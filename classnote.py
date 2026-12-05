#!/usr/bin/env python3
"""Record a class and turn it into text, all on this laptop.

    classnote start [subject]   start recording from the microphone
    classnote stop              stop, then turn the recording into text
    classnote file AUDIO [subject]   use a recording made elsewhere (e.g. a phone)
    classnote redo [name]       make the text again for a class (newest if no name)
    classnote status            is it recording? how long?
    classnote list              past classes

Each class gets a folder: ~/class-notes/classes/2026-10-01_1130_biology/
with audio.ogg (small) and transcript.txt. Then ask Claude: "summarize my last class".
"""
import datetime as dt
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import osdeps

ROOT = Path(__file__).resolve().parent
RATE_HZ = 16000
CLASSES = ROOT / "classes"
STATE = ROOT / ".recording.json"
VENV_PY = osdeps.venv_python(ROOT)
THRESHOLD = float(os.environ.get("CLASSNOTE_VOICE_THRESHOLD", "0.9"))  # higher = fewer speakers
MODEL = os.environ.get("CLASSNOTE_MODEL", "")   # empty = pick by language (see pick_model)
NAMES = ROOT / "names.txt"                       # names the user typed in, one per line
MAX_SPEAKER_MINUTES = 75                         # longer recordings run out of memory


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "class"


def new_folder(subject):
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    folder, n = CLASSES / f"{stamp}_{slug(subject)}", 2
    CLASSES.mkdir(parents=True, exist_ok=True)
    # never reuse a folder: a second recording in the same minute would overwrite the
    # first one's audio.wav while it is still being turned into text
    while True:
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            folder, n = CLASSES / f"{stamp}_{slug(subject)}-{n}", n + 1


def read_state():
    """The .recording.json dict, or None when it is missing or damaged."""
    try:
        state = json.loads(STATE.read_text())
        int(state["pid"]), state["folder"], float(state["started"])
        return state
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_recorder(pid, audio=None):
    """True when our recorder still runs (see osdeps.is_recorder)."""
    return osdeps.is_recorder(pid, audio)


def recording():
    """Return the state dict if a recording is really running, else None."""
    state = read_state()
    return state if state and is_recorder(
        state["pid"], Path(state["folder"]) / "audio.wav") else None


def interrupted():
    """The folder of a recording that died without Stop (mic unplugged, PipeWire restart,
    out of memory, reboot), or None. Clears the leftover state file."""
    if not STATE.exists() or recording():
        return None
    state = read_state()
    STATE.unlink(missing_ok=True)
    folder = Path(state["folder"]) if state else None
    if folder and (folder / "audio.wav").exists() and not (folder / "transcript.txt").exists():
        return folder
    return None


def notify(text):
    osdeps.notify(text)


def keep_awake(pid):
    """Block sleep (also on lid close) for as long as the recorder process lives."""
    osdeps.keep_awake(pid)


def cmd_start(subject):
    if recording():
        sys.exit("already recording — run: classnote stop")
    folder = new_folder(subject)
    audio = folder / "audio.wav"
    # 16 kHz mono is what the speech model wants: ~115 MB per hour
    proc = osdeps.start_recorder(audio)
    time.sleep(1.0 if osdeps.IS_LINUX else 2.5)   # recorder.py needs a moment to open the mic
    if proc.poll() is not None:
        shutil.rmtree(folder, ignore_errors=True)   # no empty class folder left behind
        sys.exit("could not start the microphone recording")
    keep_awake(proc.pid)
    tmp = STATE.with_suffix(".tmp")   # written whole, then renamed: never half a file
    tmp.write_text(json.dumps({"pid": proc.pid, "folder": str(folder),
                               "started": time.time()}))
    tmp.replace(STATE)
    print(f"🔴 recording: {subject}\n   stop with: classnote stop")
    notify(f"Recording started: {subject}")


def cmd_stop(later=False):
    state = recording()
    if not state:
        STATE.unlink(missing_ok=True)
        sys.exit("not recording")
    audio = Path(state["folder"]) / "audio.wav"
    osdeps.stop_recorder(state["pid"], audio)
    for _ in range(100):   # up to 10 s, so the wav header is final before transcribing
        if not is_recorder(state["pid"], audio):
            break
        time.sleep(0.1)
    STATE.unlink(missing_ok=True)
    folder = Path(state["folder"])
    minutes = (time.time() - state["started"]) / 60
    print(f"⏹ stopped after {minutes:.0f} min")
    if later:   # another recording is still being turned into text; the page queues this one
        return
    transcribe(folder)


def cmd_file(path, subject):
    source = Path(path).expanduser()
    if not source.exists():
        sys.exit(f"no such file: {source}")
    folder = new_folder(subject)
    audio = folder / "audio.wav"
    subprocess.run([osdeps.ffmpeg(), "-v", "error", "-y", "-i", str(source),
                    "-ac", "1", "-ar", "16000", str(audio)], check=True)
    transcribe(folder)


def repair_wav(path):
    """Fix the header of a wav whose recording was cut off (laptop died, recorder killed).

    pw-record writes the sizes into the header only when it stops cleanly; otherwise the
    header says "0 bytes of sound" and nothing can read the hours of audio behind it.
    Returns True if the header was rewritten."""
    import struct
    size = path.stat().st_size
    with open(path, "r+b") as handle:
        head = handle.read(12)
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            return False
        offset = 12
        while offset + 8 <= size:
            handle.seek(offset)
            chunk_id, chunk_size = struct.unpack("<4sI", handle.read(8))
            if chunk_id == b"data":
                real = size - offset - 8
                # only a header that was never finished: 0, "unknown" or past the end.
                # A valid file (odd size, more chunks after the sound) is left alone.
                if chunk_size not in (0, 0xFFFFFFFF) and chunk_size <= real:
                    return False
                handle.seek(12)
                fmt = handle.read(24)   # whole frames only: block align from the fmt chunk
                align = struct.unpack("<H", fmt[20:22])[0] if fmt[:4] == b"fmt " else 2
                real = min(real, 0xFFFFFFFF)
                riff = min(size - 8, 0xFFFFFFFF)
                handle.seek(offset + 4)
                handle.write(struct.pack("<I", real - real % max(align, 1)))
                handle.seek(4)
                handle.write(struct.pack("<I", riff))
                return True
            offset += 8 + chunk_size + chunk_size % 2
    return False


def wav_seconds(path):
    import wave
    with wave.open(str(path), "rb") as wav:
        return wav.getnframes() / wav.getframerate()


def load_wav_part(path, start, seconds):
    """Just [start, start+seconds) of a 16 kHz mono wav, so a 7-hour day never has to
    sit in memory at once."""
    import wave

    import numpy as np
    with wave.open(str(path), "rb") as wav:
        rate, width = wav.getframerate(), wav.getsampwidth()
        if rate != 16000 or wav.getnchannels() != 1 or width != 2:
            sys.exit(f"{path} is not 16 kHz 16-bit mono")
        first = min(int(start * rate), wav.getnframes())
        wav.setpos(first)
        raw = wav.readframes(int(seconds * rate))
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def quiet_cut(path, near, window=60, after=0.0):
    """The quietest half second in the last `window` seconds before `near` (never before
    `after`) — a place to cut the audio between two words rather than through one."""
    import numpy as np
    start = max(after, near - window)
    samples = load_wav_part(path, start, near - start)
    step = RATE_HZ // 2
    if len(samples) < step * 2:
        return near
    blocks = samples[: len(samples) // step * step].reshape(-1, step)
    loudness = np.sqrt((blocks ** 2).mean(axis=1))
    return start + float(np.argmin(loudness)) * 0.5 + 0.25


CHUNK_MINUTES = 30   # long recordings are turned into text this many minutes at a time


def compress(audio):
    """Keep a small copy for re-listening (~11 MB per hour) and drop the big wav."""
    small = audio.with_suffix(".ogg")
    done = subprocess.run([osdeps.ffmpeg(), "-v", "error", "-y", "-i", str(audio),
                           "-c:a", "libopus", "-b:a", "24k", str(small)], check=False)
    if done.returncode == 0 and small.exists() and small.stat().st_size > 0:
        audio.unlink()


def find_speakers(samples):
    """Who spoke when: list of (start, end, speaker_number). Empty if unavailable."""
    seg = ROOT / "models" / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx"
    emb = ROOT / "models" / "titanet_small.onnx"
    if not (seg.exists() and emb.exists()):
        return []
    import sherpa_onnx
    config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg)),
            num_threads=4),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(emb), num_threads=4),
        # unknown number of speakers; a higher threshold merges similar voices
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=THRESHOLD),
        min_duration_on=0.3, min_duration_off=0.5)
    diarizer = sherpa_onnx.OfflineSpeakerDiarization(config)

    def progress(done, total):
        print(f"\r   voices {done / max(total, 1) * 100:3.0f}%", end="", flush=True)
        return 0

    result = diarizer.process(samples, callback=progress).sort_by_start_time()
    turns = [(r.start, r.end, r.speaker) for r in result]
    # A far-off classroom mic splits voices into many tiny groups. Keep the voices that
    # really talk; short fragments become one "other" speaker (-1) instead of 20 fake ones.
    total = {}
    for start, end, speaker in turns:
        total[speaker] = total.get(speaker, 0.0) + end - start
    floor = max(20.0, 0.03 * sum(total.values()))
    return [(start, end, speaker if total[speaker] >= floor else -1)
            for start, end, speaker in turns]


def speaker_at(turns, start, end):
    """The speaker who talks most during [start, end], or None."""
    overlap = {}
    for turn_start, turn_end, speaker in turns:
        shared = min(end, turn_end) - max(start, turn_start)
        if shared > 0:
            overlap[speaker] = overlap.get(speaker, 0.0) + shared
    return max(overlap, key=overlap.get) if overlap else None


def write_transcript(out, header, lines, turns=(), extras=None):
    """extras (from voices.py): {"pitch": {speaker: Hz}, "tags": {line index: label},
    "sounds": [(seconds, label)]} — how the voices sounded and what else was heard."""
    extras = extras or {}
    # number speakers 1, 2, 3… in the order they first talk
    order, rows = {}, []
    for index, (start, end, text) in enumerate(lines):
        who = speaker_at(turns, start, end) if turns else None
        if who == -1:
            who = "?"
        elif who is not None:
            who = order.setdefault(who, len(order) + 1)
        label = "Other voice: " if who == "?" else f"Speaker {who}: " if who else ""
        tag = extras.get("tags", {}).get(index)
        rows.append((start, f"{label}{text}" + (f"  ({tag})" if tag else "")))
    rows += [(at, f"({label})") for at, label in extras.get("sounds", [])]
    rows.sort(key=lambda row: row[0])
    with out.open("w") as handle:
        handle.write(header.replace("{speakers}", str(len(order))))
        if extras.get("pitch"):
            import voices
            for raw, number in sorted(order.items(), key=lambda item: item[1]):
                if raw in extras["pitch"]:
                    handle.write(f"# Speaker {number}: "
                                 f"{voices.describe_pitch(extras['pitch'][raw])}\n")
            handle.write("# (voice, emotion and sound labels are guesses from the sound, "
                         "often wrong on far-away audio)\n\n")
        for start, text in rows:
            stamp = f"{int(start // 60):02d}:{int(start % 60):02d}"
            handle.write(f"[{stamp}] {text}\n")


def known_names():
    """Names from names.txt (the part before any ' - ' note), for spelling them right."""
    if not NAMES.exists():
        return []
    names = []
    for line in NAMES.read_text().splitlines():
        name = line.split(" - ")[0].split(":")[0].strip()
        if name and not name.startswith("#"):
            names.append(name)
    return names[:60]


LANGUAGES = ("en", "es", "ru")   # the languages recordings can be in


def pick_model(samples):
    """(model name, language, mixed). English gets the English-only model, which hears
    words and names better. Spanish and Russian get the multilingual model of the same
    size, with switching between languages allowed (a Spanish class has English in it)."""
    from faster_whisper import WhisperModel
    if MODEL:
        return MODEL, None, False
    detector = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=THREADS)
    _lang, _prob, scores = detector.detect_language(
        samples[:RATE_HZ * 600], vad_filter=True, language_detection_segments=4)
    del detector
    scores = dict(scores or [])
    language = max(LANGUAGES, key=lambda code: scores.get(code, 0.0))
    if language == "en":
        return "small.en", "en", False
    return "small", language, True


QUIET_DB = -58   # below this a minute counts as "almost silent" (a muted mic is ~ -90)


def health(folder):
    """Look at how the recording went and keep it in health.json: loudness per minute and
    the long quiet stretches (a muted or unplugged mic). Read a minute at a time."""
    import numpy as np
    audio = folder / "audio.wav"
    total = wav_seconds(audio)
    db = []
    for minute in range(int(total // 60) + 1):
        piece = load_wav_part(audio, minute * 60, 60)
        if len(piece) >= RATE_HZ:   # ignore a last stub under a second
            rms = float(np.sqrt(np.mean(piece ** 2)))
            db.append(20 * np.log10(rms) if rms > 1e-5 else -100.0)
    quiet, begin = [], None
    for i, level in enumerate(db + [0.0]):   # the sentinel closes a stretch at the end
        if level < QUIET_DB and begin is None:
            begin = i
        elif level >= QUIET_DB and begin is not None:
            if i - begin >= 5:
                quiet.append([begin, i])
            begin = None
    quiet_min = sum(b - a for a, b in quiet)
    out = {"minutes": len(db), "quiet_stretches": quiet, "quiet_minutes": quiet_min,
           "loudest_db": round(max(db), 1) if db else None, "text": ""}
    if quiet:
        spans = ", ".join(f"minutes {a}–{b}" if b - a > 1 else f"minute {a}" for a, b in quiet[:3])
        out["text"] = (f"🎙 Recording check: {spans} {'were' if len(quiet) > 1 or quiet[0][1] - quiet[0][0] > 1 else 'was'} "
                       f"almost silent ({quiet_min} of {len(db)} min). The mic may have been muted "
                       "or far from the speaker, so notes may miss that part.")
    (folder / "health.json").write_text(json.dumps(out, indent=2) + "\n")
    return out


def transcribe(folder):
    audio = folder / "audio.wav"
    if not audio.exists():
        sys.exit("the recording is empty — was the microphone muted?")
    if audio.stat().st_size < 20000:
        # under a second of sound: still leave a transcript, so it is not "waiting" forever
        (folder / "transcript.txt").write_text("(No speech was heard in this recording.)\n")
        print("the recording is empty — was the microphone muted?")
        return
    if repair_wav(audio):
        print("🔧 the recording was cut off before it was finished — repaired it")
    try:
        health(folder)   # plain facts about the recording; never stops the transcription
    except Exception as exc:  # noqa: BLE001
        print(f"(recording check skipped: {exc})")
    keep_awake(os.getpid())  # closing the lid must not pause this half-way
    from faster_whisper import WhisperModel

    import split
    total = wav_seconds(audio)
    name, language, mixed = pick_model(load_wav_part(audio, 0, 600))
    print(f"📝 turning speech into text (model: {name}) — this is slow on the laptop…")
    model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=THREADS)
    # short of memory: 1 guess per sentence instead of 5 — about twice as fast, so the
    # notes don't wait an hour behind a swapping laptop
    free = free_mb()
    beams = 1 if free < MIN_FREE_MB else 5
    if beams == 1:
        print(f"   (fast mode: only {free} MB of memory free)")
    import learning
    names = known_names() + [w for w in learning.hotwords() if w not in known_names()]
    out = folder / "transcript.txt"
    header = ""
    lines = []
    # one piece at a time, cut at a quiet moment, so memory stays flat on a long day
    start = 0.0
    while start < total - 0.5:
        piece = CHUNK_MINUTES * 60
        end = total if total - start <= piece * 1.2 else \
            quiet_cut(audio, start + piece, window=min(60, piece / 2), after=start + piece / 2)
        samples = load_wav_part(audio, start, end - start)
        segments, info = model.transcribe(
            samples, vad_filter=True, beam_size=beams, language=language or None,
            condition_on_previous_text=False,  # stops "I'm not here" x20 loops on noisy audio
            multilingual=mixed, hotwords=", ".join(names) if names else None)
        language = language or info.language
        header = f"# language: {info.language}  length: {total / 60:.0f} min\n\n"
        for segment in segments:
            lines.append((start + segment.start, start + segment.end, segment.text.strip()))
            write_transcript(out, header, lines)  # readable while it is still working
            done = min(100, (start + segment.end) / max(total, 1) * 100)
            print(f"\r   {done:3.0f}%", end="", flush=True)
        start = end
    del model
    if not lines:
        # silence or a very short test: still leave a transcript so it is not "waiting" forever
        out.write_text(header + "(No speech was heard in this recording.)\n")
        compress(audio)
        print(f"\n✅ {out}\n   no speech was heard")
        return

    if total > split.SPLIT_MINUTES * 60:
        print(f"\n✂️ {total / 60:.0f} minutes is a long recording — finding where each class "
              "starts and ends…")
        parts = split.split(folder, lines, total, write_transcript, header)
        if parts:
            for child, child_lines in parts:
                print(f"\n— {child.name}")
                child_header = (child / "transcript.txt").read_text(errors="replace")
                child_header = child_header[: child_header.index("\n\n") + 2]
                label_voices(child, child_lines, child_header)
                compress(child / "audio.wav")
            compress(audio)
            print(f"\n✅ split into {len(parts)} recording(s)")
            notify(f"Your {total / 60:.0f}-minute recording was split into {len(parts)} parts")
            return
        # no part had enough speech to stand alone: it stays one normal recording
        print("\n   no part had enough speech on its own — keeping it as one recording")

    label_voices(folder, lines, header)
    compress(audio)
    print(f"\n✅ {out}\n   now ask Claude: summarize my last class")
    notify("Transcript ready — ask Claude to summarize your last class")


MIN_FREE_MB = 1500   # below this the emotion model swaps and takes many minutes


def free_mb():
    return osdeps.free_mb()


THREADS = max(1, min(6, os.cpu_count() or 4))   # all the laptop's cores, not just 4


def skip_emotions():
    """Why to skip the slow emotion/laughter model now ("" = run it): "Tone of voice" is
    off in Options, or the laptop has too little free memory (the notes come much faster;
    raised voices are still marked from loudness)."""
    try:
        saved = json.loads((ROOT / "settings.json").read_text())
        if isinstance(saved, dict) and saved.get("tone") is False:
            return "Tone of voice is off in Options"
    except (OSError, ValueError):
        pass
    free = free_mb()
    if free < MIN_FREE_MB:
        return f"only {free} MB of memory free, so the notes come faster"
    return ""


def label_voices(folder, lines, header):
    """Who spoke, and how it sounded. The text is already safe on disk, so a failure
    here only loses the labels."""
    out = folder / "transcript.txt"
    seconds = wav_seconds(folder / "audio.wav")
    if seconds > MAX_SPEAKER_MINUTES * 60:
        print(f"   (speaker labels skipped: one piece over {MAX_SPEAKER_MINUTES} min is too big "
              "for this laptop's memory)")
        return
    samples = load_wav_part(folder / "audio.wav", 0, seconds)
    turns = []
    try:
        print("\n🗣 working out who is speaking…")   # \n: after a "45%" progress line
        turns = find_speakers(samples)   # kept even in fast mode
        if turns:
            header = header.rstrip("\n") + "  speakers: {speakers}\n\n"
            write_transcript(out, header, lines, turns)
    except Exception as exc:  # noqa: BLE001
        turns = []
        print(f"\n   (could not label speakers: {exc})")
    try:
        print("\n🎭 listening to how it sounded (voices, emotions, laughter)…")
        import voices
        extras = {"pitch": voices.speaker_pitch(samples, turns) if turns else {}}
        why_not = skip_emotions()
        if why_not:   # the emotion model is the slow part: on a full laptop it took 11+ min
            print(f"   (emotions and laughter skipped: {why_not})")
            extras["tags"], extras["sounds"] = {}, []
        else:
            extras["tags"], extras["sounds"] = voices.tag_sounds(
                samples, lines,
                progress=lambda part: print(f"\r   sounds {part * 100:3.0f}%", end="",
                                            flush=True))
        for index, level in voices.line_loudness(samples, lines).items():
            old = extras["tags"].get(index)
            extras["tags"][index] = f"{old}, {level}" if old else level
        write_transcript(out, header, lines, turns, extras)
    except Exception as exc:  # noqa: BLE001
        print(f"\n   (could not analyse the sound: {exc})")


def cmd_redo(name):
    """Make the text again for a class that only has the small audio.ogg left."""
    folders = sorted(f for f in CLASSES.iterdir() if f.is_dir()) if CLASSES.exists() else []
    # the exact name first, then one that starts with it ("2026-10-07_1244" is the day,
    # not its part "..._spanish"); several matches -> ask instead of guessing
    matches = [f for f in folders if f.name == name] if name else folders[-1:]
    matches = matches or [f for f in folders if f.name.startswith(name)]
    if not matches:
        sys.exit("no such class — see: classnote list")
    if len(matches) > 1:
        sys.exit("which one? " + ", ".join(f.name for f in matches))
    folder = matches[0]
    wav, ogg = folder / "audio.wav", folder / "audio.ogg"
    if not wav.exists():
        if not ogg.exists():
            sys.exit(f"{folder.name} has no audio left")
        subprocess.run([osdeps.ffmpeg(), "-v", "error", "-y", "-i", str(ogg),
                        "-ac", "1", "-ar", "16000", str(wav)], check=True)
    transcribe(folder)


def cmd_status():
    state = recording()
    if state:
        print(f"🔴 recording for {(time.time() - state['started']) / 60:.0f} min "
              f"-> {state['folder']}")
    else:
        print("not recording")


def cmd_list():
    if not CLASSES.exists():
        print("no classes yet")
        return
    for folder in sorted(CLASSES.iterdir()):
        marks = ("T" if (folder / "transcript.txt").exists() else "-") + \
                ("S" if (folder / "summary.md").exists() else "-")
        print(f"  [{marks}] {folder.name}")
    print("\n  T = transcript ready, S = summary written")


def main():
    # re-exec inside the venv so faster-whisper is importable
    if VENV_PY.exists() and Path(sys.prefix) != ROOT / ".venv":
        if osdeps.IS_WINDOWS:   # execv on Windows would end this process early: wait instead
            sys.exit(subprocess.run([str(VENV_PY), __file__, *sys.argv[1:]]).returncode)
        os.execv(str(VENV_PY), [str(VENV_PY), __file__, *sys.argv[1:]])
    args = sys.argv[1:]
    command = args[0] if args else "help"
    if command == "start":
        cmd_start(" ".join(args[1:]) or "class")
    elif command == "stop":
        cmd_stop(later="--later" in args)
    elif command == "file" and len(args) >= 2:
        cmd_file(args[1], " ".join(args[2:]) or "class")
    elif command == "redo":
        cmd_redo(args[1] if len(args) > 1 else "")
    elif command == "status":
        cmd_status()
    elif command == "list":
        cmd_list()
    else:
        print(__doc__)


if __name__ == "__main__":
    import os
    os.umask(0o077)   # recordings, notes and keys: readable only by you, also on shared PCs
    main()
