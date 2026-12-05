"""Tests for checkme.py (understanding checks). Run: python3 -m unittest tests.test_checkme -v

Everything happens in a temp folder with a fake AI: no real recordings, chat, flashcards or
settings are read or written, and no model is called.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import checkme  # noqa: E402
import study  # noqa: E402

LONG = "Photosynthesis turns light, water and carbon dioxide into sugar and oxygen. " * 5


class Fake:
    """Replaces brain.think: hands out scripted JSON and records every prompt."""

    def __init__(self):
        self.gen, self.grades, self.calls, self.fail_grade = [], [], [], False

    def questions(self, *items, topic="Photosynthesis"):
        self.gen.append({"topic": topic, "questions": [
            {"question": q, "key": f"KEY-{i}", "concept": c, "subject": "Biology"}
            for i, (q, c) in enumerate(items)]})

    def grade(self, verdict, attempt=True, **extra):
        self.grades.append({"attempt": attempt, "verdict": verdict, "feedback": f"fb-{verdict}",
                            "explain": "WALKTHROUGH", "idea": "THE-IDEA",
                            "card_front": "Card front?", "card_back": "Card back", **extra})

    def __call__(self, system, prompt, schema, timeout=0, **kw):
        self.calls.append((system, prompt, schema))
        if schema is checkme.GEN_SCHEMA:
            return self.gen.pop(0)
        if schema is checkme.GRADE_SCHEMA:
            if self.fail_grade:
                raise RuntimeError("model is down")
            return self.grades.pop(0)
        return LONG if schema is None else {"answer_md": LONG}


class Base(unittest.TestCase):
    PATCHED = [(checkme, "FILE"), (brain, "ASKS"), (brain, "SETTINGS"), (brain, "CLASSES"),
               (brain, "PEOPLE"), (brain, "THREADS"), (brain, "think"), (brain, "task_list"),
               (brain, "voice_answer"), (study, "STUDY"), (study, "CARDS"), (study, "subjects")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saved = [(m, n, getattr(m, n)) for m, n in self.PATCHED]
        checkme.FILE = root / "understanding.json"
        brain.ASKS = root / "asks.json"
        brain.SETTINGS = root / "settings.json"
        brain.SETTINGS.write_text(json.dumps({"ai": "claude"}))
        brain.CLASSES = root / "classes"
        brain.PEOPLE = root / "people.json"
        brain.THREADS = root / "threads.json"
        brain.task_list = lambda: ""
        study.STUDY = root / "study"
        study.CARDS = study.STUDY / "cards.json"
        study.subjects = lambda: [{"subject": "Biology"}]
        self.fake = Fake()
        brain.think = self.fake

    def tearDown(self):
        for module, name, value in self.saved:
            setattr(module, name, value)
        self.tmp.cleanup()

    def ask(self, text, **kw):
        return brain.ask(text, **kw)


class Start(Base):
    def test_help_answer_gets_a_check_and_key_stays_hidden(self):
        self.fake.questions(("Why do plants need light?", "light energy"),
                            ("What happens without water?", "no sugar"))
        out = self.ask("Explain photosynthesis simply")
        self.assertIn("Quick check — question 1 of 2", out)
        self.assertIn("Why do plants need light?", out)
        self.assertNotIn("KEY-0", out)                       # the answer key is never shown
        self.assertTrue(brain.load_asks()[-1]["has_check"])
        self.assertIn("Quick check", brain.load_asks()[-1]["answer"])
        self.assertEqual(checkme.status(), {"active": True, "n": 1, "of": 2})

    def test_plain_lookup_gets_no_check(self):
        self.assertEqual(self.ask("hello there"), LONG)
        self.assertFalse(checkme.status()["active"])
        self.assertEqual(sum(1 for c in self.fake.calls if c[2] is checkme.GEN_SCHEMA), 0)

    def test_nothing_to_check_leaves_the_answer_alone(self):
        self.fake.gen.append({"topic": "x", "questions": []})
        self.assertEqual(self.ask("explain my deadlines"), LONG)
        self.assertFalse(checkme.status()["active"])

    def test_generation_failure_never_loses_the_answer(self):
        def boom(system, prompt, schema, timeout=0, **kw):
            if schema is checkme.GEN_SCHEMA:
                raise RuntimeError("down")
            return {"answer_md": LONG}
        brain.think = boom
        self.assertEqual(self.ask("explain photosynthesis"), LONG)

    def test_switch_off_local_mode_and_short_answers(self):
        self.fake.questions(("Q?", "c"))
        brain.save_settings({"check": False})
        self.assertEqual(self.ask("explain photosynthesis"), LONG)
        brain.save_settings({"check": True, "ai": "local"})
        self.assertEqual(self.ask("explain photosynthesis"), LONG)
        self.assertEqual(len(self.fake.gen), 1)              # never asked to make questions
        self.assertFalse(checkme.wants_check("explain x", "short", ()))

    def test_files_trigger_a_check(self):
        self.fake.questions(("Q?", "c"))
        self.assertTrue(checkme.wants_check("what is this", LONG, ["a.jpg"]))

    def test_voice_never_starts_or_answers_a_check(self):
        self.fake.questions(("Q?", "c"))
        checkme.begin("q", LONG)
        brain.voice_answer = lambda *a, **k: "spoken"
        self.assertEqual(self.ask("hi", voice=True), "spoken")
        self.assertTrue(checkme.status()["active"])           # still waiting for a typed answer


class Conversation(Base):
    def start(self, n=2):
        self.fake.questions(*[(f"Question {i}?", f"idea {i}") for i in range(n)])
        return self.ask("Explain photosynthesis simply")

    def test_right_first_try_through_the_end(self):
        self.start()
        self.fake.grade("right")
        out = self.ask("Light gives the plant energy to make sugar")
        self.assertIn("✅ fb-right", out)
        self.assertIn("Question 2 of 2", out)
        self.fake.grade("right")
        out = self.ask("No water, no sugar")
        self.assertIn("2 of 2 right on the first try", out)
        self.assertFalse(checkme.status()["active"])
        self.assertEqual(checkme.load()["history"][-1]["how"], "done")
        self.assertEqual(study.load_cards(), [])
        self.assertTrue(all(a.get("check") for a in brain.load_asks()[1:]))

    def test_miss_then_walkthrough_then_right(self):
        self.start(1)
        self.fake.grade("not_yet")
        out = self.ask("no idea")
        self.assertIn("❌", out)
        self.assertIn("WALKTHROUGH", out)
        self.assertIn("again in your own words", out)
        self.assertTrue(checkme.status()["active"])           # still on the same question
        db = checkme.load()
        self.assertEqual(db["gaps"]["idea 0"]["state"], "open")   # saved at the first miss
        self.fake.grade("right")
        out = self.ask("Light is the energy source")
        self.assertIn("0 of 1 right on the first try", out)   # needed help: not first try
        self.assertIn("idea 0", out)
        cards = study.load_cards()
        self.assertEqual(len(cards), 1)
        self.assertEqual((cards[0]["front"], cards[0]["back"], cards[0]["subject"]),
                         ("Card front?", "Card back", "Biology"))

    def test_two_misses_move_on_and_save_once(self):
        self.start(2)
        self.fake.grade("partly")
        self.ask("kind of")
        self.fake.grade("not_yet")
        out = self.ask("still not sure")
        self.assertIn("I saved this one to practise", out)
        self.assertIn("THE-IDEA", out)
        self.assertIn("Question 2 of 2", out)
        self.assertEqual(checkme.load()["gaps"]["idea 0"]["misses"], 1)   # one miss, not two
        self.assertEqual(len(study.load_cards()), 1)

    def test_next_after_a_miss_and_skip_and_stop(self):
        self.start(3)
        self.fake.grade("not_yet")
        self.ask("dunno")
        out = self.ask("next")
        self.assertIn("Question 2 of 3", out)
        out = self.ask("skip")
        self.assertIn("Skipped.", out)
        self.assertIn("Question 3 of 3", out)
        out = self.ask("stop")
        self.assertIn("stopped", out)
        self.assertFalse(checkme.status()["active"])
        self.assertEqual(checkme.load()["history"][-1]["how"], "stopped")
        self.assertEqual(self.fake.grades, [])                # skip/next/stop never call the AI

    def test_all_skipped_saves_nothing(self):
        self.start(1)
        out = self.ask("skip")
        self.assertIn("Check skipped", out)
        self.assertEqual(checkme.load()["gaps"], {})

    def test_a_new_question_steps_the_check_aside(self):
        self.start(2)
        self.fake.grade("right", attempt=False)               # the grader: not an answer
        self.assertEqual(self.ask("What is the capital of France?"), LONG)   # answered normally
        self.assertFalse(checkme.status()["active"])
        self.assertEqual(checkme.load()["history"][-1]["how"], "left")
        self.assertNotIn("check", brain.load_asks()[-1])      # the normal answer is not a check message

    def test_grading_failure_keeps_the_check(self):
        self.start(1)
        self.fake.fail_grade = True
        out = self.ask("my answer")
        self.assertIn("couldn't check that just now", out)
        self.assertTrue(checkme.status()["active"])
        self.fake.fail_grade = False
        self.fake.grade("right")
        self.assertIn("1 of 1", self.ask("my answer again"))

    def test_the_grader_sees_earlier_replies_and_the_key_only_there(self):
        self.start(1)
        self.fake.grade("not_yet")
        self.ask("first try")
        self.fake.grade("right")
        self.ask("I disagree, because light is energy")
        system, prompt, _ = [c for c in self.fake.calls if c[2] is checkme.GRADE_SCHEMA][-1]
        self.assertIn("first try", prompt)
        self.assertIn("fb-not_yet", prompt)
        self.assertIn("KEY-0", prompt)
        self.assertIn("reconsider honestly", system)

    def test_expired_check_goes_away(self):
        self.start(1)
        db = checkme.load()
        db["active"]["at"] = time.time() - checkme.EXPIRE_SECONDS - 5
        checkme.save(db)
        self.assertFalse(checkme.status()["active"])
        self.assertEqual(self.ask("hello there"), LONG)
        self.assertEqual(checkme.load()["history"][-1]["how"], "expired")

    def test_new_chat_drops_a_waiting_check(self):
        self.start(1)
        checkme.drop()
        self.assertFalse(checkme.status()["active"])


class OnDemand(Base):
    def test_link_text_picks_that_answer(self):
        brain.remember("What is gravity?", "Gravity pulls masses together. " * 10, [], [])
        brain.remember("How do vaccines work?", "Vaccines train the immune system. " * 10, [], [])
        brain.remember("noise", "x" * 300, [], [], check=True)
        self.fake.questions(("Why does gravity pull?", "mass"))
        out = self.ask("Check my understanding of: What is gravity?")
        self.assertIn("Why does gravity pull?", out)
        self.assertNotIn("---", out)                          # standalone, not appended
        prompt = [c for c in self.fake.calls if c[2] is checkme.GEN_SCHEMA][0][1]
        self.assertIn("Gravity pulls masses", prompt)
        self.assertNotIn("immune", prompt)

    def test_without_history_or_without_questions(self):
        self.assertIn("Ask me something first", self.ask("check my understanding"))
        brain.remember("What is gravity?", "Gravity. " * 40, [], [])
        self.fake.gen.append({"topic": "x", "questions": []})
        self.assertIn("nothing in that answer to check", self.ask("do I understand this"))

    def test_start_phrases(self):
        for text in ("Check my understanding", "test my understanding please", "do I get it",
                     "Проверь, понял ли я", "comprueba que he entendido"):
            self.assertTrue(checkme.CHECK_START.search(text), text)
        self.assertFalse(checkme.CHECK_START.search("explain my understanding of loops"))


class Memory(Base):
    def miss(self, concept="Light"):
        self.fake.questions(("Q?", concept))
        self.ask("explain " + concept)
        self.fake.grade("not_yet")
        self.ask("dunno")
        self.ask("stop")

    def test_gaps_reach_later_answers_and_close_after_two_rights(self):
        self.miss()
        self.assertIn("THE-IDEA", checkme.prompt_part())
        self.ask("tell me about plants")
        main = [c for c in self.fake.calls if c[2] is brain.ASK_SCHEMA][-1][1]
        self.assertIn("NOT UNDERSTOOD YET", main)
        self.assertIn("- Light: THE-IDEA", main)
        for _ in range(2):                                    # right on the first try, twice
            self.fake.questions(("Q?", "Light"))
            self.ask("explain light again")
            self.fake.grade("right")
            self.ask("good answer")
        self.assertEqual(checkme.load()["gaps"]["light"]["state"], "solved")
        self.assertEqual(checkme.prompt_part(), "")

    def test_a_new_miss_reopens_a_solved_gap(self):
        self.miss()
        db = checkme.load()
        db["gaps"]["light"].update({"state": "solved", "streak": 2})
        checkme.save(db)
        self.assertEqual(checkme.prompt_part(), "")
        self.miss()
        self.assertEqual(checkme.load()["gaps"]["light"]["state"], "open")
        self.assertEqual(checkme.load()["gaps"]["light"]["misses"], 2)

    def test_free_ai_path_also_gets_the_gaps(self):
        self.miss()
        brain.save_settings({"ai": "local"})
        brain.ask_local("tell me about plants", lambda step: None)
        self.assertTrue([c for c in self.fake.calls if "NOT UNDERSTOOD YET" in c[1]])

    def test_gap_cap_forgets_solved_first(self):
        db = checkme.load()
        for i in range(checkme.MAX_GAPS + 5):
            db["gaps"][f"k{i}"] = {"concept": f"c{i}", "state": "solved" if i < 10 else "open",
                                   "last": f"2026-01-{i % 28 + 1:02d}", "note": "n", "misses": 1}
        checkme.save(db)
        chk = {"cards": 0}
        checkme.record(db, chk, {"concept": "brand new", "subject": "General", "q": "q"},
                       {"idea": "i", "card_front": "f", "card_back": "b"}, missed=True)
        self.assertLessEqual(len(db["gaps"]), checkme.MAX_GAPS)
        self.assertIn("brand new", [g["concept"] for g in db["gaps"].values()])
        self.assertEqual(sum(1 for g in db["gaps"].values() if g["state"] == "solved"), 4)

    def test_broken_file_is_survivable(self):
        checkme.FILE.write_text("{not json")
        self.assertEqual(checkme.status(), {"active": False})
        self.assertEqual(checkme.prompt_part(), "")
        self.assertEqual(checkme.overview(), {"open": 0, "solved": 0, "checks": 0})

    def test_the_switch_is_a_normal_setting(self):
        self.assertTrue(brain.settings()["check"])
        self.assertFalse(brain.save_settings({"check": False})["check"])
        self.assertIn("check", brain.SWITCHES)

    def test_real_data_untouched(self):
        real = Path(brain.__file__).parent / "understanding.json"
        before = real.read_bytes() if real.exists() else None
        self.miss()
        self.assertEqual(real.read_bytes() if real.exists() else None, before)


class DebugFixes(Base):
    """Bugs found by the debugger agent on 2026-11-18; each was reproduced before the fix."""

    def start(self, n=2):
        self.fake.questions(*[(f"Q{i}?", f"concept {i}") for i in range(n)])
        return self.ask("Explain photosynthesis simply")

    def test_ordinary_questions_do_not_start_a_check(self):
        for text in ("Do I get that homework tomorrow?", "do I get this grade back on Friday",
                     "how to check understanding in a reading test",
                     "quiz my understanding of loops"):
            self.assertFalse(checkme.asks_for_check(text), text)

    def test_real_requests_still_start_one(self):
        for text in ("Check my understanding", "test my understanding please", "do I get it",
                     "Please check my understanding!", "Проверь, понял ли я",
                     "comprueba que he entendido", "Check my understanding of: Explain loops"):
            self.assertTrue(checkme.asks_for_check(text), text)

    def test_skip_after_a_miss_does_not_claim_nothing_was_saved(self):
        self.start(1)
        self.fake.grade("not_yet")
        self.ask("dunno")
        out = self.ask("skip")
        self.assertNotIn("Nothing was saved", out)
        self.assertIn("0 of 1 right on the first try", out)
        self.assertIn("concept 0", out)

    def test_spanish_control_words_never_reach_the_grader(self):
        self.start(3)
        self.assertIn("Skipped.", self.ask("saltar"))
        self.assertIn("Skipped.", self.ask("siguiente"))
        self.assertIn("stopped", self.ask("parar"))
        self.assertEqual(self.fake.grades, [])                 # a grader call would pop and fail

    def test_a_quiz_request_or_the_switch_off_leaves_the_check(self):
        self.start(2)
        self.assertIsNone(checkme.handle("quiz me on photosynthesis"))
        self.assertEqual(checkme.load()["history"][-1]["how"], "left")
        self.start(2)
        brain.SETTINGS.write_text(json.dumps({"ai": "claude", "check": False}))
        self.assertIsNone(checkme.handle("light gives energy"))
        self.assertFalse(checkme.status()["active"])
        self.assertEqual(self.fake.grades, [])

    def test_a_damaged_active_check_is_dropped_not_fatal(self):
        bad = [{"at": time.time(), "i": 0, "questions": []},
               "oops", {"at": "x", "i": 0, "questions": [{}]},
               {"at": time.time(), "i": 5, "questions": [{"q": "a", "key": "b", "concept": "c",
                                                           "attempts": []}]},
               {"at": time.time(), "i": 0, "questions": "text"}]
        for active in bad:
            checkme.FILE.write_text(json.dumps({"active": active, "history": "x", "gaps": []}))
            self.assertEqual(checkme.status(), {"active": False})
            self.assertIsNone(checkme.handle("hello there"))
            checkme.drop()                                     # New chat must not raise either
            self.assertEqual(checkme.prompt_part(), "")

    def test_grader_error_offers_stop_too(self):
        self.start(1)
        self.fake.fail_grade = True
        out = self.ask("some answer")
        self.assertIn("**stop**", out)
        self.assertTrue(checkme.status()["active"])


if __name__ == "__main__":
    unittest.main()
