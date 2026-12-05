"""Tests for the Home screen of the Simple app (home_guide.py + app.py), offscreen Qt, 2026-12-05.

The window talks to the page service through app.call; here that is a small fake with a state
dict, and the chat-news and view files are in a temp folder. No real recordings, settings or
service are touched, and nothing is sent to the real service. Skipped when PyQt6 is missing.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("CLASSNOTE_VOICE_MUTE", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import home_guide  # noqa: E402

try:
    from PyQt6.QtWidgets import QApplication
    import app
    HAVE_QT = True
except ImportError:   # pragma: no cover
    HAVE_QT = False

APP = QApplication.instance() or (QApplication([]) if HAVE_QT else None)


class Guide(unittest.TestCase):
    """The text itself: what a new student should be told."""

    def test_says_what_the_app_does_and_how_long_to_record(self):
        html = home_guide.guide_html({"muted": "#777777", "raised": "#eeeeee"})
        for words in ("Start recording", "speech into text", "main points", "new words",
                      "homework", "test dates", "Study", "Cards", "30 minutes", "10-minute"):
            self.assertIn(words, html)

    def test_one_line_for_each_tab_of_the_simple_app(self):
        self.assertEqual([name for name, _ in home_guide.TABS], ["Home", "Classes", "Study", "Cards"])
        html = home_guide.guide_html({"muted": "#777777", "raised": "#eeeeee"})
        for name in ("Home", "Classes", "Study", "Cards"):
            self.assertIn(f"<b>{name}</b>", html)

    def test_only_uses_colours_of_the_look(self):
        html = home_guide.guide_html({"muted": "#123456", "raised": "#abcdef"})
        self.assertIn("#123456", html)
        self.assertIn("#abcdef", html)
        # no other colour is written in
        import re
        self.assertEqual(set(re.findall(r"#[0-9a-fA-F]{6}", html)), {"#123456", "#abcdef"})

    @unittest.skipUnless(HAVE_QT, "PyQt6 is not installed")
    def test_every_look_makes_the_guide(self):
        for name, look in app.LOOKS.items():
            for mode in ("dark", "light"):
                colours = look[mode] if mode in look else None
                if not colours:
                    continue
                merged = {**app.THEMES["dark"], **colours}
                self.assertIn("Start recording", home_guide.guide_html(merged), (name, mode))


@unittest.skipUnless(HAVE_QT, "PyQt6 is not installed")
class HomeScreen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = [(app, "call", app.call), (app, "EVENTS", app.EVENTS),
                      (app, "VIEW_FILE", app.VIEW_FILE)]
        app.EVENTS, app.VIEW_FILE = self.tmp / "chat_events.json", self.tmp / "view.json"
        self.posts = []
        self.state = {"recording": False, "seconds": 0, "marks": 0, "folder": None,
                      "transcribing": None, "summarizing": None, "processing": [], "notes": {},
                      "rebuilding": None, "pack": {}, "error": None, "ask": {}, "check": {},
                      "ai": "claude", "setup_done": True, "look": "", "backup": {}, "available": {},
                      "switches": {}, "cards_due": {}, "classes": [], "ai_check": {}}

        def fake(path, body=None, timeout=20):
            if body is not None:
                self.posts.append(path)
            if path == "/api/start":
                self.state.update(recording=True, folder="x")
                return dict(self.state)
            if path == "/api/stop":
                self.state.update(recording=False)
                return dict(self.state)
            if path == "/api/state":
                return dict(self.state)
            if path == "/api/asks":
                return {"asks": []}
            return {}
        app.call = fake
        self.win = app.Window()
        self.win.poll.stop()
        self.win.tray.hide()
        self.win.resize(820, 560)
        self.win.show()
        APP.processEvents()

    def tearDown(self):
        self.win.poll.stop()
        self.win.meter_timer.stop()
        self.win.close()
        self.win.deleteLater()
        for obj, name, value in self.saved:
            setattr(obj, name, value)

    def chat_text(self):
        return self.win.chat.toPlainText()

    def test_simple_home_has_one_big_button_and_the_guide(self):
        win = self.win
        win.show_tab("ask")
        self.assertTrue(win.home_top.isVisibleTo(win))
        self.assertFalse(win.composer.isVisibleTo(win))      # no second record button on screen
        self.assertEqual(win.home_record.text().strip(), "Start recording")
        text = self.chat_text()
        self.assertIn("Class Notes listens to your class", text)
        self.assertIn("WHAT EACH TAB IS FOR", text)
        self.assertNotIn("I'm your school assistant", text)   # the old chat welcome is gone

    def test_big_button_uses_the_same_recorder_and_the_bar_sits_under_it(self):
        win = self.win
        win.show_tab("ask")
        win.home_record.click()
        self.assertEqual(self.posts, ["/api/start"])
        self.assertEqual(win.home_record.text().strip(), "Stop recording")
        self.assertTrue(win.home_record.isEnabled())
        self.assertTrue(win.rec_bar.isVisibleTo(win))
        layout = win.ask_layout
        self.assertLess(layout.indexOf(win.rec_bar), layout.indexOf(win.chat_stack))
        win.home_record.click()
        self.assertEqual(self.posts, ["/api/start", "/api/stop"])
        self.assertEqual(win.home_record.text().strip(), "Start recording")

    def test_button_waits_while_the_last_class_is_turned_into_text(self):
        self.state["transcribing"] = "2026-12-05_0900_x"
        self.win.refresh()
        self.assertFalse(self.win.home_record.isEnabled())

    def test_recording_news_stays_under_the_guide_newest_first(self):
        now = time.time()
        app.EVENTS.write_text(json.dumps([
            {"at": now - 60, "text": "📝 Notes ready: **Biology** (Biology) — [open the summary](cn://open/a)"},
            {"at": now - 30, "text": "📝 Notes ready: **History** (History) — [open the summary](cn://open/b)"}]))
        self.win.show_tab("ask")
        text = self.chat_text()
        self.assertLess(text.index("WHAT EACH TAB IS FOR"), text.index("Latest"))
        self.assertLess(text.index("History"), text.index("Biology"))

    def test_a_finished_class_brings_its_news_into_view_but_start_does_not(self):
        win = self.win
        win.show_tab("ask")
        win.chat.resize(win.chat.width(), 120)   # a small pane: the guide needs scrolling
        APP.processEvents()
        bar = win.chat.verticalScrollBar()
        now = time.time()
        app.EVENTS.write_text(json.dumps([{"at": now, "text": "🔴 Recording started."}]))
        win.load_chat()
        self.assertEqual(bar.value(), 0)
        app.EVENTS.write_text(json.dumps([
            {"at": now, "text": "🔴 Recording started."},
            {"at": now + 1, "text": "📝 Notes ready: **Biology** (Biology) — [open the summary](cn://open/a)"}]))
        win.load_chat()
        self.assertGreater(bar.value(), 0)

    def test_how_to_use_this_app_goes_to_the_top_of_home(self):
        win = self.win
        win.show_tab("cards")
        self.assertTrue(win.guide_action.isVisible())
        win.show_guide()
        self.assertEqual(win.tab, "ask")
        self.assertEqual(win.chat.verticalScrollBar().value(), 0)
        self.assertIn("How to use this app", [a.text() for a in win.options_menu.actions()])

    def test_full_app_is_not_changed(self):
        win = self.win
        win.set_simple(False)
        win.show_tab("ask")
        self.assertFalse(win.home_top.isVisibleTo(win))
        self.assertTrue(win.composer.isVisibleTo(win))
        self.assertFalse(win.guide_action.isVisible())
        layout = win.ask_layout
        self.assertGreater(layout.indexOf(win.rec_bar), layout.indexOf(win.chat_stack))
        self.assertIn("I'm your school assistant", self.chat_text())
        win.set_simple(True)   # and back
        self.assertTrue(win.home_top.isVisibleTo(win))
        self.assertLess(layout.indexOf(win.rec_bar), layout.indexOf(win.chat_stack))


if __name__ == "__main__":
    unittest.main()
