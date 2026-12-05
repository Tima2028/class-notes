"""What the voices and sounds were like — things the plain text loses.

- pitch: is a speaker's voice low or high (a hint at male/female, never a fact)
- emotion hints from the sound of the voice (SenseVoice): happy, sad, angry…
- sounds: laughter, applause, music, coughing

All of it runs on the laptop. All of it is a hint: a far-away classroom microphone makes
these models guess wrong often, so the labels are worded as "likely" and kept sparse.
"""
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
SENSE = ROOT / "models" / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
RATE = 16000

EMOTIONS = {"HAPPY": "happy", "SAD": "sad", "ANGRY": "angry", "FEARFUL": "afraid",
            "DISGUSTED": "disgusted", "SURPRISED": "surprised"}
SOUNDS = {"Laughter": "laughter", "Applause": "applause", "BGM": "music",
          "Cry": "crying", "Cough": "coughing", "Sneeze": "sneeze"}


# --- pitch -------------------------------------------------------------------

def _pitch_of_frame(frame):
    """Fundamental frequency of one 40 ms frame in Hz, or None if it is not voiced."""
    frame = frame - frame.mean()
    energy = float(np.dot(frame, frame))
    if energy < 1e-4 * len(frame):          # too quiet to be a voice
        return None
    spectrum = np.fft.rfft(frame, 2 * len(frame))
    corr = np.fft.irfft(spectrum * np.conj(spectrum))[:len(frame)]
    low, high = RATE // 400, RATE // 70     # search 70–400 Hz
    lag = low + int(np.argmax(corr[low:high]))
    if corr[lag] < 0.45 * corr[0]:          # weak repetition = noise or a consonant
        return None
    return RATE / lag


def speaker_pitch(samples, turns, max_seconds=90):
    """Median voice pitch per speaker: {speaker: Hz}. Uses up to 90 s of each voice."""
    result = {}
    for speaker in sorted({s for _, _, s in turns if s != -1}):
        pitches, used = [], 0.0
        for start, end, who in turns:
            if who != speaker or used >= max_seconds:
                continue
            piece = samples[int(start * RATE):int(end * RATE)]
            used += len(piece) / RATE
            for at in range(0, len(piece) - 640, 320):
                pitch = _pitch_of_frame(piece[at:at + 640])
                if pitch:
                    pitches.append(pitch)
        if len(pitches) >= 25:
            result[speaker] = float(np.median(pitches))
    return result


def describe_pitch(hertz):
    # adult men are mostly 85–155 Hz, adult women 165–255 Hz; the gap between is unclear,
    # and teenagers' voices do not follow the rule well
    if hertz < 150:
        return f"low voice, likely male (~{hertz:.0f} Hz)"
    if hertz > 175:
        return f"high voice, likely female (~{hertz:.0f} Hz)"
    return f"mid voice, male or female unclear (~{hertz:.0f} Hz)"


# --- emotion and sounds ---------------------------------------------------------

def _recognizer():
    import sherpa_onnx
    return sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(SENSE / "model.int8.onnx"), tokens=str(SENSE / "tokens.txt"),
        num_threads=4, use_itn=False, language="auto")


def _listen(recognizer, piece):
    stream = recognizer.create_stream()
    stream.accept_waveform(RATE, piece)
    recognizer.decode_stream(stream)
    result = stream.result
    return result.emotion.strip("<|>"), result.event.strip("<|>")


def tag_sounds(samples, lines, progress=None, max_windows=1500):
    """Return (tags, sounds).

    tags:   {line index: "happy" | "laughter" | "happy, laughter"} for spoken lines
    sounds: [(seconds, "laughter")] heard in the gaps where nobody was transcribed
    """
    if not (SENSE / "model.int8.onnx").exists():
        return {}, []
    recognizer = _recognizer()

    # spoken lines, grouped into windows of at most ~12 s
    windows, current = [], []
    for index, (start, end, _text) in enumerate(lines):
        if current and end - lines[current[0]][0] > 12:
            windows.append(("speech", current))
            current = []
        current.append(index)
    if current:
        windows.append(("speech", current))
    # gaps of 4 s or more between lines, in 8 s steps (laughter, applause, music live here)
    previous_end = 0.0
    for start, end, _text in list(lines) + [(len(samples) / RATE, 0, "")]:
        at = previous_end
        while start - at >= 4:
            windows.append(("gap", (at, min(at + 8, start))))
            at += 8
        previous_end = max(previous_end, end)
    if len(windows) > max_windows:           # a whole-day recording: sample evenly
        step = len(windows) / max_windows
        windows = [windows[int(i * step)] for i in range(max_windows)]

    tags, sounds = {}, []
    for count, (kind, what) in enumerate(windows):
        if kind == "speech":
            start, end = lines[what[0]][0], lines[what[-1]][1]
        else:
            start, end = what
        piece = samples[int(start * RATE):int(end * RATE)]
        if len(piece) < RATE // 2:
            continue
        emotion, event = _listen(recognizer, piece)
        if kind == "speech":
            found = [label for label in (EMOTIONS.get(emotion), SOUNDS.get(event)) if label]
            if found:
                tags[what[0]] = ", ".join(found)   # mark where the window starts
        elif event in SOUNDS and float(np.abs(piece).mean()) > 0.004:
            sounds.append((start, SOUNDS[event]))
        if progress and count % 10 == 0:
            progress(count / len(windows))
    if progress:   # updates come every 10th window, so say "done" at the end
        progress(1.0)
    # one laughter note per stretch, not one every 8 seconds
    merged = []
    for at, label in sounds:
        if merged and merged[-1][1] == label and at - merged[-1][0] < 30:
            continue
        merged.append((at, label))
    return tags, merged


# --- loudness ----------------------------------------------------------------------

def line_loudness(samples, lines):
    """{line index: "raised voice" | "shouting" | "very quiet"} — each line compared with
    how loud speech normally is in THIS recording, so a far-away mic doesn't matter.
    Works for every language (SenseVoice's emotions don't know Spanish or Russian)."""
    levels = []
    for start, end, _text in lines:
        piece = samples[int(start * RATE):int(end * RATE)]
        if len(piece) < RATE // 2:
            levels.append(None)
            continue
        # the loudest half-second inside the line: a shouted word, not the line's average
        step = RATE // 2
        blocks = piece[: len(piece) // step * step].reshape(-1, step)
        loud = float(np.sqrt((blocks ** 2).mean(axis=1)).max())
        levels.append(20 * np.log10(loud + 1e-9))
    known = [level for level in levels if level is not None]
    if len(known) < 20:
        return {}
    normal = float(np.median(known))
    tags = {}
    for index, level in enumerate(levels):
        if level is None:
            continue
        if level > normal + 14:
            tags[index] = "shouting"
        elif level > normal + 8:
            tags[index] = "raised voice"
        elif level < normal - 14:
            tags[index] = "very quiet"
    return tags
