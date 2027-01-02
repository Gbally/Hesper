"""Speaker diarization ("who spoke when") with sherpa-onnx: pyannote segmentation +
TitaNet speaker embeddings + clustering. CPU-only, no account/token needed."""

import os
from dataclasses import dataclass

import numpy as np

from .config import MODELS_DIR

SEGMENTATION_MODEL = MODELS_DIR / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx"
EMBEDDING_MODEL = MODELS_DIR / "nemo_en_titanet_small.onnx"


@dataclass
class Turn:
    start: float
    end: float
    speaker: int  # 0-based, ordered by first appearance


def diarize(audio: np.ndarray, num_speakers: int = 0, threshold: float = 0.5) -> list[Turn]:
    import sherpa_onnx

    for model in (SEGMENTATION_MODEL, EMBEDDING_MODEL):
        if not model.exists():
            raise SystemExit(f"Missing model {model} — run ./setup.sh")

    threads = max(1, (os.cpu_count() or 4) // 2)
    config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(SEGMENTATION_MODEL)),
            num_threads=threads,
        ),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(EMBEDDING_MODEL), num_threads=threads),
        clustering=sherpa_onnx.FastClusteringConfig(
            num_clusters=num_speakers if num_speakers > 0 else -1, threshold=threshold
        ),
        min_duration_on=0.3,
        min_duration_off=0.5,
    )
    if not config.validate():
        raise SystemExit("Invalid diarization config (check the model files)")
    sd = sherpa_onnx.OfflineSpeakerDiarization(config)
    segments = sd.process(audio).sort_by_start_time()

    # Renumber speakers by order of first appearance → "Speaker 1" talks first.
    order: dict[int, int] = {}
    turns = []
    for s in segments:
        spk = order.setdefault(s.speaker, len(order))
        turns.append(Turn(float(s.start), float(s.end), spk))
    return turns


CRUMB = 10.0  # seconds of speech: too little for a reliable voiceprint
MAIN_VOICE = 30.0


def overlaps(turns: list[Turn]) -> list[tuple[float, float]]:
    """The stretches where two speakers or more talk at once."""
    events = sorted([(t.start, 1) for t in turns] + [(t.end, -1) for t in turns])
    out, n, since = [], 0, None
    for x, d in events:
        n += d
        if n >= 2 and since is None:
            since = x
        elif n < 2 and since is not None:
            if x > since:
                out.append((since, x))
            since = None
    return out


def clean(t: Turn, both: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The parts of a turn where nobody else talks."""
    parts, s = [], t.start
    for a, b in both:
        if b <= s or a >= t.end:
            continue
        if a > s:
            parts.append((s, a))
        s = max(s, b)
    if s < t.end:
        parts.append((s, t.end))
    return parts


def drop_overlap_crumbs(turns: list[Turn]) -> list[Turn]:
    """Two people talking at once often come out as a third "speaker": a few seconds of mixed
    voices (in a 53-min call, 4 of 14 speakers had 3–4 s, 54–93 % of it over someone else). Not a
    person: the app would ask who it is, and nobody could tell from its clips. Such a speaker's
    turns go, and its words go to whoever was talking then."""
    both = overlaps(turns)
    if not both:
        return turns
    said: dict[int, float] = {}
    alone: dict[int, float] = {}
    for t in turns:
        said[t.speaker] = said.get(t.speaker, 0.0) + t.end - t.start
        alone[t.speaker] = alone.get(t.speaker, 0.0) + sum(b - a for a, b in clean(t, both))
    mixed = {s for s in said if said[s] < CRUMB and alone[s] < 0.5 * said[s]}
    if not mixed or len(mixed) == len(said):
        return turns
    return [t for t in turns if t.speaker not in mixed]


def consolidate(turns: list[Turn], prints: dict, max_speakers: int = 0, same: float = 0.7) -> list[Turn]:
    """Clean up over-split diarization: one person often comes out as several "speakers" (a
    change of tone, a noisy stretch, VoIP compression). Speakers whose voiceprints match
    (cosine ≥ `same`; the same voice scores 0.9+, different people ≤ ~0.6) are merged; while
    there are more than `max_speakers` (e.g. the calendar's attendees), the smallest ones join
    the voice they're closest to (≥ 0.5). Speakers with too little speech for a voiceprint
    join the nearest turn's."""
    sizes: dict[int, float] = {}
    for t in turns:
        sizes[t.speaker] = sizes.get(t.speaker, 0.0) + t.end - t.start
    groups = {spk: [spk] for spk in prints}
    centre = {spk: prints[spk] / (np.linalg.norm(prints[spk]) or 1) for spk in prints}
    weight = {spk: sizes.get(spk, 0.0) for spk in prints}

    def merge(a: int, b: int):
        v = centre[a] * weight[a] + centre[b] * weight[b]
        centre[a], weight[a] = v / (np.linalg.norm(v) or 1), weight[a] + weight[b]
        groups[a] += groups.pop(b)
        del centre[b], weight[b]

    while len(groups) > 1:
        keys = sorted(groups)
        sim, a, b = max((float(centre[a] @ centre[b]), a, b) for i, a in enumerate(keys) for b in keys[i + 1:])
        if sim >= same:
            merge(a, b)
            continue
        if not max_speakers or len(groups) <= max_speakers:
            break
        # More voices than people invited: the extra one is most likely a few seconds of
        # someone in another tone, not one of two people who both talked a lot (their voices
        # can be closer). So the smallest joins the voice it's closest to — if at all alike: an
        # uninvited guest must not be glued to someone else.
        for small in sorted(groups, key=weight.get):
            sim, near = max((float(centre[small] @ centre[o]), o) for o in groups if o != small)
            if sim >= 0.5:
                merge(near, small)
                break
        else:
            break
    # Crumbs: a "speaker" with a few seconds of speech in a long call is mostly one of the main
    # voices in another tone (36 speakers for 6 people in a 50-min call). Its voiceprint is too
    # short to match well, so it joins the main voice it is clearly closest to; a crumb alike to
    # none, or to two main voices as much, stays apart (someone who only said hello).
    main = [g for g in groups if weight[g] >= MAIN_VOICE]
    if len(main) >= 2:
        for small in [g for g in groups if weight[g] < CRUMB]:
            sims = sorted(((float(centre[small] @ centre[m]), m) for m in main), reverse=True)
            if sims[0][0] >= 0.4 and sims[0][0] - sims[1][0] >= 0.1:
                groups[sims[0][1]] += groups.pop(small)
    owner = {spk: g for g, members in groups.items() for spk in members}

    merged = [Turn(t.start, t.end, owner[t.speaker]) for t in turns if t.speaker in owner]
    if merged:  # speakers without a voiceprint: whoever talks closest in time
        for t in turns:
            if t.speaker not in owner:
                mid = (t.start + t.end) / 2
                near = min(merged, key=lambda m: abs((m.start + m.end) / 2 - mid))
                merged.append(Turn(t.start, t.end, near.speaker))
    else:
        merged = list(turns)
    merged.sort(key=lambda t: t.start)

    order: dict[int, int] = {}
    return [Turn(t.start, t.end, order.setdefault(t.speaker, len(order))) for t in merged]


def speakers(audio: np.ndarray, n: int, threshold: float, cap: int = 0) -> tuple[list[Turn], dict]:
    """Who spoke when, cleaned up, with one voiceprint per speaker: the segmentation method, used
    before 2027-01 (config speaker_method = "segmentation"; the default is speakers_from_words). Run
    in its own process (see cli): sherpa-onnx holds Python's lock while it works, which would stall
    Whisper."""
    from .audio import condense
    from .transcribe import speech_pieces
    from .voices import speaker_prints

    # Like transcription: only the stretches with speech (often half the track or less).
    pieces = speech_pieces(audio)
    if not pieces:  # nothing but silence (e.g. an imported file): no speakers
        return [], {}
    short, original = condense(audio, pieces)
    turns = [Turn(*original(t.start, t.end), t.speaker) for t in diarize(short, n, threshold)]
    turns = [t for t in turns if t.end > t.start]
    if n <= 0 and len({t.speaker for t in turns}) > 1:
        turns = drop_overlap_crumbs(turns)
        turns = consolidate(turns, speaker_prints(audio, turns), max_speakers=cap)
    return turns, speaker_prints(audio, turns)


# ---------------------------------------------------------------- speakers from the words (default)

SR = 16_000
PIECE_GAP = 0.5       # seconds without words that end a piece of speech
PIECE_LONGEST = 12.0  # longer stretches are cut, so a piece rarely holds two voices
SENTENCE_END = (".", "?", "!", "。", "？", "！")
# Pieces whose voiceprints are this alike (cosine, on average) are one voice: strict, because clean
# audio makes different voices alike too (two synthetic voices: 0.58 piece to piece, the same voice
# 0.85), and the extra splits of noisy audio (AMI: one person's pieces 0.5–0.6) are merged after.
SAME_PIECE = 0.65
SAME_VOICE = 0.7      # voices whose minute-long voiceprints are this alike are one person (consolidate's)
SMALL_VOICE = 5.0     # seconds: a "voice" with less is usually a few pieces of a main voice in another tone…
DISTINCT = 0.35       # …unless it sounds like none of them (cosine below this to each) over DISTINCT_MIN s or more:
DISTINCT_MIN = 1.5    # someone who only asks a question
SMALL_LABEL = 0.05    # at the end, a voice with under this share of the speech joins the closest bigger one if their
SMALL_SAME = 0.65     # voiceprints are this alike: the same person in another tone. Never for speaking little alone
                      # (AMI: a person's extra voices sit at a median 0.63 from their main one, other people at 0.35;
                      # a 3 % share rule tried before kept 1 quiet person in 80, eval/asr_bench/ami_quiet.py).


def word_pieces(words: list, gap: float = PIECE_GAP, longest: float = PIECE_LONGEST) -> list[tuple[int, int]]:
    """The words cut into pieces of speech, as index ranges [i, j): at pauses of `gap` s or more, at
    ends of sentence, and when a piece would pass `longest` s. People take turns where speech breaks,
    so one piece is almost always one voice."""
    out, first = [], 0
    for i in range(1, len(words)):
        prev, w = words[i - 1], words[i]
        if (w.start - prev.end >= gap or prev.text.rstrip().endswith(SENTENCE_END)
                or w.end - words[first].start > longest):
            out.append((first, i))
            first = i
    if words:
        out.append((first, len(words)))
    return out


def average_linkage(x: np.ndarray, cut: float = 1.0, clusters: int = 0) -> list[int]:
    """Groups the rows of `x` (unit vectors) by average cosine distance: the two closest groups merge
    while they are at most `cut` apart, or, when `clusters` > 0, until that many are left. The same
    groups as scipy's average linkage cut at that height (the PCs don't ship scipy). A group number
    per row."""
    n = len(x)
    if n < 2:
        return [0] * n
    d = 1.0 - x.astype(np.float64) @ x.astype(np.float64).T
    np.fill_diagonal(d, np.inf)
    size = np.ones(n)
    alive = np.ones(n, dtype=bool)
    members = {i: [i] for i in range(n)}
    nearest = d.argmin(axis=1)
    best = d[np.arange(n), nearest]
    while len(members) > max(clusters, 1):
        a = int(np.argmin(best))
        b = int(nearest[a])
        if not clusters and best[a] > cut:
            break
        new = (size[a] * d[a] + size[b] * d[b]) / (size[a] + size[b])
        d[a], d[:, a] = new, new
        d[a, a] = np.inf
        d[b], d[:, b] = np.inf, np.inf
        size[a] += size[b]
        alive[b] = False
        best[b] = np.inf
        members[a] += members.pop(b)
        closer = alive & (d[a] < best)
        nearest[closer], best[closer] = a, d[a][closer]
        for i in np.flatnonzero(alive & ((nearest == a) | (nearest == b))).tolist() + [a]:
            nearest[i] = int(np.argmin(d[i]))
            best[i] = d[i, nearest[i]]
    label = [0] * n
    for g, (_, rows) in enumerate(sorted(members.items())):
        for r in rows:
            label[r] = g
    return label


def merge_small(audio: np.ndarray, turns: list[Turn], same: float = SMALL_SAME, share: float = SMALL_LABEL,
                cache: dict | None = None) -> list[Turn]:
    """A voice with under `share` of the speech joins the closest bigger voice if their voiceprints
    are `same` alike (cosine), the smallest first, one at a time (the merged voice gets a new print).
    A small voice unlike everyone stays: a quiet person is not merged for speaking little. `cache`
    keeps each voice's print by its turns (the turns of one transcript don't overlap, so a voice's
    print depends on its own turns only)."""
    from .voices import speaker_prints

    cache = {} if cache is None else cache

    def print_of(spk):
        mine = [t for t in turns if t.speaker == spk]
        key = tuple((t.start, t.end) for t in mine)
        if key not in cache:
            v = speaker_prints(audio, mine).get(spk)
            cache[key] = None if v is None or not np.linalg.norm(v) else v / np.linalg.norm(v)
        return cache[key]

    while True:
        size: dict[int, float] = {}
        for t in turns:
            size[t.speaker] = size.get(t.speaker, 0.0) + t.end - t.start
        if len(size) < 2:
            return turns
        pair = None
        for g in sorted(size, key=size.get):
            if size[g] >= share * sum(size.values()):
                break
            mine = print_of(g)
            close = [(float(mine @ print_of(h)), h) for h in size
                     if size[h] > size[g] and mine is not None and print_of(h) is not None]
            if close and max(close)[0] >= same:
                pair = (g, max(close)[1])
                break
        if pair is None:
            return turns
        turns = [Turn(t.start, t.end, pair[1] if t.speaker == pair[0] else t.speaker) for t in turns]


def speakers_from_words(audio: np.ndarray, words: list, n: int = 0, cap: int = 0, same_piece: float = SAME_PIECE,
                        same_voice: float | None = SAME_VOICE, small_same: float | None = SMALL_SAME,
                        distinct: float | None = DISTINCT) -> tuple[list[Turn], dict]:
    """Who spoke when, found from the transcript (the default since 2027-01): the words are cut into
    pieces where speech breaks (word_pieces); each piece of a second or more gets a voiceprint, and
    the pieces are grouped by voice (average_linkage, cosine ≥ `same_piece`). Pieces of 0.5–1 s join
    the closest voice; shorter ones, the speaker before. A voice with under SMALL_VOICE s is a few
    pieces of a main voice in another tone and joins the closest one, unless it sounds like none of
    them (cosine < `distinct`). Then, as with segmentation, voices whose minute-long prints match are
    merged (consolidate: `same_voice`, at most `cap` people; None skips this), and a voice with little
    speech joins a bigger one only if their prints are alike (merge_small: `small_same`): never for
    speaking little alone, so someone who only asks a question keeps their label. n > 0: exactly n
    speakers. A change of speaker can only fall where speech breaks. On 10 AMI meetings (TheWhisper's
    words), words given to the wrong person: 10.4 % of all words with segmentation, 5.1 % with this,
    in seconds and about 1.3 GB, against minutes and up to 7 GB (eval/asr_bench/ami_speakers.py);
    with one person cut to a few seconds, they keep a label of their own (eval/asr_bench/ami_quiet.py,
    2027-01). Returns the turns and a voiceprint per speaker."""
    from .voices import embed, speaker_prints

    if not words:
        return [], {}
    words = sorted(words, key=lambda w: w.start)  # pieces follow the words' order: in time, or a piece runs backwards
    spans = [(words[i].start, words[j - 1].end) for i, j in word_pieces(words)]
    prints = {k: embed(audio[int(a * SR): int(b * SR)]) for k, (a, b) in enumerate(spans) if b - a >= 0.5}
    long = [k for k in prints if spans[k][1] - spans[k][0] >= 1.0]
    label = dict(zip(long, average_linkage(np.stack([prints[k] for k in long]), 1 - same_piece, n))) if long else {}
    size: dict[int, float] = {}
    for k, g in label.items():
        size[g] = size.get(g, 0.0) + spans[k][1] - spans[k][0]
    centre = {g: np.mean([prints[k] for k in label if label[k] == g], axis=0) for g in size}
    main = [g for g in size if n > 0 or size[g] >= SMALL_VOICE]
    if n <= 0 and distinct is not None and main:  # a short voice unlike all the others: someone, not a tone
        unit = {g: c / (np.linalg.norm(c) or 1) for g, c in centre.items()}
        for g in sorted(size, key=size.get, reverse=True):
            if g not in main and size[g] >= DISTINCT_MIN and max(float(unit[g] @ unit[h]) for h in main) < distinct:
                main.append(g)
    main = main or list(size)
    for k in prints:
        if label.get(k) not in main and main:
            label[k] = max(main, key=lambda g: float(prints[k] @ centre[g]))
    turns, prev = [], main[0] if main else 0
    for k, (a, b) in enumerate(spans):
        prev = label.get(k, prev)
        turns.append(Turn(a, b, prev))
    if n <= 0 and same_voice is not None and len({t.speaker for t in turns}) > 1:
        turns = consolidate(turns, speaker_prints(audio, turns), max_speakers=cap, same=same_voice)
    if n <= 0 and small_same is not None:
        turns = merge_small(audio, turns, small_same)
    order: dict[int, int] = {}
    turns = [Turn(t.start, t.end, order.setdefault(t.speaker, len(order))) for t in turns]
    return turns, speaker_prints(audio, turns)
