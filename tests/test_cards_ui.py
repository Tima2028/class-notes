"""Tests for the Cards screen (cards_ui.py), run without a display (offscreen Qt).

The screen talks to the page service; here `api` is a small adapter that calls the real cards.py /
study.py code on a temp folder, with a fake AI. No real cards, classes, settings or model are used.
Skipped when PyQt6 is not installed.
"""
import os
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    import cards_ui
    HAVE_QT = True
except ImportError:   # pragma: no cover
    HAVE_QT = False

import brain  # noqa: E402
import cards  # noqa: E402
import recall  # noqa: E402
import study  # noqa: E402
from tests.test_recall import make  # noqa: E402

APP = QApplication.instance() or (QApplication([]) if HAVE_QT else None)


def fake_think(system, prompt, schema, timeout=0, **kw):
    if schema is cards.FILL_SCHEMA:
        return {"definition": "A made-up meaning.", "example": "An example.", "translation": ""}
    if schema is cards.FILL_MANY_SCHEMA:
        terms = [l.split(". ", 1)[1] for l in prompt.splitlines() if l[:1].isdigit() and ". " in l]
        return {"cards": [{"front": t, "definition": f"Meaning of {t}.", "example": "",
                           "translation": ""} for t in terms]}
    raise AssertionError("unexpected schema")


@unittest.skipUnless(HAVE_QT, "PyQt6 is not installed")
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
        brain.think = fake_think
        study.STUDY = root / "study"
        study.CARDS = study.STUDY / "cards.json"
        recall.DB = root / "NOT-THIS-ONE.db"
        self.graded, self.calls = [], []
        for subject, words in (("Cyber", ["hash", "vpn", "botnet", "patch", "sandbox"]),
                               ("Bio", ["cell", "enzyme", "osmosis"])):
            for word in words:
                cards.make_card(subject, word, f"The meaning of {word}. More text.")
        self.page = cards_ui.CardsPage(self.api)

    def tearDown(self):
        self.page.close()
        APP.processEvents()
        poisoned = recall.DB.exists()
        for module, name, value in self.saved:
            setattr(module, name, value)
        self.tmp.cleanup()
        self.assertFalse(poisoned, "a test used the default index file")

    def api(self, path, body=None, timeout=20):
        """What ui.py does for these routes, minus the HTTP."""
        self.calls.append(path)
        url = urllib.parse.urlparse(path)
        query = urllib.parse.parse_qs(url.query)
        arg = lambda key: (query.get(key) or [""])[0]  # noqa: E731
        route = url.path
        try:
            if body is None:
                if route == "/api/cards":
                    return {"decks": cards.deck_list(), "cards": cards.all_cards(arg("subject") or None),
                            "activity": study.activity(), "subjects": []}
                if route == "/api/cards/vocab":
                    return {"words": cards.vocab_candidates(arg("subject") or None)}
                if route == "/api/cards/quiz":
                    return {"quiz": cards.quiz_options(arg("id"), reverse=arg("reverse") == "1")}
                if route == "/api/cards/match":
                    return {"cards": cards.match_set(arg("subject") or None)}
                if route == "/api/study/due":
                    return {"cards": study.due(arg("subject") or None)}
            if route == "/api/study/grade":
                self.graded.append((body["id"], body["knew"]))
                return {"card": study.grade(body["id"], body["knew"])}
            if route == "/api/study/delete_card":
                return {"ok": study.delete_card(body["id"])}
            if route == "/api/cards/add":
                return {"card": cards.make_card(body["subject"], body["front"], body["back"],
                                                body.get("example", ""), body.get("translation", ""))}
            if route == "/api/cards/update":
                return {"card": cards.update_card(body["id"], body["fields"])}
            if route == "/api/cards/fill":
                return {"suggestion": cards.fill(body["front"], body["subject"])}
            if route == "/api/cards/fill_many":
                return cards.fill_many(body["terms"], body["subject"])
            if route == "/api/cards/import_vocab":
                return cards.import_vocab(body["subject"], body.get("fronts"))
        except ValueError as exc:
            return {"error": str(exc)}
        raise AssertionError(f"unexpected call {path}")

    def wait(self, ms=50):
        QTest.qWait(ms)

    def key(self, widget, key):
        QTest.keyClick(widget, key)
        APP.processEvents()


class HomeTest(Base):
    def test_decks_and_empty_state(self):
        self.page.refresh()
        titles = [w.text() for w in self.page.deck_box.findChildren(cards_ui.QLabel)
                  if w.objectName() == "cardFront"]
        self.assertEqual(sorted(titles), ["Bio", "Cyber"])
        self.assertIn("8 cards", self.page.stats.text())
        study.save_cards([])
        self.page.refresh()
        texts = " ".join(w.text() for w in self.page.deck_box.findChildren(cards_ui.QLabel))
        self.assertIn("Make your first flashcards", texts)

    def test_a_service_error_is_said_not_raised(self):
        self.page.api = lambda *a, **k: (_ for _ in ()).throw(OSError("service down"))
        self.page.refresh()
        self.assertIn("Could not load", self.page.note.text())

    def test_quiz_needs_enough_cards_and_match_needs_three(self):
        study.save_cards(study.load_cards()[:2])
        self.page.refresh()
        self.page.start("Cyber", "quiz")
        self.assertIn("at least 4 cards", self.page.note.text())
        self.assertNotEqual(self.page.stack.currentIndex(), self.page.PLAY)
        self.page.start("Cyber", "match")
        self.assertIn("at least 3 cards", self.page.note.text())

    def test_nothing_due_says_so(self):
        for card in study.load_cards():
            study.grade(card["id"], True)
        self.page.refresh()
        self.page.start("Bio", "flip")
        self.assertIn("Nothing to review", self.page.note.text())
        self.page.start("Bio", "flip", everything=True)
        self.assertEqual(self.page.stack.currentIndex(), self.page.PLAY)


class FlipTest(Base):
    def test_flip_grade_once_and_missed_cards_come_back(self):
        self.page.refresh()
        self.page.start("Bio", "flip")
        session = self.page.session
        first = session.queue[0]["front"]
        self.key(session, Qt.Key.Key_2)                     # not flipped yet: ignored
        self.assertEqual(self.graded, [])
        self.key(session, Qt.Key.Key_Space)
        self.assertTrue(session.back.isVisibleTo(session) or session.flipped)
        self.key(session, Qt.Key.Key_1)                     # "not yet"
        self.assertEqual(len(self.graded), 1)
        self.assertFalse(self.graded[0][1])
        self.assertEqual(session.queue[-1]["front"], first, "a missed card goes to the end")
        for _ in range(10):                                  # know everything from here on
            if self.page.stack.currentIndex() != self.page.PLAY:
                break
            self.key(session, Qt.Key.Key_Space)
            self.key(session, Qt.Key.Key_2)
        self.assertEqual(self.page.stack.currentIndex(), self.page.DONE)
        self.assertEqual(len(self.graded), 3, "every card is graded exactly once")
        first_card = next(c for c in study.load_cards() if c["front"] == first)
        self.assertEqual(first_card["box"], 1, "its first answer (a miss) is what counts")

    def test_stop_midway_keeps_the_graded_ones(self):
        self.page.refresh()
        self.page.start("Cyber", "flip")
        session = self.page.session
        self.key(session, Qt.Key.Key_Space)
        self.key(session, Qt.Key.Key_2)
        self.page.stop()
        self.assertEqual(self.page.stack.currentIndex(), self.page.HOME)
        self.assertIn("1 card saved", self.page.note.text())

    def test_a_failed_grade_save_does_not_stop_practising(self):
        self.page.refresh()
        self.page.start("Bio", "flip")
        session = self.page.session
        session.api = lambda *a, **k: (_ for _ in ()).throw(OSError("down"))
        self.key(session, Qt.Key.Key_Space)
        self.key(session, Qt.Key.Key_2)
        self.assertEqual(len(session.results), 1)

    def test_done_screen_offers_the_missed_cards(self):
        self.page.refresh()
        self.page.start("Bio", "flip", everything=True)
        session = self.page.session
        self.key(session, Qt.Key.Key_Space)
        self.key(session, Qt.Key.Key_1)
        for _ in range(10):
            if self.page.stack.currentIndex() != self.page.PLAY:
                break
            self.key(session, Qt.Key.Key_Space)
            self.key(session, Qt.Key.Key_2)
        texts = [b.text() for b in self.page.done.findChildren(cards_ui.QPushButton)]
        self.assertTrue(any(t.startswith("Practise the 1 I missed") for t in texts), texts)


class QuizTest(Base):
    def test_right_and_wrong_answers_are_graded_and_shown(self):
        self.page.refresh()
        self.page.start("Cyber", "quiz")
        session = self.page.session
        quiz = session.quiz
        self.assertEqual(len(session.buttons), len(quiz["options"]))
        wrong = (quiz["answer"] + 1) % len(quiz["options"])
        self.key(session, getattr(Qt.Key, f"Key_{wrong + 1}"))
        self.assertEqual(self.graded[0][1], False)
        self.key(session, getattr(Qt.Key, f"Key_{quiz['answer'] + 1}"))   # locked: ignored
        self.assertEqual(len(self.graded), 1)
        self.assertTrue(session.next.isVisibleTo(session))
        self.key(session, Qt.Key.Key_Space)                                # next question
        self.assertEqual(session.index, 1)
        session.choose(session.quiz["answer"])
        self.assertTrue(self.graded[1][1])

    def test_a_finished_quiz_reports(self):
        self.page.refresh()
        self.page.start("Bio", "quiz")
        session = self.page.session
        for _ in range(3):
            session.choose(session.quiz["answer"])
            session.advance()
        self.assertEqual(self.page.stack.currentIndex(), self.page.DONE)


class MatchTest(Base):
    def test_matching_grades_and_misses_count(self):
        self.page.refresh()
        self.page.start("Cyber", "match")
        session = self.page.session
        ids = list(session.word_buttons)
        a, b = ids[0], ids[1]
        session.pick_word(a)
        session.pick_meaning(b)                   # wrong
        session.pick_word(a)
        session.pick_meaning(a)                   # right, after one miss
        session.pick_word(b)
        session.pick_meaning(b)                   # right, but b was also part of the miss
        results = dict(session.results)
        self.assertFalse(results[a])
        self.assertFalse(results[b])
        for other in ids[2:]:
            session.pick_word(other)
            session.pick_meaning(other)
        self.assertTrue(all(results.get(i, dict(session.results)[i]) is not None for i in ids))
        self.assertEqual(sum(1 for _, ok in session.results if ok), len(ids) - 2)
        self.wait(800)
        self.assertEqual(self.page.stack.currentIndex(), self.page.DONE)

    def test_pressing_stop_right_after_a_wrong_pick_does_not_crash(self):
        """Regression: a timer outliving the game touched deleted buttons, and PyQt aborts the
        whole app on an exception inside a slot."""
        self.page.refresh()
        self.page.start("Cyber", "match")
        session = self.page.session
        ids = list(session.word_buttons)
        session.pick_word(ids[0])
        session.pick_meaning(ids[1])              # wrong: a 450 ms timer starts
        self.page.stop()
        self.page.start("Bio", "flip", everything=True)   # the old game's widgets are deleted
        self.wait(900)                                    # would have aborted before the fix
        self.assertEqual(self.page.stack.currentIndex(), self.page.PLAY)


class EditorTest(Base):
    def dialog(self, **kw):
        dialog = cards_ui.CardDialog(self.page, self.api, ["Bio", "Cyber"], **kw)
        dialog.show()
        return dialog

    def test_fill_with_ai_then_save(self):
        dialog = self.dialog(subject="Bio")
        dialog.front.setText("photosynthesis")
        dialog.ask_ai()
        for _ in range(40):
            APP.processEvents()
            self.wait(25)
            if dialog.back_text():
                break
        self.assertEqual(dialog.back_text(), "A made-up meaning.")
        self.assertEqual(self.calls.count("/api/cards/fill"), 1)
        self.assertEqual([c for c in study.load_cards() if c["front"] == "photosynthesis"], [],
                         "nothing is saved until Save")
        dialog.save()
        self.assertEqual(dialog.saved[0]["front"], "photosynthesis")
        self.assertTrue([c for c in study.load_cards() if c["front"] == "photosynthesis"])

    def test_messages_for_empty_fields_and_duplicates(self):
        dialog = self.dialog(subject="Bio")
        dialog.ask_ai()
        self.assertIn("Type the word", dialog.note.text())
        dialog.front.setText("cell")
        dialog.back.setPlainText("again")
        dialog.save()
        self.assertIn("already have a card", dialog.note.text())
        self.assertEqual(dialog.saved, [])
        dialog.front.setText("")
        dialog.save()
        self.assertIn("word or question", dialog.note.text())

    def test_save_and_add_another_clears_the_fields(self):
        dialog = self.dialog(subject="Bio")
        dialog.front.setText("nucleus")
        dialog.back.setPlainText("The control centre of a cell.")
        dialog.save(again=True)
        self.assertEqual((dialog.front.text(), dialog.back_text()), ("", ""))
        self.assertEqual(len(dialog.saved), 1)
        self.assertTrue(dialog.isVisible())

    def test_editing_keeps_the_schedule_and_the_ai_error_is_shown(self):
        card = study.load_cards()[0]
        study.grade(card["id"], True)
        card = study.load_cards()[0]
        dialog = self.dialog(card=card)
        dialog.back.setPlainText("A better meaning.")
        dialog.save()
        updated = next(c for c in study.load_cards() if c["id"] == card["id"])
        self.assertEqual((updated["back"], updated["box"]), ("A better meaning.", 1))
        dialog = self.dialog(subject="Bio")
        dialog.got_ai(None, RuntimeError("The AI is off"))
        self.assertIn("The AI is off", dialog.note.text())
        self.assertTrue(dialog.fill.isEnabled())


class BulkTest(Base):
    def setUp(self):
        super().setUp()
        make(brain.CLASSES, "2026-11-03_0900_cyber", "Cyber", ["x"],
             summary="## New vocabulary\n| Word | Meaning |\n|---|---|\n| malware | Bad software. |\n"
                     "| phishing | Fake emails. |\n| hash | already a card |\n")

    def test_words_from_notes_leave_out_existing_cards_and_import_the_ticked_ones(self):
        dialog = cards_ui.BulkDialog(self.page, self.api, subject="Cyber", subjects=["Cyber"])
        dialog.show()
        self.assertEqual(sorted(r["front"] for r in dialog.candidates), ["malware", "phishing"])
        self.assertEqual(dialog.add_button.text(), "Add 0 cards")
        dialog.notes_list.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(dialog.add_button.text(), "Add 1 card")
        dialog.add()
        self.assertEqual(dialog.added, 1)
        self.assertEqual(len(dialog.candidates), 1, "the list is refreshed")

    def test_typed_words_go_through_one_ai_call_and_only_ticked_ones_are_added(self):
        dialog = cards_ui.BulkDialog(self.page, self.api, subject="Bio", subjects=["Bio"])
        dialog.show()
        dialog.mode(1)
        dialog.words.setPlainText("zygote\n\nmeiosis\nzygote")
        dialog.ask_ai()
        for _ in range(40):
            APP.processEvents()
            self.wait(25)
            if dialog.suggested:
                break
        self.assertEqual([s["front"] for s in dialog.suggested], ["zygote", "meiosis"])
        self.assertEqual(self.calls.count("/api/cards/fill_many"), 1)
        dialog.typed_list.item(1).setCheckState(Qt.CheckState.Unchecked)
        dialog.add()
        self.assertEqual(dialog.added, 1)
        self.assertEqual([c["front"] for c in study.load_cards() if c["subject"] == "Bio"
                          and c["front"] in ("zygote", "meiosis")], ["zygote"])


class BrowseTest(Base):
    def test_browse_search_and_delete(self):
        self.page.refresh()
        self.page.open_browse("Cyber")
        self.assertIn("5 cards", self.page.browse_title.text())
        self.page.search.setText("bot")
        self.assertIn("1 card", self.page.browse_title.text())
        self.page.search.setText("zzz")
        self.assertIn("0 cards", self.page.browse_title.text())
        self.page.search.setText("")
        card = next(c for c in study.load_cards() if c["front"] == "hash")
        original = cards_ui.QMessageBox.question
        cards_ui.QMessageBox.question = staticmethod(
            lambda *a, **k: cards_ui.QMessageBox.StandardButton.Yes)
        try:
            self.page.delete_card(card)
        finally:
            cards_ui.QMessageBox.question = original
        self.assertIn("4 cards", self.page.browse_title.text())
        self.assertNotIn("hash", [c["front"] for c in study.load_cards()])


if __name__ == "__main__":
    unittest.main()
