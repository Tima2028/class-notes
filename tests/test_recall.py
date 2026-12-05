"""Tests for recall.py (search first, then answer). Run: python3 -m unittest tests.test_recall -v

Everything happens in a temp folder with made-up classes: no real recordings, notes or
settings are read or written, and no AI is called.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import recall  # noqa: E402


def stamped(*texts, step=20):
    return "\n".join(f"[{(i * step) // 60:02d}:{(i * step) % 60:02d}] {t}"
                     for i, t in enumerate(texts))


def make(root, name, subject, lines, summary="", kind="class", title=""):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({"subject": subject, "kind": kind,
                                                  "title": title}))
    (folder / "transcript.txt").write_text("# header line\n# Speaker 1: low voice\n\n"
                                           + stamped(*lines) + "\n")
    if summary:
        (folder / "summary.md").write_text(summary)
    return folder


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "classes"
        self.root.mkdir()
        self.db = Path(self.tmp.name) / "recall.db"

    def tearDown(self):
        self.tmp.cleanup()

    def folders(self):
        return sorted(f for f in self.root.iterdir() if f.is_dir())

    def sync(self):
        return recall.sync(self.folders(), db=self.db)

    def find(self, question, **kw):
        return recall.search(question, db=self.db, **kw)


class WordsTest(unittest.TestCase):
    def test_terms_drop_common_words_and_cut_stems(self):
        self.assertEqual(recall.terms("What did the teacher say about photosynthesis?"),
                         ["photos"])
        self.assertEqual(recall.terms("derivative derivatives"), ["deriva"])
        self.assertEqual(recall.terms("when is the next class"), ["next"])

    def test_match_query_is_safe_and_prefixes_long_words(self):
        q = recall.match_query(["deriva", "ab"])
        self.assertEqual(q, '"deriva"* OR "ab"')
        # no quotes or operators can come out of a question
        self.assertNotIn('"', "".join(recall.terms('hello" NEAR( evil')))
        self.assertEqual(recall.terms('x" OR 1=1 --'), [])

    def test_follow_up_borrows_the_earlier_question(self):
        self.assertEqual(recall.follow_up_query("and the second one?", "What is a vector?"),
                         "and the second one? What is a vector?")
        long = "tell me about the cybersecurity project deadline"
        self.assertEqual(recall.follow_up_query(long, "old"), long)
        self.assertEqual(recall.follow_up_query("why?", ""), "why?")


class SayPiecesTest(unittest.TestCase):
    def test_headers_skipped_stamps_kept_and_overlap(self):
        text = "# header\n\n" + stamped(*[f"line number {i} " + "word " * 10 for i in range(30)])
        pieces = recall.say_pieces(text, size=300)
        self.assertGreater(len(pieces), 3)
        self.assertEqual(pieces[0][0], "00:00")
        for stamp, body, shown in pieces:
            self.assertNotIn("header", shown)
            self.assertLessEqual(len(shown), 600)
        # the last line of one piece starts the next
        for a, b in zip(pieces, pieces[1:]):
            self.assertEqual(a[2].splitlines()[-1], b[2].splitlines()[0])
        every = "\n".join(p[2] for p in pieces)
        for i in range(30):
            self.assertIn(f"line number {i} ", every)

    def test_no_piece_made_of_only_the_carried_line(self):
        text = stamped("short one", "short two")
        self.assertEqual(len(recall.say_pieces(text, size=30)), 2)
        self.assertEqual(len(recall.say_pieces(stamped("only line"), size=30)), 1)

    def test_one_huge_line_is_cut_and_not_repeated(self):
        text = stamped("a " * 2000, "tail line here")
        pieces = recall.say_pieces(text, size=200)
        self.assertLessEqual(max(len(p[2]) for p in pieces), 400)
        self.assertEqual(sum("tail line here" in p[2] for p in pieces), 1)

    def test_lines_without_stamp_keep_the_last_stamp(self):
        pieces = recall.say_pieces("[01:30] first\ncontinued without a stamp\n", size=500)
        self.assertEqual(pieces[0][0], "01:30")
        self.assertIn("continued without a stamp", pieces[0][1])

    def test_empty_and_header_only(self):
        self.assertEqual(recall.say_pieces(""), [])
        self.assertEqual(recall.say_pieces("# only header\n"), [])


class NotePiecesTest(unittest.TestCase):
    def test_one_piece_per_section_and_long_ones_cut_at_blank_lines(self):
        text = "# Title\n\nIntro.\n\n## Key points\n- a\n- b\n\n## Vocabulary\n" \
               + "\n\n".join(f"| word{i} | meaning |" for i in range(80))
        pieces = recall.note_pieces(text, size=400)
        heads = [h for h, _ in pieces]
        self.assertIn("Key points", heads)
        self.assertGreater(heads.count("Vocabulary"), 1)
        self.assertTrue(all(len(t) <= 800 for _, t in pieces))


class SyncTest(Base):
    def test_index_then_untouched_then_changed_then_deleted(self):
        a = make(self.root, "2026-11-03_0900_biology", "Biology",
                 ["Plants use photosynthesis to make sugar from light."])
        make(self.root, "2026-11-04_1000_calculus", "Calculus",
             ["A derivative is the slope of a curve."])
        self.assertEqual(self.sync(), (2, 0))
        self.assertEqual(self.sync(), (0, 0), "untouched recordings are not re-read")
        self.assertEqual(len(self.find("photosynthesis")), 1)

        (a / "transcript.txt").write_text(stamped("Mitochondria make energy for the cell."))
        os.utime(a / "transcript.txt", ns=(1, 1))
        self.assertEqual(self.sync(), (1, 0))
        self.assertEqual(self.find("photosynthesis"), [])
        self.assertEqual(len(self.find("mitochondria")), 1)

        import shutil
        shutil.rmtree(a)
        self.assertEqual(self.sync(), (0, 1))
        self.assertEqual(self.find("mitochondria"), [])
        self.assertEqual(recall.stats(self.db)["recordings"], 1)

    def test_changed_subject_or_summary_is_picked_up(self):
        f = make(self.root, "2026-11-03_0900_x", "Unsorted", ["We covered the water cycle."])
        self.sync()
        (f / "meta.json").write_text(json.dumps({"subject": "Geography", "kind": "class"}))
        self.assertEqual(self.sync(), (1, 0))
        self.assertEqual(self.find("water cycle")[0]["subject"], "Geography")
        (f / "summary.md").write_text("# T\n\n## Gist\nEvaporation and rain.")
        self.assertEqual(self.sync(), (1, 0))
        self.assertTrue(any(h["kind"] == "notes" for h in self.find("evaporation")))

    def test_recording_without_files_does_not_break_anything(self):
        (self.root / "2026-11-05_0800_empty").mkdir()
        self.assertEqual(self.sync(), (1, 0))
        self.assertEqual(self.find("anything at all"), [])

    def test_damaged_index_is_rebuilt(self):
        make(self.root, "2026-11-03_0900_biology", "Biology", ["Chlorophyll is green."])
        self.sync()
        self.db.write_bytes(b"this is not a database" * 50)
        self.assertEqual(self.sync(), (1, 0))
        self.assertEqual(len(self.find("chlorophyll")), 1)


class SearchTest(Base):
    def setUp(self):
        super().setUp()
        make(self.root, "2026-11-03_0900_biology", "Biology", [
            "Today we start photosynthesis.", "Plants take in carbon dioxide and light.",
            "The test on photosynthesis is next Friday, said the teacher.",
            "Chlorophyll is the green pigment."], title="Photosynthesis intro",
            summary="# Photosynthesis\n\n## Gist\nPlants make sugar from light.\n\n"
                    "## To do\nStudy for the photosynthesis test on Friday.")
        make(self.root, "2026-11-04_1000_calculus", "Calculus", [
            "A derivative is the slope of a curve.", "We practised derivatives of polynomials.",
            "Homework: exercises five and six."], title="Derivatives")
        make(self.root, "2026-11-05_1100_spanish", "Spanish", [
            "Los exámenes son el lunes.", "Repasamos los verbos irregulares.",
            "La profesora dijo que el examen es difícil."])
        make(self.root, "2026-11-06_1200_russian", "Russian", [
            "Домашнее задание: упражнение пять.", "Мы читали рассказ про море.",
            "Контрольная работа будет в пятницу."])
        make(self.root, "2026-11-07_0800_hall", "Break", [
            "Hey did you see the football game last night.", "The teacher is late again."],
            kind="break")
        self.sync()

    def test_finds_the_right_class_with_its_subject(self):
        hits = self.find("what did the teacher say about the photosynthesis test")
        self.assertTrue(hits)
        self.assertEqual({h["rec"] for h in hits}, {"2026-11-03_0900_biology"})
        self.assertTrue(any("next Friday" in h["shown"] for h in hits))
        self.assertEqual(hits[0]["subject"], "Biology")

    def test_stems_match_word_forms(self):
        hits = self.find("explain the derivative")
        self.assertEqual({h["rec"] for h in hits}, {"2026-11-04_1000_calculus"})

    def test_accents_do_not_matter_in_either_direction(self):
        for question in ("cuando son los examenes", "cuándo son los exámenes", "el examen"):
            hits = self.find(question)
            self.assertTrue(any(h["rec"].endswith("spanish") for h in hits), question)

    def test_russian_questions_and_word_endings(self):
        for question in ("какое было домашнее задание", "что задали на домашнюю работу",
                         "когда контрольная"):
            hits = self.find(question)
            self.assertTrue(any(h["rec"].endswith("russian") for h in hits), question)

    def test_the_subject_name_counts_even_when_nobody_says_it(self):
        # "Cybersecurity" is only the class's name here: the words said never contain it
        make(self.root, "2026-11-09_1300_cyber", "Cybersecurity",
             ["We talked about strong passwords and phishing emails."], title="Passwords")
        self.sync()
        for question in ("cybersecurity passwords", "what did we do in cybersecurity",
                         "cybersecurity homework"):
            hits = self.find(question)
            self.assertTrue(any(h["rec"].endswith("cyber") for h in hits), question)
        # and a subject name does not drag in other classes
        self.assertFalse(any(h["rec"].endswith("biology")
                             for h in self.find("cybersecurity passwords")))

    def test_general_question_matches_nothing(self):
        self.assertEqual(self.find("what did the teacher say today"), [])
        self.assertEqual(self.find("???"), [])
        self.assertEqual(self.find(""), [])

    def test_unrelated_question_finds_no_class(self):
        self.assertEqual(self.find("how do volcanoes form"), [])

    def test_only_common_words_matching_is_not_enough(self):
        # "started" is in nine pieces (a common word), "french" and "revolution" nowhere:
        # a piece needs half of the question's words or one distinctive word to count
        make(self.root, "2026-11-08_0900_busy", "Art",
             [f"we started exercise number {i}" for i in range(220)])
        self.sync()
        self.assertEqual(self.find("french revolution started"), [])
        self.assertTrue(self.find("photosynthesis started"), "one distinctive word is enough")

    def test_results_come_in_order_of_time(self):
        make(self.root, "2026-11-02_0800_biology", "Biology",
             [f"line {i} about plants and chlorophyll in the leaf " + "x " * 10 for i in range(60)],
             summary="# Plants\n\n## Gist\nPlants and chlorophyll.")
        self.sync()
        hits = [h for h in self.find("plants chlorophyll", per_rec=6)
                if h["rec"] == "2026-11-02_0800_biology"]
        kinds = [h["kind"] for h in hits]
        self.assertEqual(kinds, sorted(kinds, key=lambda k: k != "notes"),
                         "the notes come before what was said")
        said = [h["stamp"] for h in hits if h["kind"] == "say"]
        self.assertGreater(len(said), 1)
        self.assertEqual(said, sorted(said), "what was said is in the order it was said")
        # and recordings are in date order
        both = self.find("photosynthesis derivative", per_rec=2)
        self.assertEqual([h["rec"] for h in both], sorted(h["rec"] for h in both))

    def test_limits_per_recording_and_characters(self):
        hits = self.find("photosynthesis plants chlorophyll carbon", per_rec=1)
        self.assertEqual(len(hits), 1)
        hits = self.find("photosynthesis", limit_chars=60)
        self.assertLessEqual(sum(len(h["shown"]) for h in hits), 60)

    def test_labels_name_date_subject_and_stamp(self):
        hit = next(h for h in self.find("photosynthesis test friday") if h["kind"] == "say")
        text = recall.label(hit)
        self.assertIn("2026-11-03 09:00", text)
        self.assertIn("Biology", text)
        self.assertRegex(text, r"said at \[\d\d:\d\d\]")
        self.assertIn("[2026-11-03 09:00", recall.format_hits([hit]))

    def test_a_question_cannot_inject_search_syntax(self):
        for nasty in ('photosynthesis" OR "', "NEAR(a b) AND NOT", "* ^ - + ( ) :", "a OR b OR",
                      "photosynthesis; DROP TABLE piece"):
            self.find(nasty)   # must not raise
        self.assertEqual(recall.stats(self.db)["recordings"], 5)


class PeopleThreadsDigestTest(Base):
    PEOPLE = {"people": [
        {"id": "you", "name": "You", "about": "The student.", "facts": []},
        {"id": "johnson", "name": "Mr. Johnson", "role": "teacher", "about": "Teaches calculus",
         "facts": [{"text": "gave a quiz", "source": "2026-11-04_1000_calculus"}]},
        {"id": "maria", "name": "Maria Lindqvist", "role": "classmate", "aliases": ["Mari"],
         "about": "Sits behind", "facts": [{"text": "plays chess", "source": "x"}]},
        {"id": "t2", "name": "Cybersecurity teacher", "role": "teacher", "about": "unknown name",
         "facts": []},
        {"id": "noise", "name": "Zorbo", "role": "not_a_person", "about": "misheard", "facts": []},
        "broken entry",
    ], "links": [{"a": "johnson", "b": "maria", "how": "teaches"},
                 {"a": "johnson", "b": "t2", "how": "colleague of"}]}

    def test_only_people_the_question_touches(self):
        text = recall.relevant_people(self.PEOPLE, "what did johnson say about the quiz", "", [])
        self.assertIn("Mr. Johnson", text)
        self.assertIn("You", text)
        self.assertNotIn("Maria", text)
        self.assertNotIn("Cybersecurity teacher", text)

    def test_alias_and_found_passages_and_shared_recordings(self):
        text = recall.relevant_people(self.PEOPLE, "what is Mari like", "", [])
        self.assertIn("Maria Lindqvist", text)
        text = recall.relevant_people(self.PEOPLE, "the quiz", "Johnson handed it out", [])
        self.assertIn("Mr. Johnson", text)
        text = recall.relevant_people(self.PEOPLE, "the quiz", "", ["2026-11-04_1000_calculus"])
        self.assertIn("Mr. Johnson", text)

    def test_links_only_between_included_people_and_roles_do_not_match(self):
        text = recall.relevant_people(self.PEOPLE, "johnson and maria", "", [])
        self.assertIn("link: Mr. Johnson — teaches — Maria Lindqvist", text)
        self.assertNotIn("colleague", text)
        # the word "teacher" alone must not pull in every teacher
        text = recall.relevant_people(self.PEOPLE, "my teacher", "", [])
        self.assertNotIn("Johnson", text)
        self.assertNotIn("Zorbo", recall.relevant_people(self.PEOPLE, "zorbo", "", []))

    def test_empty_or_broken_data_is_fine(self):
        self.assertEqual(recall.relevant_people(None, "x", "", []), "")
        self.assertEqual(recall.relevant_people({"people": "oops"}, "x", "", []), "")
        self.assertEqual(recall.relevant_threads(None, "x", []), "")
        self.assertEqual(recall.relevant_threads({"threads": [None, 3]}, "x", []), "")

    def test_threads_by_words_and_by_recording(self):
        threads = {"threads": [
            {"title": "Science fair project", "status": "open", "events": [
                {"source": "2026-11-03_0900_biology", "text": "chose a topic: plants"}]},
            {"title": "Math test", "status": "done", "events": [
                {"source": "2026-11-04_1000_calculus", "text": "test on derivatives"}]},
            {"title": "Lunch plans", "status": "open", "events": []}]}
        text = recall.relevant_threads(threads, "how is the science project going", [])
        self.assertIn("Science fair project", text)
        self.assertNotIn("Math test", text)
        text = recall.relevant_threads(threads, "zzz", ["2026-11-04_1000_calculus"])
        self.assertIn("Math test", text)
        self.assertNotIn("Lunch", text)

    def test_digest_is_newest_real_classes_only(self):
        make(self.root, "2026-11-03_0900_biology", "Biology", ["x"],
             summary="# Plants\n\n## Gist\nWe studied plants and light.\n\n## Key points\n- a")
        make(self.root, "2026-11-04_1000_calculus", "Calculus", ["x"], title="Derivatives",
             summary="# Derivs\nThe slope of a curve.")
        make(self.root, "2026-11-05_0800_hall", "Break", ["x"], kind="break",
             summary="# Hallway\n\n## Gist\nFootball chat.")
        make(self.root, "2026-11-06_0800_nosummary", "Art", ["x"])
        text = recall.recent_digest(self.folders(), n=5)
        self.assertNotIn("Football", text)
        self.assertEqual(text.splitlines()[0].split(" · ")[1], "Calculus")
        self.assertIn("The slope of a curve", text)
        self.assertIn("We studied plants and light", text)
        self.assertNotIn("Key points", text)
        self.assertEqual(len(recall.recent_digest(self.folders(), n=1).splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
