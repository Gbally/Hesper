"""Where Hesper's memory goes while it transcribes and tells the speakers apart.

The benchmark (round 0) saw Hesper's peak always in this stage, never while writing the notes,
growing with the meeting's length (6.2 GB at 14 min, 9.4 GB at 49 min). This runs the stage as
the app does (Whisper on the GPU here, the speakers in a second process) and samples each
process's footprint twice a second, so the two can be told apart.

  PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
  "$PY" eval/asr_bench/mem_probe.py work/ami/audio/EN2006a.Mix-Headset.wav
  "$PY" eval/asr_bench/mem_probe.py <wav> --whisper-cache 100  # as before 2027-01: MLX's cache not capped
  "$PY" eval/asr_bench/mem_probe.py <wav> --no-speakers      # Whisper alone
"""
import argparse
import multiprocessing
import os
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("audio")
    p.add_argument("--whisper-cache", type=float, help="GB of freed GPU buffers MLX may keep during Whisper "
                   "(default: Hesper's, transcribe.WHISPER_CACHE_LIMIT; 100 = not capped, as before)")
    p.add_argument("--no-speakers", action="store_true")
    p.add_argument("--model", default="mlx-community/whisper-large-v3-turbo")
    a = p.parse_args()

    import ctypes
    import subprocess

    import ami
    from hesper.audio import load_audio
    from hesper.diarize import speakers
    from hesper.transcribe import transcribe

    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    me = os.getpid()
    peaks, timeline, stop = {}, [], threading.Event()

    def sample():
        while not stop.wait(0.5):
            out = subprocess.run(["ps", "-x", "-o", "pid=,ppid="], capture_output=True, text=True).stdout
            kids = [int(x.split()[0]) for x in out.splitlines() if int(x.split()[1]) == me]
            now = {}
            for pid in [me] + kids:
                info = ami._Rusage()
                if lib.proc_pid_rusage(pid, 4, ctypes.byref(info)) == 0:
                    now["main" if pid == me else f"child {pid}"] = info.phys_footprint / 1e9
            for k, v in now.items():
                peaks[k] = max(peaks.get(k, 0), v)
            timeline.append((time.time() - t0, sum(now.values()), now.get("main", 0)))

    if a.whisper_cache is not None:
        import hesper.transcribe as tr
        tr.WHISPER_CACHE_LIMIT = int(a.whisper_cache * 1e9)
    audio = load_audio(Path(a.audio))
    t0 = time.time()
    threading.Thread(target=sample, daemon=True).start()
    if a.no_speakers:
        words, _ = transcribe(audio, a.model, "en")
    else:
        with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
            fut = pool.submit(speakers, audio, 0, 0.6, 0)
            words, _ = transcribe(audio, a.model, "en")
            t_words = time.time() - t0
            turns, _ = fut.result()
    stop.set()
    total = max(t for _, t, _ in timeline)
    at = next(s for s, t, _ in timeline if t == total)
    print(f"{len(audio) / 16000 / 60:.0f} min of audio, {time.time() - t0:.0f} s; peak of all processes {total:.2f} GB at {at:.0f} s")
    for k, v in sorted(peaks.items()):
        print(f"   {k}: peak {v:.2f} GB")
    if not a.no_speakers:
        print(f"   Whisper done at {t_words:.0f} s; {len({t.speaker for t in turns})} speakers")
    import mlx.core as mx
    print(f"   MLX: peak {mx.get_peak_memory() / 1e9:.2f} GB, cache now {mx.get_cache_memory() / 1e9:.2f} GB")
    for s, t, m in timeline[:: max(1, len(timeline) // 12)]:
        print(f"   {s:5.0f} s  all {t:5.2f} GB  main {m:5.2f} GB")


if __name__ == "__main__":
    main()
