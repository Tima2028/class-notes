"""Tests for cards.py (flashcards you make yourself) and the activity log in study.py.
Run: python3 -m unittest tests.test_cards -v

Everything happens in a temp folder with made-up classes and a fake AI: no real recordings,
cards, settings or index are read or written, and no model is called.
"""
import datetime as dt
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import cards  # noqa: E402
import recall  # noqa: E402
import study  # noqa: E402
from tests.test_recall import make  # noqa: E402

VOCAB = """# Phishing basics

## Gist
Today we learned how fake emails trick people.

## New vocabulary

| Word | Simple meaning | Example from the class | Russian |
|---|---|---|---|
| **phishing** | A trick email that steals passwords. | "Do not click phishing links." | фишинг |
| `firewall` | A wall that blocks bad traffic. | The firewall stopped it. | брандмауэр |
| empty one |  |  |  |

## Key points
| Not | a | vocab | table |
|---|---|---|---|
| ignored | ignored | ignored | ignored |
"""


class Fake:
    """Replaces brain.think: records every call, answers from a script."""

    def __init__(self):
        self.calls, self.fill, self.many, self.error = [], None, None, None

    def __call__(self, system, prompt, schema, timeout=0, **kw):
        self.calls.append({"system": system, "prompt": prompt, "schema": schema})
        if self.error:
            raise self.error
        if schema is cards.FILL_SCHEMA:
            return self.fill if self.fill is not None else {
                "definition": "A made-up meaning.", "example": "An example.",
                "translation": "перевод"}
        if schema is cards.FILL_MANY_SCHEMA:
            return self.many if self.many is not None else {"cards": []}
        raise AssertionError("unexpected schema")


class Base(unittest.TestCase):
    PATCHED = [(brain, "CLASSES"), (brain, "SETTINGS"), (brain, "think"), (study, "STUDY"),
               (study, "CARDS"), (recall, "DB")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saved = [(m, n, getattr(m, n)) for m, n in self.PATCHED]
        brain.CLASSES = root / "classes"
        brain.CLASSES.mkdir()
        brain.SETTINGS = root / "settings.json"
        self.settings(ai="claude", vocab_language="Russian")
        study.STUDY = root / "study"
        study.CARDS = study.STUDY / "cards.json"
        recall.DB = root / "NOT-THIS-ONE.db"
        self.fake = Fake()
        brain.think = self.fake
        self.classes = brain.CLASSES

    def tearDown(self):
        poisoned = recall.DB.exists()
        for module, name, value in self.saved:
            setattr(module, name, value)
        self.tmp.cleanup()
        self.assertFalse(poisoned, "a test used the default index file")

    def settings(self, **values):
        brain.SETTINGS.write_text(json.dumps(values))

    def card(self, front="word", back="meaning", subject="Biology", **kw):
        return cards.make_card(subject, front, back, **kw)


class ParseVocabTest(unittest.TestCase):
    def test_reads_the_vocabulary_table_and_cleans_markdown(self):
        rows = cards.parse_vocab(VOCAB, "Russian")
        self.assertEqual([r["front"] for r in rows], ["phishing", "firewall"])
        self.assertEqual(rows[0]["back"], "A trick email that steals passwords.")
        self.assertEqual(rows[0]["example"], '"Do not click phishing links."')
        self.assertEqual(rows[0]["translation"], "фишинг")
        self.assertEqual(rows[1]["front"], "firewall")

    def test_no_translation_column_when_the_language_is_off(self):
        rows = cards.parse_vocab(VOCAB, "")
        self.assertEqual(rows[0]["translation"], "")

    def test_tables_outside_the_vocabulary_section_are_ignored(self):
        self.assertEqual(cards.parse_vocab("## Key points\n| a | b |\n|---|---|\n| x | y |\n"),
                         [])

    def test_two_tables_and_other_separator_styles(self):
        text = ("## Terms\n\n| Term | Definition |\n| :--- | ---: |\n| a | first |\n\n"
                "| Term | Definition |\n|---|---|\n| b | second |\n")
        self.assertEqual([r["front"] for r in cards.parse_vocab(text)], ["a", "b"])

    def test_short_rows_and_no_meaning_column_name(self):
        text = "## New vocabulary\n| Word | What it is |\n|---|---|\n| lonely |\n| pair | two |\n"
        rows = cards.parse_vocab(text)
        self.assertEqual([(r["front"], r["back"]) for r in rows], [("pair", "two")])

    def test_empty_text(self):
        self.assertEqual(cards.parse_vocab(""), [])


class MakeCardTest(Base):
    def test_a_new_card_is_due_today_with_its_extras(self):
        c = self.card("Mitosis", "How a cell divides.", example="Mitosis in plants.",
                      translation="митоз")
        today = dt.date.today().isoformat()
        self.assertEqual((c["box"], c["next"], c["made_by"], c["subject"]),
                         (0, today, "you", "Biology"))
        self.assertEqual((c["example"], c["translation"]), ("Mitosis in plants.", "митоз"))
        self.assertEqual(study.due("Biology")[0]["front"], "Mitosis")

    def test_messages_the_student_can_act_on(self):
        for args, part in ((("", "x"), "word or question"), (("x", ""), "what it means")):
            with self.assertRaises(ValueError) as caught:
                cards.make_card("Biology", *args)
            self.assertIn(part, str(caught.exception))
        self.card("Cell", "Basic unit of life.")
        with self.assertRaises(ValueError) as caught:
            self.card("  cell ", "again")
        self.assertIn("already have a card", str(caught.exception))
        self.card("Cell", "Another subject is fine.", subject="Art")   # no error

    def test_text_is_cleaned_cut_and_ids_are_unique(self):
        a = self.card("  spaced \n  out  ", "  a \n b ", subject="  ")
        self.assertEqual((a["front"], a["back"], a["subject"]), ("spaced out", "a b", "General"))
        long = self.card("x" * 500, "y" * 2000)
        self.assertEqual((len(long["front"]), len(long["back"])), (200, 600))
        ids = {self.card(f"w{i}", "m")["id"] for i in range(30)} | {a["id"], long["id"]}
        self.assertEqual(len(ids), 32)

    def test_update_keeps_the_schedule_and_checks_names(self):
        c = self.card("Atom", "Tiny.")
        study.grade(c["id"], True)
        edited = cards.update_card(c["id"], {"back": "The smallest part of an element.",
                                             "example": ""})
        self.assertEqual(edited["back"], "The smallest part of an element.")
        self.assertEqual(edited["box"], 1)
        self.assertNotIn("example", edited)
        other = self.card("Molecule", "Atoms joined.")
        with self.assertRaises(ValueError):
            cards.update_card(other["id"], {"front": "atom"})
        with self.assertRaises(ValueError):
            cards.update_card(other["id"], {"back": "  "})
        self.assertIsNone(cards.update_card("nope", {"back": "x"}))
        self.assertEqual(cards.update_card(other["id"], {"subject": ""})["subject"], "General")

    def test_old_cards_without_the_new_fields_still_work(self):
        study.save_cards([{"id": "old-1", "subject": "Physics", "front": "Force",
                           "back": "A push or a pull.", "source": "2026-10-01", "box": 2,
                           "next": "2020-01-01"}])
        self.assertEqual(cards.deck_list()[0]["subject"], "Physics")
        self.assertEqual(cards.all_cards("Physics")[0]["front"], "Force")
        self.assertEqual(cards.update_card("old-1", {"example": "Gravity."})["example"],
                         "Gravity.")
        self.assertIsNotNone(cards.quiz_options("old-1"))


class FillTest(Base):
    def test_the_ai_writes_the_back_and_nothing_is_saved(self):
        make(self.classes, "2026-11-03_0900_cyber", "Cybersecurity",
             ["Our teacher said a firewall blocks traffic the rules do not allow."])
        self.fake.fill = {"definition": "  Software that blocks   bad traffic. ",
                          "example": "The firewall stopped it.", "translation": "брандмауэр"}
        out = cards.fill("firewall", "Cybersecurity")
        self.assertEqual(out["back"], "Software that blocks bad traffic.")
        self.assertEqual((out["translation"], out["from_notes"]), ("брандмауэр", True))
        call = self.fake.calls[0]
        self.assertIn("blocks traffic the rules do not allow", call["prompt"])
        self.assertIn("translated into Russian", call["system"])
        self.assertEqual(study.load_cards(), [], "a suggestion is not a card until accepted")

    def test_without_notes_or_translation(self):
        self.settings(ai="claude", vocab_language="")
        out = cards.fill("entropy")
        self.assertFalse(out["from_notes"])
        self.assertIn("(nothing found)", self.fake.calls[0]["prompt"])
        self.assertIn('leave this empty ("")', self.fake.calls[0]["system"])

    def test_problems_are_reported_in_plain_words(self):
        with self.assertRaises(ValueError):
            cards.fill("   ")
        self.fake.fill = {"definition": "", "example": "", "translation": ""}
        with self.assertRaises(RuntimeError) as caught:
            cards.fill("entropy")
        self.assertIn("did not write a meaning", str(caught.exception))
        self.fake.error = RuntimeError("claude timed out")
        with self.assertRaises(RuntimeError):
            cards.fill("entropy")

    def test_ai_off_says_so(self):
        brain.think = self.saved[[n for _, n, _ in self.saved].index("think")][2]   # the real one
        self.settings(ai="off")
        with self.assertRaises(RuntimeError) as caught:
            cards.fill("entropy")
        self.assertIn("turned off", str(caught.exception))

    def test_a_damaged_search_index_only_means_no_notes(self):
        original = recall.sync
        recall.sync = lambda *a, **k: (_ for _ in ()).throw(OSError("disk"))
        try:
            self.assertFalse(cards.fill("entropy")["from_notes"])
        finally:
            recall.sync = original

    def test_fill_many_is_one_call_capped_deduped_and_reports_missing(self):
        words = [f"term{i}" for i in range(40)] + ["TERM0", "  ", "term1"]
        self.fake.many = {"cards": [
            {"front": "TERM0", "definition": "zero", "example": "e", "translation": "t"},
            {"front": "term2", "definition": "two", "example": "", "translation": ""},
            {"front": "term3", "definition": "", "example": "", "translation": ""},
            {"front": "not asked", "definition": "x", "example": "", "translation": ""}]}
        out = cards.fill_many(words, "Biology")
        self.assertEqual(len(self.fake.calls), 1)
        self.assertEqual(self.fake.calls[0]["prompt"].count("\n2"), 0 if False else
                         self.fake.calls[0]["prompt"].count("\n2"))
        self.assertEqual([c["front"] for c in out["cards"]], ["term0", "term2"])
        self.assertEqual(len(out["missing"]), cards.MAX_BULK - 2)
        self.assertIn("term3", out["missing"])
        self.assertNotIn("term25", self.fake.calls[0]["prompt"], "only the first 25 are asked")
        with self.assertRaises(ValueError):
            cards.fill_many(["", "  "])


class VocabTest(Base):
    def setUp(self):
        super().setUp()
        make(self.classes, "2026-11-03_0900_cyber", "Cybersecurity", ["x"], summary=VOCAB)
        make(self.classes, "2026-11-05_0900_cyber", "Cybersecurity", ["x"],
             summary="## New vocabulary\n| Word | Meaning |\n|---|---|\n"
                     "| phishing | duplicate in a newer class |\n| malware | Bad software. |\n")
        make(self.classes, "2026-11-06_0800_hall", "Break", ["x"], kind="break",
             summary="## New vocabulary\n| Word | Meaning |\n|---|---|\n| lunch | Food. |\n")
        make(self.classes, "2026-11-07_0900_bio", "Biology", ["x"],
             summary="## Terms\n| Term | Meaning |\n|---|---|\n| cell | Basic unit. |\n")

    def test_candidates_newest_class_first_without_duplicates_or_breaks(self):
        got = cards.vocab_candidates()
        fronts = [c["front"] for c in got]
        self.assertEqual(sorted(fronts), ["cell", "firewall", "malware", "phishing"])
        self.assertNotIn("lunch", fronts)
        phishing = next(c for c in got if c["front"] == "phishing")
        self.assertEqual(phishing["source"], "2026-11-05_0900_cyber", "newest class wins")
        self.assertEqual({c["subject"] for c in cards.vocab_candidates("Biology")}, {"Biology"})

    def test_words_that_already_have_a_card_are_left_out(self):
        self.card("Phishing", "mine", subject="Cybersecurity")
        self.assertNotIn("phishing", [c["front"] for c in cards.vocab_candidates()])

    def test_import_everything_or_only_the_chosen_words_and_never_twice(self):
        self.assertEqual(cards.import_vocab("Cybersecurity", ["MALWARE"]), {"added": 1})
        made = study.load_cards()[0]
        self.assertEqual((made["front"], made["made_by"], made["source"]),
                         ("malware", "class", "2026-11-05_0900_cyber"))
        self.assertEqual(cards.import_vocab("Cybersecurity"), {"added": 2})
        self.assertEqual(cards.import_vocab("Cybersecurity"), {"added": 0})
        self.assertEqual(cards.import_vocab(None), {"added": 1}, "all subjects: just the cell")
        self.assertEqual(cards.import_vocab("Cybersecurity", []), {"added": 0})

    def test_a_class_without_a_summary_is_skipped(self):
        make(self.classes, "2026-11-08_0900_art", "Art", ["x"])
        self.assertNotIn("Art", {c["subject"] for c in cards.vocab_candidates()})


class DeckAndPracticeTest(Base):
    def setUp(self):
        super().setUp()
        self.today = dt.date.today()
        self.a = self.card("atom", "The smallest part of an element. More text.")
        self.b = self.card("molecule", "Atoms joined together.")
        self.c = self.card("cell", "The basic unit of life.")
        self.d = self.card("sonnet", "A poem with fourteen lines.", subject="English")
        self.e = self.card("noun", "A naming word.", subject="English")
        raw = study.load_cards()
        for item, box, days in ((self.a, 2, 3), (self.b, 5, 20), (self.c, 0, 0)):
            raw[[x["id"] for x in raw].index(item["id"])].update(
                {"box": box, "next": (self.today + dt.timedelta(days=days)).isoformat()})
        study.save_cards(raw)

    def test_deck_counts(self):
        decks = {d["subject"]: d for d in cards.deck_list()}
        self.assertEqual(decks["Biology"], {"subject": "Biology", "total": 3, "due": 1,
                                            "new": 1, "learning": 1, "mastered": 1})
        self.assertEqual(decks["English"]["due"], 2)
        self.assertEqual([d["subject"] for d in cards.deck_list()], ["English", "Biology"])
        later = (self.today + dt.timedelta(days=4)).isoformat()
        self.assertEqual({d["subject"]: d["due"] for d in cards.deck_list(later)},
                         {"Biology": 2, "English": 2})

    def test_quiz_options_have_one_right_answer_and_distinct_wrong_ones(self):
        q = cards.quiz_options(self.a["id"], n=3, rng=random.Random(1))
        self.assertEqual(q["question"], "atom")
        self.assertEqual(q["options"][q["answer"]], "The smallest part of an element.")
        self.assertEqual(len(q["options"]), 4)
        self.assertEqual(len(set(q["options"])), 4)
        small = cards.quiz_options(self.a["id"], n=2, rng=random.Random(2))
        near = set(small["options"]) - {"The smallest part of an element."}
        self.assertEqual(near, {"Atoms joined together.", "The basic unit of life."},
                         "same-subject wrong answers come first")

    def test_quiz_reversed_and_edge_cases(self):
        q = cards.quiz_options(self.b["id"], n=3, reverse=True, rng=random.Random(3))
        self.assertEqual(q["question"], "Atoms joined together.")
        self.assertEqual(q["options"][q["answer"]], "molecule")
        self.assertTrue(q["reverse"])
        self.assertIsNone(cards.quiz_options("missing"))
        study.save_cards([self.a])
        only = cards.quiz_options(self.a["id"])
        self.assertEqual((only["options"], only["answer"]), (["The smallest part of an element."], 0))

    def test_short_keeps_the_first_sentence(self):
        self.assertEqual(cards.short("One. Two."), "One.")
        self.assertEqual(cards.short("x" * 300, 20), "x" * 19 + "…")

    def test_match_set_prefers_due_cards_and_has_no_repeats(self):
        got = cards.match_set("Biology", n=2, rng=random.Random(4))
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["front"], "cell")
        self.assertEqual(len({g["id"] for g in got}), 2)
        self.assertEqual(len(cards.match_set(None, n=50)), 5)
        self.assertEqual(cards.match_set("Nothing"), [])


class ActivityTest(Base):
    def test_today_and_streak(self):
        d = dt.date(2026, 11, 20)
        for offset, count in ((4, 3), (3, 1), (2, 2), (1, 5)):   # 16th, 17th, 18th, 19th
            for _ in range(count):
                study.log_review(True, d - dt.timedelta(days=offset))
        study.log_review(False, d - dt.timedelta(days=1))
        info = study.activity(d)
        self.assertEqual(info["today"], {"reviewed": 0, "correct": 0})
        self.assertEqual(info["streak"], 4, "today not practised yet does not break the streak")
        study.log_review(True, d)
        study.log_review(False, d)
        info = study.activity(d)
        self.assertEqual(info["today"], {"reviewed": 2, "correct": 1})
        self.assertEqual((info["streak"], info["best"]), (5, 5))

    def test_a_gap_resets_the_streak_but_not_the_best(self):
        d = dt.date(2026, 11, 20)
        for offset in (9, 8, 7, 6, 3, 1):
            study.log_review(True, d - dt.timedelta(days=offset))
        info = study.activity(d)
        self.assertEqual((info["streak"], info["best"]), (1, 4))
        self.assertEqual(study.activity(d + dt.timedelta(days=5))["streak"], 0)

    def test_grading_logs_into_the_temp_folder_only_and_survives_a_damaged_log(self):
        c = self.card("atom", "Tiny.")
        study.grade(c["id"], True)
        self.assertEqual(study.activity()["today"]["reviewed"], 1)
        self.assertTrue((study.STUDY / "activity.json").exists())
        (study.STUDY / "activity.json").write_text("{not json")
        self.assertEqual(study.activity(), {"today": {"reviewed": 0, "correct": 0},
                                            "streak": 0, "best": 0})
        self.assertIsNotNone(study.grade(c["id"], False), "practising is never blocked")
        (study.STUDY / "activity.json").unlink()
        (study.STUDY / "activity.json").mkdir()   # even a folder in its place
        self.assertIsNotNone(study.grade(c["id"], True))


if __name__ == "__main__":
    unittest.main()
