"""The to-do check, tuned to you. What you did with the to-dos of your recent meetings says whether the check
should list more of its doubtful ones as sure, or fewer: a possible to-do you added (+) or dropped (×), a listed
one you ticked or deleted. No app keeps a log for it: the notes as the model wrote them (notes.original.json,
kept at the first edit), the notes now (notes.json) and the ticks (todo.json) are enough, with the check's odds
that each to-do carries (summarize.sort_actions)."""

import json
import time
from pathlib import Path

DAYS = 90          # the meetings looked at: the last three months
STEP = 0.25        # a nudge of the thresholds (the check's log-odds), at most two each way
MIN_CHOICES = 8    # fewer of your choices than this in a group: no change


def _key(a: dict) -> tuple[str, str]:
    return (a.get("owner") or "").strip().lower(), " ".join((a.get("task") or "").lower().split())


def _words(task: str) -> set[str]:
    return {w for w in task.split() if len(w) > 3}  # "the", "for", "to" don't make two tasks the same


def choices(notes_dir: Path, skip: Path | None = None) -> list[tuple[float, int, str]]:
    """[(the check's odds, 1 = a real to-do for you / 0 = not one, "sure" | "possible")] from recent meetings."""
    out: list[tuple[float, int, str]] = []
    cutoff = time.time() - DAYS * 86400
    for folder in (notes_dir.iterdir() if notes_dir.is_dir() else []):
        notes = folder / "notes.json"
        if skip is not None and folder.resolve() == skip.resolve():
            continue
        try:
            if not notes.is_file() or notes.stat().st_mtime < cutoff:
                continue
            now = json.loads(notes.read_text())
            original = folder / "notes.original.json"
            before = json.loads(original.read_text()) if original.exists() else now
            ticks = folder / "todo.json"
            done = set(json.loads(ticks.read_text())) if ticks.exists() else set()
        except (OSError, ValueError):
            continue
        listed = {_key(a): i for i, a in enumerate(now.get("actions") or [])}
        still_possible = {_key(a) for a in now.get("possible") or []}
        listed_words = [(_key(a)[0], _words(_key(a)[1])) for a in now.get("actions") or []]
        for where in ("actions", "possible"):
            for a in before.get(where) or []:
                odds = a.get("odds")
                if not isinstance(odds, (int, float)):
                    continue  # typed in the notes, or notes from before the odds were kept
                k = _key(a)
                if where == "possible":
                    if k in listed:
                        out.append((odds, 1, "possible"))  # added to the to-dos
                    elif k not in still_possible:
                        out.append((odds, 0, "possible"))  # dropped
                elif k in listed:
                    if listed[k] in done:
                        out.append((odds, 1, "sure"))  # ticked: it was one
                else:
                    words = _words(k[1])
                    reworded = any(o == k[0] and len(w & words) >= max(1, len(words) // 2) for o, w in listed_words)
                    if not reworded:
                        out.append((odds, 0, "sure"))  # deleted from the list
    return out


def shifts(notes_dir: Path, skip: Path | None = None) -> tuple[float, float]:
    """(sure, floor): how far to move the check's two thresholds. The possible ones you mostly add → more are
    listed as sure (sure goes down); you mostly drop them → fewer are shown (floor goes up); the listed ones you
    often delete → sure goes up. Steps of 0.25, at most 0.5 each way; (0, 0) until there are enough choices."""
    got = choices(notes_dir, skip)
    possible = [y for _, y, where in got if where == "possible"]
    listed = [y for _, y, where in got if where == "sure"]
    sure = floor = 0.0
    if len(possible) >= MIN_CHOICES:
        added = sum(possible) / len(possible)
        if added >= 0.5:
            sure -= STEP * (2 if added >= 0.75 else 1)
        elif added <= 0.15:
            floor += STEP * (2 if added == 0 and len(possible) >= 2 * MIN_CHOICES else 1)
    if len(listed) >= MIN_CHOICES:
        wrong = 1 - sum(listed) / len(listed)
        if wrong >= 0.25:
            sure += STEP * (2 if wrong >= 0.4 else 1)
    return max(-2 * STEP, min(2 * STEP, sure)), max(-2 * STEP, min(2 * STEP, floor))
