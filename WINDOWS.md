# Hesper on Windows — handover for the PC session

Handover for a Claude Code session on the Windows PC (RTX 3080 8 GB, 16 GB RAM). The Mac app is the
product today; this is step B of the Windows plan: **does the engine hold its quality on Windows,
on the GPU and on the CPU, before any Windows UI is written?** Talk to the owner in French.

## Rules

- Install nothing system-wide: everything in one folder (as `eval/ami_bench/setup_windows.ps1` does
  for the training), so deleting it removes it all. Don't change Windows settings.
- The owner commits and pushes: give him the commands, don't run them.
- The engine (`src/hesper`) is shared with the Mac app. Don't change how the Mac path behaves:
  anything Windows-only goes behind `hardware.IS_MAC` / `hardware.device()`.
- Real meetings: the owner will send some to this PC (SSH) for the tests. They never go into the
  repository, into training data, or anywhere else; delete them from the PC after the tests.
- No telemetry.

## What step A (on the Mac, 2026-11-18) did

- `hardware.py`: one place decides the backends. Mac → MLX. A PC with a usable NVIDIA GPU
  (nvidia-smi finds it and CTranslate2 sees CUDA) → faster-whisper on CUDA float16, llama.cpp with
  the model on the GPU (all layers if it fits with ~1.5 GB to spare, else a share). Any other PC →
  faster-whisper int8 and llama.cpp on the CPU. `HESPER_DEVICE=cpu` forces the CPU (a colleague's
  laptop); `HESPER_AS_PC=1` makes a Mac use the PC backends (that's how step A tested them).
- `pyproject.toml`: MLX on the Mac only; `faster-whisper` (+ `av<19`: PyAV 19 dropped an option
  faster-whisper's decoder passes) elsewhere. One universal `uv.lock`; the Mac's pins didn't move.
- `transcribe.py`: `_transcribe_faster` with the MLX path's settings (word times, no text carried
  between windows, vocabulary as `hotwords` on every window, the same hallucination filters);
  language switching with faster-whisper's `base` model (`detect_language`).
- `audio.py`: outside the Mac, decoded with faster-whisper's `decode_audio` (FFmpeg via PyAV):
  .caf from the Mac, .wav, .m4a, .mp3, video files.
- `llama_server.py` + `llm_backend = "llama"` (the default outside the Mac): the engine starts
  `llama-server(.exe)` on 127.0.0.1 and a free port, `-hf unsloth/Qwen3.5-4B-GGUF:Q4_K_M` (downloaded
  into `models/gguf` the first time), `--jinja`, 24k context; exact token counts through `/tokenize`
  (so transcripts are cut into the same parts as on the Mac); no thinking, top-p 0.8, the mild
  repetition penalty for prose only, `cache_prompt` (the transcript is read once per meeting, as the
  MLX prompt cache does). Looked for in `config.llama_server`, then `models/llama.cpp/`, then PATH.
- Checked on the Mac: the 28 rule tests pass; AMI dev replays to the same numbers (19/51, 163
  to-dos); a bench meeting re-transcribed with MLX is identical. The PC path on the Mac's CPU:
  99.4 % of the MLX words on `standup` (EN), 97.5 % on `client_bilingue` (EN/FR, language switching
  works). llama.cpp was **not** tested (no binary on the Mac).

## Step B, here

1. **Setup** in one folder (e.g. `C:\Users\guill\Documents\Project\MeetScribe\win`): uv + Python 3.12
   (as `setup_windows.ps1`), `uv sync` of the repo, llama.cpp's Windows release (CUDA build and CPU
   build, from github.com/ggml-org/llama.cpp releases) into `models/llama.cpp`. The CUDA libraries
   faster-whisper needs on the GPU (cuBLAS, cuDNN 9: the `nvidia-cublas-cu12`, `nvidia-cudnn-cu12`
   wheels, put on PATH) only on a PC with an NVIDIA GPU. `HESPER_HOME` = a folder inside it.
2. **First check: does llama.cpp run Qwen3.5 4B?** It's a hybrid (linear attention + full attention),
   the part that made the Mac training fail. Check the GGUF repo/quant name too. If llama.cpp can't,
   fall back to `Qwen3-4B-Instruct-2507` (GGUF), measured on the Mac before (a bit lower).
3. **AMI** (`eval/ami_bench`: manual transcripts, so the notes/to-dos only). `run.py` uses MLX: add a
   PC mode (the engine's `LLM` with `llm_backend = "llama"`, same cache idea) or a sibling script.
   Mac reference, one round, 4-bit MLX: **found 19/51, right owner 14, 163 to-dos, 139 unmatched,
   64 min**. Run it on the GPU and with `HESPER_DEVICE=cpu`.
4. **Notes bench** (`eval/notes_bench`: real audio, so transcription + speakers + notes). Its audio is
   made with macOS voices: the owner sends the folders from the Mac (synthetic, nothing private).
   `run.py` is Mac-centric (paths, MLX model names): adapt it or call `python -m hesper process`
   on each folder, then `score.py`. Mac reference (base, 2 rounds): **136/142 tasks found, noise 24,
   right deadlines 115, wrong 0**; speakers 89–100 % of words to the right person.
5. **Time** per 30 min of meeting, GPU and CPU-only.
6. **Real meetings** the owner sends (his 3 scored ones from 27 Oct, and new ones from his work PC
   never seen before): compare with the Mac's notes of the same meetings.

### Step B results (PC, 2026-11-19)

- **Setup** in `MeetScribe\win`: `venv` (`uv sync` with `UV_PROJECT_ENVIRONMENT`), `nvidia-cublas-cu12`
  + `nvidia-cudnn-cu12` 9 in it (their `bin` folders on PATH, see `win\env.sh`), llama.cpp b12532
  (`win-cuda-12.4-x64` + its cudart in `home\models\llama.cpp`, `win-cpu-x64` in `llama.cpp-cpu`),
  the sherpa-onnx speaker models by hand. `meetscribe setup` isn't PC-ready yet: it sizes and
  downloads `llm_model` as a whole repo (a GGUF "repo:quant" would fetch every quant) and the
  language-ID model is MLX.
- **llama.cpp runs Qwen3.5 4B** (`unsloth/Qwen3.5-4B-GGUF:Q4_K_M`): 4.2 GB of VRAM, prompt ~2100
  tok/s, answer ~75 tok/s on the RTX 3080 Laptop; CPU only ~87 / 12 tok/s. `-hf` also loaded the
  vision projector (0.7 GB): now `--no-mmproj`.
- **AMI dev** (`run.py pc-gpu --rounds 1`): 26/51 found, right owner 19, 233 to-dos, 203 unmatched
  (87 %), ~13.5 min (Mac MLX 4-bit: 19/51, 14, 163, 139, 64 min). Like the Mac's 6-bit (27/51):
  Q4_K_M seems to keep more than MLX 4-bit. CPU only, 4 meetings (`pc-cpu`): 12/18 found vs 11/18 on the GPU, 40 to-dos vs 39; ~3.5 min per
  meeting vs ~20 s (the full 20 would take 1–2 h).
- **Notes bench, GPU** (`notes_bench/run.py … --audio DIR`, 2 rounds): 131/142 tasks, noise 20,
  right deadlines 106, wrong 3 (Mac same code: 132/142, 23, 108, 2); speakers 89.6–100 % of words
  to the right person. ~4 min per 30 min of meeting (allhands, 9.5 min: 39 s transcription + 40 s notes).
- **CPU only** (`HESPER_DEVICE=cpu`, `CUDA_VISIBLE_DEVICES=-1`), 3 bench meetings, 1 round: ~20 min
  per 30 min of meeting (allhands: 166 s + 211 s); 21/25 tasks vs 23/25 on the GPU, same speakers.

Decision: if the quality holds (no more than 2–3 tasks lost on the bench compared with the Mac,
same order on AMI), next is the Windows app (tray icon, mic + WASAPI loopback, toasts, settings),
then the installer and the updates. If not, find out why first.

## Later: publishing (decided 2026-11-18)

- Same repo `Gbally/Hesper`: a release `vX.Y.Z` holds the DMG and the Windows installer.
- Feeds per platform: `latest-windows.json`, `latest-windows-beta.json`, same format as `latest.json`
  (version, build, url, sha256, notes). Mac apps only read `latest.json`: untouched.
- Per-user install (`%LOCALAPPDATA%\Programs\Hesper`): no admin, silent updates.
- Updates signed with our own Ed25519 key (public key in the app), since there's no Windows code
  certificate yet; SmartScreen will warn on the first download until there is one.
- `catalog/models.json` gets per-platform entries (MLX for the Mac, GGUF / faster-whisper for Windows).

## Step C: the Windows app (preview), asked 2026-11-20

MeetScribe is now **Hesper** (0.7.0, by Gbally). The repository moved to
`https://github.com/Gbally/Hesper.git`: on the PC, `git remote set-url origin https://github.com/Gbally/Hesper.git`,
then `git pull`. The Python package is `hesper` (`python -m hesper …`); environment variables
`HESPER_HOME`, `HESPER_DEVICE`, `HESPER_AS_PC`.

Brand (mac/App/Brand.swift): duskInk `#1B1F2E`, horizon `#2E3550`, eveningStar `#F2B544` (accent),
recording `#D93A3A` (only while recording). Tray icon in colour (Windows can't tint): a rounded
square `#2E3550` (rx 22 of 100) with the star `M50 14 Q50 40 74 40 Q50 40 50 66 Q50 40 26 40 Q50 40 50 14 Z`
in `#F2B544`; while recording, add a red dot. App icon: scripts/make_icon.swift.

Scope of the preview, minimal but clean:

1. Tray icon. Menu: Record / Stop and create notes / Open notes folder / Settings / Quit. While
   recording: the elapsed time and the red dot.
2. Microphone + PC sound (WASAPI loopback) into two 16 kHz mono WAV tracks on one timeline
   (`mic.wav`, `system.wav` in a session folder, like mic.caf / system.caf on the Mac).
3. On stop: `python -m hesper process <folder>` (src/hesper/cli.py) with its progress shown, then a
   Windows notification "Notes ready" that opens notes.md (or a simple window showing it).
4. First launch installs everything in `%LOCALAPPDATA%\Hesper`: uv, Python 3.12, `uv sync` of the
   bundled engine, the CUDA libraries only when an NVIDIA GPU is found, llama-server (CUDA or CPU),
   models via `python -m hesper setup`. Nothing system-wide, no admin rights; a simple progress window.
5. Minimal settings: your name, the notes folder, meeting languages, todo_filter (off / standard /
   strict), written to `%LOCALAPPDATA%\Hesper\config.toml` as Engine.swift does on the Mac.
6. Deliverable: one self-contained `Hesper.exe` for the GitHub releases, then `latest-windows.json`
   at the repo root, same format as latest.json (version, build, url, sha256, notes). The site
   (docs/index.html) already reads it: its Windows button turns on when the file exists.

Suggested stack: C# / .NET 8 (WinForms or WPF, NotifyIcon, NAudio for WASAPI;
`dotnet publish -r win-x64 --self-contained -p:PublishSingleFile=true`), with a portable .NET SDK
inside the project folder. Code under `win/` in the repository. No telemetry. Order: (a) capture
mic + loopback and run `hesper process` on the result, (b) tray icon and menu, (c) first-launch
install, (d) the exe. Ask the owner before each install and each long GPU job; he commits.

### Step C, done on the PC (2026-11-20)

The app is in `win/` (see win/README.md); (a)–(d) built and tested on the PC, the tray menu not yet
clicked through by hand.

- Engine changes: `cli.track()` reads `mic.wav` / `system.wav` when there's no `.caf` (the Mac's come
  first); `hesper setup` on a PC fetches faster-whisper's models (large-v3-turbo, base) and lets
  llama-server download its one GGUF file (not the whole repo); llama-server gets a random API key
  per start (LLAMA_API_KEY): a web page open in a browser can't use it; `pyproject` extra `cuda`
  (cuBLAS 12.9.2.10 — 12.9.3 has no Windows wheel — and cuDNN 9) for `uv sync --extra cuda`.
- Devices: on the PC here the "communications" defaults were the monitor's speakers and SteelSeries
  Sonar's virtual mic, both silent; the app takes Windows' default devices, or the ones picked in
  Settings, and `Hesper.exe --devices` shows which device hears what.
- Checked: 45 s recorded while a bench meeting played → its to-do with the right time; a first launch
  into an empty folder from the published 78 MB exe, without the SDK; uv picks Python 3.15 unless told
  `--python 3.12` (onnxruntime has no 3.15 wheel).

### Step C, the Mac's features (2026-11-20)

The pages are HTML in WebView2 (win/Hesper/Ui), with the Mac's texts and translations (mac/Localization)
plus Ui/i18n-windows.json for the Windows-only ones. Ported: every Settings pane (shortcut, start
with Windows, e-mail, calls recorded automatically, Teams only, Outlook calendar, notes written
later, export, AI models with the catalog's "windows" section and custom models, notifications,
storage on this PC / OneDrive / a folder, audio retention, removal, updates), call detection,
"Is the meeting over?" and the automatic stop, due-date reminders, briefs, note editing, the to-do
views, importing audio files and transcripts. Not on Windows: Reminders, Apple Notes, Things.

- Calendar: classic Outlook only (COM); the new Outlook has no API on the PC. Not tested with a
  real calendar yet (the PC here has Outlook with no account).
- Teams only: Windows 11's process loopback (ActivateAudioInterfaceAsync, VAD\Process_Loopback),
  gaps filled with silence; tested on a process playing a file, not yet in a Teams call.
- Releases: scripts/release_windows.ps1 (see win/README.md).

### Next: the detachable window (asked 2026-11-23, Mac side done)

A tester asked for the tray window to stay open. Default behaviour is unchanged (the owner prefers
it); an icon next to the gear moves the home view into a normal window. What the Mac does
(`Windows.showMain` in mac/App/SettingsWindow.swift, header in mac/App/PopoverViews.swift), to mirror:

- Popover header, home view only: a "detach" icon button left of the gear (Mac: SF Symbol
  `macwindow.badge.plus`), tooltip "Open in a window (close it to go back to the menu bar)" — on
  Windows add a Windows-only text in Ui/i18n-windows.json: "Open in a window (close it to go back to
  the notification area)", translated in fr/es/pt/ja/zh-Hans.
- Clicking it hides the popover and opens a `WebWindow` on "home" (the popover's page, same JS):
  normal border, resizable (min ~340×440, default 400×600), in the taskbar and Alt-Tab, title
  "Hesper", position/size remembered. One instance (`WebWindow.Find`).
- In that window the detach icon is replaced by a pin toggle "Keep this window on top" / "Stop keeping
  this window on top" (Mac texts, already translated) → `TopMost`, remembered.
- While it is open, a click on the tray icon brings it forward (restore if minimised) instead of
  opening the popover; the "back to home after a minute away" rule doesn't apply to it.
- Closing it = back to the popover as today. Open at quit → reopened at next launch (not over the
  welcome).
- The page needs to know where it is (e.g. a `detached` flag in the state or the URL) to draw the pin
  rather than the detach icon, and its layout must stretch with the window.

### Next: the 0.7.2 features (Mac side done 2026-11-23) — both apps ship as 0.7.2

The version is already 0.7.2 (pyproject, Hesper.csproj, uv.lock). The engine part is shared and done
(`src/hesper`, tests in eval/test_rules.py); the Windows app needs the UI and the app-side logic.
Mac reference: mac/App/Extras.swift (logic), ExtraViews.swift (views), AppModel.swift (pause, mark,
live notes, follow-up job). Texts: the Mac's (mac/Localization, already translated); Windows-only
wording (⌃⌥ → Ctrl+Alt, menu bar → notification area, Shortcuts app → none) in Ui/i18n-windows.json.
New Python deps (icalendar, recurring-ical-events): `uv sync` picks them up with the new uv.lock.

1. **Pause / Resume** while recording: nothing is written while paused and the pause is left out of
   the timeline (both tracks shift by the paused time, so they stay aligned and the transcript has no
   gap). Elapsed time = recorded time. No "is it over?" checks while paused. "Paused" in the card,
   ⏸ in the tray tooltip.
2. **Mark a moment**: button "Mark · N" + global shortcut **Ctrl+Alt+M** registered only while
   recording (Mac: ⌃⌥M, Settings → General "Mark an important moment", editable). Plays a short
   sound. Saved in meeting.json as `"marks": [seconds, …]` (recorded time, one decimal) right away.
3. **Typed notes** while recording: a multi-line box under the buttons ("Your notes (optional)…",
   hint "Used for the summary. A line starting with [ ] becomes your to-do."), saved (debounced 1 s)
   to meeting.json `"my_notes"`. The engine does the rest: context for the notes, `[ ]` / `todo:`
   lines → to-dos with `"typed": true`, notes.json `my_notes` + `highlights`
   (`[{at, seconds, lines:[{speaker,text,at}]}]`).
4. **Meeting page**: after Open questions → "Marked moments" (★ time, the lines, Listen),
   "My notes", "Talk time" (bar per speaker, % of speech, from transcript.json utterances'
   end−start, only when 2+ speakers). To-dos with `at`: a quote button "Where was this said?" that
   unfolds the line said at `at` and the 2 before (from transcript.json) + "Listen" (plays mic +
   system tracks together from 3 s before the first line, ~25 s) while the audio exists. Typed
   to-dos: a pencil icon "From your notes typed during the meeting". Edit mode: a "My notes" box
   saved to meeting.json `my_notes` and notes.json `my_notes` (Regenerate uses it). Saving edits
   must keep each to-do's `at` and `typed`.
5. **Follow-up e-mail**: ⋯ → "Write a follow-up e-mail…" and the Email button's arrow → "A
   follow-up e-mail, written for you". Job `hesper followup FOLDER` (writes followup.txt; first line
   "Subject: …") → then open the usual e-mail draft with that subject and body. A failure shows a
   message only (don't mark the meeting as failed).
6. **This week**: ⋯ → "This week" and a notification Friday from 16:00 (or Sat/Sun if missed),
   once per week, only if there were meetings (setting "Friday afternoon: my week's meetings and
   to-dos", on by default). Page: date range; 4 tiles (meetings, time in meetings, to-dos for you,
   done); Overdue (mine, open, due before today); Your open to-dos (this week's meetings, not
   overdue); Decisions per meeting; the meetings.
7. **Calendar link (ICS)** — the important one on Windows (the new Outlook has no API): Settings →
   Calendar: a text box + Use / Remove, status "Read: N events…" or "Couldn't read it: …". Every
   15 min (and on Use): `hesper calendar URL --days 2` → `@@result {"events":[{title,start,end
   (ISO with offset),organizer,attendees:[{name,email}],online,id,series}]}` or `{"error": …}`.
   Merge with Outlook events (same title + start = one), drop the attendee named like the user.
   Use them everywhere the calendar is used (current meeting, today, briefs).
8. **hesper:// links**: register the `hesper` URL protocol for the current user (HKCU\Software\
   Classes\hesper, removed on uninstall) → record, stop, toggle, pause, resume, mark,
   note?text=…, open, todos, week. Setting "Allow hesper:// links to control recording" (on);
   a recording started by a link always shows a notification. Single instance: forward the URL to
   the running app.
9. **Better model tip**: when the catalog's recommended notes model (windows section) has a higher
   `quality` than the one picked, a card on Home: "Better notes with X" / Switch (or Download and
   switch) / Not now (remembered per recommended model).

### The Linux app shares the Windows app's code (branch `linux`, 2026-11-24)

The Linux app (`linux/`, see linux/README.md) compiles the Windows app's shared files and shows its
pages. To make that possible, done on the Mac and checked to build (`dotnet build
win/Hesper/Hesper.csproj -p:EnableWindowsTargeting=true`), **without changing what the Windows app
does**:

- **Shared files** (compiled into both apps; each says so at its top): `AppModel.cs`,
  `CalendarEvent.cs` (new: `CalendarEvent` and the calendar's questions, as `CalendarSource`, which
  `OutlookCalendar` now extends), `Catalog.cs`, `Common.cs` (new: `Share`, `Export`, `Storage`,
  `Retention`, `Updater.Check`, `Uninstall.Size`, `LinkPipe`, moved out of Services.cs and
  Identity.cs), `EngineRunner.cs`, `I18n.cs`, `Meetings.cs`, `Paths.cs`, `Settings.cs`, `Setup.cs`,
  and `Ui/`. **Keep Windows-only APIs out of them**: AppModel's Windows calls now go through
  `Platform.cs` (new: the clipboard, the folder / file pickers, Explorer, the Recycle Bin, the "mark"
  sound, SetThreadExecutionState — the same code as before, moved) and `UiTimer` (WinForms' Timer
  here). Services.cs keeps the Windows halves of the partial classes (`Share.OutlookPath`,
  `Storage.OneDriveAccounts`, `Updater.Install`, `Uninstall.Run`) and `Startup`.
- Small additions: `Recorder.DeviceNames(bool input)`; AppModel's state has `platform` ("windows")
  and `desktop` (null on Windows); a command `osWords`; Paths, Hardware, EngineRunner and Setup
  branch on `OperatingSystem.IsWindows()` (Linux: `venv/bin/python`, `LD_LIBRARY_PATH`, uv's and
  llama.cpp's Linux tarballs); `Storage.SyncService` also knows Nextcloud.
- app.js: `linux()` / `desktop()` choose Linux's wording and hide Windows-only settings there; on
  Windows nothing changes. Linux's own texts are in `linux/Hesper/Ui/i18n-linux.json`.
- pyproject's `cuda` extra also covers Linux (uv.lock regenerated: only Linux wheels added).
- `.github/workflows/linux.yml` builds the Windows app on every push touching these files, so a
  change that breaks either app shows there.

### Next: 0.8.0, TheWhisper and speakers from the words (2027-01-02, Mac side done)

Version 0.8.0 (pyproject, both csproj, uv.lock, the bug report template). Measured on real meetings (AMI, see
`eval/asr_bench/README.md` → Findings, 2027-01).

What changed for Windows and Linux (shared code) — **written on the Mac, not compiled there** (no .NET SDK on the Mac;
the Linux workflow on push is the first build):
- **TheWhisper large-v3-turbo is the speech model** (TheStage AI's retrained turbo, CC BY 4.0), converted to
  CTranslate2 for Hesper: [Nibjorg/thewhisper-large-v3-turbo-ct2](https://huggingface.co/Nibjorg/thewhisper-large-v3-turbo-ct2).
  On 4 AMI meetings, PC path on the Mac's CPU: 28.1 % → 24.0 % of words wrong, 24.5 → 25.7 min per audio hour, same
  memory. Engine default (`config.py`), `Settings.cs` fallback, first in the catalog's `windows.speech`
  (`catalog/models.json`: installed apps see it once a release publishes the catalog).
- **One-time move** (`AppModel.cs` `MoveToTheWhisper`, `Settings.MovingToTheWhisper` / `MovedToTheWhisper`): a PC still
  on the old default (`large-v3-turbo`) downloads TheWhisper when nothing is recorded or processed (the engine runs one
  job at a time, so a meeting that ends during the download waits for it), switches, then deletes the old model. A
  download that fails says nothing (`Job.Quiet`) and is tried again at the next start; a model chosen in Settings
  meanwhile is kept; anyone on another model is left alone. Called from `EveryMinute` and when the download ends.
- **Speakers from the words** (`diarize.speakers_from_words`, config `speaker_method = "words"`): after Whisper, a
  voiceprint per piece of transcript between pauses, grouped by voice, then voices merged. No second process beside
  Whisper any more. A small voice joins a bigger one only if it sounds like it (the same person in another tone), never
  for speaking little: someone who only asks a question keeps their label. On 10 AMI meetings, words given to the
  wrong person 10.4 → 5.1 points, and much less memory. `speaker_method = "segmentation"` in config.toml gives the old
  method back. With it, three fixes: a word Whisper stretched across the silence cut out stays in its stretch
  (`audio.condense`; one came out 274 s long), a voiceprint reads at most 100 s (`voices.embed`; the speaker model
  failed past ~2 min and stopped the meeting's processing), and `transcribe` returns the words in time order (out of
  order, a line ran backwards).
- **A turn in another language** (`transcribe._gap_languages`): with the language on automatic, TheWhisper left out
  the French turns of an English call (the old turbo wrote them in English); the speech without words is now
  transcribed again turn by turn, each in the language heard in it; a stray word left in a lost turn, or a word
  timed over it, no longer hides it (`speech_gaps`). Found by the PC tests of 2027-01-02 (synthetic `workshop`,
  names as vocabulary): French words wrong on the GPU 36 → 9 %, on the CPU 37 → 10 %, no turn lost; AMI unchanged
  (22.2 → 22.1 %).
- **Silence cut** (`transcribe.py`, 1043a07): the bar follows each recording's background noise (a fixed one cut most
  of the speech of quiet recordings). Greeting words are no longer taken for names.
- **Credits** (About → Credits, `app.js` + `i18n-windows.json`): "Speech: TheWhisper by TheStage AI (CC BY 4.0), based on
  OpenAI Whisper (MIT), via faster-whisper."; THIRD_PARTY_NOTICES.md has TheWhisper's row.

Test on the PC, then release:
1. Build, 0 errors; `eval\test_rules.py`.
2. **The move**, in a test setup (HESPER_HOME) set up with 0.7.6's default (`large-v3-turbo` installed and chosen): start
   0.8.0 → within a minute TheWhisper downloads (Settings → AI models shows it), becomes the speech model, and
   `large-v3-turbo` is deleted. Again with the network off during the download: no error shown, still on the old model,
   tried again at the next start. And with another speech model chosen: nothing happens.
3. A real call (or an imported recording with 3+ people): the words and the speakers look right; Task Manager's peak
   memory while it transcribes.
4. On the RTX 3080 (`uv sync --frozen --extra cuda`): a recording processed with TheWhisper on the GPU.
5. Release, once the Mac has published v0.8.0 (from `main`): `.\scripts\release_windows.ps1 "What's new"`, then
   `-Publish`. What's new:
   ```
   - New speech model, TheWhisper (by TheStage AI): about a sixth fewer words wrong in real meetings. Hesper downloads it by itself and removes the old one, unless you chose another model
   - Speakers are found from the transcript: fewer words given to the wrong person, and much less memory
   - Quiet recordings no longer lose speech before it is transcribed
   - "Hello" and "Hi" are no longer taken for names
   ```
6. Store: `scripts\store_windows.ps1` → MSIX **0.8.0.0**, then a Partner Center update (What's new in
   `win/Store/LISTING.md`).

### Next: 0.7.6, fixes (code review of 2026-12-21, checked in the code)

Version 0.7.6 (pyproject, both csproj, uv.lock, the bug report template).

What changed for Windows and Linux (shared code) — **written on the Mac, not compiled there**:
- **Queue** (AppModel.cs `RunJobs` / `RunJob` / `JobFailed`): an error of Hesper's own after a job (a file in
  use, an answer that can't be read) used to stop the queue until a restart. Now it's said and the next job runs.
- **Remove Hesper** (`SaveRecordings`): recordings without notes yet are in Hesper's own folder and were deleted
  with it. They now move to the notes folder first; if one can't, nothing is removed and a notification says so.
- **Quitting stops the engine** (`EngineRunner.StopAll`), so that a Hesper opened again doesn't run a second one.
  On Windows llama-server outlived it (killed, the venv's python.exe takes the real Python with it before
  Hesper can list what that one started): the engine now puts it in a job object (`llama_server._stops_with_us`).
  And a meeting stopped while its notes were written, its transcript already there, wasn't taken up again:
  now it is (`ResumeUnprocessed`), when it's still in Hesper's own folder without notes.
- **After an update** (Program.cs): the new exe waits up to 20 s for the old one to quit (`--after-update`), as on Linux.
- **Files written whole** (`Paths.WriteWhole`: a `.tmp` beside, then a move): settings.json, config.toml, meeting.json,
  notes.json, todo.json, voices.json. The notepad writes meeting.json once per save, not twice.
- nvidia-smi and pactl can't block Hesper any more; a line break pasted in a setting no longer breaks config.toml;
  the "in 5 min" brief shows for each meeting of a series, not only the first since Hesper started; Linux: meetings
  move to a notes folder on another drive.
- **Engine**: a number like "0123-45-67" said in a meeting was read as a date and stopped the notes; an audio file
  imported on Linux stopped at the end, with nothing kept; imported texts keep their times (one speaker's lines were
  all joined); with a single wrong language chosen, a track that comes out almost empty is transcribed again in the
  language heard; notes.md of a notepad says "What you typed".
- **CTranslate2 4.9.0 → 4.9.4** (faster-whisper's engine; pyproject + uv.lock): on NVIDIA GPUs Whisper's timestamp
  ranges are compared right (signed token ids), the timestamp rules run in one pass (faster on CPU and GPU), the CUDA
  builds include RTX 50 cards. Measured on the Mac's CPU: `eval/asr_bench/results/2026-12-22-whisper-faster-cpu-ct2-4.9.4`.
- **Qwen4 35B as an optional notes model** (Windows and Linux; hidden on the Mac): see its section below.
- **Speech without words transcribed again** (`transcribe.py`, `speech_gaps`; Mac and PC): Whisper sometimes drops a
  whole turn. A stretch of at least 3 s of speech with no words goes through Whisper once more, on its own; its words
  are kept only if there are at least 1 a second (over music or typing Whisper writes a word or two, not more). Not on a
  track with hardly a word: that is a language not chosen, transcribed again in the language heard as before (test 4).

Test on the PC, then release:
1. Build, 0 errors; `eval\test_rules.py`.
2. Quit Hesper while it makes notes: no python.exe or llama-server.exe left (Task Manager). Open it again: the meeting
   is processed.
3. In a test setup (HESPER_HOME), with a recording not processed yet: Settings → Privacy → Remove Hesper → the recording
   is in the notes folder. **Not with the real setup.**
4. Languages = English only, then a short call in French: the others' lines are there (the 0.7.4 test call that lost them).
5. Type in a notepad, tick to-dos, change settings, with the notes folder in OneDrive: nothing lost, no `.tmp` file left.
6. The update restart can only be seen from 0.7.6 on (the exe updated to does the waiting).
7. CTranslate2 4.9.4 on the RTX 3080: after `uv sync --frozen --extra cuda`, a recording processed on the GPU, its
   words in the right places. Then the speech bench (`eval/asr_bench/README.md`; copy `eval\asr_bench\work\audio`
   from the Mac, the voices are macOS's): `bench.py run whisper-faster --device cuda --tag whisper-faster-cuda-ct2-4.9.4`,
   and the same in a separate venv with `ctranslate2==4.9.0` (`--tag whisper-faster-cuda-ct2-4.9.0`) to compare.
   Both runs include the speech transcribed again (look for "words found again" in the output; *Longest gap* in
   `results/README.md`). The two results folders are public: `bench.py` refuses to write a path or the PC's name; commit them.
   **Done on the PC (2026-12-31)**, on test setups with invented meetings: 1 (0 errors, 49 tests); 2, after the
   two fixes above; 3; 5, with a program holding the files open in place of OneDrive, which wasn't running. Test 3
   also removes the Run key, the hesper:// links and the Start menu shortcut, the real setup's: back them up.
   Still to do: 4 and 7.
8. Release, once the Mac has published v0.7.6 (from `main`): `.\scripts\release_windows.ps1 "What's new"`, then `-Publish`.
   What's new:
   ```
   - New optional notes model, Qwen4 35B: the best notes, for PCs with an NVIDIA card (8 GB) and 32 GB of memory
   - Speech Whisper skipped is found: a stretch of speech that came out with no words is transcribed again
   - A meeting in a language you didn't tick no longer loses the other side's lines
   - Faster transcription (CTranslate2 4.9.4)
   - An error no longer stops the queue; quitting stops the notes engine, and a meeting quit while its notes were being written gets them at the next start; removing Hesper keeps the recordings without notes yet
   - Settings and notes are saved safely, also in a OneDrive folder
   - Small fixes: numbers that look like dates no longer stop the notes, imported transcripts keep their times, the brief shows for every meeting of a series
   ```
9. Store: `scripts\store_windows.ps1` → MSIX **0.7.6.0**, then a Partner Center update. The invented interview
   meeting changed (the candidate's name), so remake the pictures too: `scripts\store_screenshots.ps1` (and `-Lang fr`),
   and replace those showing it in Partner Center.

### Qwen4 35B as an option (2026-12-13, ships in 0.7.6)

`unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS` (32 GB, two files), offered in Settings → AI models on PCs with an
NVIDIA GPU of 8 GB or more and 32 GB of RAM. Never recommended by itself: Qwen3.5 4B stays the default.

- **Notes bench** (14 invented meetings, 2 rounds, same llama.cpp): Qwen4 8.87, Qwen3.5 9B 8.66, 4B 8.50.
  Figures 8.9 against 7.3; to-dos found 9.4 / 9.4 / 9.3. About 79 / 66 / 27 s per meeting (the PC's
  heat moves these by 20–30 %).
- **How it runs**: `llama_server.split_args`: the experts in RAM with a cache on the GPU, the n-gram table
  read from the disk. 7.3 GB of GPU memory with an 8 GB card; the other sizes are untested.
- **llama.cpp b13171** for Windows + NVIDIA (it downloads again at the update, ~770 MB): Qwen3.5 4B scores
  the same (8.83 / 8.84 on 4 meetings) at the same speed. CPU and Linux builds stay at b12532.
- **Catalog**: in `windows.notes_split`, which versions up to 0.7.5 ignore (their llama.cpp can't run it).
  Don't move it to `notes`.
- Models in several files are counted, deleted and checked as one; a download may last as long as it
  moves (it stopped after 30 minutes); the disk space is checked first.
- Pruning its experts (256 → 192 / 128 per layer) was tried: 8.66 / 8.14, it misses to-dos. Dropped.

Tested in the app (separate HESPER_HOME, 2026-12-13): the update's new llama.cpp, the AI models page, the
whole download, notes on two meetings, back to Qwen3.5 4B, Delete. b13171 keeps the files in `blobs\` with
links in `snapshots\` when Windows allows them (Developer Mode), else it moves them: sizes and Delete follow
the links. Not tested: a PC without Developer Mode, an interrupted download, other graphics cards.

**Mac and Linux** (written on the Windows PC, **never run there**: the Swift code isn't compiled either):

- **Mac**, 32 GB of memory or more: mlx-lm can't read Qwen4 yet (its pull request 2140 is open), so this one
  model runs on llama.cpp with Metal, from the same GGUF. `config.load_config` picks the "llama" backend for
  any "repo:quant" model; `llama_server.mac_args` has the flags.
  **Hidden for now**: no catalog entry until someone has tried it on a Mac with 32 GB or more (below).
- **Linux**, x64, the same NVIDIA and RAM limits as Windows: llama.cpp's CUDA build, not the app's Vulkan one
  (open bugs with Qwen4 and with the experts' cache there). Other models keep b12532 with Vulkan.
- Both download their llama.cpp b13171 with the model (17 MB / 830 MB), checked by SHA-256, into
  `models/llama.cpp-split` (`SPLIT_BUILDS`); deleting the model deletes it.
- Linux shows it as "not tested with Hesper". To check first: on a 32 GB Mac, whether it fits (macOS gives
  the GPU ~21 GiB, the model takes ~19: `--n-cpu-moe 8` is a guess), then the notes bench and the speed;
  on Linux, that llama-server finds its CUDA libraries. Then set `tested` (and, on Linux, Catalog.cs).
- **To show it on the Mac** after that test: put this back in `catalog/models.json`, at the top level before
  `speech`, with the test's date in `tested` and a newer `updated` (apps keep the newest list), then `scripts/publish_catalog.sh`. No new app version needed,
  once one with this code is out (older ones ignore `notes_split`).

```json
  "notes_split": [
    {
      "id": "qwen4-35b-a3b-gguf-mac",
      "repo": "unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS",
      "name": "Qwen4 35B",
      "size_gb": 32.04,
      "min_ram_gb": 32,
      "recommended_ram_gb": 48,
      "quality": 5,
      "speed": 1,
      "license": "Apache-2.0",
      "tested": null,
      "optional": true,
      "description": "Best notes: catches more figures and risks. Takes most of a 32 GB Mac's memory while writing.",
      "descriptions": {
        "fr": "Les meilleures notes : retient plus de chiffres et de risques. Occupe l'essentiel de la mémoire d'un Mac 32 Go pendant l'écriture.",
        "es": "Las mejores notas: recoge más cifras y riesgos. Ocupa la mayor parte de la memoria de un Mac de 32 GB mientras escribe.",
        "pt": "As melhores notas: capta mais números e riscos. Ocupa a maior parte da memória de um Mac de 32 GB enquanto escreve.",
        "ja": "最良のメモ：数値やリスクをより多く拾います。32 GB の Mac では、作成中にメモリの大部分を使います。",
        "zh-Hans": "最好的笔记：数字和风险更全。在 32 GB 的 Mac 上，生成时会占用大部分内存。"
      }
    }
  ]
```

### Next: 0.7.5 on all three platforms (asked 2026-12-11)

Version 0.7.5 (pyproject, both csproj, uv.lock). New: the **notepad**, notes typed without recording (a
client visit, a call on another phone…), put in order by the engine (`hesper organize FOLDER`: topics,
decisions, open questions, to-dos; what was typed is kept as typed).

What changed for Windows (and Linux, same shared code) — **written on the Mac, not compiled there**:
- **Notepad** (AppModel.cs, Meetings.cs, app.js, app.css): a "Notes" button next to Record and "Take notes
  without recording…" in the ⋯ menu → command `newNotepad` makes a folder in the notes folder (meeting.json
  `notepad: true`, the calendar's meeting if one is on) and opens its meeting window on the "Notepad" view.
  The text is saved as it is typed (`saveNotepad` → meeting.json `my_notes` + `title`). "Organise my notes"
  (Ctrl+Enter) → job `organize` → the "Notes" view. A notepad left empty isn't listed; its folder goes at
  the next start (`Meetings.DropEmptyNotepads`). Organised notes show "What you typed" at the bottom; ⋯ →
  "Open in the notepad" / "Organise again".
- Linux CI captures a notepad page (invented notes, `HESPER_DEMO=1`).
- Already on main since 0.7.4: Windows update swap puts the old exe back if the new one can't move in;
  audio retention by the meeting's date; engine fixes (UTF-8 config, llama-server log capped, retry on a
  taken port).

Test on the PC, then release:
1. Build, 0 errors (the C# was only checked by CI).
2. Notes button → type a few lines (abbreviations, a `[ ] to-do`) → close the window → it is in the list
   (pencil icon) → open it, go on typing → Organise my notes → progress, then the notes with "What you
   typed". Change a word in the notepad, back to Notes: notes.md follows. Open the notepad and close it
   without typing: not listed, gone after a restart.
3. A recorded meeting still works end to end.
4. Release: `.\scripts\release_windows.ps1 "What's new"`, then `-Publish` (adds the exe to v0.7.5). What's new:
   ```
   - Notepad: take notes without recording (a client visit, a call on another phone…), then one click puts them in order: topics, decisions, open questions and to-dos. What you typed is kept as typed.
   - Safer updates: if the new version can't be put in place, the previous one stays
   - Old audio is deleted by the meeting's date, as set in Settings
   - Small fixes to the notes engine
   ```
5. Store: `scripts\store_windows.ps1` → MSIX **0.7.5.0**, then a Partner Center update (new package only).

### Next: 0.7.4 on all three platforms (asked 2026-12-05)

Version 0.7.4 (pyproject, both csproj, uv.lock). The history of `main` was rewritten on 2026-12-04 (invented
names in tests and comments): **a clone made before that must be re-synced** — `git fetch origin` then
`git reset --hard origin/main`, after saving any local work.

What changed for Windows (and Linux, same shared code):
- **Setup race fixed** (AppModel.cs): after a first launch, the AI models can be changed without a restart.
- **Possible to-dos**: the engine sets the doubtful to-dos apart (`notes.json` "possible", `notes.md`
  "## Possible to-dos"); the meeting page shows them folded under the to-dos, "+" adds one to the list, "×"
  drops it (app.js; C# command `possibleTodo` → `Meetings.MovePossible`). **Not compiled yet**: build it.
  With llama.cpp the band is the judge's −2.25…−1.75 (strict = −1.75 and up, as before).
- **Engine**: fewer to-dos that aren't tasks; your mic's echo of the meeting dropped (drop_speaker_echo);
  the mic leans to the meeting's language (no more translated English); caption names cut in two
  dropped; the to-do check learns from what you do with the to-dos (tuning.py, after 8 choices).
- Settings → Notes → "Check the to-dos": new help texts.

Test on the PC, then release:
1. Build (`build-cache/dn.sh build …` or the usual), 0 errors.
2. Fresh setup (or the setup screen): once "Ready", change an AI model **without restarting**.
3. A real meeting end to end (mic and the others): notes with to-dos; if "Possible to-dos (N)" shows,
   "+" moves one into the list and "×" drops it; notes.md follows (hesper render).
4. Settings → Notes: the to-do check texts.
5. Release: `.\scripts\release_windows.ps1 "What's new"`, then `-Publish` (adds the exe to v0.7.4).
6. Store: `scripts\store_windows.ps1` → MSIX **0.7.4.0**, then a Partner Center update (new package only).

### Next: 0.7.3 on all three platforms (asked 2026-11-25, Mac side done)

Prepared on the Mac. Everything builds there (`build-cache/dn.sh build …`), but **the Windows app
must be tested here before its release**: it is the first Windows build with the shared code
above, and the first on .NET 10.

What changed:
- **.NET 10** (10.0.15, supported until November 2028; .NET 8's support ended on 2026-11-10).
  Both projects target `net10.0…`; the CI uses `10.0.x`; `release_windows.ps1` now asks for a
  10.x SDK. **Install the portable .NET 10 SDK in `MeetScribe\tools\dotnet`**, beside or instead of
  the 8 one (`dotnet-install.ps1 -Channel 10.0 -InstallDir …\tools\dotnet`, or the zip from
  dotnet.microsoft.com). The only build warning, MSB3277 (WindowsBase, from WebView2.Wpf), was
  already there on .NET 8.
- **License texts inside the apps.** The exe carries the .NET runtime, the WebView2 SDK and NAudio;
  their licenses ask for their texts to travel with it. `THIRD_PARTY_LICENSES.txt` (made by
  `scripts/licenses.sh` from the restored packages; run it again when .NET, WebView2 or NAudio
  changes) is embedded, and also goes into engine.zip. Settings → About → "Third-party licenses"
  now writes it to `%LOCALAPPDATA%\Hesper\THIRD_PARTY_LICENSES.txt` and opens it (Notepad),
  instead of the GitHub page.
- PyAV 18.1.0 → 18.1.1 in uv.lock: 18.1.0 was yanked for a memory corruption when decoding audio.
- Version 0.7.3 (pyproject, both csproj, uv.lock).
- The engine's notes change (the notes pass reuses the first part's reading) is MLX only: nothing
  changes with llama.cpp.

Test on the PC, then release:
1. `uv sync --frozen` in the engine (PyAV 18.1.1), then a real meeting end to end: record (mic and
   the other people), stop, notes with speakers and to-dos.
2. Import an audio file (PyAV decodes it).
3. Settings: every pane opens. About → Third-party licenses opens the text in Notepad. Folder and
   file pickers, Show in Explorer, the Recycle Bin (delete a meeting), the hotkeys, the "mark"
   sound, keep awake while recording (`powercfg /requests` lists Hesper).
4. Outlook calendar: the meetings appear; the calendar link (ICS) still works.
5. Update: an installed 0.7.2 offers 0.7.3 once it is published. Watch the mutex point above (the
   new exe starting while the old one quits).
6. Release: `.\scripts\release_windows.ps1 "What's new"`, then `-Publish`. It adds the exe to the
   GitHub release v0.7.3, and creates that release if the Mac hasn't published yet.
