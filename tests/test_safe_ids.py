"""Recording ids from outside must never reach a delete or a write (2026-12-05 security check:
an empty id used to make forget_recording delete the whole classes/ folder).
Temp folder only: no real recordings are touched."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import control  # noqa: E402


class SafeIds(unittest.TestCase):
    def setUp(self):
        self.saved = brain.CLASSES
        self.root = Path(tempfile.mkdtemp())
        brain.CLASSES = self.root / "classes"
        self.real = brain.CLASSES / "2026-11-03_0900_biology"
        self.real.mkdir(parents=True)

    def tearDown(self):
        brain.CLASSES = self.saved

    def test_only_real_recording_names_pass(self):
        self.assertEqual(brain.recording_folder("2026-11-03_0900_biology"), self.real)
        for bad in ["", ".", "..", "../classes", "/etc", "classes", None, "2026-11-03_0900_Biology",
                    "2026-11-03_0900_biology/../..", "2026-11-04_0900_missing"]:
            self.assertIsNone(brain.recording_folder(bad), bad)

    def test_forget_with_an_empty_id_deletes_nothing(self):
        for bad in ["", ".", ".."]:
            self.assertFalse(control.forget_recording(bad))
        self.assertTrue(self.real.is_dir())
        self.assertTrue(brain.CLASSES.is_dir())

    def test_set_subject_refuses_bad_ids(self):
        self.assertFalse(control.set_subject("", "Maths"))
        self.assertFalse(control.set_subject("..", "Maths"))


if __name__ == "__main__":
    unittest.main()
