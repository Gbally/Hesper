"""Speech-to-text with MLX Whisper (runs on the Apple Silicon GPU).

Whisper normally picks ONE language per file (from the first 30 s). When the meeting can mix
languages (setting `language = "en,fr"`), we detect the language every few seconds — only
choosing among the allowed languages — and transcribe each stretch in its own language.
"""

import re
from dataclasses import dataclass

import numpy as np

from .audio import condense

SR = 16_000
WHISPER_CACHE_LIMIT = 1_000_000_000  # bytes of freed GPU buffers MLX may keep while Whisper runs

# Phrases Whisper tends to invent on silence / music.
HALLUCINATIONS = {
    "thank you.", "thank you", "thanks for watching!", "thanks for watching.", "you",
    "bye.", "bye!", "merci.", "sous-titrage st' 501", "sous-titres réalisés par la communauté d'amara.org",
    "subtitles by the amara.org community", ".", "...",
}


@dataclass
class Word:
    start: float
    end: float
    text: str  # includes its leading space, as produced by Whisper
    lang: str = ""


def parse_languages(setting: str) -> list[str]:
    return [l.strip().lower() for l in setting.split(",") if l.strip()]


def transcribe(audio: np.ndarray, model: str, language: str = "", vocabulary: str = "",
               own_mic: bool = False, prefer: str = "") -> tuple[list[Word], str]:
    """Returns the words and the main language code. Only the stretches with speech go through
    Whisper: in a call, each track is silent while the others talk (often two thirds of the
    time), so they are cut out first and the word timings put back on the original timeline.
    `own_mic`: the track is your microphone, where your voice is by far the loudest — the
    meeting's voices leaking from the speakers can be cut out too. `prefer`: the language to stay in
    unless a stretch clearly is another one (the mic: the meeting's language)."""
    pieces = speech_pieces(audio, relative=0.12 if own_mic else 0.04)
    kept = sum(e - s for s, e in pieces)
    if not pieces or kept > 0.85 * len(audio) / SR:
        return _transcribe_all(audio, model, language, vocabulary, prefer)
    print(f"   {kept / 60:.1f} of {len(audio) / SR / 60:.1f} min have speech", flush=True)
    short, original = condense(audio, pieces)
    words, lang = _transcribe_all(short, model, language, vocabulary, prefer)
    for w in words:
        w.start, w.end = original(w.start, w.end, word=True)
    # In time order, which the passes above don't guarantee: a word put in the next stretch (its middle is there) can
    # pass one that overlaps it. Out of order, a speaker piece and a line ran backwards (2027-01, a synthetic call).
    return sorted(words, key=lambda w: w.start), lang


def speech_pieces(audio: np.ndarray, relative: float = 0.04) -> list[tuple[float, float]]:
    """Stretches worth transcribing: speech with a little margin, close ones joined. Lenient on
    purpose (a quiet participant must not be cut out); only clear silence is dropped."""
    total = len(audio) / SR
    out: list[list[float]] = []
    for s, e in speech_regions(audio, relative=relative):
        s, e = max(0.0, s - 0.3), min(total, e + 0.3)
        if out and s - out[-1][1] < 1.0:
            out[-1][1] = e
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]


def _transcribe_all(audio: np.ndarray, model: str, language: str, vocabulary: str,
                    prefer: str = "") -> tuple[list[Word], str]:
    langs = parse_languages(language)
    words, lang = _transcribe_in(langs, audio, model, vocabulary, prefer)
    other = _other_language(audio, model, langs, words) if langs else ""
    if other:
        print(f"   hardly a word in {', '.join(langs)}, it sounds like {other}: transcribing again", flush=True)
        again, _ = _transcribe(audio, model, other, vocabulary)
        if len(again) > len(words):
            return again, other
    return words, lang


def _other_language(audio: np.ndarray, model: str, langs: list[str], words: list[Word]) -> str:
    """The language really spoken, when the ones chosen in Settings left a track with speech almost
    empty: a call in French with only English ticked lost everything the others said (Windows)."""
    regions = speech_regions(audio)
    spoken = sum(e - s for s, e in regions)
    if spoken < 10 or len(words) >= 0.5 * spoken:  # people say 2 to 3 words a second
        return ""
    clips = sorted(((s, min(e, s + 20)) for s, e in regions if e - s >= 1.5), key=lambda c: c[0] - c[1])[:5]
    if not clips:
        return ""
    detect = _language_probs(model, small=False)  # the model in use: the small one may not be on disk
    total: dict[str, float] = {}
    for s, e in clips:
        for lang, p in detect(audio[int(s * SR): int(e * SR)]).items():
            total[lang] = total.get(lang, 0) + float(p) / len(clips)
    best = max(total, key=total.get)
    return best if best not in langs and total[best] >= 0.6 else ""  # noise is no language for sure


def _transcribe_in(langs: list[str], audio: np.ndarray, model: str, vocabulary: str,
                   prefer: str = "") -> tuple[list[Word], str]:
    """Transcribes in the languages allowed (none: Whisper tells)."""
    if len(langs) <= 1:
        return _transcribe(audio, model, langs[0] if langs else None, vocabulary)

    from . import progress

    progress.whisper_span(0.0, 1.0)
    runs = language_runs(audio, model, langs, prefer)  # reports 0–10 % of the stage
    used = {lang for lang, _, _ in runs}
    if len(used) <= 1:  # the whole track is in one language: one plain pass
        return _transcribe(audio, model, next(iter(used), langs[0]), vocabulary)

    words: list[Word] = []
    totals: dict[str, float] = {}
    for i, lang in enumerate(sorted(used)):
        progress.whisper_span(0.1 + 0.9 * i / len(used), 0.1 + 0.9 * (i + 1) / len(used))
        spans = [(s, e) for l, s, e in runs if l == lang]
        totals[lang] = sum(e - s for s, e in spans)
        print(f"   {lang}: {totals[lang] / 60:.1f} min", flush=True)
        # Only this language's stretches go through Whisper (not the whole track with the
        # rest silenced); the word timings are put back on the track's timeline.
        short, original = condense(audio, spans)
        w, _ = _transcribe(short, model, lang, vocabulary)
        for x in w:
            x.start, x.end = original(x.start, x.end, word=True)
        words += w
    words.sort(key=lambda w: w.start)
    progress.whisper_span(0.0, 1.0)
    return words, max(totals, key=totals.get)


def _keep(text: str, start: float, end: float, no_speech: float, logprob: float, prompt: str | None) -> bool:
    """A segment worth keeping: not one of Whisper's stock phrases over silence, nor its prompt."""
    text = text.strip().lower()
    if text in HALLUCINATIONS and end - start < 4:
        return False
    if no_speech > 0.8 and logprob < -0.7:
        return False
    return not (prompt and text.startswith("vocabulary:"))  # Whisper repeating its prompt over silence


def _transcribe(audio, model, language, vocabulary) -> tuple[list[Word], str]:
    """Whisper, then once more over the stretches with speech where it wrote nothing. It sometimes
    drops a whole turn (10–20 s): hallucination_silence_threshold throws away a window that ended
    with an invented "…", or a sentence is skipped (eval/asr_bench, "Longest gap")."""
    words, lang = _whisper(audio, model, language, vocabulary)
    if len(words) < 0.5 * sum(e - s for s, e in speech_regions(audio)):
        return words, lang  # hardly a word: not a dropped turn but the wrong language (_other_language)
    gaps = speech_gaps(audio, words)
    if not gaps:
        return words, lang
    print(f"   {sum(e - s for s, e, _ in gaps):.0f} s of speech without words: transcribing it again", flush=True)
    found, filled = [], []
    for lg, part in sorted(_gap_languages(audio, model, gaps, language, lang).items()):
        short, original = condense(audio, [(s, e) for s, e, _ in part])
        again, _ = _whisper(short, model, lg, vocabulary)
        for w in again:
            w.start, w.end = original(w.start, w.end, word=True)  # stays within its stretch
        # Over noise (music, typing, a hum) Whisper may write a word or two ("I don't know."): a stretch's
        # words count only if there are as many as speech has (2 to 3 a second; at least 1 is asked).
        for s, e, speech in part:
            inside = [w for w in again if s <= w.start <= e]
            if len(inside) >= speech:
                found += inside
                filled.append((s, e))
    print(f"   {len(found)} words found again", flush=True)
    kept = [w for w in words if not any(s <= w.start < e for s, e in filled)]  # a stray word, written again
    return sorted(kept + found, key=lambda w: w.start), lang


def _gap_languages(audio: np.ndarray, model: str, gaps: list, language, lang: str) -> dict[str, list]:
    """The holes to transcribe again, by language. A language given (Settings, or this stretch's in a
    mixed meeting): all in it. Left to Whisper, which took the track's language from its first 30 s: a
    hole may hold turns in another language — TheWhisper leaves those out rather than write them in the
    track's (a call in English, its French turns: 2 of 6 lost, 2027-01) — so a hole is cut at its
    silences (1 s or more) and each turn goes in the language heard in it, when that is clear (≥ 0.5),
    else in the track's; neighbouring turns in one language stay one stretch."""
    if language:
        return {language: list(gaps)}
    try:
        detect = _language_probs(model)
    except Exception:  # no detection model (offline, not downloaded): as before
        return {lang: list(gaps)}
    regions = speech_regions(audio)
    out: dict[str, list] = {}
    for s, e, _ in gaps:
        turns: list[list[float]] = []
        for a, b in regions:
            a, b = max(a, s), min(b, e)
            if b <= a:
                continue
            if turns and a - turns[-1][1] < 1.0:
                turns[-1][1] = b
            else:
                turns.append([a, b])
        said, prev = [], lang
        for a, b in turns:
            heard = {}
            if b - a >= 1.0:
                try:
                    heard = dict(detect(audio[int(a * SR): int(b * SR)]))
                except Exception:
                    pass
            best = max(heard, key=heard.get) if heard else prev
            prev = best if not heard or heard[best] >= 0.5 else lang
            if said and said[-1][0] == prev:
                said[-1][2] = b
                said[-1][3] += b - a
            else:
                said.append([prev, a, b, b - a])
        for lg, a, b, speech in said:
            out.setdefault(lg, []).append((max(s, a - 0.3), min(e, b + 0.3), speech))
    return out


LONGEST_WORD = 1.5  # seconds: a word timed longer is stretched over speech Whisper didn't write (9 s seen)
STRAY = 2           # words: at most this many alone amid speech without words don't end a hole


def speech_gaps(audio: np.ndarray, words: list[Word], least: float = 3.0) -> list[tuple[float, float, float]]:
    """Stretches between two words (or before the first, after the last) holding at least `least`
    seconds of speech: [(start, end, seconds of speech)], cut to the speech in them. Whisper's dropped
    turns hold 10–20 s; the holes of a normal transcript, under 2 s (measured on eval/asr_bench).
    A dropped turn may keep a stray word or two: one or two words with a second of speech without
    words on each side don't split it, and a word timed over many seconds covers only its first
    LONGEST_WORD (both seen on a French turn of an English call, PC test of 0.8.0)."""
    total = len(audio) / SR
    regions = speech_regions(audio)
    spans = [(w.start, min(w.end, w.start + LONGEST_WORD)) for w in sorted(words, key=lambda w: w.start)]
    edges = [0.0] + [t for span in spans for t in span] + [total]
    holes = []  # between word i-1 and word i: (start, end, speech pieces, seconds of speech)
    for s, e in zip(edges[::2], edges[1::2]):
        inside = [(max(a, s), min(b, e)) for a, b in regions if b > s and a < e]
        # a bit of speech against a word is that word's own end (its timing stops a little early)
        inside = [(a, b) for a, b in inside if b - a >= 0.5 or s < a and b < e]
        holes.append((s, e, inside, sum(b - a for a, b in inside)))
    big = [i for i, h in enumerate(holes) if h[3] >= 1.0]
    runs: list[list[int]] = []  # holes joined across stray words
    for i in big:
        if runs and i - runs[-1][-1] <= STRAY:
            runs[-1].append(i)
        else:
            runs.append([i])
    gaps = []
    for run in runs:
        part = holes[run[0]: run[-1] + 1]
        speech = sum(h[3] for h in part)
        if speech >= least:
            pieces = [x for h in part for x in h[2]]
            gaps.append((max(part[0][0], pieces[0][0] - 0.3), min(part[-1][1], pieces[-1][1] + 0.3), speech))
    return gaps


def _whisper(audio, model, language, vocabulary) -> tuple[list[Word], str]:
    from .hardware import IS_MAC

    if not IS_MAC:
        return _transcribe_faster(audio, model, language, vocabulary)
    import importlib

    import mlx_whisper

    mt = importlib.import_module("mlx_whisper.transcribe")  # the module (the package exports a function of that name)

    # Whisper only shows its prompt to the first 30 s window when it doesn't carry text from
    # window to window (which we avoid: it causes repetition loops). The names and jargon are
    # given to every window instead, so they're spelled right for the whole meeting.
    prompt = f"Vocabulary: {vocabulary}." if vocabulary else None
    options = mt.DecodingOptions

    def with_vocabulary(**kwargs):
        if prompt and not kwargs.get("prompt"):
            kwargs["prompt"] = prompt
        return options(**kwargs)

    mt.DecodingOptions = with_vocabulary
    # MLX keeps the GPU buffers it frees, to reuse them; with no limit that cache grew to ~3 GB over
    # a meeting (peak 6 GB for Whisper alone, 8–9 GB with the speaker process beside it, over the
    # 8 GB of the Mac, which then swaps). Capped at 1 GB: the same words, 3.3–3.8 GB, and faster
    # (eval/asr_bench/ami.py and mem_probe.py, 2027-01). The notes model gets the usual limit back afterwards.
    import mlx.core as mx

    previous = mx.set_cache_limit(WHISPER_CACHE_LIMIT)
    try:
        result = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=model,
            language=language,
            word_timestamps=True,
            condition_on_previous_text=False,  # avoids repetition loops on long recordings
            hallucination_silence_threshold=2.0,
            verbose=False,  # False (not None) enables the progress bar that progress.py listens to
        )
    finally:
        mt.DecodingOptions = options
        mx.set_cache_limit(previous)
        mx.clear_cache()
    lang = result.get("language") or language or ""
    words: list[Word] = []
    for seg in result["segments"]:
        if not _keep(seg["text"], seg["start"], seg["end"], seg.get("no_speech_prob", 0), seg.get("avg_logprob", 0), prompt):
            continue
        for w in seg.get("words", []):
            if prompt and re.fullmatch(r"\s*vocabulary[,:.]", w["word"].lower()):
                continue  # the prompt's first word leaking into speech: "Vocabulary, I'm lucky as well"
            words.append(Word(float(w["start"]), float(w["end"]), w["word"], lang))
    return words, lang


_faster = {}  # faster-whisper models, loaded once: name → WhisperModel


def faster_model(name: str):
    """A faster-whisper model on the GPU when there is a usable NVIDIA one, else on the CPU."""
    if name not in _faster:
        from faster_whisper import WhisperModel

        from .hardware import device

        where, compute = device().whisper
        _faster[name] = WhisperModel(name, device=where, compute_type=compute)
    return _faster[name]


def free_faster() -> None:
    """Release the faster-whisper models (their GPU memory) before the notes model loads."""
    _faster.clear()
    import gc

    gc.collect()


def _transcribe_faster(audio, model, language, vocabulary) -> tuple[list[Word], str]:
    """faster-whisper (CTranslate2), with the settings of the MLX path: words timed, no text carried
    from window to window, the vocabulary given to every window (its "hotwords"), the same filters."""
    from . import progress

    prompt = f"Vocabulary: {vocabulary}." if vocabulary else None
    segments, info = faster_model(model).transcribe(
        audio, language=language or None, word_timestamps=True, condition_on_previous_text=False,
        hallucination_silence_threshold=2.0, hotwords=prompt, vad_filter=False)
    lang = info.language or language or ""
    words: list[Word] = []
    bar = progress._WhisperBar(total=max(info.duration, 1.0))
    with bar:
        done = 0.0
        for seg in segments:  # a generator: the transcription runs as it is read
            bar.update(max(0.0, seg.end - done))
            done = max(done, seg.end)
            if not _keep(seg.text, seg.start, seg.end, seg.no_speech_prob, seg.avg_logprob, prompt):
                continue
            for w in seg.words or []:
                if prompt and re.fullmatch(r"\s*vocabulary[,:.]", w.word.lower()):
                    continue
                words.append(Word(float(w.start), float(w.end), w.word, lang))
    return words, lang


def speech_regions(audio: np.ndarray, min_gap: float = 0.4, relative: float = 0.08) -> list[tuple[float, float]]:
    """Simple energy-based voice activity detection → [(start, end)] in seconds. A frame is
    speech when it is louder than `relative` × the track's loud level (95th percentile) and
    clearly louder (× 3) than its background (the quietest tenth of the frames) — but never needs
    more than 0.15 × the loud level: in speech without a pause, the quietest tenth is speech too.

    The background sets the bar, not a fixed level: a fixed 0.004 cut most of the speech of quiet
    recordings (AMI meetings, 2027-01: 57 % of the words of one meeting, 5 % over 30 meetings, never
    reaching Whisper nor the speaker separation). Now 0.3 %, with ~9 % of the audio still left out
    as silence."""
    hop = int(0.03 * SR)
    n = len(audio) // hop
    if n == 0:
        return []
    rms = np.sqrt(np.mean(audio[: n * hop].reshape(n, hop) ** 2, axis=1))
    loud, background = float(np.percentile(rms, 95)), float(np.percentile(rms, 10))
    threshold = max(0.0005, relative * loud, min(3 * background, 0.15 * loud))
    speech = rms > threshold
    regions, start, last = [], None, -1e9
    for i, s in enumerate(speech):
        t = i * hop / SR
        if s:
            if start is None or t - last > min_gap:
                if start is not None:
                    regions.append((start, last))
                start = t
            last = t + hop / SR
    if start is not None:
        regions.append((start, last))
    return [(s, e) for s, e in regions if e - s > 0.25]


# Small Whisper used only to tell the languages apart: as reliable as the big one between the
# allowed languages, ~20× faster (detection was most of the time of mixed-language meetings).
LANGUAGE_ID_MODEL = "mlx-community/whisper-base-mlx"
_language_id = None


def _language_id_model(fallback: str):
    """The small detection model if it's downloaded, else the transcription model."""
    global _language_id
    import mlx.core as mx

    if _language_id is None:
        try:
            from huggingface_hub import snapshot_download
            from mlx_whisper.load_models import load_model

            _language_id = load_model(snapshot_download(LANGUAGE_ID_MODEL, local_files_only=True), mx.float16)
        except Exception:
            from mlx_whisper.transcribe import ModelHolder

            return ModelHolder.get_model(fallback, mx.float16)
    return _language_id


def _language_probs(model_path: str, small: bool = True):
    """A function: a clip → {language: probability}, with the small detection model (or `model_path`)."""
    from .hardware import IS_MAC

    if not IS_MAC:
        whisper = faster_model("base" if small else model_path)  # base: ~20× faster, as reliable between the allowed languages

        def probs(clip):
            _, _, ranked = whisper.detect_language(clip)
            return dict(ranked)
        return probs
    import mlx.core as mx
    from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
    from mlx_whisper.transcribe import ModelHolder

    model = _language_id_model(model_path) if small else ModelHolder.get_model(model_path, mx.float16)

    def probs(clip):
        mel = log_mel_spectrogram(clip, n_mels=model.dims.n_mels, padding=N_SAMPLES)
        _, p = model.detect_language(pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16))
        return p
    return probs


def language_runs(audio: np.ndarray, model_path: str, allowed: list[str], prefer: str = "") -> list[tuple[str, float, float]]:
    """Split the audio into stretches of one language: [(lang, start, end)]. With `prefer`, leaving that
    language takes a clearer, longer stretch (accented English heard as French gets translated by Whisper)."""
    detect = _language_probs(model_path)

    # Group speech into windows of ~4–20 s (short bits are too short to identify reliably).
    windows: list[list[float]] = []
    for s, e in speech_regions(audio):
        while e - s > 20:
            windows.append([s, s + 20])
            s += 20
        if windows and s - windows[-1][1] < 0.6 and windows[-1][1] - windows[-1][0] < 3 and e - windows[-1][0] <= 20:
            windows[-1][1] = e
        else:
            windows.append([s, e])

    from . import progress

    runs: list[list] = []
    previous = prefer if prefer in allowed else None
    for k, (s, e) in enumerate(windows):
        progress.update(0.1 * k / max(len(windows), 1))
        clip = audio[int(s * SR): int(e * SR)]
        probs = detect(clip)
        scores = {l: float(probs.get(l, 0)) for l in allowed}
        total = sum(scores.values()) or 1
        lang = max(scores, key=scores.get)
        # Hysteresis: only switch language on a confident, long-enough window.
        sure, long = (0.9, 4) if previous == prefer else (0.75, 2)
        if previous and lang != previous and (scores[lang] / total < sure or e - s < long):
            lang = previous
        previous = lang
        if runs and runs[-1][0] == lang:
            runs[-1][2] = e
        else:
            runs.append([lang, s, e])

    # Pad each run a little so word edges aren't cut, without overlapping the next.
    out = []
    for i, (lang, s, e) in enumerate(runs):
        s = max(0.0, s - 0.3 if i == 0 else (runs[i - 1][2] + s) / 2)
        e = e + 0.3 if i == len(runs) - 1 else (e + runs[i + 1][1]) / 2
        out.append((lang, round(s, 2), round(min(e, len(audio) / SR), 2)))
    return out
