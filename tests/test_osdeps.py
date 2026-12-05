"""Windows / macOS recording path (recorder.py + osdeps), tested on any computer with a fake
microphone: no real mic, no sound, temp folder only."""
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import osdeps  # noqa: E402
import recorder  # noqa: E402


class FakeStream:
    """Stands in for sounddevice.RawInputStream: feeds 0.1 s of a quiet tone every 0.1 s."""
    def __init__(self, samplerate, channels, dtype, callback):
        self.callback, self.running = callback, False

    def __enter__(self):
        self.running = True
        threading.Thread(target=self.feed, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.running = False

    def feed(self):
        while self.running:
            self.callback(b"\x10\x00" * 1600, 1600, None, None)
            time.sleep(0.1)


class FakeSd:
    RawInputStream = FakeStream


class Recorder(unittest.TestCase):
    def setUp(self):
        self.audio = Path(tempfile.mkdtemp()) / "audio.wav"

    def test_records_until_the_stop_file_and_leaves_a_valid_wav(self):
        thread = threading.Thread(target=recorder.record, args=(self.audio, FakeSd()))
        thread.start()
        time.sleep(1.3)
        self.assertTrue(osdeps.alive_flag(self.audio).exists())   # "still recording"
        osdeps.stop_flag(self.audio).write_text("stop")
        thread.join(5)
        self.assertFalse(thread.is_alive())
        with wave.open(str(self.audio)) as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()),
                             (16000, 1, 2))
            self.assertGreater(wav.getnframes(), 16000)   # more than a second came in
        self.assertFalse(osdeps.alive_flag(self.audio).exists())
        self.assertFalse(osdeps.stop_flag(self.audio).exists())

    def test_is_recorder_elsewhere_follows_the_alive_file(self):
        saved = osdeps.IS_LINUX
        osdeps.IS_LINUX = False
        try:
            self.assertFalse(osdeps.is_recorder(123, self.audio))
            osdeps.alive_flag(self.audio).touch()
            self.assertTrue(osdeps.is_recorder(123, self.audio))
            osdeps.stop_recorder(123, self.audio)
            self.assertTrue(osdeps.stop_flag(self.audio).exists())
        finally:
            osdeps.IS_LINUX = saved

    def test_paths_per_system(self):
        self.assertTrue(str(osdeps.venv_python(Path("/x"))).endswith(
            "python.exe" if osdeps.IS_WINDOWS else "bin/python"))
        self.assertTrue(osdeps.ffmpeg())


if __name__ == "__main__":
    unittest.main()
