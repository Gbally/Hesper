"""Someone who barely speaks: does Hesper keep them apart? The speaker step, on AMI meetings where one
person says only a few seconds.

AMI's participants all talk a lot, so a rule that merges small voices looks free there. Here, from
each AMI meeting of ami.py, one of the two quietest participants has their speech cut out of the
audio except a few of their turns, spread over the meeting, totalling about 4, 8, 15 or 30 s (a
question or two in an hour). Other people's speech during the cut parts goes too, from the audio,
the reference and the words alike. Then hesper.diarize.speakers_from_words runs as in the app, on
the words of an ami.py run with the same cuts. Also scored: each meeting as recorded.

  PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
  "$PY" eval/asr_bench/ami_quiet.py run --words 2027-01-02-thewhisper-final --tag final
  "$PY" eval/asr_bench/ami_quiet.py run --words ... --no-distinct --no-small-merge --tag floor-only
  <python with meeteval + jiwer + whisper-normalizer> eval/asr_bench/ami_quiet.py score

Per case: does the quiet person keep a label of their own (one that holds more of their words than
anyone else's)? For the meetings as recorded: words given to the wrong person (cpWER −
WER, as ami_speakers.py), the right number of labels, extra labels, and real people left without a
label of their own. 2027-01: the 3 % rule of 0.8.0's first draft (a voice under 3 % of the speech
joins the closest) kept 1 quiet person out of 80 cases at 4–30 s (the same cases, scored by a first
version of this tool before the rule was removed); 0.8.0's rule, 54 of 80. See the README's findings.
"""
import argparse
import io
import json
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
import ami  # noqa: E402

RESULTS = HERE / "results_ami_quiet"
REF = ami.WORK / "quiet_ref"  # the cut references (rebuilt by each run, the same every time)
SECONDS = [4, 8, 15, 30]
SR = ami.SR


def ref_words(m):
    """The reference words of a meeting, as ami.py's references (no punctuation, no cut-off words)."""
    z = zipfile.ZipFile(ami.WORK / "ami_public_manual_1.6.2.zip")
    out = []
    for name in sorted(n for n in z.namelist() if n.startswith(f"words/{m}.") and n.endswith(".words.xml")):
        speaker = name.split("/")[-1].split(".")[1]
        for w in ET.parse(io.BytesIO(z.read(name))).getroot():
            if w.tag != "w" or w.get("punc") == "true" or w.get("trunc") == "true":
                continue
            if w.get("starttime") is None or not (w.text or "").strip():
                continue
            s = float(w.get("starttime"))
            out.append((s, max(float(w.get("endtime") or s), s), speaker, w.text.strip()))
    return sorted(out)


def segments(words):
    """Per speaker, a segment until a 1 s pause (the benchmark's rule): (start, end, speaker, text)."""
    by = {}
    for s, e, spk, t in sorted(words):
        cur = by.get(spk)
        if cur and s - cur[-1][1] < ami.PAUSE:
            cur[-1] = (cur[-1][0], max(cur[-1][1], e), spk, cur[-1][3] + " " + t)
        else:
            by.setdefault(spk, []).append((s, e, spk, t))
    return sorted(x for v in by.values() for x in v)


def cuts_for(turns, seconds):
    """The parts to cut so that about `seconds` of these turns stay: every 7th turn, then every 5th…,
    skipping turns longer than the target, until it is reached. Cuts are padded 0.2 s, never into a
    kept turn."""
    order = []
    for stride in (7, 5, 3, 2, 1):
        order += [i for i in range(0, len(turns), stride) if i not in order]
    keep, kept = set(), 0.0
    for i in order:
        if kept >= seconds:
            break
        if turns[i][1] - turns[i][0] <= seconds:
            keep.add(i)
            kept += turns[i][1] - turns[i][0]
    kept_spans = sorted((turns[i][0], turns[i][1]) for i in keep)
    cuts = []
    for i, t in enumerate(turns):
        if i in keep:
            continue
        a, b = t[0] - 0.2, t[1] + 0.2
        for ka, kb in kept_spans:
            if a < kb and b > ka:
                a, b = (kb, b) if ka <= a else (a, min(b, ka))
        if b > a:
            cuts.append([a, b])
    merged = []
    for a, b in sorted(cuts):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged, kept


def _meeting(m, a):
    """All cases of one meeting, in its own process (the speaker model keeps memory it has used)."""
    import bisect

    import numpy as np
    from hesper import diarize
    from hesper.transcribe import Word
    from hesper.transcript import group_words, speaker_for

    audio = ami.load(m)
    rw = ref_words(m)
    hw = json.loads((ami.WORK / "words" / a.words / f"{m}.json").read_text())
    talk = {}
    for s, e, spk, _ in rw:
        talk[spk] = talk.get(spk, 0.0) + e - s
    plan = [(None, None)] + [(x, t) for x in sorted(talk, key=talk.get)[:2] if talk[x] >= 20 for t in a.seconds]
    out, info = RESULTS / a.tag, {}
    for who, seconds in plan:
        name = f"{m}-as-recorded" if who is None else f"{m}-{who}-{seconds}s"
        cuts, kept = ([], 0.0) if who is None else cuts_for([t for t in segments(rw) if t[2] == who], seconds)
        starts = [c[0] for c in cuts]
        before = np.cumsum([0.0] + [b - a_ for a_, b in cuts])

        def inside(t):
            i = bisect.bisect_right(starts, t) - 1
            return i >= 0 and t < cuts[i][1]

        def shift(t):
            return t - float(before[bisect.bisect_right(starts, t)])
        pieces, last = [], 0.0
        for c0, c1 in cuts:
            pieces.append(audio[int(last * SR): int(max(c0, 0) * SR)])
            last = c1
        pieces.append(audio[int(last * SR):])
        cut = np.ascontiguousarray(np.concatenate(pieces))
        ref = [(shift(s), max(shift(e), shift(s)), spk, t) for s, e, spk, t in rw if not inside((s + e) / 2)]
        words = [Word(shift(s), max(shift(e), shift(s)), t) for s, e, t in hw if not inside((s + e) / 2)]
        REF.mkdir(parents=True, exist_ok=True)
        (REF / f"{name}.json").write_text(json.dumps(
            [{"session_id": m, "speaker": spk, "start_time": s, "end_time": e, "words": t} for s, e, spk, t in segments(ref)]))
        t0 = time.time()
        turns, _ = diarize.speakers_from_words(cut, words, 0, 0, diarize.SAME_PIECE, diarize.SAME_VOICE, a.small_same, a.distinct)
        dt = time.time() - t0
        utts = group_words(words, lambda w: f"S{speaker_for(w, turns) + 1}") if turns else []
        (out / f"{name}.json").write_text(json.dumps(
            [{"session_id": m, "speaker": u.speaker, "start_time": u.start, "end_time": u.end, "words": u.text} for u in utts]))

        count = {}  # reference words per label and person; a person is kept if some label holds more of theirs
        for s, e, spk, t in ref:
            lab = speaker_for(Word(s, e, t), turns) if turns else 0
            count.setdefault(lab, {}).setdefault(spk, 0)
            count[lab][spk] += 1
        owners = {max(c, key=c.get) for c in count.values()}
        present = {spk for _, _, spk, _ in ref}
        own = None if who is None else who in owners
        speech = sum(e - s for s, e, _, _ in ref)
        info[name] = {"meeting": m, "quiet": who, "seconds": seconds, "kept_s": round(kept, 1),
                      "quiet_share": round(sum(e - s for s, e, spk, _ in ref if spk == who) / speech, 4) if who else None,
                      "own_label": own, "lost": sorted(present - owners), "labels": len({t.speaker for t in turns}),
                      "time_s": round(dt, 1)}
        print(f"{name}: {len({t.speaker for t in turns})} labels" + ("" if who is None else
              f", {kept:.0f} s kept, quiet person {'kept' if own else 'merged'}"), flush=True)
    return info


def cmd_run(a):
    import multiprocessing as mp
    from hesper import diarize
    a.small_same = None if a.no_small_merge else diarize.SMALL_SAME if a.small_same is None else a.small_same
    a.distinct = None if a.no_distinct else diarize.DISTINCT if a.distinct is None else a.distinct
    out = RESULTS / a.tag
    out.mkdir(parents=True, exist_ok=True)
    meetings = ami.MEETINGS if a.meetings == "all" else a.meetings.split(",")
    meta = {"words_from": a.words, "small_same": a.small_same, "distinct": a.distinct, "seconds": a.seconds,
            "note": a.note, "cases": {}}
    for m in meetings:
        with mp.get_context("spawn").Pool(1) as pool:
            meta["cases"].update(pool.apply(_meeting, (m, a)))
        (out / "run.json").write_text(json.dumps(meta, indent=1))


def cmd_score(a):
    import inspect

    import jiwer
    import meeteval.wer.wer.cp as cp_module
    from meeteval.io import SegLST
    from meeteval.wer.api import cpwer
    from whisper_normalizer.english import EnglishTextNormalizer
    exec(inspect.getsource(cp_module._minimum_permutation_word_error_rate)  # as ami_speakers.py: no 20-label limit
         .replace("len(reference)) > 20:", "len(reference)) > 100:"), cp_module.__dict__)
    norm = EnglishTextNormalizer()

    def load(path):
        segs = [{**s, "words": norm(s["words"]).strip(), "end_time": max(s["end_time"], s["start_time"] + 0.01)}
                for s in json.loads(path.read_text())]
        return sorted((s for s in segs if s["words"]), key=lambda s: s["start_time"])

    lines = ["# Someone who barely speaks (AMI)", "",
             "Written by `ami_quiet.py score`. **Quiet person kept**: one of the two quietest participants cut to "
             "about that many seconds of speech; kept = a label of their own. **As recorded**: the 10 meetings "
             "unchanged; wrong person = cpWER − WER (points), right count, extra labels, and real people left "
             "without a label of their own.", "",
             "| Run | Small voices merge if alike | Distinct short voice kept | Quiet person kept (4 / 8 / 15 / 30 s) | "
             "As recorded: wrong person | Right count | Extra labels | People lost |",
             "|---|---|---|---|---|---|---|---|"]
    for d in sorted(p for p in RESULTS.iterdir() if (p / "run.json").exists()):
        meta = json.loads((d / "run.json").read_text())
        cases = meta["cases"]
        kept = []
        for s in meta["seconds"]:
            c = [v for v in cases.values() if v["seconds"] == s]
            kept.append(f"{sum(bool(v['own_label']) for v in c)}/{len(c)}")
        e = n = ce = cn = right = extra = lost = 0
        for name, v in cases.items():
            if v["quiet"] is not None:
                continue
            ref, hyp = load(REF / f"{name}.json"), load(d / f"{name}.json")
            o = jiwer.process_words(" ".join(s["words"] for s in ref), " ".join(s["words"] for s in hyp))
            e += o.substitutions + o.deletions + o.insertions
            n += o.hits + o.substitutions + o.deletions
            cp = cpwer(SegLST(ref), SegLST(hyp))[v["meeting"]]
            ce, cn = ce + cp.errors, cn + cp.length
            people, labels = {s["speaker"] for s in ref}, {s["speaker"] for s in hyp}
            right += len(labels) == len(people)
            extra += max(0, len(labels) - len(people))
            lost += len(v["lost"])
        small = "–" if meta["small_same"] is None else meta["small_same"]
        dist = "–" if meta["distinct"] is None else meta["distinct"]
        k = sum(1 for v in cases.values() if v["quiet"] is None)
        lines.append(f"| {d.name} | {small} | {dist} | {' / '.join(kept)} | {(ce / cn - e / n) * 100:.1f} | "
                     f"{right}/{k} | {extra} | {lost} |")
    (RESULTS / "README.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    r = sub.add_parser("run")
    r.add_argument("--words", required=True, help="an ami.py run whose timed words to use")
    r.add_argument("--tag", required=True)
    r.add_argument("--meetings", default="all")
    r.add_argument("--seconds", type=lambda s: [int(x) for x in s.split(",")], default=SECONDS)
    r.add_argument("--small-same", type=float, help="default diarize.SMALL_SAME")
    r.add_argument("--no-small-merge", action="store_true")
    r.add_argument("--distinct", type=float, help="default diarize.DISTINCT")
    r.add_argument("--no-distinct", action="store_true")
    r.add_argument("--note", default="")
    r.set_defaults(f=cmd_run)
    sub.add_parser("score").set_defaults(f=cmd_score)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
