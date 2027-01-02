"""Speech-to-text on real meetings: AMI meetings, with the words people really said.

The synthetic meetings of bench.py are clean voices reading scripts: no crosstalk, no "yeah"
said over someone else, no half sentences. On those, Whisper looked best (2026-12-22). The
public benchmark (github.com/Gbally/meeting-notes-benchmark, round 0) showed the other side:
on AMI, Hesper left out a quarter of the words. This runs the engines on AMI meetings that are
NOT among that benchmark's 20, so Hesper can be tuned here without being tuned on the test.

  PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
  "$PY" eval/asr_bench/ami.py fetch                      # audio + annotations (~700 MB), once
  "$PY" eval/asr_bench/ami.py refs                       # reference transcripts
  "$PY" eval/asr_bench/ami.py run whisper-mlx --tag whisper-mlx
  "$PY" eval/asr_bench/ami.py run parakeet --tag parakeet
  work/mlx-audio-venv/bin/python eval/asr_bench/ami.py run cohere-mlx --tag cohere-nano
  work/mlx-audio-venv/bin/python eval/asr_bench/ami.py score    # needs jiwer + whisper-normalizer

Scoring is the benchmark's: each side's segments in order of start time, joined, normalised
with Whisper's English normaliser, aligned word by word (jiwer) — but only over the part of the
meeting AMI wrote down (from 5 s before its first word to 5 s after its last). The AMI corpus is CC BY 4.0
(University of Edinburgh); its audio and annotations stay in work/ (not in git).
"""
import argparse
import ctypes
import io
import json
import os
import platform
import sys
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
WORK = Path(os.environ.get("ASR_BENCH_WORK", HERE / "work")) / "ami"
AUDIO, REF, RESULTS = WORK / "audio", WORK / "ref", HERE / "results_ami"
SR = 16000
# The AMI "dev" meetings (none is in the benchmark's test set) plus two free discussions (EN):
# the benchmark's hardest meetings were of that kind. 5.4 hours, 4 speakers each.
MEETINGS = "ES2011a ES2011c IS1008b IS1008d TS3004a TS3004c IB4001 IB4004 EN2006a EN2009b".split()
QUICK = "ES2011a IS1008d TS3004a EN2009b".split()  # 1.7 hours, for a first look
# AMI's own full-corpus-ASR partition (groups.inf.ed.ac.uk/ami/corpus/datasets.shtml): EN2006 and
# EN2009 are in its training part, which a model may have learned from; the others are its dev part.
TRAINING_PART = {"EN2006a", "EN2009b"}
AMI_AUDIO = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/{m}/audio/{m}.Mix-Headset.wav"
AMI_NOTES = "https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip"
PAUSE = 1.0  # a speaker's words form one segment until a pause of 1 s (the benchmark's rule)


# ---------------------------------------------------------------- data

def cmd_fetch(a):
    AUDIO.mkdir(parents=True, exist_ok=True)
    notes = WORK / "ami_public_manual_1.6.2.zip"
    for url, dest in [(AMI_NOTES, notes)] + [(AMI_AUDIO.format(m=m), AUDIO / f"{m}.Mix-Headset.wav") for m in MEETINGS]:
        if dest.exists() and dest.stat().st_size:
            continue
        for attempt in range(5):
            try:
                print(f"downloading {dest.name}", flush=True)
                part = dest.with_suffix(dest.suffix + ".part")
                urllib.request.urlretrieve(url, part)
                part.rename(dest)
                break
            except Exception as e:  # Edinburgh's server often answers 503 for a while
                print(f"   {e}; again in {30 * (attempt + 1)} s", flush=True)
                time.sleep(30 * (attempt + 1))
        else:
            raise SystemExit(f"could not download {url}")


def cmd_refs(a):
    """Reference transcripts from the manual word annotations, with the benchmark's rules:
    punctuation and cut-off words left out, a segment per speaker until a 1 s pause."""
    REF.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(WORK / "ami_public_manual_1.6.2.zip")
    for m in MEETINGS:
        out = []
        for name in sorted(n for n in z.namelist() if n.startswith(f"words/{m}.") and n.endswith(".words.xml")):
            speaker = name.split("/")[-1].split(".")[1]
            seg = None
            for w in ET.parse(io.BytesIO(z.read(name))).getroot():
                if w.tag != "w" or w.get("punc") == "true" or w.get("trunc") == "true":
                    continue
                if w.get("starttime") is None or not (w.text or "").strip():
                    continue
                start, end = float(w.get("starttime")), float(w.get("endtime") or w.get("starttime"))
                if seg and start - seg["end_time"] < PAUSE:
                    seg["words"] += " " + w.text.strip()
                    seg["end_time"] = max(seg["end_time"], end)
                else:
                    seg = {"session_id": m, "speaker": speaker, "start_time": start, "end_time": end,
                           "words": w.text.strip()}
                    out.append(seg)
        out.sort(key=lambda s: s["start_time"])
        (REF / f"{m}.json").write_text(json.dumps(out, indent=0, ensure_ascii=False))
        print(m, len({s["speaker"] for s in out}), "speakers", sum(len(s["words"].split()) for s in out), "words")


def load(m):
    import numpy as np
    import soundfile as sf

    audio, sr = sf.read(AUDIO / f"{m}.Mix-Headset.wav", dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    assert sr == SR, sr
    return np.ascontiguousarray(audio)


# ---------------------------------------------------------------- memory

class _Rusage(ctypes.Structure):  # rusage_info_v4 (macOS)
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size",
        "resident_size", "phys_footprint", "proc_start_abstime", "proc_exit_abstime",
        "child_user_time", "child_system_time", "child_pkg_idle_wkups", "child_interrupt_wkups",
        "child_pageins", "child_elapsed_abstime", "diskio_bytesread", "diskio_byteswritten",
        "cpu_time_qos_default", "cpu_time_qos_maintenance", "cpu_time_qos_background",
        "cpu_time_qos_utility", "cpu_time_qos_legacy", "cpu_time_qos_user_initiated",
        "cpu_time_qos_user_interactive", "billed_system_time", "serviced_system_time",
        "logical_writes", "lifetime_max_phys_footprint", "instructions", "cycles",
        "billed_energy", "serviced_energy", "interval_max_phys_footprint", "runnable_time")]


class Peak:
    """The largest memory footprint of this process and its children (the speaker process) while
    it runs, sampled twice a second. On a Mac the footprint includes the GPU's memory."""

    def __init__(self):
        self.peak, self._stop = 0, threading.Event()
        self._lib = ctypes.CDLL("/usr/lib/libproc.dylib") if platform.system() == "Darwin" else None

    def _now(self):
        if not self._lib:
            return 0
        import subprocess
        pids = [os.getpid()]
        out = subprocess.run(["ps", "-x", "-o", "pid=,ppid="], capture_output=True, text=True).stdout
        for line in out.splitlines():
            p, pp = map(int, line.split())
            if pp in pids:
                pids.append(p)
        total = 0
        for p in pids:
            info = _Rusage()
            if self._lib.proc_pid_rusage(p, 4, ctypes.byref(info)) == 0:
                total += max(info.phys_footprint, info.resident_size)
        return total

    def _loop(self):
        while not self._stop.wait(0.5):
            self.peak = max(self.peak, self._now())

    def __enter__(self):
        self.peak = self._now()
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()
        self.peak = max(self.peak, self._now())


# ---------------------------------------------------------------- engines
# Each returns (run(audio) → [(start, end, word)], description of the model, settings).

def whisper_engine(a):
    from hesper import transcribe as t

    model = a.model or "Nibjorg/thewhisper-large-v3-turbo-mlx"  # the Mac app's default

    def run(audio):  # the language setting as in the app: "en", "en,fr", or "" (Whisper tells)
        words, _ = t.transcribe(audio, model, a.language)
        return [(w.start, w.end, w.text) for w in words]
    return run, {"name": model, "code": "hesper.transcribe.transcribe (the app's own path)"}, {"language": a.language}


def whisper_faster_engine(a):
    """Hesper's PC path (faster-whisper, CTranslate2) on the same function; on a Mac it runs on the CPU, like a
    PC without an NVIDIA card. Needs its own environment (README: fw-venv)."""
    from hesper import hardware
    os.environ.setdefault("HESPER_DEVICE", "cpu")
    hardware.IS_MAC = False
    from hesper import transcribe as t

    model = a.model or "Nibjorg/thewhisper-large-v3-turbo-ct2"  # the PC app's default

    def run(audio):
        words, _ = t.transcribe(audio, model, a.language)
        return [(w.start, w.end, w.text) for w in words]
    return run, {"name": model, "code": "hesper.transcribe.transcribe, PC path (faster-whisper)",
                 "device": "/".join(hardware.device().whisper)}, {"language": a.language}


def parakeet_engine(a):
    import types

    import bench

    run, info, settings = bench.parakeet_engine(types.SimpleNamespace(model=a.model, threads=a.threads,
                                                                      provider="cpu", chunk=25.0))
    return (lambda audio: run(audio, "")), info, settings


def cohere_engine(a):
    """Cohere Transcribe 2 (nano by default) through mlx-audio, on the GPU. Long audio is cut by
    the model's own code near quiet points into 35 s windows.

    Word times: mlx-audio lines the whole recording's words up in one pass; once that pass slips,
    every word after it is dropped (TS3004c, 2027-01: 16 minutes gone, the text itself was right).
    Here each window is timed on its own (also keeps memory flat), and a window whose timing
    still fails gets its words spread evenly over it."""
    from mlx_audio.stt import load as load_model
    import mlx_audio.stt.models.cohere_asr_v2.cohere_asr_v2 as cohere

    name = a.model or "CohereLabs/cohere-transcribe-2.0-nano"
    model = load_model(name)
    if a.align == "window":
        cohere._MAX_ALIGNMENT_BYTES = 0  # → each window aligned on its own
    spread = {"windows": 0}

    def run(audio):  # one language, or None: the model tells (also for "en,fr")
        lang = a.language if a.language and "," not in a.language else None
        r = model.generate(audio, language=lang, transcript_mode=a.mode, word_timestamps=True)
        out = []
        for s in r.segments:
            timed, said = s.get("words", []), s["text"].split()
            if said and len(timed) < 0.8 * len(said):
                spread["windows"] += 1
                step = (s["end"] - s["start"]) / len(said)
                out += [(s["start"] + i * step, s["start"] + (i + 1) * step, " " + w) for i, w in enumerate(said)]
            else:
                out += [(float(w["start"]), float(w["end"]), " " + w["word"].strip()) for w in timed]
        return collapse_loops(out)
    import importlib.metadata as md
    return run, {"name": name, "runtime": f"mlx-audio {md.version('mlx-audio')}"}, \
        {"language": a.language, "mode": a.mode, "align": a.align, "windows_spread": spread,
         "loops": "runs of more than 10 identical words cut to 3"}


def collapse_loops(words, longest=10, keep=3):
    """A run of more than `longest` identical words is a decoding loop, not speech (Cohere nano
    wrote "M" 512 times over 35 s of TS3004c): its first `keep` stay."""
    import re
    out, i = [], 0
    key = [re.sub(r"[^\w']", "", w[2].lower()) for w in words]
    while i < len(words):
        j = i
        while j < len(words) and key[j] == key[i]:
            j += 1
        out += words[i: j if j - i <= longest else i + keep]
        i = j
    return out


ENGINES = {"whisper-mlx": whisper_engine, "whisper-faster": whisper_faster_engine, "parakeet": parakeet_engine,
           "cohere-mlx": cohere_engine}


def segments(m, words):
    """Words → one segment per pause of 1 s (one speaker: this measures the words only)."""
    out, cur = [], None
    for s, e, w in sorted(words):
        if cur and s - cur["end_time"] < PAUSE:
            cur["words"] += w
            cur["end_time"] = max(cur["end_time"], e)
        else:
            cur = {"session_id": m, "speaker": "x", "start_time": s, "end_time": e, "words": w.strip()}
            out.append(cur)
    return out


def cmd_run(a):
    sys.path.insert(0, str(HERE))
    meetings = MEETINGS if a.meetings == "all" else QUICK if a.meetings == "quick" else a.meetings.split(",")
    out = RESULTS / f"{datetime.now():%Y-%m-%d}-{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    if a.cache_limit is not None:  # MLX keeps freed GPU buffers for reuse, up to this (GB)
        import mlx.core as mx
        mx.set_cache_limit(int(a.cache_limit * 1e9))
    t0 = time.time()
    with Peak() as p:
        run, info, settings = ENGINES[a.engine](a)
    if a.cache_limit is not None:
        settings["mlx_cache_limit_gb"] = a.cache_limit
    loaded = time.time() - t0
    meta = {"engine": a.engine, "model": info, "settings": settings, "load_s": round(loaded, 1),
            "note": a.note, "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "machine": f"{platform.machine()}, {platform.mac_ver()[0] or platform.platform()}",
            "meetings": {}}
    for m in meetings:
        audio = load(m)
        t = time.time()
        with Peak() as p:
            words = run(audio)
        dt = time.time() - t
        (out / f"{m}.json").write_text(json.dumps(segments(m, words), indent=0, ensure_ascii=False))
        (WORK / "words" / out.name).mkdir(parents=True, exist_ok=True)  # timed words, for the speaker tests
        (WORK / "words" / out.name / f"{m}.json").write_text(json.dumps([list(w) for w in words], ensure_ascii=False))
        meta["meetings"][m] = {"audio_min": round(len(audio) / SR / 60, 2), "seconds": round(dt, 1),
                               "peak_gb": round(p.peak / 1e9, 2), "words": len(words)}
        print(f"{m}: {len(audio) / SR / 60:.1f} min in {dt:.0f} s, peak {p.peak / 1e9:.2f} GB, {len(words)} words", flush=True)
        (out / "run.json").write_text(json.dumps(meta, indent=1))


# ---------------------------------------------------------------- scoring

def cmd_score(a):
    import jiwer
    from whisper_normalizer.english import EnglishTextNormalizer

    norm = EnglishTextNormalizer()

    def text(path, span=None):
        segs = [s for s in json.loads(path.read_text()) if norm(s["words"]).strip()]
        if span:  # only the part of the meeting AMI wrote down (EN2009b: 4 min of chat after it aren't)
            segs = [s for s in segs if span[0] - 5 <= s["start_time"] <= span[1] + 5]
        return " ".join(norm(s["words"]).strip() for s in sorted(segs, key=lambda s: s["start_time"]))

    spans = {}
    for m in MEETINGS:
        r = json.loads((REF / f"{m}.json").read_text())
        spans[m] = (min(s["start_time"] for s in r), max(s["end_time"] for s in r))
    refs = {m: text(REF / f"{m}.json") for m in MEETINGS}
    rows = []
    for d in sorted(p for p in RESULTS.iterdir() if (p / "run.json").exists()):
        meta = json.loads((d / "run.json").read_text())
        tot = {"n": 0, "S": 0, "D": 0, "I": 0}
        dev = {"n": 0, "S": 0, "D": 0, "I": 0}
        per = {}
        for m in MEETINGS:
            if not (d / f"{m}.json").exists():
                continue
            o = jiwer.process_words(refs[m], text(d / f"{m}.json", spans[m]))
            n = o.hits + o.substitutions + o.deletions
            per[m] = {"wer": (o.substitutions + o.deletions + o.insertions) / n, "missing": o.deletions / n,
                      "wrong": o.substitutions / n, "extra": o.insertions / n}
            for k, v in (("n", n), ("S", o.substitutions), ("D", o.deletions), ("I", o.insertions)):
                tot[k] += v
                if m not in TRAINING_PART:
                    dev[k] += v
        if not per:
            continue
        runs = meta["meetings"]
        minutes = sum(runs[m]["audio_min"] for m in per)
        score = {"wer": (tot["S"] + tot["D"] + tot["I"]) / tot["n"], "missing": tot["D"] / tot["n"],
                 "wrong": tot["S"] / tot["n"], "extra": tot["I"] / tot["n"], "meetings": per,
                 "wer_dev_part": (dev["S"] + dev["D"] + dev["I"]) / dev["n"] if dev["n"] else None,
                 "min_per_audio_hour": sum(runs[m]["seconds"] for m in per) / 60 / (minutes / 60),
                 "peak_gb": max(runs[m]["peak_gb"] for m in per)}
        (d / "score.json").write_text(json.dumps(score, indent=1))
        rows.append((d.name, meta, score))
    lines = ["# Speech-to-text on AMI meetings", "",
             "Written by `ami.py score`. Word error rate over all the meetings run (words weighted), "
             "the benchmark's scoring, over the part of each meeting AMI wrote down. Time: minutes per hour of audio, model loading left out. "
             "Memory: the largest footprint while transcribing (GPU included). "
             f"WER dev part: without {' and '.join(sorted(TRAINING_PART))}, which are in the training part of AMI's "
             "own partition (a model may have learned from them).", "",
             "| Run | Engine | Meetings | WER | WER dev part | Missing | Wrong | Extra | Time | Memory |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for name, meta, s in rows:
        model = meta["model"].get("name", "")
        extra = ", ".join(f"{k} {v}" for k, v in meta["settings"].items() if k in ("mode", "chunk_s"))
        lines.append(f"| {name} | {meta['engine']}: {model}{' (' + extra + ')' if extra else ''} | {len(s['meetings'])} | "
                     f"**{s['wer']:.1%}** | {'—' if s['wer_dev_part'] is None else format(s['wer_dev_part'], '.1%')} | "
                     f"{s['missing']:.1%} | {s['wrong']:.1%} | {s['extra']:.1%} | "
                     f"{s['min_per_audio_hour']:.1f} | {s['peak_gb']:.2f} GB |")
    lines += ["", "## Per meeting (WER)", "", "| Run | " + " | ".join(MEETINGS) + " |",
              "|---|" + "---|" * len(MEETINGS)]
    for name, _, s in rows:
        lines.append(f"| {name} | " + " | ".join(f"{s['meetings'][m]['wer']:.1%}" if m in s["meetings"] else "—"
                                                  for m in MEETINGS) + " |")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "README.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch").set_defaults(f=cmd_fetch)
    sub.add_parser("refs").set_defaults(f=cmd_refs)
    r = sub.add_parser("run")
    r.add_argument("engine", choices=ENGINES)
    r.add_argument("--tag", required=True)
    r.add_argument("--meetings", default="all", help="all, quick, or a comma-separated list")
    r.add_argument("--model")
    r.add_argument("--language", default="en")
    r.add_argument("--mode", default="verbatim", choices=["verbatim", "clean"], help="Cohere: transcript mode")
    r.add_argument("--align", default="window", choices=["window", "whole"], help="Cohere: time words per window or in one pass")
    r.add_argument("--threads", type=int, default=4)
    r.add_argument("--cache-limit", type=float, help="MLX buffer cache limit in GB")
    r.add_argument("--note", default="")
    r.set_defaults(f=cmd_run)
    sub.add_parser("score").set_defaults(f=cmd_score)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
