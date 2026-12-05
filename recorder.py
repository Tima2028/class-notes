"""Records the microphone into a .wav file: the recorder for Windows and macOS.
(Linux uses pw-record.)

    python recorder.py <audio.wav>

16 kHz mono 16-bit, what the speech model wants (~115 MB per hour). The wav header is kept
correct after every write, so a crash or power cut still leaves a playable file. While it
records it touches <audio.wav>.alive every second; it stops when <audio.wav>.stop appears
(or on Ctrl+C / terminate). On Windows it also keeps the computer from going to sleep.
"""
import queue
import signal
import sys
import time
import wave
from pathlib import Path

RATE = 16000


def keep_awake(on):
    """Windows: no sleep while recording (the screen may still turn off)."""
    if sys.platform != "win32":
        return
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(
        ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))


def record(audio, sd=None):
    """Record until the stop file appears. `sd` can be a stand-in for tests."""
    if sd is None:
        import sounddevice as sd
    audio = Path(audio)
    stop, alive = Path(str(audio) + ".stop"), Path(str(audio) + ".alive")
    stop.unlink(missing_ok=True)
    chunks = queue.Queue()
    stopping = []
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            try:
                signal.signal(getattr(signal, name), lambda *_: stopping.append(True))
            except ValueError:   # not the main thread (tests): the stop file still works
                pass

    def got(data, frames, when, status):   # runs in the audio thread: only hand over
        chunks.put(bytes(data))

    keep_awake(True)
    try:
        with wave.open(str(audio), "wb") as out, \
                sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", callback=got):
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            beat = 0.0
            while not stopping and not stop.exists():
                try:
                    out.writeframes(chunks.get(timeout=0.2))   # also fixes the header sizes
                except queue.Empty:
                    pass
                if time.time() - beat >= 1:
                    alive.touch()
                    beat = time.time()
            while not chunks.empty():   # what was still on its way
                out.writeframes(chunks.get_nowait())
    finally:
        keep_awake(False)
        alive.unlink(missing_ok=True)
        stop.unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        record(sys.argv[1])
    except Exception as exc:  # noqa: BLE001 — said in the log next to the audio
        print(f"recording failed: {exc}", flush=True)
        sys.exit(1)
