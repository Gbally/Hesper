"""Turn words + speaker turns into a readable, speaker-labelled transcript."""

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .diarize import Turn
from .transcribe import Word

PAUSE_SPLIT = 2.0  # start a new paragraph after this many seconds of silence


@dataclass
class Utterance:
    start: float
    end: float
    speaker: str
    text: str
    lang: str = ""
    track: str = ""  # which recording it came from: "meeting", "mic", "room" or "file"


def speaker_for(word: Word, turns: list[Turn]) -> int:
    """Turn with the most overlap with the word; else the nearest turn."""
    best, best_overlap = None, 0.0
    for t in turns:
        overlap = min(word.end, t.end) - max(word.start, t.start)
        if overlap > best_overlap:
            best, best_overlap = t.speaker, overlap
    if best is not None:
        return best
    mid = (word.start + word.end) / 2
    return min(turns, key=lambda t: min(abs(mid - t.start), abs(mid - t.end))).speaker


SNAP_WORDS = 8  # how far a change of speaker can move to reach the end of a sentence


def _ends_sentence(w: Word) -> bool:
    return w.text.rstrip().endswith((".", "?", "!", "…"))


def snap_to_sentences(words: list[Word], labels: list[str]) -> list[str]:
    """People rarely take over in the middle of a sentence. When the voices come apart there
    ("…if we reach the fourth | quarter target…", often a reply chained on in under a second),
    the change moves to the nearest end of sentence — a few words at most, and only when the
    words around it run on (no full stop before, no capital after, no pause)."""
    labels = list(labels)
    changes = [i for i in range(1, len(words)) if labels[i] != labels[i - 1]]
    settled = 0  # where the previous change ended up: words before it aren't moved again
    for n, i in enumerate(changes):
        nxt = changes[n + 1] if n + 1 < len(changes) else len(words)
        j = i
        runs_on = (not _ends_sentence(words[i - 1]) and words[i].text.strip()[:1].islower()
                   and words[i].start - words[i - 1].end <= 1.5)
        if runs_on:
            lo, hi = max(settled, i - SNAP_WORDS), min(nxt, i + SNAP_WORDS)
            # Each side keeps at least one word — except the end of a sentence that came apart on
            # its own ("…personne | ne la met à jour." then someone else): it goes back to its start.
            ends = [k for k in range(lo + 1, hi) if _ends_sentence(words[k - 1])]
            if not ends and nxt - i <= 6 and _ends_sentence(words[nxt - 1]):
                ends = [nxt]
            if ends:
                j = min(ends, key=lambda k: abs(k - i))  # the change goes between words j-1 and j
                if j < i:
                    labels[j:i] = [labels[i]] * (i - j)  # the start of the next speaker's sentence
                elif j > i:
                    labels[i:j] = [labels[i - 1]] * (j - i)  # the end of the previous speaker's sentence
        settled = j
    return labels


def group_words(words: list[Word], label_of) -> list[Utterance]:
    """Group consecutive words of the same speaker into utterances."""
    out: list[Utterance] = []
    labels = snap_to_sentences(words, [label_of(w) for w in words])
    for w, label in zip(words, labels):
        last = out[-1] if out else None
        if last and last.speaker == label and w.start - last.end < PAUSE_SPLIT and last.lang == w.lang:
            last.text += w.text
            last.end = w.end
        else:
            out.append(Utterance(w.start, w.end, label, w.text, w.lang))
    for u in out:
        u.text = u.text.strip()
    return [u for u in out if u.text]


def _norm(text: str) -> str:
    return re.sub(r"[^\w]", "", text.lower())


def drop_echo(mic: list[Word], system: list[Word], window: float = 1.0) -> list[Word]:
    """Without headphones the mic also hears the remote people. Drop mic words that the
    system track heard at (about) the same time, plus short leftover fragments of echo."""
    by_text: dict[str, list[float]] = {}
    for w in system:
        by_text.setdefault(_norm(w.text), []).append(w.start)
    echo = [any(abs(t - w.start) < window for t in by_text.get(_norm(w.text), ())) for w in mic]

    # A short run of "own" words squeezed between echo words is misrecognized echo.
    kept, i = [], 0
    while i < len(mic):
        j = i
        while j < len(mic) and echo[j] == echo[i]:
            j += 1
        run = mic[i:j]
        if not echo[i]:
            between_echo = i > 0 and j < len(mic)
            if not (between_echo and len(run) <= 3 and run[-1].end - run[0].start < 2):
                kept.extend(run)
        i = j
    return kept


def _loudness(audio: np.ndarray, sr: int = 16_000) -> np.ndarray:
    """Loudness in dB per 10 ms."""
    hop = sr // 100
    frames = audio[: len(audio) // hop * hop].reshape(-1, hop).astype(np.float64)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(1)) + 1e-6)


def _follows(mic: np.ndarray, meeting: np.ndarray, a: int, b: int, max_lag: int = 30) -> float:
    """How closely the mic's loudness copies the meeting's, the mic up to 300 ms behind (the speakers, heard)."""
    m, best = mic[a:b], -1.0
    for lag in range(0, max_lag + 1):
        if a - lag < 0:
            break
        y = meeting[a - lag:b - lag]
        if len(y) == len(m) and y.std() > 1e-3 and m.std() > 1e-3:
            best = max(best, float(np.corrcoef(m, y)[0, 1]))
    return best


SMALL_WORDS = set("""yeah yes okay right well just like know mean really sure think going want there here that this
with have what about would could from they them their then than also some very much""".split())


def drop_speaker_echo(words: list[Word], mic: np.ndarray, meeting: np.ndarray, meeting_words: list[Word],
                      sr: int = 16_000) -> list[Word]:
    """Without headphones, or with the mic muted in the call while Hesper still records it, your mic hears the
    meeting from the speakers, and Whisper makes words of it — mostly not the meeting's words ("seven and
    suggested that"), so `drop_echo` can't match them. Three clues, per stretch of words: the meeting much
    louder than the mic (20 dB: never your own voice); or 10 dB louder while the mic is far under your usual
    voice; or the mic's loudness copying the meeting's. In between, only when the meeting said the same words
    then. 9 real meetings (2026-11): 227 of 524 mic lines dropped, none of them yours."""
    if not words or meeting is None or len(meeting) == 0:
        return words
    me, se = _loudness(mic, sr), _loudness(meeting, sr)
    n = min(len(me), len(se))
    me, se = me[:n], se[:n]
    runs: list[list[Word]] = []
    for w in words:
        if runs and w.start - runs[-1][-1].end < 1.0:
            runs[-1].append(w)
        else:
            runs.append([w])
    content = lambda ws: {t for t in (re.sub(r"[^\w']", "", w.text.lower()) for w in ws) if len(t) > 2 and t not in SMALL_WORDS}
    rows = []
    for run in runs:
        a = min(int(run[0].start * 100), max(n - 20, 0))
        b = min(max(int(run[-1].end * 100), a + 20), n)
        if b - a < 5:
            rows.append(None)
            continue
        level = float(np.percentile(me[a:b], 90))
        gap = level - float(np.percentile(se[a:b], 90))
        near = [w for w in meeting_words if run[0].start - 3 <= w.start <= run[-1].end + 3]
        rows.append((level, gap, a, b, len(content(run) & content(near))))
    alone = [r[0] for r in rows if r and r[1] > 20]  # said while the meeting was silent: your voice
    levels = [r[0] for r in rows if r]
    if not levels:
        return words
    usual = float(np.median(alone)) if len(alone) >= 3 else float(np.percentile(levels, 75))
    kept = []
    for run, row in zip(runs, rows):
        if row:
            level, gap, a, b, shared = row
            below = level - usual
            if gap < -20 or (gap < -10 and below < -12) or (gap < -10 and below < -6 and shared >= 2) \
                    or (gap < 3 and below < -3 and _follows(me, se, a, b) >= 0.85):
                continue
        kept.extend(run)
    return kept


def silence(audio: np.ndarray, spans: list, sr: int = 16_000) -> np.ndarray:
    """The audio with these [start, end] stretches (seconds) made silent: "Ignore my mic" while recording."""
    out = audio.copy()
    for s, e in spans:
        out[max(int(s * sr), 0): max(int(e * sr), 0)] = 0
    return out


def outside(words: list[Word], spans: list) -> list[Word]:
    """The words not said inside these [start, end] stretches."""
    return [w for w in words if not any(s <= (w.start + w.end) / 2 <= e for s, e in spans)]


def drop_faint(words: list[Word], audio: np.ndarray, below: float = 16.0, sr: int = 16_000) -> list[Word]:
    """The mic also catches the room: people talking nearby, the call from the speakers, a car.
    Whisper makes fragments of it ("I have a good I have a good", "they're out of dog") that the
    echo check can't match. They are far quieter than your own voice: drop the stretches of words
    more than `below` dB under your usual level."""
    runs: list[list[Word]] = []
    for w in words:
        if runs and w.start - runs[-1][-1].end < 1.0:
            runs[-1].append(w)
        else:
            runs.append([w])
    if len(runs) < 5:
        return words

    def level(run: list[Word]) -> float:
        seg = audio[int(run[0].start * sr): int(max(run[-1].end, run[0].start + 0.3) * sr)]
        frames = seg[: len(seg) // 480 * 480].reshape(-1, 480)  # 30 ms
        if not len(frames):
            return -99.0
        return float(20 * np.log10(np.percentile(np.sqrt((frames ** 2).mean(1)), 90) + 1e-9))

    levels = [level(r) for r in runs]
    usual = np.percentile(np.repeat(levels, [len(r) for r in runs]), 90)  # your voice, by word
    return [w for r, lv in zip(runs, levels) if lv >= usual - below for w in r]


GREETINGS = set("""hi hello hey thanks thank dear welcome bye good morning merci bonjour salut bonsoir coucou hola gracias
buenos guten danke hallo ciao grazie buongiorno ola obrigado obrigada oi""".split())
CAPTION_NAME = re.compile(r"(?:^|(?<=[.?!] ))([A-ZÀ-Ý][\w'’]+) ([A-ZÀ-Ý][\w'’]+)([,-])(?: (?=[A-ZÀ-Ý])|\s*$)")


def drop_caption_names(utterances: list[Utterance]) -> list[Utterance]:
    """Whisper, trained on captioned videos, sometimes starts a sentence with an invented full
    name, as captions do ("Theo Leibrand, So all of the parts", "Sami Farrant- Absolutely").
    A name ending in "-" goes; one ending in "," only when its second word is said nowhere else
    in the meeting ("Hi Lucas, I'm Aisha" and "Hive AI, I think" stay)."""
    words: dict[str, int] = {}
    for u in utterances:
        for w in re.findall(r"[\w'’]+", u.text.lower()):
            words[w] = words.get(w, 0) + 1
    found = [m for u in utterances for m in CAPTION_NAME.finditer(u.text)]
    in_names: dict[str, int] = {}
    for m in found:
        in_names[m[2].lower()] = in_names.get(m[2].lower(), 0) + 1

    people = {w for u in utterances for w in u.speaker.lower().split()}

    def invented(m: re.Match) -> bool:
        if m[1].lower() in GREETINGS or m[2].lower() in people:
            return False  # "Thanks Lisa, Emma joins us too"
        return m[3] == "-" or words.get(m[2].lower(), 0) <= in_names.get(m[2].lower(), 0)

    for u in utterances:
        u.text = CAPTION_NAME.sub(lambda m: "" if invented(m) else m[0], u.text).strip()
    # The same, cut in two by the speaker turns: "…call you back later. Theo" | "Brannigan- Yeah,", or
    # "…so good. Theo Brannigan" | "-". Not a word also said in lower case ("…with Theo" | "So- so we").
    lower = {w for u in utterances for w in re.findall(r"\b[a-zà-ÿ][\w'’]*", u.text)}
    people |= lower
    for u, v in zip(utterances, utterances[1:]):
        if v.start - u.end >= 1.5:
            continue
        first = re.search(r"(?:^|\s)([A-ZÀ-Ý][\w'’]+)$", u.text)
        second = re.match(r"^([A-ZÀ-Ý][\w'’]+)-(?:\s+|$)", v.text)
        both = re.search(r"(?:^|\s)([A-ZÀ-Ý][\w'’]+) ([A-ZÀ-Ý][\w'’]+)$", u.text)
        if first and second and first[1].lower() not in GREETINGS and second[1].lower() not in people:
            u.text, v.text = u.text[:first.start()].strip(), v.text[second.end():].strip()
        elif both and re.match(r"^-(?:\s+|$)", v.text) and both[1].lower() not in GREETINGS and both[2].lower() not in people:
            u.text, v.text = u.text[:both.start()].strip(), v.text[1:].strip()
    return [u for u in utterances if u.text]


def merge(*tracks: list[Utterance]) -> list[Utterance]:
    return sorted((u for t in tracks for u in t), key=lambda u: u.start)


def fmt_time(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def main_language(utterances: list[Utterance]) -> str:
    counts: dict[str, int] = {}
    for u in utterances:
        if u.lang:
            counts[u.lang] = counts.get(u.lang, 0) + len(u.text.split())
    return max(counts, key=counts.get) if counts else ""


def _lang_tag(u: Utterance, main: str) -> str:
    """Marks passages in another language than the meeting's main one, e.g. ' (FR)'."""
    return f" ({u.lang.upper()})" if u.lang and main and u.lang != main else ""


def to_markdown(utterances: list[Utterance], title: str) -> str:
    main = main_language(utterances)
    lines = [f"# Transcript — {title}", ""]
    for u in utterances:
        lines.append(f"**[{fmt_time(u.start)}] {u.speaker}{_lang_tag(u, main)}:** {u.text}")
        lines.append("")
    return "\n".join(lines)


def to_plain(utterances: list[Utterance]) -> str:
    """Compact form fed to the LLM."""
    main = main_language(utterances)
    return "\n".join(f"[{fmt_time(u.start)}] {u.speaker}{_lang_tag(u, main)}: {u.text}" for u in utterances)


def save_json(utterances: list[Utterance], path: Path, meta: dict) -> None:
    path.write_text(json.dumps({**meta, "utterances": [asdict(u) for u in utterances]}, indent=1, ensure_ascii=False))


def load_json(path: Path) -> tuple[list[Utterance], dict]:
    data = json.loads(path.read_text())
    utterances = [Utterance(**u) for u in data.pop("utterances")]
    return utterances, data
