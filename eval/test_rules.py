"""Regression checks for the rules around the models (no model needed, a few seconds):
to-do and decision checks, merging, dates, speaker names, sentence boundaries, note parsing,
transcript import.   .venv/bin/python eval/test_rules.py"""

import json
import os
import re
import sys
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import hesper.summarize as sm  # noqa: E402
from hesper import names  # noqa: E402
from hesper.dates import parse_due  # noqa: E402
from hesper.imports import read_transcript  # noqa: E402
from hesper.notes import parse_notes  # noqa: E402
from hesper.transcribe import Word  # noqa: E402
from hesper.transcript import Utterance, snap_to_sentences  # noqa: E402

D = date(2026, 10, 23)  # a Friday


def A(owner, task, at, due="", line=None):
    return dict(owner=owner, task=task, at=at, due=due, quote="", line=line)


def U(speaker, text, t):
    return Utterance(t, t + 2, speaker, text)


def W(text):
    out, t = [], 0.0
    for x in text.split():
        out.append(Word(t, t + 0.3, " " + x))
        t += 0.35
    return out


def snap(text, labels):
    ws = W(text)
    return [label for label in snap_to_sentences(ws, labels)]


# ---------------------------------------------------------------- dates

def test_dates():
    for text in ("today", "this afternoon", "this morning", "ce matin", "cet après-midi", "cet après midi", "ce soir"):
        assert parse_due(text, D) == D, text
    assert str(parse_due("next Wednesday", D)) == "2026-10-28"
    assert str(parse_due("Friday", D)) == "2026-10-30"
    assert str(parse_due("le 6 novembre", D)) == "2026-11-06"


# ---------------------------------------------------------------- to-dos

def test_numbers_that_look_like_dates():
    """A phone or ticket number said in a meeting isn't a date (it stopped the notes), and the 29th of
    February asked for after it has passed is next year's last day of February."""
    for text in ["0123-45-67", "2026-31-12", "2026-02-30", "in 99999999 days", "12-2026-10-30-4"]:
        assert parse_due(text, D) is None, (text, parse_due(text, D))
    assert str(parse_due("2026-10-30", D)) == str(parse_due("by 2026-10-30.", D)) == "2026-10-30"
    leap = date(2028, 5, 1)
    for text in ["2月29日", "29/02", "29 February", "29 février"]:
        assert str(parse_due(text, leap)) == "2029-02-28", (text, parse_due(text, leap))
    line = "[00:00:05] Ana: I'll call the supplier back on 0123-45-67."
    raw = json.dumps({"owner": "Ana", "task": "Call the supplier back", "due": "", "at": "00:00:05",
                      "quote": "I'll call the supplier back on 0123-45-67."})
    assert [(a["owner"], a["due"]) for a in sm.check_actions(raw, line, D)] == [("Ana", "")]


def test_any_text_as_a_date():
    """Whatever is said, looking for a date in it never fails."""
    import random

    rng = random.Random(7)
    pieces = ["0", "00", "29", "31", "99", "2026", "9999", "0000", "/", ".", "-", " ", "月", "日", "mars", "feb", "in", "dans",
              "days", "mois", "next", "friday", "end of month", "2月", "29日", "30/02", "13/13", "th", "de", "may"]
    for meeting in (D, date(2028, 2, 29), date(2026, 12, 31), date(2028, 5, 1)):
        for _ in range(20000):
            text = "".join(rng.choice(pieces) + rng.choice(["", " "]) for _ in range(rng.randint(1, 6)))
            parse_due(text, meeting)  # raises: the test fails


def test_check_actions_owners():
    tr = """[00:01:54] Guillaume: We can do a remote training in November. Nadia, could you propose two dates to Julia?
[00:02:03] Nadia: Of course, I'll send two dates by Friday.
[00:03:00] Fiona: Chloe, I'll send you the job description by Wednesday.
[00:03:10] Lisa: Emma, can you send us the list of the forty pilot users?
[00:03:15] Emma: Yes, I'll send the list on Monday.
[00:03:30] Guillaume: I'll ask Sarah to prepare the deck for Monday.
[00:03:50] Marc: Julie will document the network code before she leaves.
[00:05:43] Chloe: And about the two roles Peter mentioned: we're hiring. I'll publish both job ads next week. Please refer people.
[00:06:00] Peter: Sure."""
    raw = "\n".join(json.dumps(x) for x in [
        {"owner": "Julia", "task": "send two training dates", "due": "Friday", "at": "00:02:03", "quote": "I'll send two dates by Friday"},
        {"owner": "Chloe", "task": "send the job description", "due": "Wednesday", "at": "00:03:00",
         "quote": "I'll send you the job description by Wednesday"},
        {"owner": "Lisa", "task": "send the pilot list", "due": "", "at": "00:03:10",
         "quote": "can you send us the list of the forty pilot users"},
        {"owner": "Sarah", "task": "prepare the deck", "due": "Monday", "at": "00:03:30", "quote": "I'll ask Sarah to prepare the deck"},
        {"owner": "Julie", "task": "document the network code", "due": "", "at": "00:03:50", "quote": "Julie will document the network code"},
        {"owner": "Chloe", "task": "publish job ads", "due": "next week", "at": "00:05:43", "quote": "I'll publish both job ads next week"},
        {"owner": "Marc", "task": "invented", "due": "", "at": "00:09:00", "quote": "I will rewrite everything from scratch"},
    ])
    got = [(a["owner"], a["task"]) for a in sm.check_actions(raw, tr, D)]
    assert got == [("Nadia", "send two training dates"), ("Fiona", "send the job description"), ("Emma", "send the pilot list"),
                   ("Sarah", "prepare the deck"), ("Julie", "document the network code"), ("Chloe", "publish job ads")], got


def test_translated_quote():
    tr = ("[00:01:10] Camille: Je vais regarder ça avec l'équipe.\n"
          "[00:01:20] Camille: Je t'envoie les 3 contrats pour le 15 novembre.")
    raw = ('{"owner":"Camille","task":"send the 3 contracts","due":"","at":"00:01:10","quote":"I will send the 3 contracts by the 15th"}\n'
           '{"owner":"Camille","task":"send the 3 contracts","due":"","at":"00:01:20","quote":"I will send the 3 contracts by the 15th"}\n'
           '{"owner":"Speaker 2","task":"x","due":"","at":"00:01:10","quote":"I will do it"}')
    assert [a["at"] for a in sm.check_actions(raw, tr, D)] == ["00:01:20"]


def test_not_tasks():
    raw = ('{"owner":"Camille","task":"je vais faire attention","due":"","at":"00:01:00","quote":"Je vais faire attention"}\n'
           '{"owner":"Lisa","task":"be in touch","due":"","at":"00:01:00","quote":"Je vais faire attention"}')
    assert sm.check_actions(raw, "[00:01:00] Camille: Oui. Je vais faire attention.", D) == []


def test_merge():
    cases = [
        ([A("Camille", "prendre le pilotage du projet analytique", "00:02:13", "", 15),
          A("Camille", "envoyer la proposition pour le projet analytique", "00:02:38", "", 18)], 2),
        ([A("Tom", "order the new demo server", "00:01:43", "this week", 20), A("Tom", "have the new server running", "00:01:50", "Thursday", 21)], 1),
        ([A("Guillaume", "talk to sales director", "00:01:35", "November 15th", 11),
          A("Guillaume", "talk to sales director about price proposal", "00:02:27", "Monday", 17)], 2),
        ([A("Nadia", "check why PDF fix wasn't released earlier", "00:02:37", "Thursday"),
          A("Nadia", "make a point about PDF fix delay on Thursday", "00:02:37", "Thursday")], 1),
        ([A("Ana", "write the release notes", "00:01:17", "", 7), A("Ana", "deploy the build to staging", "00:01:17", "Monday", 7)], 2),
        ([A("Ben", "send the plan", "00:03:13", "November 6th", 9), A("Ben", "send the plan and the agency quote", "00:03:28", "November 6", 10)], 1),
        ([A("Guillaume", "ask HR whether we can offer a relocation package", "00:10:28"), A("Guillaume", "check with HR by Wednesday", "00:10:28", "Wednesday")], 1),
        ([A("Tom", "review pull request 482", "00:00:44"), A("Tom", "do it", "00:00:50", "before noon")], 1),
        ([A("Sarah", "contact W4 Games for a quote", "00:05:00"), A("Sarah", "ask W4 Games about C# on consoles", "00:05:30")], 2),
        ([A("Ana", "deploy the build to staging", "00:01:17", "after Tom's review"), A("Ana", "deploy the staging build", "00:05:00", "once the review is done")], 1),
        ([A("Marc", "build both prototypes", "00:10:00", "14 Nov"), A("Marc", "build the two prototypes with Julie", "00:28:24", "14 novembre")], 1),
    ]
    for items, want in cases:
        got = sm.merge_actions(items)
        assert len(got) == want, [g["task"] for g in got]


def test_second_look_candidates():
    tr = """[00:00:02] Emily: Hello.
[00:00:05] Guillaume: The build will be ready, and Emily runs the next retro.
[00:01:17] Ana: Today I'm writing the release notes, and I'll deploy the build to staging on Monday morning.
[00:01:20] Peter: Chloe will say more about that."""
    found = [c["sentence"] for c in sm.unclaimed(tr, [], D)]
    assert any("Emily runs" in s for s in found) and any(s.startswith("I'll deploy") for s in found), found
    assert not any("say more" in s for s in found), found


# ---------------------------------------------------------------- decisions

def test_check_decisions():
    tr = """[00:01:00] Guillaume: Okay, let's decide it now: the German version is the priority for November, and the offline mode moves to January.
[00:03:00] Guillaume: No, it stays the same: two days a week in the office, the rest remote."""
    raw = "\n".join(json.dumps(x) for x in [
        {"decision": "German version is the priority for November", "at": "00:01:00", "quote": "the German version is the priority for November"},
        {"decision": "Offline mode moves to January", "at": "00:01:00", "quote": "the offline mode moves to January"},
        {"decision": "Invented", "at": "00:09:00", "quote": "we will open an office in Tokyo"},
        {"decision": "Remote policy unchanged", "at": "00:03:00", "quote": "Remote stays the same 2 days"},
    ])
    assert [d["decision"] for d in sm.check_decisions(raw, tr)] == [
        "German version is the priority for November", "Offline mode moves to January", "Remote policy unchanged"]


def test_final_decisions():
    sm.DECISIONS_MODE = "union"
    acts = [{"owner": "Lucas", "task": "send two references"}, {"owner": "Guillaume", "task": "come back with a decision"},
            {"owner": "Guillaume", "task": "demander aux RH de financer la formation"}, {"owner": "Emma", "task": "send list of 40 pilot users"},
            {"owner": "Guillaume", "task": "move Orbis to next quarter"}]
    checked = ["References are requested by Monday", "The decision will be communicated by November 6th",
               "Guillaume demandera aux RH de financer la formation avant la fin du mois.", "The final choice is made on 20 November",
               "Unreal stays as a fallback", "Not decided yet", "Move Orbis deal to Q1", "Emma will send the list of 40 pilot users on Monday"]
    own = ["The final choice is made on November 20th.", "Partners are welcome at the party."]
    got = sm.final_decisions(checked, own, acts)  # the same decision from both lists: kept once, in either wording
    assert len(got) == 4 and "final choice" in got[0] and got[1:] == [
        "Unreal stays as a fallback", "Move Orbis deal to Q1", "Partners are welcome at the party."], got
    got = sm.final_decisions([], ["No formal decisions were recorded; the meeting focused on reporting issues.", "Aucune décision prise.",
                                  "No new hires until January"], [])
    assert got == ["No new hires until January"], got


def test_merge_decisions():
    merged = lambda xs: [d["decision"] for d in sm.merge_decisions([{"decision": x, "line": i} for i, x in enumerate(xs)])]
    assert len(merged(["Phase 1 goes live on December 1st without single sign-on.", "Single sign-on added in Phase 2 during January."])) == 2
    assert len(merged(["The final choice is made on 20 November", "The final choice is made on November 20th."])) == 1
    assert len(merged(["A February start is accepted", "A February start is agreed upon"])) == 1
    sm.DECISIONS_MODE = "union"
    tom = [{"owner": "Tom", "task": "order the new demo server"}]
    assert sm.final_decisions(["Approval granted to order a new server for €300/month."], [], tom) == ["Approval granted to order a new server for €300/month."]
    assert sm.final_decisions(["References are requested", "The reference deadline is set", "Not decided yet"], [], []) == []


def test_with_decisions():
    sm.DECISIONS_MODE = "union"
    body = "## Summary\n- a\n\n## Decisions taken\n- Keep Unity\n\n## Open questions\nNone."
    out = sm._with_decisions(body, [{"decision": "Unreal stays as a fallback", "line": 3}], [])
    assert parse_notes(out)["decisions"] == ["Unreal stays as a fallback", "Keep Unity"]
    out = sm._with_decisions("## Summary\n- a\n\n## Open questions\nNone.", [{"decision": "X stays", "line": 1}], [])
    assert parse_notes(out)["decisions"] == ["X stays"]


# ---------------------------------------------------------------- speaker names

def test_names():
    u = [U("Speaker 2", "For the flaky tests, each pipeline should create its own test data.", 0),
         U("Guillaume", "Okay, Karim, take it in the next sprint.", 4), U("Speaker 4", "Another idea: group work on Friday afternoons.", 8)]
    assert "Speaker 4" not in names.guess_names(u, ["Karim Haddad", "Lucas Martin"], "Guillaume")
    u = [U("Guillaume", "Okay, let's move on to the next point.", 0), U("Speaker 1", "Right, and Karim, take the testing part this sprint.", 3),
         U("Speaker 2", "Sure, I will prepare the test plan by Monday.", 7)]
    assert names.guess_names(u, ["Karim Haddad", "Lucas Martin"], "Guillaume").get("Speaker 2") == "Karim"
    assert not names._hands_over("Ana, can you check the bananas tomorrow", "ana")
    assert names._hands_over("Thanks. Fiona, support.", "fiona") and names._hands_over("Zoe, marketing?", "zoe")


# ---------------------------------------------------------------- sentence boundaries

def test_snap():
    assert snap("are the bonuses planned for December? Yes. If we reach the fourth quarter target, they will be paid.",
                ["A"] * 12 + ["B"] * 7)[7] == "B"  # "If…" goes to the next speaker
    assert snap("Et la documentation, personne ne la met à jour. Oui, on n'a pas de solution.",
                ["K"] * 4 + ["E"] * 5 + ["G"] * 6).count("K") == 9  # a stray end of sentence rejoins its start
    assert snap("so we keep going. Yes that's right. Okay then.", ["A"] * 4 + ["B"] * 3 + ["C"] * 2).count("B") == 3
    assert snap("one two three. four five six seven eight. nine ten", ["A"] * 3 + ["B"] * 2 + ["C"] * 3 + ["D"] * 2)[:3] == ["A"] * 3


# ---------------------------------------------------------------- notes

def test_parse_notes():
    n = parse_notes("## Summary\n- Budget approved\nDecision pending on the venue\n- Launch in March\n## Decisions\n- Keep Unity")
    assert n["summary"] == ["Budget approved", "Decision pending on the venue", "Launch in March"] and n["decisions"] == ["Keep Unity"]
    assert parse_notes("## Summary\n- a\n## \n- b")["summary"] == ["a"]  # an empty heading: no crash
    n = parse_notes("**Résumé**\n- point A\n\n**Décisions :**\n- choix B\n\n**Questions ouvertes**\n- Q ?")
    assert (n["summary"], n["decisions"], n["questions"]) == (["point A"], ["choix B"], ["Q ?"])


# ---------------------------------------------------------------- import

def test_import():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "teams.vtt").write_text("WEBVTT\n\n1\n00:00:01.200 --> 00:00:04.800\n<v Sarah Martin>Hi everyone.</v>\n\n"
                                       "2\n00:00:08.500 --> 00:00:12.000\n<v Marc Dubois>I'll send the quote by Friday.</v>\n")
        (tmp / "lines.txt").write_text("Sarah Martin\n00:00:05\nHello everyone, let us start.\nMarc Dubois\n00:00:12\nI will send it.\n")
        (tmp / "labels.txt").write_text("Sarah: Are we ready?\nNote: the budget is approved.\nMarc: Yes.\n")
        (tmp / "granola.txt").write_text("Me: Okay so the plan is to finish the migration.\nThem: Sounds good, I'll check the backups.\n")
        (tmp / "be.txt").write_bytes(b"\xfe\xff" + "Sarah: Hello there everyone.\n".encode("utf-16-be"))
        doc = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
               + "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in ["Meeting transcript", "Ana Lima   0:02", "I deployed the build."])
               + "</w:body></w:document>")
        with zipfile.ZipFile(tmp / "teams.docx", "w") as z:
            z.writestr("word/document.xml", doc)
        (tmp / "youtube.sbv").write_text("0:00:01.000,0:00:04.000\nHello everyone, welcome.\n\n0:00:04.500,0:00:07.000\nToday the budget.\n")
        (tmp / "rev.txt").write_text("Speaker 1 (00:01):\nOkay, let's start.\n\nSpeaker 2 (00:15):\nSure, the timeline first.\n")
        (tmp / "fireflies.txt").write_text("Sarah Martin - 00:01\nGood morning, team.\nMarc Dubois - 00:08\nMorning.\n")
        (tmp / "chat.txt").write_text("[Sarah Martin] 10:00:01\nHi all\n[Marc Dubois] 10:00:05\nHello, can you hear me?\n")
        speakers = lambda f, me="": [u.speaker for u in read_transcript(tmp / f, me)]
        assert speakers("youtube.sbv") == ["Speaker 1"] and read_transcript(tmp / "youtube.sbv")[0].text.endswith("budget.")
        assert speakers("rev.txt") == ["Speaker 1", "Speaker 2"] and speakers("fireflies.txt") == ["Sarah Martin", "Marc Dubois"]
        chat = read_transcript(tmp / "chat.txt")
        assert [u.speaker for u in chat] == ["Sarah Martin", "Marc Dubois"] and chat[0].start == 0 and chat[1].start == 4
        assert speakers("teams.vtt") == ["Sarah Martin", "Marc Dubois"]
        assert speakers("lines.txt") == ["Sarah Martin", "Marc Dubois"]
        assert speakers("labels.txt") == ["Sarah", "Marc"]
        assert speakers("granola.txt", "Guillaume") == ["Guillaume", "Speaker 1"]
        assert speakers("be.txt") == ["Sarah"]
        assert speakers("teams.docx") == ["Ana Lima"]


def test_import_same_speaker_later():
    """Lines of the same person stay together, unless minutes passed (their time is what the notes
    give) or the line is getting long: a one-voice transcript came out as a single line."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "a.txt"
        f.write_text("[00:00:05] Ana: First point.\n[00:00:08] Ana: Right after it.\n[00:10:00] Ana: Ten minutes later.\n[00:20:00] Leo: Ok.\n")
        got = [(u.speaker, u.start, u.text) for u in read_transcript(f)]
        assert got == [("Ana", 5, "First point. Right after it."), ("Ana", 600, "Ten minutes later."), ("Leo", 1200, "Ok.")], got
        f.write_text("".join(f"[00:{i // 60:02d}:{i % 60:02d}] We keep talking about the same budget line here.\n" for i in range(0, 1200, 4)))
        got = read_transcript(f)
        assert len(got) > 10 and {u.speaker for u in got} == {"Speaker 1"} and max(len(u.text) for u in got) < 1200, len(got)
        assert all(a.end <= b.start + 1 for a, b in zip(got, got[1:]))
        f.write_text("Ana: One.\nAna: Two.\nLeo: Three.\n")  # no times: as before
        assert [u.text for u in read_transcript(f)] == ["One. Two.", "Three."]


def test_started_without_creation_time():
    """An audio file imported on Linux: no meeting.json, and a folder without a creation time."""
    from hesper import cli

    class Folder:  # a folder as Linux describes it
        def __truediv__(self, name):
            return Path("/nowhere") / name

        def stat(self):
            return type("Stat", (), {"st_mtime": 1_790_000_000.0})()

    assert cli.started_at(Folder()) == datetime.fromtimestamp(1_790_000_000)


def test_files_written_whole():
    from hesper.files import write_whole

    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "notes.json"
        write_whole(f, "été")
        write_whole(f, "déjà")
        assert f.read_text(encoding="utf-8") == "déjà" and [p.name for p in Path(tmp).iterdir()] == ["notes.json"]


def test_session_dirs():
    from hesper.cli import new_session_dir
    from hesper.config import Config

    with tempfile.TemporaryDirectory() as tmp:
        cfg = Config(notes_dir=tmp)
        when = datetime(2026, 10, 23, 9)
        a = new_session_dir(cfg, "Standup", when)
        (a / "transcript.json").write_text("{}")
        assert new_session_dir(cfg, "Standup", when).name == "2026-10-23_0900_Standup-2"


def test_not_now_not_done_not_availability():
    """Done right now in the meeting, already done, or where someone will be: not to-dos. For later, it is."""
    tr = "\n".join(["[00:00:10] Ana: I can take a screenshot. Let me do that.",
                    "[00:00:20] Ana: Let me try this, it should work.",
                    "[00:00:30] Ben: Oh yes, I did that this morning.",
                    "[00:00:40] Ana: I will be busy with the migration project next week.",
                    "[00:00:50] Ana: Let me send you the deck after the call.",
                    "[00:01:00] Ben: I can just mention it to Paul in my call this afternoon."])
    raw = "\n".join('{"owner": "%s", "task": "%s", "due": "", "at": "%s", "quote": "%s"}' % x for x in [
        ("Ana", "take a screenshot", "00:00:10", "I can take a screenshot"), ("Ana", "try something", "00:00:20", "Let me try this"),
        ("Ben", "do it", "00:00:30", "I did that this morning"), ("Ana", "be busy with the migration project", "00:00:40", "I will be busy with the migration project"),
        ("Ana", "send the deck", "00:00:50", "Let me send you the deck after the call")])
    assert [a["task"] for a in sm.check_actions(raw, tr, D)] == ["send the deck"]
    found = [c["sentence"] for c in sm.unclaimed(tr, [], D)]
    assert found == ["Let me send you the deck after the call.", "I can just mention it to Paul in my call this afternoon."], found
    for text in ["So let me reset your password. I've just done that.", "I've forwarded it to you over the weekend.", "Oh yes, I did that this morning."]:
        assert sm.DONE.search(text), text
    for text in ["Yes, and I can set up the server, I've done it before.", "I've asked IT and I'll chase them next week."]:
        assert not (sm.DONE.search(text) and not sm.STILL_TO_DO.search(text)), text
    assert sm.AVAILABILITY.match("be at the show all day") and not sm.AVAILABILITY.match("book the stand for the show")
    u = [U("Guillaume", "Hello, Erik.", 0), U("Guillaume", "How are you?", 2), U("Speaker 1", "Good, thanks. Did you get Leo sorted?", 4),
         U("Guillaume", "Hi everyone, let's start.", 9), U("Speaker 2", "Sure, I can go first today.", 12)]
    assert names.guess_names(u, [], "Guillaume") == {"Speaker 1": "Erik"}  # no calendar: the person greeted by name
    # A greeting ends its sentence: the next sentence's first word is no name.
    for said in ["Hello everyone. Hi. How are we doing?", "Hello. Hello. I'm here.", "Hello. Good afternoon.",
                 "Hi, good afternoon, shall we start?", "Hello, Hello, can you hear me?"]:
        u = [U("Speaker 1", said, 0), U("Speaker 2", "Yes, I can hear you fine now.", 3)]
        assert names.guess_names(u, [], "Guillaume") == {}, said
    u = [U("Speaker 1", "Hi Nadia, are you there?", 0), U("Speaker 2", "Yes, I can hear you fine now.", 3)]
    assert names.guess_names(u, [], "Guillaume") == {"Speaker 2": "Nadia"}


def test_running_the_meeting_and_empty_tasks():
    """Real work meetings (2026-11): the recording, the screen, a break, the talk itself, done while the others
    wait, "keep you posted", tasks that say nothing, and the same task noted for two people."""
    for task in ["stop the recording", "record the conversation", "make the screen bigger", "make first milestone bigger",
                 "take a quick break", "continue the presentation", "hand over to Mia", "attend the deep dive with the vendor team"]:
        assert sm.MEETING_ITSELF.search(task), task
    for task in ["send the recording to Ana", "attend to the customer's complaint", "take the bigger room for the workshop"]:
        assert not sm.MEETING_ITSELF.search(task), task
    for text in ["Let's quickly go ahead and order that new laptop.", "This one I'm sending it to you on chat.",
                 "Cool. I will send that in a second."]:
        assert sm.IMMEDIATE.search(text), text
    assert sm.LATER.search("I'll go ahead and order it next week.")  # for later: kept
    for task in ["see what I can do", "see what can do", "remember how he has done it", "jump on it", "leave this message"]:
        assert sm.EMPTY_TASK.search(task), task
    assert not sm.EMPTY_TASK.search("see what the client can do about the parking")
    assert sm.BEHAVIOUR.match("keep you posted") and sm.BEHAVIOUR.match("keep an eye on it")
    assert sm.DURING.match("click apply to see everything from September")
    # "…Lucas and Mia, we will organize another call": both are spoken to, the speaker does it
    tr = "[00:54:17] Nora: And once we get the information, Lucas and Mia, we will organize another call to update both of you."
    raw = '{"owner": "Lucas", "task": "organize another call", "due": "", "at": "00:54:17", "quote": "we will organize another call to update"}'
    assert [a["owner"] for a in sm.check_actions(raw, tr, D)] == ["Nora"]
    # the same task for two people a moment apart: one, the first — unless the second answers the first
    acts = sm.merge_actions([A("Tom", "speak to Sam", "00:10:53", line=40), A("Nora", "speak to Sam", "00:11:06", line=42)])
    assert [a["owner"] for a in acts] == ["Tom"], acts
    acts = sm.merge_actions([A("Peter", "send details for the trade show", "00:07:40", line=25),
                             A("Zoe", "send details for the trade show", "00:07:45", line=26)])
    assert [a["owner"] for a in acts] == ["Zoe"], acts
    assert sm.judge_context([f"line {i}" for i in range(10)], 5, "").count("\n") == 5  # 3 before, the line, 2 after


def test_leaving_showing_asking_done_since():
    """Leaving the call, showing something, a plain question, a promise already kept, "I just sent":
    not to-dos. Asking someone, offering, and later tasks still are."""
    tr = "\n".join(["[00:00:10] Leo: I'll just leave you guys to it.",
                    "[00:00:20] Leo: And I'll give an example, which was the wheels.",
                    "[00:00:30] Erik: Is that Omar and Sami?",
                    "[00:00:40] Erik: So I will write that up first thing in the morning. And I did that.",
                    "[00:00:50] Lena: I just sent a whole list of cable suppliers.",
                    "[00:01:00] Lena: Theo, can you order ten cables?",
                    "[00:01:10] Theo: Shall I send the stock sheet to Ines?",
                    "[00:01:20] Theo: I'll drop you an email after the call."])
    raw = "\n".join('{"owner": "%s", "task": "%s", "due": "", "at": "%s", "quote": "%s"}' % x for x in [
        ("Leo", "leave the team", "00:00:10", "I'll just leave you guys to it"), ("Leo", "give an example", "00:00:20", "I'll give an example"),
        ("Erik", "identify the people", "00:00:30", "Is that Omar and Sami"), ("Erik", "write up the discussion", "00:00:40", "I will write that up first thing"),
        ("Lena", "send the list of suppliers", "00:00:50", "I just sent a whole list of cable suppliers"),
        ("Theo", "order ten cables", "00:01:00", "can you order ten cables"), ("Theo", "send the stock sheet", "00:01:10", "Shall I send the stock sheet"),
        ("Theo", "email Lena", "00:01:20", "I'll drop you an email after the call")])
    assert [a["task"] for a in sm.check_actions(raw, tr, D)] == ["order ten cables", "send the stock sheet", "email Lena"]
    found = [c["sentence"] for c in sm.unclaimed(tr, [], D)]
    assert found == ["I'll drop you an email after the call."], found
    assert sm.HERE_AND_NOW.search("I'll leave that to you guys if that's all right.") and not sm.HERE_AND_NOW.search("Leave it with me.")
    assert not sm.DONE.search("I just wanted to send you the deck.") and not sm.DONE_SINCE.search("We did the slides last week.")


def test_meeting_itself_and_bare_verbs():
    """Ending the meeting, watching the clock, lunch, being told something, or a verb alone: not
    to-dos (seen on the AMI meetings). Real tasks with the same words still are."""
    tr = "\n".join(["[00:00:10] Kate: Okay, I'll end the meeting there.",
                    "[00:00:20] Kate: I'll keep an eye on the clock for us.",
                    "[00:00:30] Ed: I'll show you.",
                    "[00:00:40] Ed: I'll take the lunch now.",
                    "[00:00:50] Ed: I'll book a table for the team lunch on Friday.",
                    "[00:01:00] Kate: I'll send the minutes after the meeting."])
    raw = "\n".join('{"owner": "%s", "task": "%s", "due": "", "at": "%s", "quote": "%s"}' % x for x in [
        ("Kate", "end the meeting", "00:00:10", "I'll end the meeting there"),
        ("Kate", "keep an eye on the clock", "00:00:20", "keep an eye on the clock"),
        ("Ed", "show", "00:00:30", "I'll show you"), ("Ed", "take the lunch", "00:00:40", "I'll take the lunch now"),
        ("Ed", "receive further instructions", "00:00:40", "I'll take the lunch now"),
        ("Ed", "book a table for the team lunch", "00:00:50", "book a table for the team lunch"),
        ("Kate", "send the minutes", "00:01:00", "I'll send the minutes after the meeting")])
    got = [a["task"] for a in sm.check_actions(raw, tr, D)]
    assert got == ["book a table for the team lunch", "send the minutes"], got


def test_during_the_meeting_and_vague():
    """Presenting, rating, taking minutes in the meeting: not to-dos, unless for later. A task that
    doesn't say what ("do something", "send it") goes once merging is done."""
    tr = "\n".join(["[00:00:10] Ana: I'll present the prototype now.",
                    "[00:00:20] Ana: I'll give it a three.",
                    "[00:00:30] Ana: I'll present the prototype to the board next week.",
                    "[00:00:40] Tom: I'll do something about it.",
                    "[00:05:00] Tom: I'll send it.",
                    "[00:06:00] Ana: And I'll present the demo, I guess."])
    raw = "\n".join('{"owner": "%s", "task": "%s", "due": "", "at": "%s", "quote": "%s"}' % x for x in [
        ("Ana", "present the prototype", "00:00:10", "I'll present the prototype now"),
        ("Ana", "give it a three", "00:00:20", "I'll give it a three"),
        ("Ana", "present the prototype to the board", "00:00:30", "present the prototype to the board next week"),
        ("Tom", "do something", "00:00:40", "I'll do something about it"), ("Tom", "send it", "00:05:00", "Tom: I'll send it")])
    raw += "\n" + json.dumps({"owner": "Ana", "task": "present the demo", "due": "Friday", "at": "00:06:00",
                              "quote": "I'll present the demo, I guess"})
    got = [a["task"] for a in sm.check_actions(raw, tr, D)]
    assert got == ["present the prototype to the board", "do something", "send it", "present the demo"], got
    merged = [a["task"] for a in sm.merge_actions([A("Ana", "present the prototype to the board", "00:00:30"),
                                                    A("Tom", "do something", "00:00:40"), A("Tom", "send it", "00:05:00")])]
    assert merged == ["present the prototype to the board"], merged


def test_deadline_said_but_not_given():
    """The model gave no deadline but the sentence says one: it's taken from there ("by Friday" →
    "Friday"). Not when it says two dates, or a word that's a date only sometimes ("Marco")."""
    tr = "\n".join(["[00:00:10] Ana: I'll send the report by Friday.",
                    "[00:00:20] Tom: Le mando el informe el lunes.",
                    "[00:00:30] Ana: We met on Monday, and I'll call them on Thursday.",
                    "[00:00:40] Tom: I sat with Marco and I'll update the plan.",
                    "[00:00:50] Ana: I'll check the invoices next week."])
    raw = "\n".join('{"owner": "%s", "task": "%s", "due": "%s", "at": "%s", "quote": "%s"}' % x for x in [
        ("Ana", "send the report", "", "00:00:10", "I'll send the report by Friday"),
        ("Tom", "mandar el informe", "", "00:00:20", "Le mando el informe el lunes"),
        ("Ana", "call them", "", "00:00:30", "and I'll call them on Thursday"),
        ("Tom", "update the plan", "", "00:00:40", "I sat with Marco and I'll update the plan"),
        ("Ana", "check the invoices", "next week", "00:00:50", "I'll check the invoices next week")])
    got = [(a["task"], a["due"]) for a in sm.check_actions(raw, tr, D)]
    assert got == [("send the report", "Friday"), ("mandar el informe", "lunes"), ("call them", ""),
                   ("update the plan", ""), ("check the invoices", "next week")], got


def test_faint_mic():
    """The room heard by the mic (much quieter than your voice) goes; your quieter words stay."""
    import numpy as np
    from hesper.transcript import drop_faint
    sr, audio = 16000, np.zeros(16000 * 40, dtype=np.float32)
    words = []
    for k in range(8):  # your voice every 4 s, one in four 6 dB quieter; the room in between, 26 dB down
        t = k * 4.0
        audio[int(t * sr): int((t + 1) * sr)] = 0.2 * (0.5 if k % 4 == 3 else 1) * np.sin(np.arange(sr) * 0.05)
        audio[int((t + 2) * sr): int((t + 2.6) * sr)] = 0.01 * np.sin(np.arange(int(0.6 * sr)) * 0.05)
        words += [Word(t, t + 1, " mine"), Word(t + 2, t + 2.6, " room")]
    assert [w.text for w in drop_faint(words, audio)] == [" mine"] * 8


def test_caption_names():
    """Full names Whisper invents at the start of a sentence go; greetings and real names stay."""
    from hesper.transcript import drop_caption_names
    u = [U("Theo", "Theo Leibrand, So all of the parts are here.", 0), U("Sami", "Sami Farrant- Absolutely. We will.", 3),
         U("Lisa", "Thanks Lisa, Emma from IT joins us too.", 6), U("Aisha", "Hi Lucas, I'm Aisha.", 9),
         U("Ben", "Hive AI, I think the AI part is the key.", 12), U("Omar", "Jurgen Lerner,", 15)]
    assert [x.text for x in drop_caption_names(u)] == [
        "So all of the parts are here.", "Absolutely. We will.", "Thanks Lisa, Emma from IT joins us too.",
        "Hi Lucas, I'm Aisha.", "Hive AI, I think the AI part is the key."]


def test_speaker_echo():
    """Your mic hearing the meeting from the speakers (a copy of its loudness, far quieter) goes, whatever words
    Whisper made of it; your own voice stays, also when you speak softly while someone else talks."""
    import numpy as np
    from hesper.transcript import drop_speaker_echo
    sr, rng = 16000, np.random.default_rng(1)
    meeting, mic = np.zeros(sr * 32, dtype=np.float32), np.zeros(sr * 32, dtype=np.float32)

    def voice(start, end, amp, seed):
        t = np.arange(int((end - start) * sr)) / sr
        r = np.random.default_rng(seed)
        return (amp * r.normal(size=len(t)) * (0.55 + 0.45 * np.sin(2 * np.pi * (2.3 + 0.7 * seed) * t))).astype(np.float32)

    for s, e, seed in [(2, 6, 1), (14, 18, 2)]:  # the others talk
        meeting[s * sr: e * sr] = voice(s, e, 0.3, seed)
    mic[2 * sr + 800: 6 * sr + 800] = 0.02 * meeting[2 * sr: 6 * sr]  # their echo, 50 ms late, ~34 dB down
    for s, e, seed in [(8, 12, 3), (20, 23, 4), (25, 28, 5), (29, 31, 6)]:  # you, alone
        mic[s * sr: e * sr] = voice(s, e, 0.25, seed)
    mic[14 * sr: 18 * sr] += voice(14, 18, 0.12, 7)  # you, softly, while someone talks
    W = lambda s, e, text: [Word(s + k * (e - s) / len(text.split()), s + (k + 1) * (e - s) / len(text.split()), " " + x)
                            for k, x in enumerate(text.split())]
    words = (W(2.2, 5.8, "seven and suggest a hat") + W(8.2, 11.8, "I will send the deck") + W(14.2, 17.8, "yeah I'll book the room")
             + W(20.2, 22.8, "okay sounds good") + W(25.2, 27.8, "see you Monday") + W(29.2, 30.8, "bye everyone"))
    heard = W(2, 6, "the server suggests the site survey") + W(14, 18, "no book some time next week")
    kept = " ".join(w.text.strip() for w in drop_speaker_echo(words, mic, meeting, heard))
    assert kept == "I will send the deck yeah I'll book the room okay sounds good see you Monday bye everyone", kept
    assert drop_speaker_echo(words, mic, None, heard) == words  # no meeting track: nothing to compare with


def test_mic_language():
    """The mic leans to the meeting's language: a short stretch that sounds a bit French stays English
    (Whisper would translate it); a clear, long one switches."""
    import numpy as np
    from hesper import transcribe as T
    sr = 16000
    audio = np.zeros(sr * 40, dtype=np.float32)
    for s, e in [(1, 9), (11, 19), (21, 29), (31, 39)]:
        audio[s * sr: e * sr] = 0.2 * np.sin(np.arange((e - s) * sr) * 0.05)
    said = {1: {"en": 0.9, "fr": 0.1}, 11: {"en": 0.2, "fr": 0.8}, 21: {"en": 0.9, "fr": 0.1}, 31: {"en": 0.03, "fr": 0.97}}
    real = T._language_probs
    try:
        windows = iter([said[1], said[11], said[21], said[31]] * 4)
        T._language_probs = lambda model: (lambda clip: next(windows))
        free = [lang for lang, _, _ in T.language_runs(audio, "m", ["en", "fr"])]
        windows = iter([said[1], said[11], said[21], said[31]] * 4)
        leaning = [lang for lang, _, _ in T.language_runs(audio, "m", ["en", "fr"], prefer="en")]
    finally:
        T._language_probs = real
    assert free == ["en", "fr", "en", "fr"], free
    assert leaning == ["en", "fr"], leaning  # 0.8 for 8 s isn't enough to leave English; 0.97 is


def test_wrong_language_chosen():
    """A call in French with only English ticked: Whisper on Windows kept nothing of the others.
    Transcribed again in the language heard; not when words came out, nor over noise."""
    import numpy as np
    from hesper import transcribe as T
    sr = 16000
    audio = (0.2 * np.sin(np.arange(30 * sr) * 0.05)).astype(np.float32)
    said = [T.Word(i / 2, i / 2 + 0.3, " mot", "fr") for i in range(60)]
    asked = []

    def whisper(audio, model, language, vocabulary):
        asked.append(language)
        return (said, "fr") if language == "fr" else ([], language or "")

    real = T._language_probs, T._transcribe
    try:
        T._transcribe = whisper
        T._language_probs = lambda model, small=True: (lambda clip: {"fr": 0.9, "en": 0.1})
        assert T._transcribe_all(audio, "m", "en", "") == (said, "fr") and asked == ["en", "fr"]
        asked.clear()
        T._language_probs = lambda model, small=True: (lambda clip: {"fr": 0.3, "en": 0.2})  # noise
        assert T._transcribe_all(audio, "m", "en", "") == ([], "en") and asked == ["en"]
        asked.clear()
        assert T._transcribe_all(audio, "m", "fr", "") == (said, "fr") and asked == ["fr"]
        assert T._transcribe_all(audio[: 5 * sr], "m", "en", "") == ([], "en")  # too short to tell
    finally:
        T._language_probs, T._transcribe = real


def test_dropped_speech_transcribed_again():
    """Whisper dropped a whole turn (eval/asr_bench, "Longest gap"): the stretch with speech but no words
    goes through it once more, on its own; a short hole doesn't, nor a transcript without holes. A word or
    two written over noise (music, typing) isn't kept: real speech gives 2 to 3 words a second. A track
    with hardly a word is a wrong language, not a dropped turn: left alone. Language left to Whisper: the
    hole goes in the language heard in it (a French turn in an English call); a language given: in it.
    A stray word left in a dropped turn, or a word timed over it, doesn't hide it (PC test of 0.8.0)."""
    import numpy as np
    from hesper import transcribe as T
    sr = 16000
    t = np.arange(24 * sr) / sr
    on = (t < 5) | ((t >= 6) & (t < 12)) | ((t >= 13) & (t < 16)) | ((t >= 17) & (t < 18)) | (t >= 19)
    audio = (0.2 * np.sin(t * 2000) * on).astype(np.float32)
    said = [T.Word(s, s + 0.4, " mot", "fr") for part in ((0.1, 4.7), (13.0, 15.7), (19.0, 23.7))
            for s in np.arange(*part, 0.5)]  # nothing said 6–12 (dropped), nor 17–18 (1 s: a cough)
    gaps = T.speech_gaps(audio, said)
    assert len(gaps) == 1 and abs(gaps[0][0] - 5.7) < 0.1 and abs(gaps[0][1] - 12.3) < 0.1, gaps
    assert abs(gaps[0][2] - 6) < 0.1, gaps  # seconds of speech in it
    assert T.speech_gaps(audio, said + [T.Word(s, s + 0.4, " mot", "fr") for s in np.arange(6.1, 11.6, 0.5)]) == []
    # the dropped turn kept a stray word ("Moi,"): still one hole, 2.8 + 2.8 s of speech around the word
    stray = T.Word(8.8, 9.2, " Moi,", "fr")
    gaps = T.speech_gaps(audio, sorted(said + [stray], key=lambda w: w.start))
    assert len(gaps) == 1 and abs(gaps[0][0] - 5.7) < 0.1 and abs(gaps[0][1] - 12.3) < 0.1, gaps
    assert abs(gaps[0][2] - 5.6) < 0.1, gaps
    three = [T.Word(s, s + 0.4, " mot", "fr") for s in (8.0, 8.5, 9.0)]  # three words: a real bit of the turn
    assert T.speech_gaps(audio, sorted(said + three, key=lambda w: w.start)) == []
    # a word timed over the turn (Whisper stretched it over speech it didn't write): it covers 1.5 s
    long = T.Word(6.0, 12.0, " idea.", "en")
    gaps = T.speech_gaps(audio, sorted(said + [long], key=lambda w: w.start))
    assert len(gaps) == 1 and abs(gaps[0][0] - 7.5) < 0.1 and abs(gaps[0][1] - 12.3) < 0.1, gaps
    assert abs(gaps[0][2] - 4.5) < 0.1, gaps
    calls, second = [], []

    def whisper(clip, model, language, vocabulary):
        calls.append((round(len(clip) / sr, 1), language))
        return (list(said), "fr") if len(calls) % 2 else (list(second), language)

    heard = {"fr": 0.9, "en": 0.1}  # the language the detection model hears in a hole
    real, real_probs = T._whisper, T._language_probs
    try:
        T._whisper = whisper
        T._language_probs = lambda model, small=True: (lambda clip: heard)
        second[:] = [T.Word(s, s + 0.4, " retrouvé", "fr") for s in np.arange(0.5, 6.4, 0.5)]  # 12 words in 6 s
        words, lang = T._transcribe(audio, "m", None, "")
        assert lang == "fr" and calls == [(24.0, None), (7.2, "fr")], calls  # the detected language, again
        found = [round(w.start, 1) for w in words if w.text == " retrouvé"]
        assert len(found) == 12 and found[0] == 6.2 and found[-1] <= 12.3, found
        assert [w.start for w in words] == sorted(w.start for w in words)
        said.append(stray)  # a stray word in the dropped turn: written again by the second pass, so it goes
        said.sort(key=lambda w: w.start)
        words, _ = T._transcribe(audio, "m", None, "")
        assert stray not in words and sum(w.text == " retrouvé" for w in words) == 12, words
        said.remove(stray)
        calls.clear()
        heard.update(fr=0.2, en=0.8)  # a turn in another language: transcribed in it
        T._transcribe(audio, "m", None, "")
        assert calls == [(24.0, None), (7.2, "en")], calls
        calls.clear()
        T._transcribe(audio, "m", "fr", "")  # a language given in Settings: the hole in it, whatever is heard
        assert calls == [(24.0, "fr"), (7.2, "fr")], calls
        heard.update(fr=0.45, en=0.4)  # not clear: the track's language
        calls.clear()
        T._transcribe(audio, "m", None, "")
        assert calls == [(24.0, None), (7.2, "fr")], calls
        second[:] = [T.Word(2.0, 2.3, " I", "fr"), T.Word(4.0, 4.6, " don't know.", "fr")]  # over noise
        assert T._transcribe(audio, "m", None, "") == (said, "fr")
        calls.clear()
        said[:] = said[:3]  # hardly a word on the whole track: a wrong language, left to _other_language
        assert T._transcribe(audio, "m", "en", "") == (said, "fr") and len(calls) == 1
    finally:
        T._whisper, T._language_probs = real, real_probs


def test_split_caption_names():
    """A caption name cut in two by the speaker turns goes too; a stutter ("So- so") and a real name stay."""
    from hesper.transcript import drop_caption_names
    u = [U("Theo", "I'll call you back later. Theo", 0), U("Nora", "Brannigan- Yeah,", 1.2),
         U("Theo", "Well, it's so good. Theo Brannigan", 3), U("Nora", "-", 4.1), U("Ana", "We met with Theo", 6), U("Ben", "So- so we agreed.", 7.1)]
    assert [x.text for x in drop_caption_names(u)] == ["I'll call you back later.", "Yeah,", "Well, it's so good.",
                                                       "We met with Theo", "So- so we agreed."]


def test_todo_tuning():
    """What you did with earlier to-dos moves the check's thresholds: the possible ones you add, drop; the listed
    ones you tick, delete, reword. Nothing moves until there are enough choices; never more than 0.5."""
    import tempfile
    from hesper import tuning
    from hesper.summarize import sort_actions

    def meeting(root, name, before, now, done=()):
        d = Path(root) / name
        d.mkdir()
        (d / "notes.original.json").write_text(json.dumps(before))
        (d / "notes.json").write_text(json.dumps(now))
        (d / "todo.json").write_text(json.dumps(list(done)))
        return d

    T = lambda owner, task, odds=None: dict(owner=owner, task=task, **({} if odds is None else {"odds": odds}))
    with tempfile.TemporaryDirectory() as root:
        before = {"actions": [T("Ana", "send the deck", 1.2), T("Ben", "call the vendor", 0.8), T("Ana", "book the room", 2.0),
                              T("Me", "typed by hand")],
                  "possible": [T("Ana", "share her screen", -1.8), T("Ben", "look into the flaky test", -1.7), T("Ben", "fix CI", -1.6)]}
        now = {"actions": [T("Ana", "send the slide deck"), T("Ana", "book the room"), T("Me", "typed by hand"), T("Ben", "look into the flaky test")],
               "possible": [T("Ben", "fix CI", -1.6)]}
        mine = meeting(root, "2026-12-01_100000", before, now, done=[1])
        got = sorted(tuning.choices(Path(root)))
        # added (+), dropped (×), ticked; "send the deck" reworded (not deleted); "call the vendor" deleted; "fix CI" undecided
        assert got == [(-1.8, 0, "possible"), (-1.7, 1, "possible"), (0.8, 0, "sure"), (2.0, 1, "sure")], got
        assert tuning.choices(Path(root), skip=mine) == []  # the meeting being written isn't counted
        assert tuning.shifts(Path(root)) == (0.0, 0.0)  # too few choices yet
        for k in range(8):  # eight meetings where you added most possible ones
            meeting(root, f"2026-11-{10 + k}_100000", {"actions": [], "possible": [T("A", f"task {k}", -1.7), T("A", f"other {k}", -1.9)]},
                    {"actions": [T("A", f"task {k}")], "possible": []} if k % 4 else {"actions": [T("A", f"task {k}"), T("A", f"other {k}")], "possible": []})
        assert tuning.shifts(Path(root)) == (-0.25, 0.0), tuning.shifts(Path(root))
    assert tuning.shifts(Path("/nonexistent")) == (0.0, 0.0)

    class Fake:  # the check's odds, as sort_actions asks
        def __init__(self, odds, shift=(0.0, 0.0)):
            self.odds, self.cfg = list(odds), type("Cfg", (), {"llm_backend": "mlx", "todo_shift": shift})()

        def yes_odds(self, head, question):
            return self.odds.pop(0)

    todos = [{"owner": "Ana", "task": t, "line": None, "quote": t} for t in ("a1", "a2", "a3")]
    assert sort_actions(Fake([-1.4, -1.6, -2.1]), "", todos) == (todos[:1], todos[1:2])
    assert sort_actions(Fake([-1.4, -1.6, -2.1], (-0.25, 0.0)), "", todos) == (todos[:2], [])  # more listed as sure
    assert sort_actions(Fake([-1.4, -1.6, -1.9], (0.0, 0.25)), "", todos) == (todos[:1], todos[1:2])  # fewer shown
    assert sort_actions(Fake([-1.4, -1.6, -2.1], (0.5, 0.0)), "", todos, "strict") == ([], [])  # strict: no possible ones


def test_crumb_speakers():
    """A few seconds of "another speaker" join the main voice they are clearly closest to; a
    crumb alike to none, or to two voices as much, stays apart."""
    import numpy as np
    from hesper.diarize import Turn, consolidate
    rng = np.random.default_rng(0)
    a, b, other = (v / np.linalg.norm(v) for v in rng.normal(size=(3, 192)))
    mix = lambda *vs: sum(vs) / np.linalg.norm(sum(vs))
    prints = {0: a, 1: b, 2: mix(a, 0.8 * rng.normal(size=192) / 14), 3: other, 4: mix(a, b, other)}
    turns = [Turn(0, 120, 0), Turn(120, 240, 1), Turn(240, 243, 2), Turn(243, 246, 3), Turn(246, 249, 4)]
    out = consolidate(turns, prints)
    who = {t.start: t.speaker for t in out}
    assert who[240] == who[0] and len({who[0], who[120], who[243], who[246]}) == 4, who



def test_overlap_crumbs():
    """Two people talking at once come out as a third "speaker" of a few seconds: it goes. Someone
    who says a few words alone (hello), or a person who often talks over others, stays."""
    from hesper.diarize import Turn, drop_overlap_crumbs, overlaps
    turns = [Turn(0, 60, 0), Turn(55, 120, 1),           # 0 and 1 overlap 5 s
             Turn(56, 59, 2), Turn(100, 102, 2),         # 2: 5 s, all over 0 or 1
             Turn(130, 134, 3),                          # 3: 4 s alone ("hello")
             Turn(140, 200, 4), Turn(150, 160, 0)]       # 4 talks a lot, 0 over it
    assert overlaps(turns)[0] == (55, 60)
    left = {t.speaker for t in drop_overlap_crumbs(turns)}
    assert left == {0, 1, 3, 4}, left
    assert drop_overlap_crumbs([Turn(0, 5, 0), Turn(0, 5, 1)]) == [Turn(0, 5, 0), Turn(0, 5, 1)]  # not everyone


def test_condense_word_in_one_stretch():
    """Times put back after the silence is cut out: a word stays in its stretch however long Whisper
    made it (one came out 274 s long), while a speaker turn may run over several."""
    import numpy as np
    from hesper.audio import condense
    audio = np.zeros(16000 * 320, dtype=np.float32)
    _, original = condense(audio, [(0, 10), (300, 310)])  # in the short audio: 0-10, then 10.6-20.6
    assert original(8.0, 12.0, word=True) == (8.0, 10.0)
    assert original(8.0, 12.0) == (8.0, 301.4)             # a turn: each end in its own stretch
    assert original(2.0, 3.0, word=True) == (2.0, 3.0)
    assert original(11.0, 11.5, word=True) == (300.4, 300.9)


def test_word_pieces():
    """The transcript is cut where speech breaks: a pause, an end of sentence, or 12 s of talk."""
    from hesper.diarize import word_pieces
    words = [Word(0, 0.4, " So"), Word(0.5, 0.9, " we"), Word(1.0, 1.4, " agreed."),   # end of sentence
             Word(1.5, 1.9, " Yes"), Word(2.6, 3.0, " and"),                             # 0.7 s pause
             Word(3.1, 3.5, " then"), Word(3.6, 4.0, " what？")]                        # a Chinese-style stop
    assert word_pieces(words) == [(0, 3), (3, 4), (4, 7)]
    talk = [Word(0.5 * i, 0.5 * i + 0.4, " la") for i in range(40)]                     # 20 s without a break
    assert [j - i for i, j in word_pieces(talk)] == [24, 16]
    assert word_pieces([]) == []


def test_average_linkage():
    """Grouping voiceprints without scipy: the same groups as its average linkage."""
    import numpy as np
    from hesper.diarize import average_linkage
    rng = np.random.default_rng(1)
    centres = np.eye(8)[:3]
    x = np.concatenate([c + 0.15 * rng.standard_normal((20, 8)) for c in centres])
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    got = average_linkage(x, cut=0.55)
    assert len(set(got)) == 3 and all(len(set(got[i:i + 20])) == 1 for i in (0, 20, 40)), got
    assert len(set(average_linkage(x, clusters=2))) == 2
    assert average_linkage(x[:1]) == [0]
    try:
        from scipy.cluster.hierarchy import fcluster, linkage
    except ImportError:  # the PCs don't ship scipy
        return
    y = rng.standard_normal((200, 16))
    y /= np.linalg.norm(y, axis=1, keepdims=True)
    for cut in (0.6, 0.9, 1.0):
        ours, theirs = average_linkage(y, cut), fcluster(linkage(y, "average", metric="cosine"), cut, "distance")
        assert len({(a, b) for a, b in zip(ours, theirs)}) == len(set(ours)) == len(set(theirs)), cut


def test_speakers_from_words():
    """Voices found from the transcript's pieces: each piece gets a voiceprint (a fake one here, from
    the audio's level), pieces group by voice, a short "yeah." joins the closest voice, a piece too
    short for a print goes to the speaker before; a short voice is merged only if it sounds like
    someone else, never for speaking little."""
    import numpy as np
    from hesper import voices
    from hesper.diarize import Turn, merge_small, speakers_from_words
    level = {1.0: [1, 0, 0, 0], -1.0: [0, 1, 0, 0], 0.5: [0, 0, 1, 0], 0.9: [0.9, 0, 0, 0.44]}  # 0.9: like 1.0, other tone

    def fake_embed(a):
        v = np.array(level[round(float(np.median(a)), 1)], dtype=np.float32)
        return v / np.linalg.norm(v)

    audio = np.ones(16000 * 90, dtype=np.float32)
    audio[16000 * 30: 16000 * 60] = -1.0           # someone else from 30 to 60 s
    audio[16000 * 80: 16000 * 90] = 0.5            # a third voice at the end
    words = []
    for start, end in ((0, 29), (31, 59), (61, 79), (81, 89)):
        t = float(start)
        while t + 2 <= end:                        # sentences of 2 s
            words += [Word(t, t + 0.9, " one"), Word(t + 1, t + 1.9, " two.")]
            t += 2
    words.insert(0, Word(30.2, 30.6, " hm."))     # 0.4 s: no print, the speaker before
    words.sort(key=lambda w: w.start)
    real = voices.embed
    voices.embed = fake_embed
    try:
        turns, prints = speakers_from_words(audio, words)
        who = lambda t: next(x.speaker for x in turns if x.start <= t <= x.end)
        assert (who(10), who(30.4), who(45), who(70), who(85)) == (0, 0, 1, 0, 2), turns
        assert sorted(prints) == [0, 1, 2]
        two, _ = speakers_from_words(audio, words, n=2)
        assert len({t.speaker for t in two}) == 2
        # someone who only asks a question (two sentences, under 4 s, unlike everyone) keeps their own label
        asks = audio.copy()
        asks[16000 * 80: 16000 * 90] = 1.0
        asks[16000 * 85: 16000 * 89] = 0.5
        q, _ = speakers_from_words(asks, words)
        who = lambda t: next(x.speaker for x in q if x.start <= t <= x.end)
        assert len({t.speaker for t in q}) == 3 and who(86) == who(88) not in (who(10), who(45)), q
        assert len({t.speaker for t in speakers_from_words(asks, words, distinct=None)[0]}) == 2  # the 5 s floor alone
        # a small voice like a bigger one is that person in another tone: merged; one unlike everyone stays
        tone = np.ones(16000 * 84, dtype=np.float32)
        tone[16000 * 40: 16000 * 80] = -1.0
        tone[16000 * 80: 16000 * 82] = 0.9
        tone[16000 * 82: 16000 * 84] = 0.5
        merged = merge_small(tone, [Turn(0, 40, 0), Turn(40, 80, 1), Turn(80, 82, 2), Turn(82, 84, 3)])
        assert [t.speaker for t in merged] == [0, 1, 0, 3], merged
        shuffled = words[40:] + words[:40]                           # words out of time order: the same turns
        assert speakers_from_words(audio, shuffled)[0] == turns
    finally:
        voices.embed = real
    assert speakers_from_words(audio, []) == ([], {})


def test_judge_actions():
    """The judge drops the to-dos it's fairly sure aren't ones, keeps the rest; off, or a backend that
    can't tell (None), keeps them all."""
    from hesper.summarize import JUDGE_PROMPT, judge_actions

    class Fake:
        def __init__(self, odds):
            self.odds, self.asked = odds, []

        def yes_odds(self, head, question):
            assert head == JUDGE_PROMPT
            self.asked.append(question)
            return self.odds[len(self.asked) - 1]

    transcript = "[00:00:01] Ana: let me share my screen\n[00:00:09] Ana: I'll send the deck tonight"
    todos = [{"owner": "Ana", "task": "share her screen", "line": 0}, {"owner": "Ana", "task": "send the deck", "line": 1}]
    llm = Fake([-3.0, 1.5])
    assert judge_actions(llm, transcript, todos) == todos[1:]
    assert ">> [00:00:09] Ana: I'll send the deck tonight" in llm.asked[1] and "To-do: Ana: send the deck" in llm.asked[1]
    assert judge_actions(Fake([-1.8, 1.5]), transcript, todos) == todos  # standard: -1.8 is not sure enough
    assert judge_actions(Fake([-1.8, 1.5]), transcript, todos, "strict") == todos[1:]
    assert judge_actions(Fake([None, None]), transcript, todos) == todos
    llama = Fake([-2.1, 1.5])
    llama.cfg = type("Cfg", (), {"llm_backend": "llama"})()
    assert judge_actions(llama, transcript, todos) == todos  # llama.cpp scores lower: its standard is -2.25
    # The calendar details above the transcript don't shift the lines (the to-dos count spoken lines)
    llm = Fake([-3.0, 1.5])
    judge_actions(llm, "Organizer: Guillaume\nInvited: Ana\n(Speaker labels …)\n\n" + transcript, todos)
    assert ">> [00:00:09] Ana: I'll send the deck tonight" in llm.asked[1], llm.asked[1]
    assert judge_actions(Fake([]), transcript, todos, "off") == todos
    # The doubtful ones (between standard and strict) are listed apart as possible to-dos; strict drops them
    from hesper.summarize import _with_actions, sort_actions
    assert sort_actions(Fake([-1.8, 1.5]), transcript, todos) == (todos[1:], todos[:1])
    assert sort_actions(Fake([-1.8, 1.5]), transcript, todos, "strict") == (todos[1:], [])
    assert sort_actions(Fake([-3.0, 1.5]), transcript, todos) == (todos[1:], [])
    assert sort_actions(Fake([]), transcript, todos, "off") == (todos, [])
    from hesper.notes import parse_notes, render_markdown
    rows = [dict(t, due="", at="00:00:0" + str(i)) for i, t in enumerate(todos)]
    md = _with_actions("## Summary\n- The deck\n\n## Open questions\n- None.", rows[1:], rows[:1])
    notes = parse_notes(md)
    assert [a["task"] for a in notes["actions"]] == ["send the deck"], notes
    assert [a["task"] for a in notes["possible"]] == ["share her screen"], notes
    assert "## Possible to-dos" not in _with_actions("## Summary\n- x", rows[1:], [])
    assert parse_notes("## Action items\n| Owner | Task | Due | At |\n|---|---|---|---|\n| Ana | send it | — | 00:00:01 |")["possible"] == []
    out = render_markdown(dict(notes, title="T", date="2026-12-03T10:00:00"), "00:01:00")
    assert out.index("## Action items") < out.index("## Possible to-dos") < out.index("## Open questions"), out
    assert [a["task"] for a in parse_notes(out)["possible"]] == ["share her screen"]

def test_whisper_stall():
    """Whisper that stops moving ends the job with a message instead of running forever."""
    import subprocess
    code = ("import time, hesper.progress as p; p.STALL = 1; b = p._WhisperBar(10); b.__enter__(); "
            "b.update(1); time.sleep(5); print('still running')")
    r = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
                       capture_output=True, text=True, encoding="utf-8", timeout=30)  # Windows: not its ANSI code page
    assert r.returncode == 3 and "stopped responding" in r.stderr and "still running" not in r.stdout, (r.returncode, r.stderr[-300:])


def test_other_languages():
    """Spanish, German, Portuguese and Italian: deadlines read, asked / volunteered tasks given to
    the right person, commitments found for the second look, decisions told from tasks."""
    for text, want in [("el lunes", "2026-10-26"), ("mañana", "2026-10-24"), ("esta mañana", "2026-10-23"), ("antes de fin de mes", "2026-10-31"),
                       ("el 12 de noviembre", "2026-11-12"), ("bis Freitag", "2026-10-30"), ("heute morgen", "2026-10-23"),
                       ("nächste Woche", "2026-10-26"), ("12. November", "2026-11-12"), ("até sexta-feira", "2026-10-30"),
                       ("na segunda-feira", "2026-10-26"), ("entro mercoledì", "2026-10-28"), ("venerdì prossimo", "2026-10-30"),
                       ("dentro de dos semanas", "2026-11-06")]:
        assert str(parse_due(text, D)) == want, (text, parse_due(text, D))
    es = "\n".join(["[00:00:36] Guillaume: Javier, ¿puedes llamar al banco el lunes y presionar un poco?",
                    "[00:00:40] Javier: Sí, los llamo el lunes a primera hora."])
    raw = "\n".join(['{"owner": "Guillaume", "task": "llamar al banco", "due": "el lunes", "at": "00:00:36", "quote": "puedes llamar al banco el lunes"}',
                     '{"owner": "Guillaume", "task": "llamar al banco", "due": "lunes", "at": "00:00:40", "quote": "los llamo el lunes a primera hora"}'])
    got = sm.check_actions(raw, es, D)
    assert [(a["owner"], str(parse_due(a["due"], D))) for a in got] == [("Javier", "2026-10-26")] * 2, got
    tr = "\n".join(["[00:01:00] Guillaume: Ich schicke Ihnen bis Freitag ein neues Angebot.",
                    "[00:02:00] Sara: Perfetto, preparo io il test A B e lo lancio lunedì.",
                    "[00:03:00] Mariana: Combinado, eu te mando até sexta."])
    found = [c["speaker"] for c in sm.unclaimed(tr, [], D)]
    assert found == ["Guillaume", "Sara", "Mariana"], found
    assert sm.DECIDES.search("Entonces la apertura se queda el doce de noviembre.") and sm.DECIDES.search("Dann bleibt die Schulung im Dezember.")
    assert sm.SETTLED.search("Le sfide tra amici restano per il prossimo trimestre") and not sm.SETTLED.search("The decision will be sent")
    acts = [{"owner": "Carmen", "task": "enviar el borrador de la campaña de correo"}]
    assert sm.final_decisions(["Carmen enviará el borrador de la campaña de correo el miércoles", "Presupuesto repartido a partes iguales"],
                              [], acts) == ["Presupuesto repartido a partes iguales"]
    u = [U("Guillaume", "Guten Tag. Frau Vogel, was denken Sie über das Angebot?", 0), U("Speaker 1", "Ich finde es zu teuer für unser Budget.", 3),
         U("Guillaume", "Und Sie, Herr Brandt?", 6), U("Speaker 2", "Ich sehe das genauso, ehrlich gesagt.", 9),
         U("Guillaume", "Frau Vogel, wann entscheiden Sie?", 12), U("Speaker 1", "Im Vorstand am zwölften November.", 15)]
    assert names.guess_names(u, ["Katrin Vogel", "Stefan Brandt"], "Guillaume") == {"Speaker 1": "Katrin", "Speaker 2": "Stefan"}


def test_chinese_japanese():
    """No spaces between words: their quotes are checked on pairs of characters, so the to-dos and
    decisions said are kept (they all went before) — and a made-up one still goes."""
    ja = "\n".join([
        "[00:00:30] 佐藤: では、リリースを1月に延期することに決めましょう。",
        "[00:00:40] 田中: 了解です。月曜日にプロバイダーに電話して契約をまとめます。",
        "[00:01:05] 田中: 来週確認しましょう。予算は4万ユーロのままです。"])
    raw = "\n".join([
        '{"owner": "田中", "task": "プロバイダーに電話して契約をまとめる", "due": "", "at": "00:00:40", "quote": "月曜日にプロバイダーに電話して契約をまとめます。"}',
        '{"owner": "田中", "task": "来週最終デザインを確認する", "due": "", "at": "00:01:05", "quote": "来週確認しましょう。"}',
        '{"owner": "佐藤", "task": "見積もりを送る", "due": "", "at": "00:00:50", "quote": "見積もりを今日中に送ります。"}'])
    kept = sm.merge_actions(sm.check_actions(raw, ja, D))
    assert [(a["owner"], a["at"]) for a in kept] == [("田中", "00:00:40"), ("田中", "00:01:05")], kept
    dec = sm.check_decisions('{"decision": "リリースを1月に延期", "at": "00:00:30", "quote": "リリースを1月に延期することに決めましょう"}', ja)
    assert [d["at"] for d in dec] == ["00:00:30"], dec
    zh = "[00:00:40] 李明: 好的。我周一给供应商打电话，把合同定下来。"
    raw = '{"owner": "李明", "task": "给供应商打电话并定下合同", "due": "", "at": "00:00:40", "quote": "我周一给供应商打电话，把合同定下来。"}'
    assert [a["owner"] for a in sm.check_actions(raw, zh, D)] == ["李明"]
    assert sm._norm_words("l'équipe a décidé ﬁn 5,000") == ["l", "equipe", "a", "decide", "fin", "5", "000"]
    raw = '{"owner": "田中", "task": "プロバイダーに電話する", "due": "月曜日", "at": "00:00:40", "quote": "月曜日にプロバイダーに電話して契約をまとめます。"}'
    assert [a["due"] for a in sm.check_actions(raw, ja, D)] == ["月曜日"]  # the deadline is read, so it's kept
    for text, want in [("月曜日", "2026-10-26"), ("11月12日", "2026-11-12"), ("明日の午後", "2026-10-24"), ("下周五", "2026-10-30"),
                       ("星期三", "2026-10-28"), ("月底", "2026-10-31")]:
        assert str(parse_due(text, D)) == want, (text, parse_due(text, D))


def test_out_of_memory():
    """The app is told which model ran out of memory (the speech one while transcribing, else the
    notes one), and the notes are retried in parts before giving up."""
    import contextlib
    import dataclasses
    import io
    import weakref

    from hesper import progress
    from hesper.config import Config

    def said(stage, fn=progress.out_of_memory):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            progress.plan([("mic", 1), ("notes", 1)])
            if stage:
                progress.start(stage)
            fn()
        return [line for line in out.getvalue().splitlines() if line.startswith("@@memory")]

    assert said("mic") == ["@@memory speech"] and said("notes") == ["@@memory notes"] and said("") == ["@@memory notes"]
    tried, first, real = [], [], sm._summarize

    class Model:
        pass

    def short_of_memory(transcript, cfg, *rest):
        tried.append(cfg.max_context_tokens)
        if cfg.max_context_tokens > 6000:
            model = Model()  # the first attempt's model: gone before the retry loads it again
            first.append(weakref.ref(model))
            raise MemoryError("[METAL] Insufficient Memory")
        assert first[0]() is None, "the first attempt's model is still in memory during the retry"
        return "notes"

    def never_fits(*_):
        raise MemoryError("[METAL] Insufficient Memory")

    cfg = dataclasses.replace(Config(), llm_backend="openai", max_context_tokens=20000)
    sm._summarize = short_of_memory
    try:
        assert said("notes", lambda: sm.summarize("t", cfg)) == ["@@memory notes"] and tried == [20000, 6000], tried
        sm._summarize = never_fits
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                sm.summarize("t", cfg)
            raise AssertionError("no SystemExit when even the parts don't fit")
        except SystemExit as e:
            assert "memory" in str(e).lower() and out.getvalue().count("@@memory notes") == 2, out.getvalue()
    finally:
        sm._summarize = real


ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//EN
BEGIN:VTIMEZONE
TZID:Europe/Paris
BEGIN:STANDARD
DTSTART:19701025T030000
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
END:STANDARD
BEGIN:DAYLIGHT
DTSTART:19700329T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
END:DAYLIGHT
END:VTIMEZONE
BEGIN:VEVENT
UID:standup-1
SUMMARY:Daily stand-up
DTSTART;TZID=Europe/Paris:20261102T091500
DTEND;TZID=Europe/Paris:20261102T093000
RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR
EXDATE;TZID=Europe/Paris:20261124T091500
LOCATION:https://teams.microsoft.com/l/meetup-join/abc
ORGANIZER;CN=Ana Lopez:mailto:ana@example.com
ATTENDEE;CN=Ana Lopez;CUTYPE=INDIVIDUAL:mailto:ana@example.com
ATTENDEE;CN=Room 4;CUTYPE=ROOM:mailto:room4@example.com
ATTENDEE:mailto:bob@example.com
END:VEVENT
BEGIN:VEVENT
UID:offsite
SUMMARY:Offsite
DTSTART;VALUE=DATE:20261123
DTEND;VALUE=DATE:20261124
END:VEVENT
BEGIN:VEVENT
UID:cancelled
SUMMARY:Cancelled call
STATUS:CANCELLED
DTSTART:20261123T140000Z
DTEND:20261123T143000Z
END:VEVENT
END:VCALENDAR
"""


def test_ics_calendar():
    """A calendar link: recurring events expanded (with their exceptions), all-day and cancelled ones
    left out, rooms not counted as people, times with their offset."""
    from datetime import timezone

    from hesper.ics import parse_events

    ev = parse_events(ICS, days=2, now=datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc))
    assert [e["start"] for e in ev] == ["2026-11-23T09:15:00+01:00", "2026-11-25T09:15:00+01:00"], ev  # the 24th is an exception
    e = ev[0]
    assert e["title"] == "Daily stand-up" and e["online"] and e["organizer"] == "Ana Lopez", e
    assert e["attendees"] == [{"name": "Ana Lopez", "email": "ana@example.com"}, {"name": "bob", "email": "bob@example.com"}], e
    assert e["series"] == "standup-1" and e["id"] != ev[1]["id"]


def test_typed_notes_and_marks():
    """Notes typed while recording: to-do lines become the note-taker's to-dos; marked moments keep
    what was said in the minute before them; both reach the model as context."""
    from hesper import cli
    from hesper.notes import render_markdown

    typed = "Budget is the real issue\n[ ] send the deck to Ana\n- todo: book the room\nTODO list later"
    assert cli.typed_todos(typed, "Alex") == [
        {"owner": "Alex", "task": "send the deck to Ana", "due": "", "typed": True},
        {"owner": "Alex", "task": "book the room", "due": "", "typed": True}]
    utts = [Utterance(start=t, end=t + 5, speaker=s, text=x) for t, s, x in
            [(10, "Ana", "Hello"), (100, "Bob", "The budget doubles"), (130, "Ana", "We need approval"), (400, "Bob", "Later")]]
    h = cli.highlights(utts, [150, 5])
    assert [x["at"] for x in h] == ["00:00:05", "00:02:30"], h
    assert [line["text"] for line in h[1]["lines"]] == ["The budget doubles", "We need approval"], h
    assert [line["text"] for line in h[0]["lines"]] == [] or h[0]["lines"][0]["text"] == "Hello", h
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "meeting.json").write_text(json.dumps({"title": "x", "started": "2026-11-23T10:00:00",
                                                          "my_notes": typed, "marks": [150]}))
        cfg = type("C", (), {"me": "Alex"})()
        ctx = cli.typed_context(Path(d), cfg)
        assert "Notes Alex typed" in ctx and "send the deck" in ctx and "00:02:30" in ctx, ctx
    md = render_markdown({"title": "T", "date": "2026-11-23T10:00:00", "participants": [], "highlights": h,
                          "my_notes": "Budget"}, "5:00")
    assert "## Marked moments" in md and "- **00:02:30**" in md and "## My notes" in md, md
    md = render_markdown({"title": "T", "date": "2026-11-23T10:00:00", "kind": "notepad", "my_notes": "Budget"}, "")
    assert "## What you typed\n\nBudget" in md and "## My notes" not in md, md  # a notepad: as the apps call it


def test_follow_up_first_person():
    """The writer's own tasks read "I will…" in the follow-up e-mail, whatever the model wrote."""
    t = "Lisa Moreau will send the quote.\nAlex Martin will confirm the backups.\n- Alex va préparer l'atelier.\nBest,\nAlex Martin"
    assert sm.first_person(t, "Alex Martin") == ("Lisa Moreau will send the quote.\nI will confirm the backups.\n"
                                                 "- Je vais préparer l'atelier.\nBest,\nAlex Martin"), sm.first_person(t, "Alex Martin")


def test_count_lines_in_one_request():
    """llama.cpp: the tokens of each line come from one /tokenize with pieces, and the transcript is
    cut in the same parts as when counting line by line."""
    from hesper.llama_server import LlamaServer

    srv = LlamaServer.__new__(LlamaServer)
    calls = []

    def post(path, body, stream=False):
        calls.append(body)
        pieces = re.findall(r"\n|[^\s]+ ?|\s", body["content"])
        return {"tokens": [{"id": 0, "piece": p} if body.get("with_pieces") else 0 for p in pieces]}

    srv.post = post
    lines = ["Ana: hello there", "Ben: the budget doubles next year", "", "Ana: ok"]
    assert srv.count_lines(lines) == [srv.count_tokens(x) for x in lines] and len(calls) == 1 + len(lines), calls
    llm = type("L", (), {"count_tokens": lambda self, t: len(t.split()),
                         "count_lines": lambda self, ls: [len(x.split()) for x in ls]})()
    text = "\n".join(f"Ana: line {i} about the plan" for i in range(40))
    parts = sm._parts(llm, text, 30)
    assert len(parts) > 3 and all(len(p.split()) <= 30 + 12 for p in parts), [len(p.split()) for p in parts]
    assert parts[1].splitlines()[:2] == parts[0].splitlines()[-2:], parts[:2]


def test_gguf_in_parts():
    """A big model comes in parts: they count as one model, "Q4_K_M" isn't "IQ4_XS", and only Qwen4 is
    shared between the GPU and the RAM."""
    from hesper.llama_server import SPLIT_MODELS, gguf_name, gguf_sizes, is_quant, split_args

    part = "UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
    assert is_quant(part, "UD-IQ4_XS") and not is_quant(part, "Q4_K_M")
    assert gguf_name(part.split("/")[1]) == ("Qwen4-35B-A3B-UD-IQ4_XS", "UD-IQ4_XS")
    assert is_quant("Qwen3.5-4B-Q4_K_M.gguf", "q4_k_m") and gguf_name("mmproj-BF16.gguf") is None
    assert SPLIT_MODELS.search("unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS") and not SPLIT_MODELS.search("unsloth/Qwen3.5-4B-GGUF:Q4_K_M")
    assert is_quant("custom.Q4_K_M.gguf", "Q4_K_M") and not is_quant("mmproj-Q4_K_M.gguf", "Q4_K_M")
    with tempfile.TemporaryDirectory() as tmp:
        one, two, again = (Path(tmp) / x for x in ("a/M-Q4_K_M-00001-of-00002.gguf", "a/M-Q4_K_M-00002-of-00002.gguf", "b/M-Q4_K_M-00001-of-00002.gguf"))
        for f in (one, two, again):
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(b"12345")
        assert gguf_sizes([one, again]) == {} and gguf_sizes([one, two, again]) == {"Q4_K_M": 10}
    cache = {gb: int(split_args(gb)[split_args(gb).index("--moe-cache-mib") + 1]) for gb in (4, 8, 48)}
    assert cache == {4: 0, 8: 3072, 48: 17000}, cache


def test_llama_server_stops_with_the_engine():
    """Windows: the engine killed (Hesper quits, no atexit), what it started for llama.cpp ends too."""
    import subprocess
    import time

    if sys.platform != "win32":
        return
    engine = ("import subprocess, sys, time; from hesper.llama_server import _stops_with_us as tie; "
              "p = subprocess.Popen([sys._base_executable, '-c', 'import time; time.sleep(60)']); tie(p); "
              "print(p.pid, flush=True); time.sleep(60)")
    p = subprocess.Popen([sys._base_executable, "-c", engine], stdout=subprocess.PIPE, text=True,
                         env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), *sys.path])})
    child = int(p.stdout.readline())
    alive = lambda: str(child) in subprocess.run(["tasklist", "/FI", f"PID eq {child}", "/NH"], capture_output=True, text=True).stdout  # noqa: E731
    assert alive()
    p.kill()
    for _ in range(50):
        if not alive():
            return
        time.sleep(0.1)
    raise AssertionError("still running")


def test_split_engine():
    """Qwen4 on a Mac or on Linux: GGUF models go to llama.cpp, whose archive unpacks flat, is checked,
    and isn't downloaded twice."""
    import hashlib
    import io
    import tarfile

    from hesper import config, llama_server as ls

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        archive = tmp / "a.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for name in ("llama-b1/llama-server", "llama-b1/libllama.so.0", "../outside"):
                m = tarfile.TarInfo(name)
                m.size, m.mode = 3, 0o755
                tar.addfile(m, io.BytesIO(b"abc"))
        saved = ls.SPLIT_DIR, ls.SPLIT_BUILDS, ls.urllib.request.urlopen, config.CONFIG_FILE
        asked = []
        try:
            ls.SPLIT_DIR = tmp / "split"
            ls.urllib.request.urlopen = lambda url, timeout: asked.append(url) or io.BytesIO(archive.read_bytes())
            here = (sys.platform, ls.platform.machine())
            ls.SPLIT_BUILDS = {here: [("a.tar.gz", "0" * 64)]}
            try:
                ls.fetch_split()
                assert False, "a damaged download went through"
            except RuntimeError:
                assert not ls.split_ready()
            ls.SPLIT_BUILDS = {here: [("a.tar.gz", hashlib.sha256(archive.read_bytes()).hexdigest())]}
            seen = []
            ls.fetch_split(seen.append)
            ls.fetch_split()
            assert len(asked) == 2 and seen[-1] == archive.stat().st_size, (asked, seen)
            assert sorted(f.name for f in ls.SPLIT_DIR.iterdir()) == ["build.txt", "libllama.so.0", "llama-server", "outside"]
            assert not (tmp / "outside").exists()
            assert Path(ls.binary(config.Config(), split=True)).parent == ls.SPLIT_DIR
            config.CONFIG_FILE = tmp / "config.toml"
            for model, backend in (("unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS", "llama"), ("mlx-community/Qwen3.5-4B-4bit", "mlx")):
                config.CONFIG_FILE.write_text(f'llm_backend = "mlx"\nllm_model = "{model}"\n')
                assert config.load_config().llm_backend == backend, model
        finally:
            ls.SPLIT_DIR, ls.SPLIT_BUILDS, ls.urllib.request.urlopen, config.CONFIG_FILE = saved
    assert "--n-cpu-moe" in ls.mac_args(32) and "--n-cpu-moe" not in ls.mac_args(48)
    assert set(ls.SPLIT_BUILDS) == {("darwin", "arm64"), ("linux", "x86_64")}


def test_notepad_rules():
    """Notes typed without a recording: the to-dos keep the person typed with them and come from a
    line of the notes, nothing typed gets lost, and what the notes don't say is marked."""
    from hesper.notepad import _bulleted, flag_unsupported, guess_language, left_out, tasks, unsupported

    notes = ("RDV Verdane - Lisa + Tom\n- Tom envoie logs SSO vendredi\n- -> envoyer doc SSO à Tom\n"
             "[ ] devis 3 ans à Lisa avant 15/02\n- budget gelé jusqu'en mars\n- volumes 1200 → 1500")
    raw = "\n".join([
        '{"owner": "Alex", "task": "envoyer logs SSO", "due": "vendredi", "line": "Tom envoie logs SSO vendredi"}',
        '{"owner": "Lisa", "task": "envoyer devis 3 ans", "due": "15/02", "line": "[ ] devis 3 ans à Lisa avant 15/02"}',
        '{"owner": "Alex", "task": "envoyer doc SSO à Tom", "due": "", "line": "-> envoyer doc SSO à Tom"}',
        '{"owner": "Alex", "task": "organiser un séminaire", "due": "", "line": "séminaire à Lisbonne"}',
        '{"owner": "Alex", "task": "suivre le budget", "due": "", "line": "budget gelé jusqu\'en mars"}',
        '{"owner": "Alex", "task": "appeler Lisa", "due": "", "line": "RDV Verdane - Lisa + Tom"}'])
    got = {t["task"]: (t["owner"], t["possible"]) for t in tasks(raw, notes, "Alex")}
    assert got == {"envoyer logs SSO": ("Tom", False), "envoyer devis 3 ans": ("Alex", False),
                   "envoyer doc SSO à Tom": ("Alex", False), "suivre le budget": ("Alex", True)}, got
    assert unsupported("- call du 12 mai avec Marc\n- report to Ben by Friday", "call du 12\nreport to Ben by Fri") \
        == ["12 mai", "mai", "Marc"]
    assert flag_unsupported("## X\n- call du 12 mai\n- 1200 licences", "call du 12\n1200 lic") == \
        "## X\n- call du 12 mai (?)\n- 1200 licences"
    body = "## Volumes\n- de 1200 à 1500 licences\n## Budget\n- trois sites gelés jusqu'en mars"
    assert left_out(body, notes + "\n3 sites", []) == ["RDV Verdane - Lisa + Tom", "Tom envoie logs SSO vendredi",
                                                       "-> envoyer doc SSO à Tom", "[ ] devis 3 ans à Lisa avant 15/02"]
    assert _bulleted("## Décisions\nOn garde le support.\n- déjà une puce\nNone.") == \
        "## Décisions\n- On garde le support.\n- déjà une puce\nNone."
    assert (guess_language(notes), guess_language("send the deck to Ben by Friday and check the budget with them")) \
        == ("fr", "en")


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)):
        try:
            fn()
            print(f"ok    {name}")
        except Exception as e:  # noqa: BLE001 — a crash in one test mustn't hide the others
            failed += 1
            print(f"FAIL  {name}: {type(e).__name__ if not isinstance(e, AssertionError) else ''} {e}")
    sys.exit(1 if failed else 0)
