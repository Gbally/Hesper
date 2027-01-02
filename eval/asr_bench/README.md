# Speech-to-text benchmark

Compares the speech-to-text engines Hesper uses (Whisper, through Hesper's own code) with other
engines, on meetings whose every word is known. It answers: how many words does each engine get
wrong, in which languages, how fast, with how much memory, and would its word timings still let
Hesper tell who said what.

**Results: [results/README.md](results/README.md)** (every run side by side), and below under
[Findings](#findings).

## The meetings

The 15 synthetic meetings of the [notes benchmark](../notes_bench/README.md): invented scripts
(`scenarios.py`, `engine_script.py`) spoken by the macOS voices. English, French, both mixed
in one meeting, Spanish, German, Brazilian Portuguese and Italian, 2 to 30 minutes, 87 minutes
in all, 9 551 words to recognise. Every name, company and figure in them is made up. **No real
meeting is ever used here**: the results, transcripts included, are public.

Each meeting's two tracks (your microphone and the call) are mixed into one, so what's measured
is the engine and not Hesper's echo handling or two-track logic.

The audio is made once per Mac (`bench.py audio`) and should come out the same everywhere: each run
records a fingerprint of it. Some macOS voices exist twice (plain and Siri/premium, same name);
`make_audio.py` then asks for the plain one by its id, since the premium one changes from take to
take. Checked on 2026-12-23: 13 meetings made again are identical to the bit. `pipeline` isn't: its
Tara voice can't be pinned (its id begins the premium one's), so keep the audio you have.
`interview` was made again that day (its candidate renamed, Aisha's voice Tessa instead of Tara):
compare it only between runs from 2026-12-23 on.

## The engines

| Engine | What runs |
|---|---|
| `whisper-mlx` | Hesper on a Mac: `hesper.transcribe.transcribe` with the app's model (TheWhisper large-v3-turbo since 0.8.0, Whisper large-v3-turbo before; `--model` for another) — silence cut out, the language of each stretch found with Whisper base, hallucination filters. Exactly the app's code, from this checkout. |
| `whisper-faster` | Hesper on a PC: the same function with faster-whisper (CTranslate2) and the PC app's model. Runs on a Mac too (CPU, like a PC without an NVIDIA GPU). |
| `parakeet` | NVIDIA Parakeet TDT 0.6B v3 (25 European languages, CC-BY-4.0), int8, through sherpa-onnx, which Hesper already ships for speaker separation. Hesper's speech pieces cut at pauses into pieces of at most 25 s (`--chunk`). |

Each meeting is transcribed with its own languages ticked, plus English (the default):
`en,fr` for the French ones. Parakeet can't be told a language; it finds it on its own.

## Run

On a Mac, from the repository, with the app's Python:

```sh
PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
"$PY" eval/asr_bench/bench.py audio                 # the meetings' audio, once (macOS voices)
"$PY" eval/asr_bench/bench.py fetch parakeet        # only for the parakeet engine (~490 MB)
"$PY" eval/asr_bench/bench.py run whisper-mlx --note "why this run"
"$PY" eval/asr_bench/bench.py run parakeet --tag parakeet-coreml --provider coreml
```

- A run writes `results/<date>-<tag>/` and rewrites `results/README.md`. Commit both.
- `--meetings standup,retro` for a subset (the run is marked *partial*); `--no-silence-threshold`
  runs Whisper without `hallucination_silence_threshold`; `--model` tries another model.
- About 20 min for `whisper-mlx`, 6 min for `parakeet` and 45 min for `whisper-faster` on the
  CPU of an M2 (8 GB). Don't run anything heavy at the same time: the speed is part of the result.
- `whisper-faster` on a Mac needs a separate environment with the versions `uv.lock` pins for
  faster-whisper, ctranslate2 and av (on 2026-12-22: 1.2.1, 4.9.4, 18.1.1):

  ```sh
  uv venv eval/asr_bench/work/fw-venv --python 3.12
  uv pip install --python eval/asr_bench/work/fw-venv "faster-whisper==1.2.1" "ctranslate2==4.9.4" "av==18.1.1" soundfile numpy
  eval/asr_bench/work/fw-venv/bin/python eval/asr_bench/bench.py run whisper-faster --device cpu --tag whisper-faster-cpu
  ```
- On a PC: copy `work/audio` from a Mac (the voices are macOS's) and run with Hesper's Python.
  Each run records a fingerprint of every meeting's audio, so runs on the same audio can be told.
- `bench.py score` scores every run again (after a change to the scoring: bump `SCORER_VERSION`).

`work/` (audio, models) stays out of git.

## What a run records

`run.json` says what was measured, so a result can be trusted or redone later:

- Hesper: version, commit, and whether the engine's code (`src/`, `pyproject.toml`, `uv.lock`,
  the meetings' scripts) had changes not committed yet (`modified`).
- The model: name, Hugging Face revision or file checksum, download source, and the language
  detection model for Whisper.
- The settings (languages, chunk length, threads, provider…) and the package versions
  (mlx-whisper, faster-whisper, CTranslate2, sherpa-onnx, Python…).
- The machine: chip, memory, NVIDIA GPU if any, operating system — never its name, a user name or a path
  (`bench.py` refuses to write a result containing the home folder or the computer's name).
- Voices missing on that Mac (replaced by a default one, which makes the audio different).
- Timing: model load, time per meeting, × real time, peak memory (process, and MLX's GPU memory).

`score.json` has the scores; `transcripts/` each meeting's words with their times, and the truth
(who spoke when) they were scored against.

## Scoring

- **Word error rate (WER)**: words substituted, missing or extra, over the script's words.
  Lowercase, no punctuation, "d'avoir" one word. **Numbers are left out on both sides**: the
  scripts spell them ("fifteen percent"), engines write "15 %" — neither is wrong. Totals by
  kind: English only, French only, English and French in one meeting, other languages.
- **Names**: the people's first names said in the meeting, and how many the engine wrote right.
  No engine is given the names here (Hesper normally gives Whisper the calendar's names and the
  vocabulary from Settings, which helps it).
- **Longest gap**: the longest stretch of the script missing from the transcript, in words —
  a whole sentence dropped shows here, while it is only a small part of the WER.
- **Words at the right person**: is each recognised word, by its time, inside the turn of the
  person who said it? Hesper gives each word to whoever was talking then, so an engine needs
  usable word times. The synthetic turns are clean (no one talks over anyone), so this only
  tells whether the times can be used, not how well people would be told apart in a real call.

Limits: synthetic voices are cleaner than real calls (no crosstalk, no bad microphones), and
what an engine invents over long silences or noise isn't measured. Compare runs with each other
rather than reading the numbers as absolute.

## Real meetings (AMI)

The synthetic meetings can't show what real meetings do to an engine: crosstalk, "yeah" said over
someone else, half sentences, quiet microphones. `ami.py` runs Hesper's engines on 10 meetings of the
[AMI corpus](https://groups.inf.ed.ac.uk/ami/corpus/) (CC BY 4.0, University of Edinburgh; 5.4 hours),
none of them among the 20 of the public benchmark
([meeting-notes-benchmark](https://github.com/Gbally/meeting-notes-benchmark)), so Hesper can be tuned
here without being tuned on the test. Scoring is the benchmark's (Whisper's English normalizer, jiwer),
over the part of each meeting AMI wrote down.

- `ami.py fetch | refs | run <engine> | score`: see the file's header. `--meetings quick` runs 4 of them
  (ES2011a, IS1008d, TS3004a, EN2009b). Results: **[results_ami/README.md](results_ami/README.md)**.
  EN2006a and EN2009b are in AMI's training part (a model may have learned from them), so the tables
  also give the error rate without them ("dev part").
- `ami_speakers.py`: who said what, with the words of one `ami.py` run fixed and only the speaker step
  changing; cpWER − WER = words given to the wrong person. Results:
  **[results_ami_speakers/README.md](results_ami_speakers/README.md)**.
- `mem_probe.py`: Hesper's memory while it transcribes and finds the speakers, process by process.
- `convert_whisper_hf.py`: a Whisper checkpoint from Hugging Face to MLX (how TheWhisper was converted for
  the Mac; the PC copy comes from CTranslate2's own converter). `model_cards/`: the cards of the converted
  models on Hugging Face.
- `work/ami/` (audio, annotations) stays out of git, like `work/`.

## Findings

### 2026-12-22 — Parakeet TDT 0.6B v3 against Whisper large-v3-turbo

Hesper 0.7.6 in progress (`69f39ba`), Apple M2 with 8 GB.

- **Parakeet isn't worth switching to.** 5.5 % of words wrong against 3.3–4.0 % for Whisper.
  As good in English (2.8 % against 2.2–2.6 %) and German, clearly worse in French (5.4 %
  against 2.8 %: "les projets" → "le projet", first names mangled), and lost when English and
  French alternate (8.2 % against 4.4 %): it chooses the language per piece by itself, and a
  piece holding both comes out as a mix of the two. Shorter pieces (8 s) don't help (6.4 %):
  less context. Names: 72 of 93 against 80.
- **Its strength is speed on a CPU**: × 15.7 real time against × 2.3–2.9 for faster-whisper on
  the same CPU (CTranslate2 4.9.0 and 4.9.4, see below; × 1.9 in the first run, disturbed) — a
  one-hour meeting in 4 minutes instead of 20–25 — loaded in 2 s. Its word
  times are good enough for telling speakers apart. It would only make sense as a fast mode for
  PCs without an NVIDIA GPU, for meetings in one language.
- Missing for Hesper: no way to give it the vocabulary (names, jargon), no way to tell it the
  language, 25 European languages only.

### 2026-12-22 — Whisper sometimes drops a whole stretch of speech

Found by the comparison above (column *Longest gap*), same version and Mac.

- With `hallucination_silence_threshold=2.0` (Hesper's setting, Mac and PC), mlx-whisper
  dropped the last 20 seconds of `revue_projet` (45 words): Whisper ended that window with a
  made-up "…", and the threshold threw the whole window away. Without the threshold the stretch
  is back (16.9 % → 5.1 %), and `interview`, `retro`, `workshop_it` get a little better too.
- But then `allhands` loses a 47-word turn instead, and faster-whisper loses a 28-word French
  sentence in `engine` with or without the threshold. On the Mac, 4.0 % → 3.6 % overall: turning
  the setting off moves the problem rather than solving it.
- Worth trying next: after transcribing, look for stretches with speech but no words, and
  transcribe them again on their own. *Longest gap* will tell whether it works. (Done, see
  2026-12-23 below.)
- Also seen on both paths: "Bonne question. On n'a pas assez d'éléments aujourd'hui" (4 s, in a
  French meeting with English allowed) was taken for English by the language detection, so
  Whisper wrote it in English.

### 2026-12-22 — CTranslate2 4.9.4 (faster-whisper's engine) against 4.9.0

Hesper 0.7.6 in progress (`90967c7` with `pyproject.toml` and `uv.lock` moved to 4.9.4), Apple
M2 with 8 GB, faster-whisper on the CPU (int8), the two runs one after the other.

- **Same transcription**: the 15 meetings give exactly the same words at the same times
  (3.3 % of words wrong).
- **Faster**: 30 minutes instead of 37 for the 87 minutes of meetings (× 2.9 real time against
  × 2.3), faster on 14 meetings and as fast on the last; 1.62 GB of memory at most against
  1.80. Likely the new one-pass timestamp rules: Hesper asks Whisper for word times.
- Speeds vary from one run to another: the first 4.9.0 run (`2026-12-22-whisper-faster-cpu`)
  took 46 minutes, probably with other work on the Mac. Compare runs made one after the other.
- Not measured here: NVIDIA GPUs, where 4.9.4 also fixes how timestamp tokens are compared
  (to run on the PC, see `WINDOWS.md`).

### 2026-12-23 — Speech without words transcribed again

Hesper 0.7.6 in progress (`d8985c3` with the change in `transcribe.py`, `speech_gaps`), Apple M2
with 8 GB. After Whisper, a stretch of at least 3 s of speech with no words goes through Whisper
once more, on its own. The holes of a normal transcript hold under 2 s of speech; the turns
Whisper dropped, 11 to 20 s.

- **Mac** (mlx-whisper): 4.0 % → 3.4 % of words wrong. `revue_projet` 16.9 % → 5.1 %: its last
  20 seconds are back (53 words). No other meeting changes.
- **PC path on the CPU** (faster-whisper, CTranslate2 4.9.4): 3.3 % → 3.0 %. The French sentence
  of `engine` is back (3.9 % → 3.1 %, longest gap 28 → 3 words), and in the new `interview` audio
  Whisper dropped 45 s, all found again (141 words). No other meeting changes.
- **Over noise**, Whisper writes a word or two: "I", "don't know.", "Please." over music, typing
  and a hum (8 bursts of 5 s put into two meetings, both paths). So a stretch's words are kept
  only if there are at least as many as seconds of speech in it (people say 2 to 3 a second).
  With that, nothing is written over the noise.
- **Cost**: only the stretches found go through Whisper again, 21 s and 58 s of audio out of
  87 minutes here. The runs' speeds differ from the earlier ones for other reasons (this Mac's
  load varies from run to run by ±30 %).
- The one name fewer (79 of 93) is in the new `interview` audio: "Owen" is sometimes heard as
  "own".

### 2027-01 — Real meetings (AMI): the silence cut, memory, TheWhisper, speakers from the words

Hesper 0.8.0 in progress, Apple M2 with 8 GB; [results_ami](results_ami/README.md),
[results_ami_speakers](results_ami_speakers/README.md). Round 0 of the public benchmark put Hesper at
28.7 % of words wrong on AMI, against 20.3 % for Yogurt: about as many words *wrong*, far more *left out*.
The synthetic meetings above couldn't show it (clean voices, no crosstalk).

- **The silence cut lost quiet speech** (1043a07). Its bar was a fixed loudness, so quiet recordings lost
  most of their speech before Whisper heard it (5 % of all words on 30 AMI meetings, 57 % in one). It now
  follows each recording's background noise: 38.2 % → 29.0 % of words wrong on the 4 quick meetings.
- **MLX's cache of freed GPU memory is capped at 1 GB while Whisper runs** (1043a07): the same words,
  Whisper's peak from about 6 GB to under 4 GB, and not slower.
- **TheWhisper large-v3-turbo**, TheStage AI's retrained turbo (CC BY 4.0), converted for Hesper
  ([Mac](https://huggingface.co/Nibjorg/thewhisper-large-v3-turbo-mlx),
  [PC](https://huggingface.co/Nibjorg/thewhisper-large-v3-turbo-ct2); `model_cards/`), the speech model from 0.8.0:

  | | Whisper large-v3-turbo | TheWhisper |
  |---|---|---|
  | Mac, 10 meetings, words wrong | 27.2 % | **22.1 %** |
  | …left out | 20.7 % | **15.1 %** |
  | Mac, minutes per hour of audio | **9.5** | 10.4 |
  | Mac, peak memory | 4.06 GB | **3.96 GB** |
  | PC path (the Mac's CPU, int8), 4 meetings, words wrong | 28.1 % | **24.0 %** |
  | PC path, minutes per hour of audio | **24.5** | 25.7 |
  | Synthetic meetings (Mac), words wrong | **3.3 %** | 3.8 % |
  | …names right, of 93 | **80** | 77 |

  Real meetings count more than the clean synthetic ones, where it is slightly worse. Also tried:
  TheWhisper in 8-bit, the same words (22.1 %) with 0.5 GB less but 12 % slower (not used); Cohere
  Transcribe 2 nano, the model Yogurt uses for English, 20.9 % at 1.3 min per hour and 3.0 GB, but it takes
  no vocabulary list and neither of Hesper's engines (mlx-whisper, faster-whisper) runs it; Parakeet TDT 0.6B
  v3, 34.5 % on the 4 quick meetings.
- **Speakers from the words** (`diarize.speakers_from_words`, the default from 0.8.0): a voiceprint per piece
  of transcript between pauses, the pieces grouped by voice (0.65), then voices merged (0.7). The two
  thresholds were chosen on the 4 quick meetings and checked on the 6 others. On the 10 meetings, with
  TheWhisper's words: words given to the wrong person (cpWER − WER) 10.4 points with segmentation, **5.1**
  with the words method; 6 labels holding under 1 % of the words, against 51; 3 min for the 10 meetings
  instead of 28, about 1.3 GB instead of up to 7 (`words-final`, `segmentation-final`).
- **Someone who barely speaks** (`ami_quiet.py`, results in `results_ami_quiet/`). A first draft merged every
  voice under 3 % of the speech into the closest one (`ss-*` runs: 3.7 points, the right number of people in 8
  meetings): AMI's participants all talk a lot, so it looked free. With one of the two quietest participants
  cut to about 4, 8, 15 or 30 s of speech, it kept them apart in 1 case of 80; in the meetings as recorded it
  lost 2 real people (one with 8.8 % of the speech, split into small voices). Now a voice is never merged for
  speaking little: one under 5 % of the speech joins a bigger one only if their voiceprints are alike (≥ 0.65;
  a person's extra voices sit at a median 0.63 from their main one, other people at 0.35), and a voice under 5
  s is kept if it sounds like no one else (< 0.35). The quiet person keeps a label of their own in **4/20
  cases at 4 s, 14/20 at 8 s, 17/20 at 15 s, 19/20 at 30 s**, no real person is lost, and the synthetic calls
  are unchanged (0.1 %, the right number in all 15, no extra label). The price: labels too many (13 across the
  10 meetings as recorded, against 1), which the app joins when two are given the same name. Four seconds
  remain hard: a print of so little speech is often closer to someone else's, and keeping voices under 10 s
  apart as well (consolidate's crumbs, 5 s or none) finds no more of them and adds 6–7 labels.
- **Memory on a 59-minute meeting** (EN2006a, `mem_probe.py`, all processes): 8.8 GB the 0.7.6 way (Whisper's
  cache not capped, speakers by segmentation in a second process, 31 of them); **3.75 GB** with 0.8.0's
  (TheWhisper, the cache cap, speakers from the words: 4, the right number), and 10.3 min instead of 14.5. (In
  the AMI rerun with 0.8.0's code, Whisper alone once peaked at 4.6 GB on that meeting; measured again, 3.75
  GB.) On the 15 synthetic calls, the whole pipeline: words at the wrong person 0.7 % → 0.1 %, the number of
  people right in all 15.
- **A word 274 s long.** Stretches of speech are transcribed joined together (the silence cut out); a word
  Whisper made longer than 2.5 s across a join had each end put back in its own stretch: one word spanned the
  minutes cut out between (twice in the 10 meetings). Only its start counts for the error rate, but the new
  speaker step took a voiceprint of those minutes and the speaker model failed (it takes about 2 minutes at
  most). Now a word stays in the stretch it starts in (`audio.condense`), and a voiceprint never reads more
  than 100 s (`voices.embed`). And words now leave `transcribe` in time order, which nothing guaranteed: in
  one synthetic call (French and English) a word came out before earlier ones, and the speaker step made a
  piece that ran backwards.
- **A turn in another language, lost.** With the language left to Whisper (the default), each track is
  transcribed in the language of its first 30 s. The old turbo wrote a French turn of an English call in
  English or French anyway; TheWhisper on the PC path (CTranslate2) leaves it out (found on the PC, synthetic
  call `workshop`, remote track: 3 of its 19 turns lost, 44 % of the French words wrong; the Mac's path wrote
  them). The speech without words already went through Whisper again, but in the track's language; now each
  hole is cut at its silences and each turn goes in the language heard in it (`transcribe._gap_languages`, the
  small detection model). The PC's second test found two more turns lost on its GPU: the first pass had left a
  stray "Moi," in the middle of one (two bits of speech under 3 s each, so no hole) and timed a word over 9 s
  across the other. Now one or two words with a second of speech without words on each side don't split a
  hole, a word covers at most 1.5 s when looking for holes, and a stray word the second pass writes again is
  replaced (`transcribe.speech_gaps`). The attendees' names as vocabulary (as `process` gives them) change the
  first pass: reproduce with them. The Mac's CPU in float32 matches the PC's GPU run (the same 25 s of holes,
  70 words found again, 322 words; the CPU's int8 is the PC without NVIDIA). That track, with the names,
  French / English words wrong: GPU-like 35.6 → 8.8 % / 8.8 → 8.0 %, CPU int8 36.9 → 10.0 % / 8.4 %, no turn
  lost (Mac path 9.4 / 7.5 %, unchanged). Of the 15 synthetic calls, both tracks, Mac and PC paths (58
  tracks), only that one track changes. AMI (10 meetings, Mac path, language "en"): 22.2 → 22.1 %, no meeting
  moves more than 0.1 point (`results_ami/2027-01-02-stray-words`).
