"""Tests for the simple app's notes (brain.summarize_notes_only), 2026-12-05.
Run: python3 -m unittest tests.test_simple -v

Temp folder, made-up class, fake AI: no real recordings, people, tasks or settings are touched.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import homework  # noqa: E402

CLASS = "2026-11-03_0900_biology"


class Simple(unittest.TestCase):
    PATCHED = [(brain, "ROOT"), (brain, "CLASSES"), (brain, "SETTINGS"), (brain, "VIEW_FILE"),
               (brain, "PEOPLE"), (brain, "THREADS"), (brain, "think"), (brain, "rebuild_subject_folders"),
               (homework, "add_from_summary")]

    def setUp(self):
        self.saved = [(mod, name, getattr(mod, name)) for mod, name in self.PATCHED]
        self.tmp = Path(tempfile.mkdtemp())
        brain.ROOT, brain.CLASSES = self.tmp, self.tmp / "classes"
        brain.SETTINGS, brain.VIEW_FILE = self.tmp / "settings.json", self.tmp / "view.json"
        brain.PEOPLE, brain.THREADS = self.tmp / "people.json", self.tmp / "threads.json"
        brain.SETTINGS.write_text(json.dumps({"ai": "claude", "learn": False}))
        brain.rebuild_subject_folders = lambda: None
        self.tasks = []
        homework.add_from_summary = lambda source, tasks, when: self.tasks.extend(tasks)
        folder = brain.CLASSES / CLASS
        folder.mkdir(parents=True)
        (folder / "transcript.txt").write_text("[00:01] Today: cells and the cell membrane.\n")
        (folder / "meta.json").write_text(json.dumps({"kind": "class", "from": "x"}))
        self.calls = []
        self.fail_first = None

        def fake(system, prompt, schema, timeout=0, **kw):
            self.calls.append({"system": system, "schema": schema, "timeout": timeout})
            if self.fail_first and len(self.calls) == 1:
                raise self.fail_first
            return {"subject": "Biology", "title": "Cells", "summary_md": "# Cells\n## Gist\nok",
                    "tasks": [{"title": "Read ch. 4", "kind": "homework", "subject": "Biology",
                               "due": "", "details": ""}]}
        brain.think = fake

    def tearDown(self):
        for mod, name, value in self.saved:
            setattr(mod, name, value)

    def test_simple_is_the_default_and_asks_only_for_notes(self):
        brain.summarize(CLASS)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(sorted(self.calls[0]["schema"]["properties"]),
                         ["subject", "summary_md", "tasks", "title"])
        self.assertNotIn("NAMES MATTER", self.calls[0]["system"])
        self.assertIn("## How it works", self.calls[0]["system"])
        folder = brain.CLASSES / CLASS
        self.assertIn("# Cells", (folder / "summary.md").read_text())
        meta = json.loads((folder / "meta.json").read_text())
        self.assertEqual((meta["subject"], meta["title"], meta["from"]), ("Biology", "Cells", "x"))
        self.assertEqual(self.tasks[0]["title"], "Read ch. 4")
        self.assertFalse(brain.PEOPLE.exists())      # people memory is not touched
        self.assertFalse(brain.THREADS.exists())

    def test_a_timeout_gets_one_more_try_with_more_time(self):
        self.fail_first = subprocess.TimeoutExpired("claude", 480)
        brain.summarize(CLASS)
        self.assertEqual([c["timeout"] for c in self.calls], [480, 960])

    def test_subject_moved_by_hand_is_kept(self):
        meta = brain.CLASSES / CLASS / "meta.json"
        meta.write_text(json.dumps({"subject": "Science", "subject_by_you": True}))
        brain.summarize(CLASS)
        self.assertEqual(json.loads(meta.read_text())["subject"], "Science")

    def test_full_app_uses_the_full_request(self):
        brain.VIEW_FILE.write_text(json.dumps({"simple": False}))
        self.assertFalse(brain.simple_app())
        self.calls.clear()
        try:
            brain.summarize(CLASS)
        except Exception:  # noqa: BLE001 — the fake answer is too small for the full path
            pass
        self.assertIn("people", self.calls[0]["schema"]["properties"])


if __name__ == "__main__":
    unittest.main()
