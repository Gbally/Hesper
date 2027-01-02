"""Who said what, on the AMI meetings of ami.py: Hesper's speaker separation, scored alone.

The words stay fixed (the timed words of one ami.py run); only the speaker step changes, done as
the app does it (turns, then each word to the turn it overlaps most, then sentences kept whole).
Two speaker steps: `--method words`, the app's since 2027-01 (hesper.diarize.speakers_from_words: a
voiceprint per piece of transcript between pauses, grouped by voice, then voices merged), and
`--method segmentation`, the app's before (hesper.diarize.speakers: pyannote segmentation +
clustering; called "app" in the runs made before the switch, as "pieces" was the words method).
Scored like the public benchmark: cpWER (MeetEval; the words of each reference speaker against the
best-matching label) minus the run's WER tells how many words went to the wrong person; and the
number of labels holding 1 % of the words or more.

  PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
  "$PY" eval/asr_bench/ami_speakers.py run --words 2027-01-01-cohere-nano-fixed-all --tag words
  "$PY" eval/asr_bench/ami_speakers.py run --words ... --method segmentation --threshold 0.6 --tag small-0.6
  "$PY" eval/asr_bench/ami_speakers.py run --words ... --method segmentation --embedding work/models/nemo_en_titanet_large.onnx --tag large-0.6
  <python with meeteval + jiwer + whisper-normalizer> eval/asr_bench/ami_speakers.py score

--turns-from <run> reuses a run's speaker turns, only the words' assignment changes (--no-snap,
--tie shorter). 2027-01: the words method's two thresholds were chosen on the quick meetings
(ES2011a IS1008d TS3004a EN2009b) and checked on the 6 others ("-heldout" runs; "app-heldout" =
segmentation on the same 6).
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


def _words_step(m, words_run, embedding, same_piece, same_voice, small_same, distinct):
    """hesper.diarize.speakers_from_words on an AMI meeting, in its own process."""
    from hesper import diarize, voices
    from hesper.transcribe import Word
    if embedding:
        diarize.EMBEDDING_MODEL = voices.EMBEDDING_MODEL = Path(embedding).resolve()
    words = [Word(*w) for w in json.loads((ami.WORK / "words" / words_run / f"{m}.json").read_text())]
    turns, _ = diarize.speakers_from_words(ami.load(m), words, 0, 0, same_piece, same_voice, small_same, distinct)
    return [[t.start, t.end, t.speaker] for t in turns]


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
    a.method = {"app": "segmentation", "pieces": "words"}.get(a.method, a.method)
    if a.threshold is None:
        a.threshold = diarize.SAME_PIECE if a.method == "words" else 0.6
    if a.method == "words":
        a.merge = None if a.no_merge else diarize.SAME_VOICE if a.merge is None else a.merge
        a.small_same = None if a.no_small_merge else diarize.SMALL_SAME if a.small_same is None else a.small_same
        a.distinct = None if a.no_distinct else diarize.DISTINCT if a.distinct is None else a.distinct
    out = RESULTS / a.tag
    out.mkdir(parents=True, exist_ok=True)
    meta = {"words_from": a.words, "embedding": Path(diarize.EMBEDDING_MODEL).name, "threshold": a.threshold,
            "turns_from": a.turns_from, "snap_to_sentences": not a.no_snap, "tie": a.tie, "method": a.method, "merge": a.merge,
            "small_same": getattr(a, "small_same", None), "distinct": getattr(a, "distinct", None),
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
                    job = (_words_step, (m, a.words, a.embedding, a.threshold, a.merge, a.small_same, a.distinct)) if a.method == "words" else \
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
             "`small-*`, `large-*`, `app-*`: segmentation, the app's method before 2027-01 (threshold = its "
             "clustering threshold). `pieces-*` (one pass) and `p2-*` (two passes: pieces, then voices merged; "
             "threshold-merge in the name), `words-*`: a voiceprint per piece of transcript between pauses, the "
             "app's method since 2027-01 (threshold = how alike two pieces must be). Its settings were chosen on "
             "the 4 quick meetings (`-quick`) and checked on the 6 others (`-heldout`; `app-heldout` = segmentation "
             "on those 6). `ss-*`: a voice with under that share of the speech joins the closest one (tried for 0.8.0, "
             "dropped: it merged real people who spoke little, see `ami_quiet.py`; 0.8.0 merges a small voice only if "
             "it sounds like a bigger one). "
             "`words-final`, `segmentation-final`: 0.8.0's method and 0.7.6's, on the words of 0.8.0's code "
             "(TheWhisper). `v-*`: segmentation's turns (from `small-0.6-turns`), words assigned another way.", "",
             "| Run | Method | Embedding | Threshold | Merge | WER | cpWER | cpWER − WER | Right count | Small labels | Time |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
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
        method = {"app": "segmentation", "pieces": "words"}.get(meta.get("method") or "app", meta.get("method"))
        if meta.get("turns_from"):
            method = "segmentation (reused turns)"
        merge = meta.get("merge") if meta.get("merge") is not None else "–"
        lines.append(f"| {d.name} | {method} | {meta['embedding']} | {meta['threshold']} | {merge} | {e / n:.1%} | **{ce / cn:.1%}** | "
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
    r.add_argument("--threshold", type=float, help="segmentation: clustering threshold (default 0.6); words: how alike "
                   "two pieces' voiceprints must be (default diarize.SAME_PIECE)")
    r.add_argument("--meetings", default="all")
    r.add_argument("--note", default="")
    r.add_argument("--turns-from", help="reuse the speaker turns saved by an earlier run (no speaker step)")
    r.add_argument("--no-snap", action="store_true", help="don't move speaker changes to sentence ends")
    r.add_argument("--method", default="words", choices=["words", "segmentation", "pieces", "app"],
                   help="words: the app's since 2027-01; segmentation: the app's before (pieces, app: their old names)")
    r.add_argument("--merge", type=float, help="words: how alike two voices' minute-long voiceprints must be to merge "
                   "(default diarize.SAME_VOICE)")
    r.add_argument("--no-merge", action="store_true", help="words: skip merging voices")
    r.add_argument("--small-same", type=float, help="words: a voice with under diarize.SMALL_LABEL of the speech joins "
                   "the closest bigger one if their voiceprints are this alike (default diarize.SMALL_SAME)")
    r.add_argument("--no-small-merge", action="store_true", help="words: skip that")
    r.add_argument("--distinct", type=float, help="words: a voice under diarize.SMALL_VOICE s is kept if it is less alike "
                   "than this to every other (default diarize.DISTINCT)")
    r.add_argument("--no-distinct", action="store_true", help="words: skip that (the 5 s floor alone)")
    r.add_argument("--tie", default="first", choices=["first", "shorter"],
                   help="a word two turns cover as much: the app's (the turn that started first) or the shorter turn")
    r.set_defaults(f=cmd_run)
    sub.add_parser("score").set_defaults(f=cmd_score)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
