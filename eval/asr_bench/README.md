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
| `whisper-mlx` | Hesper on a Mac: `hesper.transcribe.transcribe` with mlx-whisper large-v3-turbo — silence cut out, the language of each stretch found with Whisper base, hallucination filters. Exactly the app's code, from this checkout. |
| `whisper-faster` | Hesper on a PC: the same function with faster-whisper (CTranslate2). Runs on a Mac too (CPU, like a PC without an NVIDIA GPU). |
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
