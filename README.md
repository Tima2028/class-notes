<div align="center">

<img src="icon.svg" alt="" width="72">

# Class Notes

**Record your school classes. Get notes that explain the topic. Learn it with flashcards.**

A desktop app for students: it turns a class recording into text on your own computer,
and an AI writes study notes that *teach* the topic, not just retell it.

![Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-informational)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Speech to text](https://img.shields.io/badge/speech--to--text-on%20your%20computer-orange)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

<img src="docs/screenshots/home.png" alt="Class Notes home screen with a big Start recording button and a short guide" width="760">

</div>

## Contents

- [Why](#why)
- [What it does](#what-it-does)
- [Download](#download)
- [AI modes](#ai-modes)
- [Privacy](#privacy)
- [Limits](#limits)
- [Be fair to the people you record](#be-fair-to-the-people-you-record)
- [Extras](#extras)
- [For developers](#for-developers-how-it-works-how-to-debug-what-to-improve)

## Why

In class you either listen or you write — it is hard to do both, especially when the
lesson is not in your first language. Class Notes records the class, so you can listen,
and afterwards gives you notes that explain the topic in simple English, with examples,
the key terms (with a translation) and the homework.

## What it does

**1 · Record → 2 · Text → 3 · Notes → 4 · Study**

| | |
|---|---|
| **Record** | Press **Start recording** when the class begins and **Stop** at the end. Works with the laptop lid closed, for hours. |
| **Full text** | The speech becomes text on your computer. English, Spanish and Russian are detected automatically. |
| **Notes that explain** | The AI writes: **The idea** · **How it works** (examples; in maths a formula and a worked example) · **Watch out** (what the teacher said will be on the test ⚠) · **Key terms** (with a translation) · **Homework** with dates. |
| **Every class by day** | The Classes list shows each day with its main topic, or groups by subject. **Go to date…** opens a calendar. |
| **Study** | A study guide for a whole subject, made from all its classes, plus flashcards for today. |
| **Cards** | Flashcards from the new words in your notes (one click), your own cards, or cards the AI fills in. Three games: flip cards (spaced repetition), multiple choice and a timed match game. |

<p align="center">
  <img src="docs/screenshots/notes.png" alt="Notes for a biology class: the idea, how it works, watch out" width="49%">
  <img src="docs/screenshots/cards.png" alt="Flashcard decks for Biology, AP Calculus and History" width="49%">
</p>

<sub>Screenshots use made-up example classes.</sub>

<details>
<summary><b>More: the full app</b> (Options → turn off <i>Simple app</i>)</summary>

The app starts in a **simple mode** with four tabs (Home, Classes, Study, Cards). Turning
off *Simple app* in Options brings back everything else:

- **Chat assistant:** ask "what homework is due this week?", "what did the teacher say
  about the budget?", or any study question. It searches your classes first and cites the
  date and minute. Add a photo or PDF of a worksheet and get it explained step by step.
- **Understanding checks:** after an explanation it asks 1–3 short questions you answer in
  your own words; misses become flashcards.
- **Talk:** a voice chat — speak, and it answers out loud.
- **People and Situations:** who was mentioned in class and what goes on across classes
  (projects, tests).
- **⭐ Mark a moment** while recording (Ctrl+M), **🎯 Quiz me**, and subject pages.

</details>

## Download

| | 🪟 Windows 10 / 11 | 🍎 macOS 12 or newer | 🐧 Linux |
|---|---|---|---|
| **1. Download** | [**ClassNotes-Windows.zip**](https://github.com/Tima2028/class-notes/releases/latest/download/ClassNotes-Windows.zip) | [**ClassNotes-macOS.zip**](https://github.com/Tima2028/class-notes/releases/latest/download/ClassNotes-macOS.zip) | [**ClassNotes-Linux.tar.gz**](https://github.com/Tima2028/class-notes/releases/latest/download/ClassNotes-Linux.tar.gz) |
| **2. Install** | Unzip it and double-click **Install Class Notes.bat** | Unzip it and double-click **Install Class Notes.command** | Unpack it and run `./install.sh` |
| **3. Open** | Start menu or desktop → **Class Notes** | Applications or Launchpad → **Class Notes** | App menu → **Class Notes** |

The installer checks what your computer is missing and sets everything up by itself (it
installs Python for you if needed). The first start shows a short welcome and tests your
microphone. Allow microphone access when your computer asks.

<details>
<summary><b>"Windows protected your PC" or "can't be opened" on Mac?</b></summary>

The installers are not signed by a company, so the computer asks first.
**Windows:** click **More info → Run anyway**. **Mac:** right-click the file → **Open** → **Open**.
You can read both installers first: they are short text files
([`install-windows.ps1`](install-windows.ps1), [`install-mac.sh`](install-mac.sh), [`install.sh`](install.sh)).

</details>

<details>
<summary><b>Install from a terminal instead</b></summary>

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/Tima2028/class-notes/main/install-windows.ps1 | iex
```
```bash
# macOS (Terminal)
curl -fsSL https://raw.githubusercontent.com/Tima2028/class-notes/main/install-mac.sh | bash

# Linux
git clone https://github.com/Tima2028/class-notes ~/class-notes && ~/class-notes/install.sh
```

</details>

<details>
<summary><b>What gets downloaded, and why</b></summary>

| What | Size | Why |
|---|---|---|
| The app itself | ~1 MB | — |
| Python packages (in the app's own `.venv` folder) | ~250 MB | the app window, and the speech-to-text engine |
| Speech-to-text model (on your first recording) | ~500 MB | turns speech into text **on your computer**, so your audio never has to leave it |

**Remove it:** Windows — delete `%USERPROFILE%\ClassNotes` and the shortcuts; Mac —
`bash ~/ClassNotes/install-mac.sh --uninstall`, then delete `~/ClassNotes`; Linux —
`./install.sh --uninstall`, then delete the folder.

</details>

**AI notes:** pick an AI at the bottom left of the app (see [AI modes](#ai-modes)).
Without an AI you still get the full text of every class.

## AI modes

Pick one at the bottom left of the app; change it any time. Recording and speech-to-text
are **always free** and run on your computer.

| Mode | Cost | Speed | Quality | What you need |
|---|---|---|---|---|
| **Claude plan** | Your Claude subscription | ~1 minute per class | Best | [Claude Code](https://claude.com/claude-code), logged in |
| **Claude API** | Pay per use | ~1 minute | Best | An API key from console.anthropic.com |
| **Free** | Free | ~3+ minutes per class | Good, more mistakes | [Ollama](https://ollama.com), ~2 GB disk and RAM |
| **Off** | Free | — | No notes, only the full text | Nothing |

The line under the picker tests the AI with one tiny message (never your classes) and says
`● Connected · 4 s`, or what is wrong and how to fix it.

## Privacy

- **Audio never leaves your computer.** Recordings, text and notes stay in the app's
  folder, readable only by your user account.
- In the **Claude** modes, the *text* of a class is sent to Anthropic to write the notes.
  With **Free** or **Off**, nothing leaves your computer.
- The person who made the app has no access to anything. There is no account, no
  analytics and no server.
- The AI can only write text: it cannot run commands or change your files, so nothing said
  in a recording can make it do anything.

## Limits

- **Windows and macOS are new:** everything in the simple app works there; the full app's
  voice chat (Talk) is Linux-only for now.
- **The text is not perfect:** a laptop far from the teacher mishears some words, especially
  names.
- **Needs RAM:** speech-to-text uses 1–2 GB; the free AI 2–4 GB more.
- **Takes time:** about 1 minute of waiting for every 5 minutes recorded.
- **Short recordings make thin notes:** record a whole class (30 minutes or more).

## Be fair to the people you record

Ask your teacher before recording a class, and tell classmates when you record a
conversation. In many schools and countries, recording people without permission is
not allowed.

## Extras

- **Claude API mode, speaker labels ("Speaker 1 / 2") and voice chat** (full app):
  `~/class-notes/install.sh --full`. Speaker labels and the voice also need model files in
  `models/`: `sherpa-onnx-pyannote-segmentation-3-0`, `titanet_small.onnx` and
  `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17` from the
  [sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases); for a more natural
  voice, `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin` from the
  [kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)
  into `models/kokoro/`.
- **Free AI mode:** install [Ollama](https://ollama.com), then once: `ollama pull qwen3.5:2b-q4_K_M`
  (1.9 GB).
- **Daily backup** of your notes (no audio) to `~/.local/share/class-notes/backups/`, and to
  another computer over SSH if you set Options → *Back up to my PC*:
  `cp class-notes-backup.service class-notes-backup.timer ~/.config/systemd/user/ && systemctl --user enable --now class-notes-backup.timer`
- **Update:** `cd ~/class-notes && git pull && ./install.sh`

**Try a second copy** next to an installed one (it starts empty and keeps its own files):

```bash
git clone https://github.com/Tima2028/class-notes ~/class-notes-test && cd ~/class-notes-test
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CLASSNOTE_PORT=8798 CLASSNOTE_LIBRARY=~/class-notes-test/library .venv/bin/python ui.py &
CLASSNOTE_PORT=8798 .venv/bin/python app.py
```

**Your files.** Each recording is a folder in `classes/` (`audio.ogg`, `transcript.txt`,
`summary.md`, `meta.json`). Homework and tests are in `tasks.json`, flashcards in `study/`,
settings in `settings.json`. **Never upload these:** they are your private recordings (the
`.gitignore` already keeps them out of git).

Command line, if you prefer: `python3 classnote.py start biology`, `python3 classnote.py stop`,
`python3 classnote.py list`.

---

# For developers: how it works, how to debug, what to improve

## The pieces

```
app.py  (PyQt6 window + tray)  ──HTTP──▶  ui.py  (local service, 127.0.0.1:8790,
   │                                          systemd user unit "class-notes")
   └─ voice_agent.py (talking circle,             │
      its own process, JSON over stdin)           ├─ classnote.py  record (pw-record) + speech-to-text
                                                  ├─ split.py      cut a long day into classes/breaks
                                                  ├─ voices.py     pitch, emotion hints, sounds
                                                  ├─ brain.py      every AI call: summaries, people,
                                                  │                situations, Ask, quiz (Claude / API / Ollama)
                                                  ├─ recall.py     search index: finds the right passages
                                                  │                for a question (no AI, no network)
                                                  ├─ study.py      study guides, packs, cards
                                                  ├─ homework.py   homework/tests → tasks.json
                                                  ├─ control.py    edit/forget what the app remembers
                                                  ├─ learning.py   misheard words and fixes it learned
                                                  └─ backup.py     daily notes snapshot + copy to PC (timer)
```

The window never touches files directly: it calls the service's API, so the app and the
`classnote.py` command always show the same state.

| File | Lines | What it does |
|---|---|---|
| `app.py` | ~4700 | The desktop UI: Home, Classes, Study, Options (and Chat, People, Situations in the full app) |
| `ui.py` | ~730 | The service: HTTP API, runs transcription and the automatic notes after Stop |
| `classnote.py` | ~610 | `start` / `stop` / `file` / `redo`: recording, wav repair, 30-minute chunks, Whisper, speaker separation |
| `brain.py` | ~1980 | All prompts and AI calls (Claude plan / API / Ollama); the prompts are the source of truth for the notes format |
| `homework.py` | ~50 | Homework and tests found in the notes (`tasks.json`) |
| `classes_view.py`, `classes_ui.py` | ~330 | The Classes list: by day / by subject, row text, the Go to date calendar |
| `home_guide.py` | ~50 | The Home screen guide (what the app does, what each tab is for) |
| `study.py` | ~510 | Study guide per subject, study packs, spaced-repetition review (Leitner boxes) |
| `cards.py`, `cards_ui.py` | ~1400 | The Cards tab: decks, editor, AI fill, cards from the notes' Key terms, three games |
| `recall.py` | ~440 | "Search first, then answer": a SQLite full-text index of transcripts and notes (`.recall.db`, safe to delete) |
| `checkme.py` | ~450 | Understanding checks after an explanation (full app) |
| `note_styles.py` | ~230 | Note layouts per subject type for the full app's notes |
| `split.py` | ~250 | Recordings over 60 min → one folder per class / break / conversation |
| `voice_agent.py`, `voices.py` | ~440 | Talk (voice chat) and pitch / emotion hints in transcripts |
| `control.py` | ~230 | Edit or forget what the app remembers; delete a recording and everything from it |
| `learning.py` | ~110 | Remembers misheard words ("equal and grain" → "equilibrium") |
| `backup.py` | ~150 | Daily snapshot (no audio) + optional copy to another PC over SSH |
| `osdeps.py`, `recorder.py` | ~280 | What differs between Linux, Windows and macOS; the microphone recorder for Windows and macOS |

## What happens to one recording

1. **Start** → `pw-record` writes `classes/<date>_<time>_<subject>/audio.wav`; the laptop is
   kept awake (lid can close).
2. **Stop** → `repair_wav()` fixes a cut-off file → speech-to-text 30 minutes at a time:
   `base` detects the language, then `small.en` (English) or `small` (Spanish/Russian).
3. Speaker separation (sherpa-onnx) → "Speaker 1/2…" (skipped for pieces over 75 min: not
   enough RAM) → `voices.py` adds pitch / emotion / laughter hints.
4. Over 60 minutes → `split.py` makes one folder per class / break / conversation.
5. `summarize_when_ready` (in `ui.py`) → `brain.summarize()` (simple app: `summarize_notes_only`,
   the tutor-style notes) → `summary.md`, `meta.json`
   (subject, title), and saves the homework and tests in `tasks.json` (the full app also merges
   people, situations and promises). Recordings with no speech are skipped.
6. The wav becomes `audio.ogg` to save space.

## How a question is answered (search first)

A question is answered in four steps (`brain.answer_question`):

1. `recall.sync()` brings the index up to date (one `stat()` per file; changed recordings are
   re-cut) — the index sits next to `classes/` as `.recall.db`.
2. `recall.search()` finds the best pieces (about 900 characters of transcript, or one
   section of a summary), at most 3 per recording and 8 recordings, ~16,000 characters in
   all, each labelled `[date time · subject · said at [mm:ss]]`. A short follow-up
   ("and the second one?") borrows the words of the question before it.
3. `recall.relevant_people()` / `relevant_threads()` pick only the people and situations the
   question names or the found recordings mention; `recall.recent_digest()` adds the newest
   classes in a sentence each (for "what did we do last time?").
4. One AI call with `ASK_SYSTEM + RECALL_RULES` (cite date, subject and `[mm:ss]`; say so when
   nothing was found; never guess). Typically 5–25k characters.

Quiz mode, and any case where the index cannot be used (a locked or damaged file; a damaged
one is rebuilt once), use the old send-everything way (`answer_from_everything`). An AI
error is NOT retried that way. The free (Ollama) mode and the voice circle keep their own
shorter paths. See what a question finds, without any AI call:
`python3 brain.py search "when is the photosynthesis test"`; index size: `python3 recall.py stats`.

## Debugging

**Is it running? What is it doing?**
```
systemctl --user status class-notes
curl -s http://127.0.0.1:8790/api/state      # recording, transcribing %, summarizing, error
journalctl --user -u class-notes -f          # service output
tail -f .transcribe.log .autosummary.log      # speech-to-text and summary logs
```
Check `"recording"` and `"transcribing"` in `/api/state` before restarting anything
heavy. Restarting the service during a recording is safe (`KillMode=process` keeps
`pw-record` alive).

**Common problems**

| Symptom | Look at | Fix |
|---|---|---|
| Notes say "no speech" | `ffmpeg -i classes/<x>/audio.ogg -af volumedetect -f null -` — around -91 dB means pure silence | The mic was muted (mute key or system settings). Check before class: `pactl get-source-mute @DEFAULT_SOURCE@` |
| Transcript stuck or wrong | `.transcribe.log` | `python3 classnote.py redo <folder>`; force a model with `CLASSNOTE_MODEL=small` |
| Names misheard | — | Add them in People → "Names I know" (`names.txt`), then `redo` |
| No summary | `.autosummary.log`, AI mode in Options | `python3 brain.py summarize classes/<folder>` |
| Bad answer in Ask | — | `python3 brain.py ask "your question"` to see it outside the app |
| All notes need the new format | — | `python3 brain.py rebuild` (rewrites every summary, oldest first) |
| A layout looks wrong | — | `QT_QPA_PLATFORM=offscreen python3 app.py --shot out.png <tab>` saves a picture |

**Testing without touching real data.** Never test on `classes/` or the `.json` memory files.
Import the modules and point their paths at a temp folder (`brain.CLASSES`, `brain.PEOPLE`,
`brain.THREADS`, `brain.ASKS`, `study.STUDY`, `homework.TASKS`, `classnote.CLASSES` …), or run
a second service on another port: `ThreadingHTTPServer(("127.0.0.1", 8797), ui.Handler)`.
Fake the AI by replacing `brain.think` with a function that returns schema-shaped JSON.
Voice tests: `CLASSNOTE_VOICE_MUTE=1` (makes the sound, doesn't play it) and
`CLASSNOTE_VOICE_MIC=<file.raw>` (16 kHz mono s16, used instead of the microphone).

**Settings you can tune**

| Where | What |
|---|---|
| `CLASSNOTE_MODEL` | force a Whisper model (`base`, `small`, `small.en`, `medium`…) |
| `CLASSNOTE_VOICE_THRESHOLD` | speaker separation: higher = fewer speakers (default 0.9) |
| `classnote.py` `CHUNK_MINUTES` | how much audio is transcribed at once (RAM) |
| `split.py` `SPLIT_MINUTES` | recordings longer than this get split (60) |
| `brain.py` `LOCAL_MODEL`, `LOCAL_CONTEXT` | the free model and how much it reads |

**API (all on 127.0.0.1:8790; POSTs need the header `x-classnote: 1`)**
`/api/state`, `/api/start`, `/api/stop`, `/api/mark`, `/api/class/<folder>`,
`/api/summarize`, `/api/rebuild`, `/api/ask`, `/api/asks`, `/api/people`, `/api/threads`,
`/api/tasks`, `/api/promises`, `/api/control`, `/api/fixword`, `/api/names`,
`/api/settings`, `/api/level`, `/api/study/*`, `/api/lesson`, `/api/backup`,
`/api/warm`.

## Known problems and limits

- **A muted mic is only noticed after Stop.** A whole silent class comes out as "no speech".
- **Speaker labels are per recording** ("Speaker 1" is not the same person next class), and
  speaker separation is skipped for any piece over 75 minutes (it ran out of memory on a
  7 GB laptop). No voiceprints are stored, on purpose.
- **Far-away microphone** (back of a big room) → many "(unclear in recording)" parts.
- **Free AI mode** is slower (a summary takes ~3 minutes) and simpler; small models can
  invent things.
- **Emotion hints are weak:** tone comes from the words; SenseVoice doesn't know Spanish or
  Russian.
- **Per system:** Linux records with `pw-record` and runs the service with systemd; Windows and
  macOS record with `recorder.py` (PortAudio) and the app starts the service itself (`osdeps.py`).
- **`app.py` is one ~4700-line file**, which makes it hard to change safely.
- **Search matches words, not meaning.** `recall.py` finds pieces that share words with the
  question (stems, any accents, English/Spanish/Russian). "What did he say about money?"
  will not find a piece that only says "dollars". Idea: add a small embedding model next
  to it (RAM is the limit on this laptop).
- **Tests:** `python3 -m unittest discover -s tests` (188 tests: notes, Classes list, Home,
  Cards, search, understanding checks, safe ids, AI errors). They use a temp folder and a
  fake AI and never touch real data.

## Ideas for improving it

- Split `app.py` into modules (recorder, chat, notes tabs, study, options).
- Grow `tests/` (the temp-folder and fake-AI setup above) to the rest of the app.
- An `install.sh`, then Windows and macOS support.
- Send long recordings to a stronger computer's GPU for faster, more accurate transcripts.
- Practice tests made by the AI from a subject's notes (the Study tab can already show them).

## Contributing

Issues and pull requests are welcome. Please run the tests before sending a change, and
never include real recordings or notes in an issue — use made-up examples.

## License

[MIT](LICENSE)
