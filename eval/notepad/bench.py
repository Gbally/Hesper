"""Typed notes put in order (hesper.notepad) on invented client-meeting notes: are the to-dos found,
the topics that came back gathered in one section, every number kept, nothing made up?

    HESPER_HOME=… uv run python eval/notepad/bench.py [runs]      (all names and companies invented)
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from hesper.config import load_config  # noqa: E402
from hesper.notepad import organize, unsupported  # noqa: E402
from hesper.notes import parse_notes, split_title  # noqa: E402

HERE = Path(__file__).parent
# file: (language, me, to-dos as (owner regex, task regex), topics that must each be ONE section
# (words that must sit together), numbers/facts that must be kept, decisions (regex))
CASES = {
    "client_fr": ("French", "Alex", [
        (r"alex", r"sso.*tom|tom.*sso|doc"), (r"alex", r"devis"), (r"tom", r"log"),
    ], [["1200", "1500", "1800"], ["4471", "azure", "40"]],
        ["1200", "1500", "1800", "40", "4471", "15/02|15 février"], [r"premium"]),
    "client_en": ("English", "Alex", [
        (r"alex", r"report"), (r"priya", r"firmware|date"), (r"priya", r"site"),
    ], [["3 (more |additional )?sites|three", "site list"], ["warehouse 2", "firmware"], ["cfo", "phase 1"]],
        ["18", "warehouse 2", "phase 1"], [r"monthly|1st tuesday|first tuesday"]),
    "client_mixed": ("French", "Alex", [
        (r"alex", r"1000|limit|product|produit"), (r"alex|us|nous|we", r"legal|juridique|avenant|amendment"),
        (r"kai", r"credential|identifiant|acc[eè]s|environnement"),
    ], [["3 juin", "20 mai"], ["500", "1000"], ["2 to|2 tb", "dry run|essai"]],
        ["500", "1000", "2 To|2 TB", "50", "3 juin", "20 mai"], [r"report|12"]),
}


def score(name, body, todos):
    lang, me, want, topics, facts, decisions = CASES[name]
    notes = parse_notes(body)
    text = body.lower()
    found = [any(re.search(o, t["owner"].lower()) and re.search(k, t["task"].lower() + " " + t["line"].lower())
                 for t in todos) for o, k in want]
    sections = [" ".join(s["items"]).lower() for s in notes["sections"]]
    merged = [any(all(re.search(w, s) for w in group) for s in sections) for group in topics]
    kept = [bool(re.search(f.lower(), text)) for f in facts]
    dec = [any(re.search(d, x.lower()) for x in notes["decisions"]) for d in decisions]
    return found, merged, kept, dec


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    cfg = load_config()
    totals = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    for _ in range(runs):
        for name, (lang, me, want, topics, facts, decisions) in CASES.items():
            cfg.me = me
            notes = (HERE / f"{name}.txt").read_text(encoding="utf-8")
            t0 = time.time()
            written, todos = organize(notes, cfg, lang)
            title, body = split_title(written)
            found, merged, kept, dec = score(name, body, todos)
            made_up = unsupported(written, notes)
            print(f"\n===== {name} ({time.time() - t0:.0f}s) — {title}\n{body.strip()}\n--- to-dos")
            for t in todos:
                print(f"  {'?' if t['possible'] else ' '} {t['owner'] or '—'} | {t['task']} | {t['due'] or '—'}   ← {t['line']}")
            sure = [t for t in todos if not t["possible"]]
            print(f"--- to-dos found {sum(found)}/{len(found)}, sure {len(sure)} / possible {len(todos) - len(sure)}; topics gathered "
                  f"{sum(merged)}/{len(merged)}; facts kept {sum(kept)}/{len(kept)}; decisions {sum(dec)}/{len(dec)}; "
                  f"not in the notes: {made_up or 'none'}")
            for i, v in enumerate((sum(found), len(found), len(todos) - sum(found), sum(merged), len(merged),
                                   sum(kept), len(kept), sum(dec), len(dec), len(made_up))):
                totals[i] += v
    print(f"\nTOTAL to-dos {totals[0]}/{totals[1]} (extra {totals[2]}), topics {totals[3]}/{totals[4]}, "
          f"facts {totals[5]}/{totals[6]}, decisions {totals[7]}/{totals[8]}, made-up words {totals[9]}")


if __name__ == "__main__":
    main()
