"""Who said what, on the AMI meetings of ami.py: Hesper's speaker separation, scored alone.

The words stay fixed (the timed words of one ami.py run); only the speaker step changes, done as
the app does it (hesper.diarize.speakers, then each word to the turn it overlaps most, then
sentences kept whole). Scored like the public benchmark: cpWER (MeetEval; the words of each
reference speaker against the best-matching label) minus the run's WER tells how many words
went to the wrong person; and the number of labels holding 1 % of the words or more.

  PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
  "$PY" eval/asr_bench/ami_speakers.py run --words 2027-01-01-cohere-nano-all --tag small-0.6
  "$PY" eval/asr_bench/ami_speakers.py run --words ... --embedding work/models/nemo_en_titanet_large.onnx --threshold 0.6 --tag large-0.6
  <python with meeteval + jiwer + whisper-normalizer> eval/asr_bench/ami_speakers.py score

Other ways, same scoring: --method pieces (no segmentation model: a voiceprint per piece of
transcript between pauses, grouped by voice); --turns-from <run> (reuse a run's speaker turns, only
the words' assignment changes: --no-snap, --tie shorter). 2027-01: the pieces method's threshold was
chosen on the quick meetings (ES2011a IS1008d TS3004a EN2009b) and checked on the 6 others
("-heldout" runs; "app-heldout" = the app's method on the same 6).
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
import ami  # noqa: E402

RESULTS = HERE / "results_ami_speakers"


def _speaker_step(m, embedding, threshold):
    """In its own process, as in the app (cli.py): the speaker library keeps memory it has used, so
    meetings run one after another in one process would add up."""
    from hesper import diarize, voices
    if embedding:
        diarize.EMBEDDING_MODEL = voices.EMBEDDING_MODEL = Path(embedding).resolve()
    turns, _ = diarize.speakers(ami.load(m), 0, threshold, 0)
    return [[t.start, t.end, t.speaker] for t in turns]


def _segment_step(m, words_run, embedding, threshold, gap=0.5, longest=12.0):
    """Another way to tell the speakers apart, without the segmentation model: the transcript is
    cut where speech pauses (≥ `gap` s), at ends of sentence and every `longest` s; each piece of a
    second or more gets a voiceprint; pieces are grouped by voice (average linkage, cosine ≥
    `threshold`); shorter pieces join the closest voice, or the speaker before when too short for a
    print. A change of speaker can then only fall where speech breaks."""
    import numpy as np
    from scipy.cluster.hierarchy import fcluster, linkage

    from hesper import diarize, voices
    if embedding:
        diarize.EMBEDDING_MODEL = voices.EMBEDDING_MODEL = Path(embedding).resolve()
    audio = ami.load(m)
    words = json.loads((ami.WORK / "words" / words_run / f"{m}.json").read_text())
    pieces, cur = [], []
    for w in words:
        if cur and (w[0] - cur[-1][1] >= gap or cur[-1][2].rstrip().endswith((".", "?", "!"))
                    or w[1] - cur[0][0] > longest):
            pieces.append(cur)
            cur = []
        cur.append(w)
    if cur:
        pieces.append(cur)
    spans = [(p[0][0], p[-1][1]) for p in pieces]
    prints = {}
    for i, (a, b) in enumerate(spans):
        if b - a >= 0.5:
            v = voices.embed(audio[int(a * 16000): int(b * 16000)])
            prints[i] = v / (np.linalg.norm(v) or 1)
    long = [i for i in prints if spans[i][1] - spans[i][0] >= 1.0]
    label = {}
    if len(long) >= 2:
        groups = fcluster(linkage(np.stack([prints[i] for i in long]), "average", metric="cosine"),
                          1 - threshold, "distance")
        for i, g in zip(long, groups):
            label[i] = int(g)
    elif long:
        label[long[0]] = 1
    # voices with under 5 s in all: a few pieces in another tone, they join the closest main voice
    size = {}
    for i, g in label.items():
        size[g] = size.get(g, 0) + spans[i][1] - spans[i][0]
    centre = {g: np.mean([prints[i] for i in label if label[i] == g], axis=0) for g in size}
    main = [g for g in size if size[g] >= 5] or list(size)
    for i, g in list(label.items()):
        if g not in main:
            label[i] = max(main, key=lambda h: float(prints[i] @ centre[h]))
    for i in prints:
        if i not in label and main:
            label[i] = max(main, key=lambda h: float(prints[i] @ centre[h]))
    turns, prev = [], main[0] if main else 1
    for i, (a, b) in enumerate(spans):
        prev = label.get(i, prev)
        turns.append([a, b, prev])
    order = {}
    return [[a, b, order.setdefault(g, len(order))] for a, b, g in turns]


def speaker_for_shorter(word, turns):
    """Like hesper.transcript.speaker_for, but when two turns cover the word as much (a short "yeah"
    inside someone's long turn), the shorter turn wins, not the one that started first."""
    best, key = None, None
    for t in turns:
        overlap = min(word.end, t.end) - max(word.start, t.start)
        if overlap <= 0:
            continue
        k = (round(overlap / max(word.end - word.start, 1e-3), 2), t.start - t.end)
        if key is None or k > key:
            best, key = t.speaker, k
    if best is not None:
        return best
    mid = (word.start + word.end) / 2
    return min(turns, key=lambda t: min(abs(mid - t.start), abs(mid - t.end))).speaker


def cmd_run(a):
    from hesper import diarize, transcript, voices
    from hesper.transcribe import Word
    from hesper.transcript import group_words, speaker_for

    if a.no_snap:
        transcript.snap_to_sentences = lambda words, labels: list(labels)  # each word keeps its own turn

    if a.embedding:
        diarize.EMBEDDING_MODEL = voices.EMBEDDING_MODEL = Path(a.embedding).resolve()
    out = RESULTS / a.tag
    out.mkdir(parents=True, exist_ok=True)
    meta = {"words_from": a.words, "embedding": Path(diarize.EMBEDDING_MODEL).name, "threshold": a.threshold,
            "turns_from": a.turns_from, "snap_to_sentences": not a.no_snap, "tie": a.tie, "method": a.method,
            "note": a.note, "meetings": {}}
    if a.turns_from:  # the speaker step of an earlier run, only the words' assignment changes
        old_meta = json.loads((RESULTS / a.turns_from / "run.json").read_text())
        meta.update(embedding=old_meta["embedding"], threshold=old_meta["threshold"])
    meetings = ami.MEETINGS if a.meetings == "all" else ami.QUICK if a.meetings == "quick" else a.meetings.split(",")
    for m in meetings:
        words = [Word(s, e, t) for s, e, t in json.loads((ami.WORK / "words" / a.words / f"{m}.json").read_text())]
        t0 = time.time()
        saved = RESULTS / (a.turns_from or "-") / "turns" / f"{m}.json"
        with ami.Peak() as p:
            if a.turns_from:
                turns = [diarize.Turn(*t) for t in json.loads(saved.read_text())]
            else:
                import multiprocessing as mp
                with mp.get_context("spawn").Pool(1) as pool:
                    job = (_segment_step, (m, a.words, a.embedding, a.threshold)) if a.method == "pieces" else \
                        (_speaker_step, (m, a.embedding, a.threshold))
                    turns = [diarize.Turn(*t) for t in pool.apply(*job)]
        dt = time.time() - t0
        if not a.turns_from:  # reused turns stay where they are (run.json: turns_from)
            (out / "turns").mkdir(exist_ok=True)
            (out / "turns" / f"{m}.json").write_text(json.dumps([[t.start, t.end, t.speaker] for t in turns]))
        pick = speaker_for_shorter if a.tie == "shorter" else speaker_for
        utts = group_words(words, lambda w: f"S{pick(w, turns) + 1}") if turns else group_words(words, lambda w: "S1")
        segs = [{"session_id": m, "speaker": u.speaker, "start_time": u.start, "end_time": u.end, "words": u.text}
                for u in utts]
        (out / f"{m}.json").write_text(json.dumps(segs, indent=0, ensure_ascii=False))
        meta["meetings"][m] = {"seconds": round(dt, 1), "peak_gb": round(p.peak / 1e9, 2),
                               "labels": len({t.speaker for t in turns})}
        print(f"{m}: {len({t.speaker for t in turns})} labels, {dt:.0f} s, peak {p.peak / 1e9:.2f} GB", flush=True)
        (out / "run.json").write_text(json.dumps(meta, indent=1))


def cmd_score(a):
    import jiwer
    from meeteval.io import SegLST
    from meeteval.wer.api import cpwer
    from whisper_normalizer.english import EnglishTextNormalizer

    norm = EnglishTextNormalizer()
    # MeetEval refuses more than 20 labels, as a sanity check. Hesper really gives that many when it
    # doesn't know how many people attend (EN2006a: 31 labels, 27 of them under 1 % of the words), so
    # the limit is raised and the labels are scored as they are.
    import inspect

    import meeteval.wer.wer.cp as cp_module
    source = inspect.getsource(cp_module._minimum_permutation_word_error_rate)
    exec(source.replace("len(reference)) > 20:", "len(reference)) > 100:"), cp_module.__dict__)

    def load(path, span=None):
        segs = [{**s, "words": norm(s["words"]).strip()} for s in json.loads(path.read_text())]
        segs = [s for s in segs if s["words"] and (not span or span[0] - 5 <= s["start_time"] <= span[1] + 5)]
        return sorted(segs, key=lambda s: s["start_time"])

    lines = ["# Speaker separation on AMI meetings", "",
             "Written by `ami_speakers.py score`. Same words in every run (from the ami.py run named); "
             "cpWER − WER = words given to the wrong person. Labels: those holding ≥ 1 % of the words, "
             "then how many meetings got the right number (AMI: 4, EN2009b: 3). "
             "`pieces-*`: a voiceprint per piece of transcript between pauses (`--method pieces`); its threshold was "
             "chosen on the 4 quick meetings (`-quick`) and checked on the 6 others (`-heldout`; `app-heldout` = the "
             "app's method on those 6). `v-*`: the app's turns (from `small-0.6-turns`), words assigned another way.", "",
             "| Run | Embedding | Threshold | WER | cpWER | cpWER − WER | Right count | Small labels | Time |",
             "|---|---|---|---|---|---|---|---|---|"]
    for d in sorted(p for p in RESULTS.iterdir() if (p / "run.json").exists()):
        meta = json.loads((d / "run.json").read_text())
        e = n = ce = cn = right = small = 0
        secs = 0.0
        detail = {}
        for m in meta["meetings"]:
            r_raw = json.loads((ami.REF / f"{m}.json").read_text())
            span = (min(s["start_time"] for s in r_raw), max(s["end_time"] for s in r_raw))
            ref, hyp = load(ami.REF / f"{m}.json"), load(d / f"{m}.json", span)
            o = jiwer.process_words(" ".join(s["words"] for s in ref), " ".join(s["words"] for s in hyp))
            e += o.substitutions + o.deletions + o.insertions
            n += o.hits + o.substitutions + o.deletions
            cp = cpwer(SegLST(ref), SegLST(hyp))[m]
            ce, cn = ce + cp.errors, cn + cp.length
            per = {}
            for s in hyp:
                per[s["speaker"]] = per.get(s["speaker"], 0) + len(s["words"].split())
            main = sum(1 for w in per.values() if w >= 0.01 * sum(per.values()))
            right += main == len({s["speaker"] for s in ref})
            small += len(per) - main
            secs += meta["meetings"][m]["seconds"]
            we = o.substitutions + o.deletions + o.insertions
            detail[m] = {"wer": round(we / (o.hits + o.substitutions + o.deletions), 4), "cpwer": round(cp.error_rate, 4),
                         "people": len({s["speaker"] for s in ref}), "labels_1pct": main, "labels": len(per)}
        (d / "score.json").write_text(json.dumps(detail, indent=1))
        k = len(meta["meetings"])
        lines.append(f"| {d.name} | {meta['embedding']} | {meta['threshold']} | {e / n:.1%} | **{ce / cn:.1%}** | "
                     f"{(ce / cn - e / n) * 100:.1f} | {right}/{k} | {small} | {secs / 60:.1f} min |")
    (RESULTS / "README.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--words", required=True, help="an ami.py run whose timed words to use")
    r.add_argument("--tag", required=True)
    r.add_argument("--embedding", help="speaker embedding model (.onnx); default: the app's")
    r.add_argument("--threshold", type=float, default=0.6, help="clustering threshold (the app's default: 0.6)")
    r.add_argument("--meetings", default="all")
    r.add_argument("--note", default="")
    r.add_argument("--turns-from", help="reuse the speaker turns saved by an earlier run (no speaker step)")
    r.add_argument("--no-snap", action="store_true", help="don't move speaker changes to sentence ends")
    r.add_argument("--method", default="app", choices=["app", "pieces"],
                   help="app: hesper.diarize.speakers; pieces: a voiceprint per piece of transcript between pauses")
    r.add_argument("--tie", default="first", choices=["first", "shorter"],
                   help="a word two turns cover as much: the app's (the turn that started first) or the shorter turn")
    r.set_defaults(f=cmd_run)
    sub.add_parser("score").set_defaults(f=cmd_score)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
