"""Parse the LLM's Markdown notes into structured data (notes.json) for the app."""

import re

EMPTY = re.compile(r"^(none( recorded)?|n/?a|—|-)\.?$", re.I)


def split_title(md: str) -> tuple[str, str]:
    """Remove the leading 'Title: …' line the model is asked to write."""
    lines = md.strip().splitlines()
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        m = re.match(r"^\W*title\W*:\s*(.+)$", line.strip(), re.I)
        if m:
            title = m.group(1).strip().strip("*#\"' ")
            return title, "\n".join(lines[i + 1:]).strip()
        break
    return "", md.strip()


def _bullets(lines: list[str]) -> list[str]:
    out, seen = [], set()
    for line in lines:
        m = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$", line)
        text = (m.group(1) if m else line).strip()
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        if text and not EMPTY.match(text) and not text.startswith("|") and text.lower() not in seen:
            seen.add(text.lower())  # a line repeated (a model stuck in a loop) is kept once
            out.append(text)
    return out


def _table_rows(lines: list[str]) -> list[str]:
    """A Markdown table in a section (e.g. Options compared) → one line per row:
    "Unity — For: … — Against: … — Status: …"."""
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in lines
            if l.strip().startswith("|") and not set(l.strip()) <= set("|-: ")]
    if len(rows) < 2:
        return []
    header, out = rows[0], []
    for r in rows[1:]:
        cells = [f"{h}: {c}" if i and h else c for i, (h, c) in enumerate(zip(header, r)) if c and not EMPTY.match(c)]
        if cells:
            out.append(" — ".join(cells))
    return out


def _actions(lines: list[str]) -> list[dict]:
    out = []
    for line in lines:
        line = line.strip()
        if not line.startswith("|") or set(line) <= set("|-: "):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2 or cells[0].lower() == "owner":
            continue
        owner, task = cells[0], cells[1]
        due = cells[2] if len(cells) > 2 else ""
        at = cells[3] if len(cells) > 3 and re.fullmatch(r"\d+:\d{2}(:\d{2})?", cells[3]) else ""
        if EMPTY.match(task):
            continue
        item = {"owner": "" if EMPTY.match(owner) else owner, "task": task, "due": "" if EMPTY.match(due) else due}
        if at:
            item["at"] = at  # where it was said in the transcript
        out.append(item)
    if not out:  # model used bullets instead of a table
        out = [{"owner": "", "task": t, "due": ""} for t in _bullets(lines)]
    return out


def _section_key(heading: str) -> str:
    """A section heading, lowercased, with the usual French names mapped to the English ones
    (in case a model translates the headings)."""
    import unicodedata

    key = heading.strip().lower()
    plain = unicodedata.normalize("NFKD", key).encode("ascii", "ignore").decode()
    for french, english in (("resume", "summary"), ("synthese", "summary"), ("decision", "decisions"),
                            ("taches", "action items"), ("actions a mener", "action items"),
                            ("a faire", "action items"), ("questions ouvertes", "open questions")):
        if plain.startswith(french):
            return english
    return key


BASE_SECTIONS = ("summary", "decision", "action", "to-do", "todo", "question")
# Headings some models write as "**Résumé**" or "Décisions :" instead of "## …" — only these
# exact names, so a line like "Decision pending on the venue" stays a line.
LABELS = {"summary", "resume", "synthese", "decisions", "decision", "action items", "actions", "to-dos", "todos",
          "to do", "taches", "a faire", "actions a mener", "open questions", "questions", "questions ouvertes"}


def parse_notes(md: str) -> dict:
    import unicodedata

    sections: dict[str, list[str]] = {}
    shown: dict[str, str] = {}  # each section's heading as written ("API limits", not "Api limits")
    current = None
    for line in md.splitlines():
        m = re.match(r"^#{1,4}\s+(.*)$", line)
        label = re.match(r"^\s*\**\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ -]{1,24}?)\s*:?\s*\**\s*:?\s*$", line) if not m else None
        plain = unicodedata.normalize("NFKD", label[1]).encode("ascii", "ignore").decode().lower().strip() if label else ""
        if m or plain in LABELS:
            current = _section_key(m[1] if m else label[1])
            sections[current] = []
            shown[current] = (m[1] if m else label[1]).strip().strip("*").strip()
        elif current:
            sections[current].append(line)

    def get(*names, skip="possible"):
        for key, lines in sections.items():
            if any(n in key for n in names) and (not skip or skip not in key):
                return lines
        return []

    extra = [{"title": title_case(shown.get(k) or k), "items": _table_rows(v) + _bullets(v)} for k, v in sections.items()
             if not any(n in k for n in BASE_SECTIONS)]
    return {
        "summary": _bullets(get("summary")),
        "decisions": _bullets(get("decision")),
        "actions": _actions(get("action", "to-do", "todo")),
        "possible": _actions(get("possible", skip="")),  # doubtful to-dos, listed apart
        "questions": _bullets(get("question")),
        "sections": [x for x in extra if x["items"]],
    }


def title_case(heading: str) -> str:
    return heading[:1].upper() + heading[1:]


def render_markdown(notes: dict, duration_text: str) -> str:
    """notes.md from notes.json — the single format, also after edits made in the app."""
    from datetime import datetime

    created = datetime.fromisoformat(notes["date"])
    typed = notes.get("kind") == "notepad"  # notes typed without a recording: no duration, no transcript
    out = [f"# {notes['title']}", "", f"- **Date:** {created:%Y-%m-%d %H:%M}"]
    if not typed:
        out.append(f"- **Duration:** {duration_text}")
    out.append(f"- **Participants:** {', '.join(notes.get('participants', []))}")
    out += ["- **From:** the notes typed (below, as typed)", ""] if typed else ["- **Full transcript:** [transcript.md](transcript.md)", ""]

    def bullets(title, items, empty="None recorded."):
        out.extend([f"## {title}", ""] + ([f"- {i}" for i in items] or [empty]) + [""])

    bullets("Summary", notes.get("summary", []))
    for sec in notes.get("sections", []):
        bullets(sec["title"], sec["items"], "None.")
    bullets("Decisions", notes.get("decisions", []))
    def table(items):
        out.extend(["| Owner | Task | Due | Said at |", "|---|---|---|---|"])
        for a in items:
            due = a.get("due") or "—"
            if a.get("due_date") and a["due_date"] not in due:
                due += f" ({a['due_date']})"
            out.append(f"| {a.get('owner') or '—'} | {a['task']} | {due} | {a.get('at') or '—'} |")

    out += ["## Action items", ""]
    if notes.get("actions"):
        table(notes["actions"])
    else:
        out.append("None recorded.")
    out.append("")
    if notes.get("possible"):  # doubtful to-dos: the app can move one into the list
        out += ["## Possible to-dos", ""]
        table(notes["possible"])
        out.append("")
    bullets("Open questions", notes.get("questions", []), "None.")
    if notes.get("highlights"):
        out += ["## Marked moments", ""]
        for h in notes["highlights"]:
            out.append(f"- **{h['at']}**")
            out += [f"  - {line['speaker']}: {line['text']}" for line in h.get("lines", [])]
        out.append("")
    if notes.get("my_notes"):
        out += ["## What you typed" if typed else "## My notes", "", notes["my_notes"], ""]
    return "\n".join(out)
