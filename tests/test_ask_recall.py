"""Tests for the search-first Ask (brain.answer_question + recall.py).
Run: python3 -m unittest tests.test_ask_recall -v

Everything happens in a temp folder with made-up classes and a fake AI: no real recordings,
chat, settings or index are read or written, and no model is called.
"""
import json
import random
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import checkme  # noqa: E402
import recall  # noqa: E402
from tests.test_recall import make  # noqa: E402

TARGET = "2026-11-03_0900_biology"


class Fake:
    """Replaces brain.think: records every call, answers with a fixed text."""

    def __init__(self):
        self.calls, self.error = [], None

    def __call__(self, system, prompt, schema, timeout=0, **kw):
        self.calls.append({"system": system, "prompt": prompt, "schema": schema,
                           "timeout": timeout})
        if self.error:
            raise self.error
        return "plain answer" if schema is None else {"answer_md": "the answer"}


def filler(rng, n, tag):
    words = [f"{tag}w{rng.randrange(5000)}" for _ in range(n)]
    return [" ".join(words[i:i + 12]) for i in range(0, n, 12)]


class Base(unittest.TestCase):
    PATCHED = [(checkme, "FILE"), (brain, "ASKS"), (brain, "SETTINGS"), (brain, "CLASSES"),
               (brain, "PEOPLE"), (brain, "THREADS"), (brain, "think"), (brain, "task_list"),
               (recall, "DB")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saved = [(m, n, getattr(m, n)) for m, n in self.PATCHED]
        checkme.FILE = root / "understanding.json"
        brain.ASKS = root / "asks.json"
        brain.SETTINGS = root / "settings.json"
        brain.SETTINGS.write_text(json.dumps({"ai": "claude"}))
        brain.CLASSES = root / "classes"
        brain.CLASSES.mkdir()
        brain.PEOPLE = root / "people.json"
        brain.THREADS = root / "threads.json"
        brain.task_list = lambda: "TODAY: test day"
        recall.DB = root / "NOT-THIS-ONE.db"   # the default index: must never be used here
        self.fake = Fake()
        brain.think = self.fake
        self.classes = brain.CLASSES
        self.index = root / ".recall.db"       # where the index must go: next to classes/

    def tearDown(self):
        poisoned = recall.DB.exists()
        for module, name, value in self.saved:
            setattr(module, name, value)
        self.tmp.cleanup()
        self.assertFalse(poisoned, "a test used the default index file instead of its own")

    def library(self, count=60, chars=30000):
        """A big made-up library: `count` classes of ~`chars` characters of filler, each with a
        word that only appears in that class, plus the one class we will ask about."""
        rng = random.Random(7)
        for i in range(count):
            make(self.classes, f"2026-10-{(i % 28) + 1:02d}_{i:04d}_filler{i}", f"Filler{i}",
                 filler(rng, chars // 8, f"f{i}") + [f"marker-{i}"], kind="class",
                 summary=f"# Filler {i}\n\n## Gist\nFiller class {i}. " + "blah " * 200)
        make(self.classes, TARGET, "Biology", [
            "Today we start photosynthesis.", "Plants take in carbon dioxide and light.",
            "The test on photosynthesis is next Friday, said the teacher.",
            "Chlorophyll is the green pigment."], title="Photosynthesis",
            summary="# Photosynthesis\n\n## Gist\nPlants make sugar from light.\n\n"
                    "## To do\nStudy for the photosynthesis test on Friday.")

    def ask(self, question, files=()):
        return brain.answer_question(question, progress=lambda step: None, files=files)


class SearchFirstTest(Base):
    def test_a_big_library_still_sends_a_small_prompt_in_one_call(self):
        self.library()
        total = sum(len((f / "transcript.txt").read_text()) for f in self.classes.iterdir())
        self.assertGreater(total, 1_500_000)
        self.assertEqual(self.ask("when is the photosynthesis test"), "the answer")
        self.assertEqual(len(self.fake.calls), 1, "no extra 'pick recordings' call")
        call = self.fake.calls[0]
        self.assertIs(call["schema"], brain.ASK_SCHEMA)
        self.assertLess(len(call["prompt"]), 40000)
        self.assertIn("next Friday", call["prompt"])
        self.assertIn("[2026-11-03 09:00 · Biology · said at [", call["prompt"])
        self.assertNotIn("marker-17", call["prompt"], "other classes are not sent")
        self.assertIn("SEARCH RULES", call["system"])
        self.assertLessEqual(call["timeout"], 180)

    def test_it_remembers_which_recordings_were_read(self):
        self.library(count=5, chars=2000)
        self.ask("when is the photosynthesis test")
        saved = json.loads(brain.ASKS.read_text())
        self.assertEqual(saved[-1]["read"], [TARGET])
        self.assertEqual(saved[-1]["answer"], "the answer")

    def test_general_question_gets_the_tutor_path_with_nothing_matched(self):
        self.library(count=5, chars=2000)
        self.ask("how do volcanoes form")
        prompt = self.fake.calls[0]["prompt"]
        self.assertIn("(nothing matched this question)", prompt)
        self.assertIn("NEWEST CLASSES", prompt)
        self.assertIn("Filler", prompt)   # the digest still gives the latest classes

    def test_follow_up_borrows_the_previous_question(self):
        self.library(count=5, chars=2000)
        self.ask("when is the photosynthesis test")
        self.ask("and what else did the teacher say?")
        self.assertIn("next Friday", self.fake.calls[1]["prompt"])
        self.assertIn("EARLIER QUESTIONS IN THIS CHAT:\nQ: when is the photosynthesis test",
                      self.fake.calls[1]["prompt"])

    def test_people_and_situations_are_filtered(self):
        self.library(count=5, chars=2000)
        brain.PEOPLE.write_text(json.dumps({"people": [
            {"id": "you", "name": "You", "about": "The student.", "facts": []},
            {"id": "ana", "name": "Ana Ruiz", "role": "teacher", "about": "Teaches biology",
             "facts": [{"text": "sets Friday tests", "source": TARGET}]},
            {"id": "bob", "name": "Bob Stone", "role": "classmate", "about": "Plays guitar",
             "facts": []}], "links": []}))
        brain.THREADS.write_text(json.dumps({"threads": [
            {"title": "Photosynthesis test", "status": "open", "events": [
                {"source": TARGET, "text": "test announced for Friday"}]},
            {"title": "Guitar club", "status": "open", "events": []}]}))
        self.ask("what did Ana say about the photosynthesis test")
        prompt = self.fake.calls[0]["prompt"]
        self.assertIn("Ana Ruiz", prompt)
        self.assertNotIn("Bob Stone", prompt)
        self.assertIn("Photosynthesis test (open)", prompt)
        self.assertNotIn("Guitar club", prompt)

    def test_a_new_recording_is_found_right_away(self):
        self.library(count=3, chars=2000)
        self.ask("anything about chlorophyll")
        make(self.classes, "2026-11-09_1000_art", "Art", ["We painted with watercolours today."])
        self.ask("what did we do with watercolours")
        self.assertIn("watercolours", self.fake.calls[-1]["prompt"])


class FallbackTest(Base):
    def test_quiz_keeps_the_old_way(self):
        self.library(count=3, chars=2000)
        self.ask("quiz me on biology")
        call = self.fake.calls[0]
        self.assertNotIn("SEARCH RULES", call["system"])
        self.assertIn("SUMMARIES (newest first)", call["prompt"])
        self.assertIn("QUIZ MODE", call["system"])

    def test_index_failure_falls_back_to_the_old_way_once(self):
        self.library(count=3, chars=2000)
        original = recall.sync
        recall.sync = lambda folders, db=None: (_ for _ in ()).throw(
            sqlite3.OperationalError("disk I/O error"))
        try:
            self.assertEqual(self.ask("when is the photosynthesis test"), "the answer")
        finally:
            recall.sync = original
        self.assertEqual(len(self.fake.calls), 1)
        self.assertIn("SUMMARIES (newest first)", self.fake.calls[0]["prompt"])

    def test_damaged_people_or_situations_file_is_left_out_not_fatal(self):
        self.library(count=3, chars=2000)
        brain.PEOPLE.write_text("{not json")
        brain.THREADS.write_text("")
        self.assertEqual(self.ask("when is the photosynthesis test"), "the answer")
        prompt = self.fake.calls[0]["prompt"]
        self.assertIn("next Friday", prompt, "the search still worked")
        self.assertIn("PEOPLE THIS QUESTION TOUCHES:\n(none)", prompt)
        self.assertEqual(brain.PEOPLE.read_text(), "{not json", "the file is never rewritten")

    def test_an_ai_error_is_not_retried_with_the_heavy_way(self):
        self.library(count=3, chars=2000)
        self.fake.error = RuntimeError("claude timed out")
        with self.assertRaises(RuntimeError):
            self.ask("when is the photosynthesis test")
        self.assertEqual(len(self.fake.calls), 1)

    def test_the_index_lives_next_to_the_classes_folder(self):
        self.library(count=3, chars=2000)
        self.ask("when is the photosynthesis test")
        self.assertTrue(self.index.exists())
        self.assertEqual(brain.recall_db(), self.index)

    def test_a_damaged_index_is_rebuilt_once_and_the_search_still_runs(self):
        self.library(count=3, chars=2000)
        self.ask("anything about chlorophyll")   # creates the index
        real, calls = recall.search, []

        def flaky(question, **kw):
            calls.append(1)
            if len(calls) == 1:
                raise sqlite3.DatabaseError("database disk image is malformed")
            return real(question, **kw)

        recall.search = flaky
        try:
            self.assertEqual(self.ask("when is the photosynthesis test"), "the answer")
        finally:
            recall.search = real
        self.assertEqual(len(calls), 2, "rebuilt once, then searched again")
        self.assertIn("next Friday", self.fake.calls[-1]["prompt"])
        self.assertNotIn("SUMMARIES (newest first)", self.fake.calls[-1]["prompt"])
        self.assertTrue(self.index.exists())

    def test_a_busy_index_is_never_deleted(self):
        self.library(count=3, chars=2000)
        self.ask("anything about chlorophyll")
        before = self.index.read_bytes()
        original = recall.sync

        def busy(folders, db=None):
            raise sqlite3.OperationalError("database is locked")

        recall.sync = busy
        try:
            self.assertEqual(self.ask("when is the photosynthesis test"), "the answer")
        finally:
            recall.sync = original
        self.assertEqual(self.index.read_bytes(), before, "the file was not touched")
        self.assertIn("SUMMARIES (newest first)", self.fake.calls[-1]["prompt"])

    def test_local_mode_does_not_touch_the_index(self):
        self.library(count=3, chars=2000)
        brain.SETTINGS.write_text(json.dumps({"ai": "local"}))
        original = recall.sync
        recall.sync = lambda *a, **k: self.fail("local mode must not use recall.sync")
        try:
            self.ask("when is the photosynthesis test")
        finally:
            recall.sync = original
        self.assertEqual(len(self.fake.calls), 1)


class ContextTest(Base):
    def test_the_search_makes_no_ai_call_and_reports_what_it_read(self):
        # this is what `python3 brain.py search "<question>"` prints
        self.library(count=3, chars=2000)
        steps = []
        found = brain.recall_context("photosynthesis test", steps.append)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(found["read"], [TARGET])
        self.assertIn("next Friday", found["pieces"])
        self.assertEqual(steps, ["Searching your notes…"])


if __name__ == "__main__":
    unittest.main()
