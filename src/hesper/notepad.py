"""Notes typed during a meeting that wasn't recorded (a client visit, a room where recording isn't
allowed): put back in order by topic, with the decisions, the to-dos and the open questions. Nothing
is added — what the notes don't say isn't written, unclear lines are kept and marked to check — and
the notes as typed are kept with the result."""

from __future__ import annotations

import re

from .config import Config
from .summarize import LLM, _action_lines, _norm_words

TYPED_TODO = re.compile(r"^\s*(?:[-*•]\s*)?(?:\[\s?\]|(?:todo|to-do|to do|à faire|a faire|tarea|tarefa|pendiente)\s*:)", re.I)
MONTHS = ("janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
          "january|february|march|april|may|june|july|august|september|october|november|december|"
          "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec")

ORGANIZE_PROMPT = """These are notes {me} typed during a meeting{about}, in the order they were typed:
short, abbreviated, jumping from one topic to another and back. Rewrite them as clean meeting notes
in {language}, in Markdown.

Rules:
- Use ONLY what the notes say. Never add a fact, name, number, date, reason or conclusion; never
  link two points the notes don't link. Keep numbers, dates, prices and names exactly as typed.
- Dates and times stay exactly as precise as typed: never add a month, day or year to them ("call
  du 12" stays "call du 12", not "12 mai"), and keep words like "semaine pro" / "next week",
  "tmrw", "vendredi" with their meaning (next week is not this week).
- Every point is a bullet line starting with "- ". No paragraphs.
- Keep every point: nothing typed may be left out (except the to-dos, listed separately).
- Spell out an abbreviation only when its meaning is certain ("RDV" → meeting, "AP:" → action
  point, not a person); else keep it.
- A line whose meaning is unclear is kept close to how it was typed, followed by "(to check)".
- Who said, wants or does what stays exactly as typed: a wish ("Ana veut avancer au 20 mai") is not a
  decision, "côté nous" means our side, and a task keeps the person it was typed with.

Start with one line "Title: <a short title, max 6 words>", then:

## Summary
One or two bullets: the topics discussed, nothing more — no outcome or conclusion here (they are in
the sections below, as typed).

## Decisions
What was agreed or decided, as the decision itself — lines like "décidé :", "agreed:", "OK pour",
"on garde…" belong here (and may also stay in their topic). "None recorded." if nothing.

## Open questions
Questions still open and points still to be settled ("??", "à voir", "TBD"). Not the tasks.
"None." if nothing.

Then one section per topic discussed, "## <topic name>" (a few words), with everything the notes say
about that topic as bullets — gathered from wherever it appears in the notes: a topic that came back
later in the notes gets ONE section, not two. Order the topics as they first appeared.

Do not write a to-do section (the to-dos are listed separately).

The notes:
{notes}"""

TASKS_PROMPT = """These are notes {me} typed during a meeting, in the order they were typed. List every
task they mention: things someone will do, send, check, prepare, call about or follow up on — also
when written in shorthand ("→ send deck", "TODO", "AP:", "[ ]", "à envoyer", "Marc: devis vendredi").

Answer with one JSON object per line and nothing else:
{{"owner": "…", "task": "…", "due": "…", "line": "…"}}
- owner: who will do it, as written in the notes ("Marc", "client", "us"). A task written with no
  name, as a reminder ("send deck", "envoyer devis", "rappeler"), is {me}'s: write "{me}".
- task: short, starting with a verb, in {language}, saying what it is about.
- due: the deadline exactly as typed for THIS task ("vendredi", "end of Jan", "12/01"), else "".
- line: the line of the notes the task comes from, copied exactly.
- "with X" / "avec X" / "à X" names who it's done with or for, not the owner ("à valider avec Paul",
  "devis à Lisa": {me}'s tasks).
No tasks that nobody has to do (facts, wishes, things already done), none from the first line when
it only says who attended. No duplicates.

The notes:
{notes}"""


# A line that asks for something to be done: an arrow, "todo:", "[ ]", "X to / will …", or a verb of action.
TASK_MARK = re.compile(r"->|→|=>|\[\s?\]|\b(?:todo|to-do|ap|action|next)\s*:|"
                       r"\b(?:to|will|va|vont|doit|doivent)\s+[a-zà-ÿ]{3,}|"
                       r"\b(?:send|sends|envoyer|envoie|envoient|check(?!-in)|vérifier|verifier|ask|demander|call back|appeler|"
                       r"rappeler|prepare|préparer|preparer|draft|confirm|confirmer|need|needs|besoin|follow up|relancer|valider|validate|"
                       r"book|réserver|organiser|schedule|planifier)\b", re.I)
# "Kai sends…", "Priya to confirm…", "Tom: logs vendredi": the person the line gives the task to.
SUBJECT = re.compile(r"(?:^|[-:;,]\s*)([A-ZÀ-Ý][a-zà-ÿ]+)\s+(?:to|will|sends?|envoie|va|doit|confirms?|"
                     r"checks?|prepares?|prépare|fait|does|asks?|demande)\b")


def organize(notes: str, cfg: Config, language: str, context: str = "") -> tuple[str, list[dict]]:
    """(the organised notes as Markdown with "Title:" first, the to-dos) from typed notes. To-dos from
    lines that don't ask for anything ("budget frozen until March") are marked `possible`."""
    llm = LLM(cfg)
    me = cfg.me if cfg.me and cfg.me != "Me" else "the note-taker"
    about = f" ({context.strip()})" if context.strip() else ""
    body = llm.chat(ORGANIZE_PROMPT.format(me=me, about=about, language=language, notes=notes.strip()),
                    max_tokens=2500, prose=True)
    raw = llm.chat(TASKS_PROMPT.format(me=me, language=language, notes=notes.strip()), max_tokens=1500)
    found = tasks(raw, notes, cfg.me)
    body = flag_unsupported(_bulleted(_no_task_section(body)), notes)
    return with_left_out(body, notes, found, OTHER_POINTS.get(guess_language(notes), OTHER_POINTS["en"])), found


OTHER_POINTS = {"en": "Other points (as typed)", "fr": "Autres points (tels que tapés)", "es": "Otros puntos (tal como se escribieron)",
                "pt": "Outros pontos (como digitados)", "de": "Weitere Punkte (wie getippt)", "it": "Altri punti (come scritti)"}


# "3 more sites" written "three additional sites": the number is there
NUMBER_WORDS = {w: i for i, ws in enumerate([
    "zero", "one un une uno una um", "two deux dos dois due", "three trois tres três tre", "four quatre cuatro quatro quattro",
    "five cinq cinco cinque", "six seis sei", "seven sept siete sete sette", "eight huit ocho oito otto",
    "nine neuf nueve nove", "ten dix diez dez dieci", "eleven onze once undici", "twelve douze doce dodici"])
    for w in ws.split()}


def left_out(body: str, notes: str, todos: list[dict]) -> list[str]:
    """Lines of the typed notes found neither in the organised notes nor among the to-dos: most of
    their words (numbers included) are nowhere in the result. Nothing typed may get lost."""
    result = set(_norm_words(body)) | {w for t in todos for w in _norm_words(t["task"] + " " + t.get("line", ""))}
    result |= set(re.findall(r"\d+", body)) | {str(n) for w, n in NUMBER_WORDS.items() if w in result}
    out = []
    for line in notes.splitlines():
        words = [w for w in _norm_words(line) if len(w) > 2 or w.isdigit()]
        numbers = re.findall(r"\d+", line)
        if not words:
            continue
        missing_number = any(n not in result for n in numbers)
        if missing_number or (not numbers and sum(w in result for w in words) / len(words) < 0.25):
            out.append(re.sub(r"^[-*•]\s+", "", line.strip()))  # its bullet, not an arrow "->"
    return out


def with_left_out(body: str, notes: str, todos: list[dict], heading: str) -> str:
    """The organised notes, plus what they left out, as typed (so it can't be lost)."""
    missing = left_out(body, notes, todos)
    return body.rstrip() + (f"\n\n## {heading}\n" + "\n".join(f"- {x}" for x in missing) + "\n" if missing else "\n")


def flag_unsupported(body: str, notes: str) -> str:
    """A "(?)" after each line with a number, name or month the typed notes don't have: to check."""
    out = []
    for line in body.splitlines():
        if re.match(r"^\s*[-*•]\s", line) and unsupported(line, notes) and not line.rstrip().endswith("(?)"):
            line = line.rstrip() + " (?)"
        out.append(line)
    return "\n".join(out)


def _bulleted(body: str) -> str:
    """Every line under a heading as a bullet (small models sometimes write plain lines)."""
    out = []
    for line in body.splitlines():
        plain = line.strip()
        if plain and not re.match(r"^(#|[-*•]\s|\d+[.)]\s|\||title\s*:)", plain, re.I) \
                and not re.match(r"^(none|aucune?|ninguna|nenhuma)\b", plain, re.I):
            line = "- " + plain
        out.append(line)
    return "\n".join(out)


def tasks(raw: str, notes: str, me: str) -> list[dict]:
    """The model's to-dos, kept only when they come from a line of the notes (so none is made up),
    one per line of notes and task."""
    lines = [ln for ln in notes.splitlines() if ln.strip()]
    out, seen = [], set()
    for t in _action_lines(raw):
        task = str(t.get("task", "")).strip()
        source = _source_line(str(t.get("line", "")), lines) or _source_line(task, lines)
        if not task or source is None:
            continue
        if source == 0 and not TASK_MARK.search(lines[0]):  # the heading: who attended, not a task
            continue
        key = (source, " ".join(_norm_words(task)[:3]))
        if key in seen:
            continue
        seen.add(key)
        owner = str(t.get("owner", "")).strip()
        if TYPED_TODO.match(lines[source]):  # "[ ] …", "todo: …": written as your own to-do
            owner = ""
        if owner.lower() in ("me", "moi", "i", "je", "the note-taker", "", me.lower()):
            named = SUBJECT.search(lines[source])
            owner = named[1] if named and named[1].lower() != me.lower() and not TYPED_TODO.match(lines[source]) \
                else (me if me != "Me" else "")
        out.append({"owner": owner, "task": task, "due": str(t.get("due", "")).strip(), "at": "",
                    "line": lines[source].strip(), "possible": not TASK_MARK.search(lines[source])})
    return out


def _source_line(text: str, lines: list[str]) -> int | None:
    """The line of the notes `text` was taken from: the one sharing most of its words (at least half)."""
    words = set(_norm_words(text))
    if not words:
        return None
    best, score = None, 0.0
    for i, line in enumerate(lines):
        shared = len(words & set(_norm_words(line))) / len(words)
        if shared > score:
            best, score = i, shared
    return best if score >= 0.5 else None


def _no_task_section(body: str) -> str:
    """Without an action-item section, if the model wrote one anyway (the checked to-dos are added apart)."""
    return re.sub(r"^#{1,4}\s*(action items?|to-?dos?|tasks?|next steps|actions?)\b.*?(?=^#{1,4}\s|\Z)", "",
                  body, flags=re.I | re.M | re.S)


def unsupported(written: str, notes: str) -> list[str]:
    """Numbers and names in the organised notes that the typed notes don't have: what the model may
    have made up (checked by the tests and the benchmark)."""
    have = set(_norm_words(notes)) | set(re.findall(r"\d+", notes))
    text = re.sub(r"^#.*$|^Title:.*$", "", written, flags=re.M)
    # numbers, and capitalised words inside a sentence (names: "send it to Marc"), not at its start
    found = re.findall(r"\d+(?:[.,]\d+)?|(?<=[a-zà-ÿ,] )[A-ZÀ-Ý][\wÀ-ÿ'-]{2,}", text)
    plain = " ".join(_norm_words(notes))
    # a day given a month the notes don't give it ("call du 12" → "12 mai")
    out = [d for d in re.findall(rf"\b\d{{1,2}}(?:er|st|nd|rd|th)? (?:{MONTHS})\b", text, flags=re.I)
           if " ".join(_norm_words(d)) not in plain]
    # a month the notes don't name ("maj de nov" read as "mai novembre")
    out += [m for m in re.findall(rf"\b(?:{MONTHS})\b", text, flags=re.I) if " ".join(_norm_words(m)) not in plain.split()
            and not any(n.startswith(" ".join(_norm_words(m))[:3]) for n in plain.split() if n.isalpha())]
    for f in found:
        parts = re.findall(r"\d+", f) if f[0].isdigit() else _norm_words(f)
        # a word typed shortened counts ("Fri" → "Friday", "Prod" → "Production")
        known = lambda p: p in have or (not p.isdigit() and any(len(h) >= 3 and p.startswith(h) for h in have if h.isalpha()))
        if parts and not all(known(p) for p in parts):
            out.append(f)
    return list(dict.fromkeys(out))


STOPWORDS = {
    "en": "the and to of for with is are was we they will need by on in at it this that from",
    "fr": "le la les des de du et pour avec est sont on ils elle pas une un au aux sur dans à qui que",
    "es": "el la los las de del y para con es son que una un por en al se no",
    "pt": "o a os as de do da e para com é são que uma um por em no na não",
    "de": "der die das und für mit ist sind wir sie nicht ein eine zu von im auf",
    "it": "il lo la gli le di del e per con è sono che una un in al non",
}


def guess_language(text: str) -> str:
    """The language the notes are typed in ("fr"), from their small words; "" when unclear."""
    words = re.findall(r"[a-zà-ÿ]+", text.lower())
    scores = {code: sum(w in set(sw.split()) for w in words) for code, sw in STOPWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else ""
