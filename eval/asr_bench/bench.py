"""Speech-to-text benchmark: Hesper's Whisper paths and other engines on the notes bench's synthetic
meetings (macOS voices, scripts in eval/notes_bench), scored against the scripts.

  bench.py audio                      make the meetings' audio (macOS, once) into work/audio
  bench.py fetch parakeet             download Parakeet TDT 0.6B v3 (int8, sherpa-onnx) into work/models
  bench.py run ENGINE [options]       transcribe every meeting → results/<date>-<tag>/
  bench.py score [RUN ...]            score runs again (after a change to the scoring)
  bench.py report                     rewrite results/README.md (all runs side by side)

Engines: whisper-mlx (Hesper on a Mac), whisper-faster (Hesper on a PC: faster-whisper),
parakeet (NVIDIA Parakeet through sherpa-onnx, which Hesper already ships). Each run is one
process, so its memory peak is its own. The results are public: run.json records the versions
and settings, never a path, a user or machine name (checked before writing). See README.md."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import socket
import subprocess
import sys
import tarfile
import time
import unicodedata
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "eval/notes_bench"))
from scenarios import SCENARIOS  # noqa: E402

WORK = Path(os.environ.get("ASR_BENCH_WORK", HERE / "work"))  # audio + downloaded models (not in git)
AUDIO, MODELS, RESULTS = WORK / "audio", WORK / "models", HERE / "results"
SR = 16000
MEETINGS = list(SCENARIOS) + ["engine"]
BENCH_VERSION = 1  # bump when the way engines are run changes
SCORER_VERSION = 1  # bump when the scoring changes (then `score` every run again)
PARAKEET = {
    "name": "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
    "url": "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
           "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2",
    "label": "NVIDIA Parakeet TDT 0.6B v3, int8 (sherpa-onnx)",
}


# ---------------------------------------------------------------- meetings

def script(name):
    """[(person, lang, text)] in spoken order."""
    if name == "engine":
        from engine_script import SCRIPT
        names = {"G": "Guillaume", "S": "Sarah", "M": "Marc"}
        return [(names[s], lang, t) for s, lang, t in SCRIPT]
    sc = SCENARIOS[name]
    return [(sc["people"][s]["name"], lang, t) for s, lang, t in sc["turns"]]


def languages(name):
    """The languages ticked in Settings for this meeting: its own, plus English (the default)."""
    return "en,fr" if name == "engine" else ",".join(sorted({lang for _, lang, _ in script(name)} | {"en"}))


def kind(name):
    langs = sorted({lang for _, lang, _ in script(name)})
    return "en" if langs == ["en"] else "fr" if langs == ["fr"] else "en+fr" if langs == ["en", "fr"] else "other"


def mix(name):
    """The meeting as one track (mic + system): echo handling and the two-track logic stay out of it."""
    tracks = [sf.read(AUDIO / name / f"{t}.caf", dtype="float32")[0] for t in ("mic", "system")]
    m = np.zeros(max(len(x) for x in tracks), np.float32)
    for x in tracks:
        m[: len(x)] += x
    return np.clip(m, -1, 1)


def cmd_audio(a):
    for name in a.meetings or MEETINGS:
        if (AUDIO / name / "truth_turns.json").exists():
            continue
        subprocess.run([sys.executable, str(REPO / "eval/notes_bench/make_audio.py"), name, str(AUDIO / name)], check=True)


def missing_voices():
    """Voices of the scripts not installed on this Mac (make_audio swaps in a default one)."""
    if platform.system() != "Darwin":
        return None
    from make_audio import installed
    have = installed()
    wanted = {v for sc in SCENARIOS.values() for p in sc["people"].values() for v in p["voice"].values()}
    wanted |= {f"{n} ({lang})" for n in ("Eddy", "Flo", "Rocko") for lang in ("English (US)", "French (France)")}
    return sorted(v for v in wanted if not any(h == v or h.startswith(v + " (") for h in have))


# ---------------------------------------------------------------- engines

def no_silence_threshold():
    """Whisper's `hallucination_silence_threshold` off (Hesper sets 2.0), to measure what it costs."""
    try:
        import mlx_whisper
        orig = mlx_whisper.transcribe
        mlx_whisper.transcribe = lambda *x, **k: orig(*x, **{**k, "hallucination_silence_threshold": None})
    except ImportError:
        pass
    try:
        from faster_whisper import WhisperModel
        orig2 = WhisperModel.transcribe
        WhisperModel.transcribe = lambda self, *x, **k: orig2(self, *x, **{**k, "hallucination_silence_threshold": None})
    except ImportError:
        pass


def hf_revision(repo):
    try:
        from huggingface_hub import snapshot_download
        return Path(snapshot_download(repo, local_files_only=True)).name
    except Exception:
        return None


def whisper_engine(a, mac):
    """Hesper's own transcription (hesper.transcribe.transcribe): silence cut out, language runs,
    hallucination filters — exactly what the app does with one track."""
    from hesper import hardware
    if not mac:
        if a.device:
            os.environ["HESPER_DEVICE"] = a.device
        hardware.IS_MAC = False  # the PC path also runs on a Mac (CPU), for comparison
    if a.no_silence_threshold:
        no_silence_threshold()
    from hesper.transcribe import LANGUAGE_ID_MODEL, transcribe
    model = a.model or ("Nibjorg/thewhisper-large-v3-turbo-mlx" if mac else "Nibjorg/thewhisper-large-v3-turbo-ct2")  # the app's

    def run(audio, name):
        words, lang = transcribe(audio, model, languages(name))
        return [(w.start, w.end, w.text) for w in words]

    if mac:
        info = {"name": model, "revision": hf_revision(model),
                "language_id": {"name": LANGUAGE_ID_MODEL, "revision": hf_revision(LANGUAGE_ID_MODEL)}}
    else:
        from faster_whisper.utils import _MODELS
        repo = _MODELS.get(model, model)
        info = {"name": model, "repo": repo, "revision": hf_revision(repo),
                "language_id": {"name": "base", "repo": _MODELS["base"], "revision": hf_revision(_MODELS["base"])},
                "device": "/".join(hardware.device().whisper)}
    settings = {"languages": "the meeting's own + en (en,fr for engine)", "silence_threshold": not a.no_silence_threshold}
    return run, info, settings


def parakeet_engine(a):
    import sherpa_onnx
    folder = Path(a.model) if a.model else MODELS / PARAKEET["name"]
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(folder / "encoder.int8.onnx"), decoder=str(folder / "decoder.int8.onnx"),
        joiner=str(folder / "joiner.int8.onnx"), tokens=str(folder / "tokens.txt"),
        num_threads=a.threads, sample_rate=SR, feature_dim=80, decoding_method="greedy_search",
        model_type="nemo_transducer", provider=a.provider)

    def run(audio, name):
        words, pieces = [], chunks(audio, a.chunk)
        for i in range(0, len(pieces), 8):
            batch, streams = pieces[i: i + 8], []
            for s, e in batch:
                st = rec.create_stream()
                st.accept_waveform(SR, audio[int(s * SR): int(e * SR)])
                streams.append(st)
            rec.decode_streams(streams)
            for (s, e), st in zip(batch, streams):
                words += to_words(st.result, s, e)
        return words

    info = {"name": PARAKEET["label"] if not a.model else folder.name, "source": PARAKEET["url"] if not a.model else None,
            "encoder_sha256": sha256_file(folder / "encoder.int8.onnx")}
    settings = {"languages": "detected by the model (it can't be told)", "chunk_s": a.chunk,
                "threads": a.threads, "provider": a.provider, "decoding": "greedy_search"}
    return run, info, settings


def cohere_engine(a):
    """Cohere Transcribe 2 nano through mlx-audio (run with work/mlx-audio-venv/bin/python), as
    ami.py runs it: words timed per 35 s window, decoding loops cut. More than one language ticked
    (always here: the meeting's own + en) → the model finds the language itself."""
    import types

    import mlx.core as mx

    import ami
    mx.set_cache_limit(1_000_000_000)
    ns = types.SimpleNamespace(model=a.model, language=None, mode="verbatim", align="window")
    inner, info, settings = ami.cohere_engine(ns)

    def run(audio, name):
        ticked = languages(name).split(",")
        ns.language = ticked[0] if len(ticked) == 1 else None
        return inner(audio)
    settings = {**settings, "languages": "detected by the model (the meeting's own + en ticked)", "mlx_cache_limit_gb": 1}
    return run, info, settings


def chunks(audio, longest):
    """Hesper's speech pieces, cut at pauses into pieces of at most `longest` s (Parakeet's full
    attention needs short inputs)."""
    from hesper.transcribe import speech_pieces, speech_regions
    out = []
    for s, e in speech_pieces(audio, relative=0.04):
        if e - s <= longest:
            out.append((s, e))
            continue
        cur = None
        for rs, re_ in speech_regions(audio[int(s * SR): int(e * SR)], min_gap=0.15, relative=0.04):
            rs, re_ = s + rs, s + re_
            if cur and re_ - cur[0] <= longest:
                cur[1] = re_
            else:
                if cur:
                    out.append(tuple(cur))
                cur = [rs, re_]
            while cur[1] - cur[0] > longest:  # no pause at all: hard cut
                out.append((cur[0], cur[0] + longest))
                cur[0] += longest
        if cur:
            out.append(tuple(cur))
    return [(max(0.0, s - 0.15), min(len(audio) / SR, e + 0.15)) for s, e in out]


def to_words(r, offset, end):
    """sherpa-onnx tokens ("▁" starts a word) and their start times → [(start, end, " word")]."""
    toks, times = list(r.tokens), list(r.timestamps)
    durs = list(getattr(r, "durations", []) or [])
    words = []
    for i, (tok, t) in enumerate(zip(toks, times)):
        t_end = t + durs[i] if i < len(durs) and durs[i] > 0 else (times[i + 1] if i + 1 < len(times) else min(t + 0.4, end - offset))
        text = tok.replace("▁", " ")
        if text.startswith(" ") or not words:  # sherpa-onnx gives "▁" as a space already
            words.append([offset + t, offset + t_end, text if text.startswith(" ") else " " + text])
        else:
            words[-1][1] = offset + t_end
            words[-1][2] += text
    return [tuple(w) for w in words if w[2].strip()]


def cmd_fetch(a):
    dest = MODELS / PARAKEET["name"]
    if (dest / "encoder.int8.onnx").exists():
        print(f"already there: {dest.relative_to(HERE)}")
        return
    MODELS.mkdir(parents=True, exist_ok=True)
    archive = MODELS / (PARAKEET["name"] + ".tar.bz2")
    print(f"downloading {PARAKEET['url']} (~490 MB)")
    urllib.request.urlretrieve(PARAKEET["url"], archive)
    with tarfile.open(archive) as t:
        t.extractall(MODELS, filter="data")
    archive.unlink()


# ---------------------------------------------------------------- run

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def packages():
    out = {"python": platform.python_version()}
    for p in ("mlx-whisper", "mlx", "mlx-audio", "faster-whisper", "ctranslate2", "sherpa-onnx", "numpy"):
        try:
            out[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            pass
    return out


def hesper_version():
    text = (REPO / "pyproject.toml").read_text()
    version = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)

    def git(*args):
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True).stdout.strip()
    # what the run depends on: the engine's code, its pinned packages, the meetings' scripts
    dirty = bool(git("status", "--porcelain", "--untracked-files=no", "--", "src", "pyproject.toml", "uv.lock",
                     "eval/notes_bench"))
    return {"version": version, "commit": git("rev-parse", "--short=10", "HEAD"), "modified": dirty}


def machine():
    m = {"arch": platform.machine()}
    if platform.system() == "Darwin":
        m["os"] = f"macOS {platform.mac_ver()[0]}"
        sysctl = lambda k: subprocess.run(["sysctl", "-n", k], capture_output=True, text=True).stdout.strip()  # noqa: E731
        m["chip"] = sysctl("machdep.cpu.brand_string")
        m["ram_gb"] = round(int(sysctl("hw.memsize")) / 2**30)
    elif platform.system() == "Windows":
        m["os"] = f"Windows {platform.release()} ({platform.version()})"
        try:  # never lose a run over this
            import ctypes
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                m["chip"] = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()

            class Mem(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                    [(n, ctypes.c_ulonglong) for n in ("total", "free", "pt", "pf", "vt", "vf", "ve")]
            mem = Mem(length=ctypes.sizeof(Mem))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                m["ram_gb"] = round(mem.total / 2**30)
        except Exception:
            m.setdefault("chip", platform.processor() or None)
    else:
        m["os"] = f"{platform.system()} {platform.release()}"
        m["chip"] = platform.processor() or None
        try:
            m["ram_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)
        except (ValueError, AttributeError, OSError):
            pass
    if platform.system() != "Darwin":  # the NVIDIA GPU, when there is one (the app runs Whisper on it)
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                                 capture_output=True, text=True, timeout=10).stdout.strip().splitlines()
            if out:
                name, memory, driver = (x.strip() for x in out[0].split(","))
                m["gpu"] = {"name": name, "memory": memory, "driver": driver}
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return m


def peak_memory():
    """(process peak in GB, MLX GPU peak in GB or None)."""
    rss = None
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss = r / 1e9 if platform.system() == "Darwin" else r * 1024 / 1e9  # bytes on macOS, KB on Linux
    except ImportError:
        pass
    if platform.system() == "Windows":
        try:  # the process's peak working set
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + \
                    [(n, ctypes.c_size_t) for n in ("peak_ws", "ws", "a", "b", "c", "d", "pf", "peak_pf")]
            k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            c = Counters(cb=ctypes.sizeof(Counters))
            if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
                rss = c.peak_ws / 1e9
        except Exception:
            pass
    gpu = None
    if "mlx.core" in sys.modules:
        import mlx.core as mx
        gpu = (mx.get_peak_memory() if hasattr(mx, "get_peak_memory") else mx.metal.get_peak_memory()) / 1e9
    return rss, gpu


def check_public(text):
    """Nothing in a result may say whose computer it ran on."""
    home = str(Path.home())
    for secret in {home, json.dumps(home)[1:-1], socket.gethostname(), socket.gethostname().split(".")[0]}:
        if secret and len(secret) > 3 and secret in text:
            raise SystemExit(f"refusing to write a result containing '{secret}'")


def write_json(path, data, one_per_line=None):
    if one_per_line:  # transcripts: one word per line, so git diffs stay readable
        body = ",\n".join(json.dumps(x, ensure_ascii=False) for x in data[one_per_line])
        rest = json.dumps({k: v for k, v in data.items() if k != one_per_line}, ensure_ascii=False)[1:-1]
        text = "{" + rest + (", " if rest else "") + f'"{one_per_line}": [\n' + body + "\n]}\n"
    else:
        text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    check_public(text)
    path.write_text(text)


def cmd_run(a):
    meetings = a.meetings or MEETINGS
    missing = [m for m in meetings if not (AUDIO / m / "truth_turns.json").exists()]
    if missing:
        raise SystemExit(f"no audio for {', '.join(missing)}: run `bench.py audio` first (on a Mac)")
    started = datetime.now(timezone.utc)
    tag = a.tag or a.engine
    out = RESULTS / f"{started:%Y-%m-%d}-{tag}"
    if out.exists() and not a.force:
        raise SystemExit(f"{out.relative_to(HERE)} exists (--force to replace it, or --tag another name)")
    (out / "transcripts").mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    if a.engine == "parakeet":
        run, model, settings = parakeet_engine(a)
    elif a.engine == "cohere-mlx":
        run, model, settings = cohere_engine(a)
    else:
        run, model, settings = whisper_engine(a, mac=a.engine == "whisper-mlx")
    run(mix(meetings[0])[: 5 * SR], meetings[0])  # model load + first pass
    load = time.time() - t0

    total_audio = total_time = 0.0
    per = {}
    for name in meetings:
        audio = mix(name)
        t = time.time()
        words = run(audio, name)
        dt, dur = time.time() - t, len(audio) / SR
        total_audio, total_time = total_audio + dur, total_time + dt
        per[name] = {"audio_s": round(dur, 1), "time_s": round(dt, 1),
                     "audio_sha256": hashlib.sha256(np.round(audio * 32767).astype(np.int16).tobytes()).hexdigest()[:16]}
        # the truth (who spoke when, from make_audio) travels with the transcript: scoring needs no audio
        turns = json.loads((AUDIO / name / "truth_turns.json").read_text())
        write_json(out / "transcripts" / f"{name}.json",
                   {"turns": turns, "words": [[round(float(s), 2), round(float(e), 2), w] for s, e, w in words]},
                   one_per_line="words")
        print(f"{tag:24} {name:16} {dur / 60:5.1f} min  {dt:6.1f} s  x{dur / dt:5.1f}", flush=True)

    rss, gpu = peak_memory()
    write_json(out / "run.json", {
        "bench": BENCH_VERSION, "date": f"{started:%Y-%m-%d}", "engine": a.engine, "tag": tag, "note": a.note,
        "hesper": hesper_version(), "model": model, "settings": settings, "packages": packages(),
        "machine": machine(), "voices_missing": missing_voices(),
        "timing": {"load_s": round(load, 1), "audio_s": round(total_audio, 1), "time_s": round(total_time, 1),
                   "x_realtime": round(total_audio / total_time, 1),
                   "peak_rss_gb": rss and round(rss, 2), "mlx_peak_gb": gpu and round(gpu, 2)},
        "meetings": per})
    score_run(out)
    print(f"{tag}: {total_audio / 60:.0f} min in {total_time:.0f} s (x{total_audio / total_time:.1f}), "
          f"load {load:.0f} s → {out.relative_to(HERE)}")


# ---------------------------------------------------------------- scoring

NUMBERS = set("""zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen
seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion
third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth
seventeenth eighteenth nineteenth twentieth thirtieth
percent euros euro dollars dollar pounds k
zéro un une deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize vingt trente quarante
cinquante soixante cent cents mille million millions pour
cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce quince veinte treinta cuarenta cincuenta cien mil
por ciento
null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf zwanzig dreißig vierzig fünfzig hundert tausend prozent
zero uno due tre quattro cinque sei sette otto nove dieci venti trenta quaranta cinquanta cento mille percento
um uma dois duas três quatro cinco seis sete oito nove dez vinte trinta quarenta cinquenta cem mil
""".split())


def norm_tokens(text):
    """Lowercase words without punctuation. Numbers are left out on both sides: the scripts spell them
    ("fifteen percent"), engines write "15 %" — neither is wrong."""
    t = unicodedata.normalize("NFC", text).lower().replace("’", "'").replace("‘", "'")
    t = re.sub(r"[-–—/]", " ", t)
    t = re.sub(r"[^\w' ]", " ", t)
    out = []
    for w in t.split():
        w = w.strip("'")
        if not w or re.fullmatch(r"\d+(st|nd|rd|th|er|e|o|a|º|ª)?", w) or w in NUMBERS:
            continue
        out.append(w)
    return out


def wer(ref, hyp):
    """Word errors (Levenshtein over words: substituted + missing + extra), vectorised row by row."""
    if not ref:
        return 0
    vocab = {}
    r = np.array([vocab.setdefault(w, len(vocab)) for w in ref])
    h = np.array([vocab.setdefault(w, len(vocab)) for w in hyp])
    prev = idx = np.arange(len(h) + 1)
    for i in range(1, len(r) + 1):
        tmp = np.empty(len(h) + 1, dtype=np.int64)
        tmp[0] = i
        tmp[1:] = np.minimum(prev[1:] + 1, prev[:-1] + (h != r[i - 1]))
        prev = np.minimum.accumulate(tmp - idx) + idx
    return int(prev[-1])


def hyp_words(words):
    """Pieces without a leading space belong to the word before ("d" + "'avoir")."""
    groups = []
    for s, e, text in sorted(words, key=lambda w: w[0]):
        if groups and not text.startswith(" "):
            groups[-1][1], groups[-1][2] = e, groups[-1][2] + text
        else:
            groups.append([s, e, text])
    return [(w, (s + e) / 2) for s, e, text in groups for w in norm_tokens(text)]


def score_meeting(run, name):
    data = json.loads((run / "transcripts" / f"{name}.json").read_text())
    words, turns = data["words"], data.get("turns")
    lines = script(name)
    ref, ref_person = [], []
    for person, _, text in lines:
        for w in norm_tokens(text):
            ref.append(w)
            ref_person.append(person)
    hyp = hyp_words(words)
    hw = [w for w, _ in hyp]
    errors = wer(ref, hw)
    blocks = SequenceMatcher(None, ref, hw, autojunk=False).get_matching_blocks()

    right = matched = None
    if turns:  # timing: is each recognised word inside the turn of the person who said it?
        def who(t):
            inside = [x for x in turns if x["start"] - 0.2 <= t <= x["end"] + 0.2]
            if inside:
                return min(inside, key=lambda x: abs((x["start"] + x["end"]) / 2 - t))["person"]
            return min(turns, key=lambda x: min(abs(x["start"] - t), abs(x["end"] - t)))["person"]
        right = matched = 0
        for b in blocks:
            for k in range(b.size):
                matched += 1
                right += who(hyp[b.b + k][1]) == ref_person[b.a + k]

    names = {p.lower() for p, _, _ in lines} | {n.split()[0].lower() for n in SCENARIOS.get(name, {}).get("calendar", [])}
    said, heard = Counter(w for w in ref if w in names), Counter(w for w in hw if w in names)
    # the longest stretch of the script missing from the transcript (whole sentences dropped)
    holes, at = [], 0
    for b in blocks:
        holes.append(b.a - at)
        at = b.a + b.size
    return {"kind": kind(name), "ref_words": len(ref), "errors": errors, "wer": round(errors / len(ref), 4),
            "names_said": sum(said.values()), "names_heard": sum(min(heard[n], said[n]) for n in said),
            "longest_gap_words": max(holes, default=0), "timed_right": right, "timed_matched": matched}


def score_run(run):
    meetings = sorted((p.stem for p in (run / "transcripts").glob("*.json")), key=lambda m: MEETINGS.index(m))
    per = {m: score_meeting(run, m) for m in meetings}
    total = {"ref_words": sum(r["ref_words"] for r in per.values()), "errors": sum(r["errors"] for r in per.values())}
    total["wer"] = round(total["errors"] / total["ref_words"], 4)
    for k in ("en", "fr", "en+fr", "other"):
        rs = [r for r in per.values() if r["kind"] == k]
        if rs:
            total[f"wer_{k}"] = round(sum(r["errors"] for r in rs) / sum(r["ref_words"] for r in rs), 4)
    total["names"] = [sum(r["names_heard"] for r in per.values()), sum(r["names_said"] for r in per.values())]
    if all(r["timed_matched"] for r in per.values()):
        total["timed_right"] = round(sum(r["timed_right"] for r in per.values()) / sum(r["timed_matched"] for r in per.values()), 4)
    write_json(run / "score.json", {"scorer": SCORER_VERSION, "complete": meetings == MEETINGS, "total": total, "meetings": per})
    return total


def cmd_score(a):
    runs = [RESULTS / r for r in a.runs] if a.runs else sorted(p for p in RESULTS.iterdir() if (p / "run.json").exists())
    for run in runs:
        t = score_run(run)
        print(f"{run.name:48} WER {100 * t['wer']:.1f} %  names {t['names'][0]}/{t['names'][1]}")
    cmd_report(a)


# ---------------------------------------------------------------- report

def pct(x):
    return "—" if x is None else f"{100 * x:.1f} %"


def cmd_report(a):
    runs = []
    for p in sorted(RESULTS.iterdir()):
        if (p / "run.json").exists() and (p / "score.json").exists():
            runs.append((p.name, json.loads((p / "run.json").read_text()), json.loads((p / "score.json").read_text())))
    lines = [
        "# Speech-to-text benchmark results",
        "",
        "Written by `bench.py report` — don't edit by hand. What the tests are and how they're scored:",
        "[../README.md](../README.md). Word error rate (WER): lower is better.",
        "",
        "| Run | Engine and model | Hesper | WER | EN | FR | EN+FR | Other | Names | Longest gap | Speed | Load | Memory | Machine |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, r, s in runs:
        t, tm, h = s["total"], r["timing"], r["hesper"]
        mem = (f"{tm['peak_rss_gb']} GB" if tm.get("peak_rss_gb") else "—") + (f" + {tm['mlx_peak_gb']} GB GPU" if tm.get("mlx_peak_gb") else "")
        gap = max(m["longest_gap_words"] for m in s["meetings"].values())
        lines.append(
            f"| [{name}]({name}/run.json){'' if s['complete'] else ' (partial)'} | {model_label(r)} | "
            f"{h['version']} ({h['commit'][:7]}{', modified' if h['modified'] else ''}) | **{pct(t['wer'])}** | "
            f"{pct(t.get('wer_en'))} | {pct(t.get('wer_fr'))} | {pct(t.get('wer_en+fr'))} | {pct(t.get('wer_other'))} | "
            f"{t['names'][0]}/{t['names'][1]} | {gap} words | ×{tm['x_realtime']} | {tm['load_s']:.0f} s | {mem} | "
            f"{r['machine'].get('chip')}, {r['machine'].get('ram_gb')} GB"
            f"{', ' + r['machine']['gpu']['name'] if r['machine'].get('gpu') else ''}, {r['machine']['os']} |")
    lines += ["", "## Per meeting (WER)", "",
              "| Meeting | Languages | " + " | ".join(name for name, _, _ in runs) + " |",
              "|---|---|" + "---|" * len(runs)]
    for m in MEETINGS:
        cells = [pct(s["meetings"][m]["wer"]) if m in s["meetings"] else "—" for _, _, s in runs]
        lines.append(f"| `{m}` | {kind(m)} | " + " | ".join(cells) + " |")
    lines += ["", "## Notes", ""]
    for name, r, _ in runs:
        settings = ", ".join(f"{k} {v}" for k, v in r["settings"].items())
        pk = ", ".join(f"{k} {v}" for k, v in r["packages"].items())
        lines.append(f"- **{name}** — {r.get('note') or ''} Settings: {settings}. Packages: {pk}.")
    text = "\n".join(lines) + "\n"
    check_public(text)
    (RESULTS / "README.md").write_text(text)
    print(text)


def model_label(r):
    m = r["model"]
    if r["engine"] == "parakeet":
        return f"{m['name']}, pieces ≤ {r['settings']['chunk_s']:g} s"
    if r["engine"] == "cohere-mlx":
        return f"{m['name'].split('/')[-1]}, {m.get('runtime', '')} (Mac), {r['settings'].get('mode', '')}"
    v = r.get("packages", {})
    where = (f"mlx-whisper {v.get('mlx-whisper', '')} (Mac)" if r["engine"] == "whisper-mlx" else
             f"faster-whisper {v.get('faster-whisper', '')} + CTranslate2 {v.get('ctranslate2', '')}, {m.get('device', '')}")
    extra = "" if r["settings"].get("silence_threshold", True) else ", silence threshold off"
    return f"Whisper {m['name'].split('/')[-1].removeprefix('whisper-')}, {where}{extra}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("audio")
    p.add_argument("--meetings", type=lambda s: s.split(","))
    p = sub.add_parser("fetch")
    p.add_argument("what", choices=["parakeet"])
    p = sub.add_parser("run")
    p.add_argument("engine", choices=["whisper-mlx", "whisper-faster", "parakeet", "cohere-mlx"])
    p.add_argument("--tag", help="the run's name in results/ (default: the engine)")
    p.add_argument("--note", default="", help="what this run is for (public)")
    p.add_argument("--meetings", type=lambda s: s.split(","))
    p.add_argument("--model", help="another model (Whisper: repo or name; Parakeet: a sherpa-onnx folder)")
    p.add_argument("--device", help="whisper-faster: cpu or cuda (default: what Hesper picks)")
    p.add_argument("--no-silence-threshold", action="store_true", help="Whisper without hallucination_silence_threshold")
    p.add_argument("--chunk", type=float, default=25.0, help="Parakeet: longest piece in seconds")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--provider", default="cpu", help="Parakeet: cpu, coreml or cuda")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("score")
    p.add_argument("runs", nargs="*")
    sub.add_parser("report")
    a = ap.parse_args()
    {"audio": cmd_audio, "fetch": cmd_fetch, "run": cmd_run, "score": cmd_score, "report": cmd_report}[a.cmd](a)
