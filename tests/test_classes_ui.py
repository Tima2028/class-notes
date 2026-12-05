"""The calendar popup and the By day / By subject switch (classes_ui.py), offscreen Qt, made-up days.
Skipped when PyQt6 is not installed."""
import datetime as dt
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from PyQt6.QtWidgets import QApplication
    import classes_ui
    HAVE_QT = True
except ImportError:   # pragma: no cover
    HAVE_QT = False

APP = QApplication.instance() or (QApplication([]) if HAVE_QT else None)
COLOURS = {"text": "#000000", "accent_text": "#0036a8", "accent_soft": "#dce6ff"}
DAYS = {dt.date(2026, 12, 4), dt.date(2026, 12, 5), dt.date(2026, 11, 18)}
TODAY = dt.date(2026, 12, 5)


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class Popup(unittest.TestCase):
    def test_a_day_with_recordings_is_chosen(self):
        popup = classes_ui.DatePopup(None, DAYS, COLOURS, TODAY)
        got = []
        popup.chosen.connect(got.append)
        popup.choose(classes_ui.to_qdate(dt.date(2026, 12, 4)))
        self.assertEqual(got, [dt.date(2026, 12, 4)])

    def test_a_day_without_recordings_says_so_and_chooses_nothing(self):
        popup = classes_ui.DatePopup(None, DAYS, COLOURS, TODAY)
        got = []
        popup.chosen.connect(got.append)
        popup.choose(classes_ui.to_qdate(dt.date(2026, 11, 12)))
        self.assertEqual(got, [])
        self.assertEqual(popup.note.text(), "No recordings on 12 November")

    def test_no_recordings_at_all_still_opens(self):
        popup = classes_ui.DatePopup(None, set(), COLOURS, TODAY)
        popup.choose(classes_ui.to_qdate(TODAY))
        self.assertEqual(popup.note.text(), "No recordings on 5 December")

    def test_marked_days_have_their_own_format(self):
        popup = classes_ui.DatePopup(None, DAYS, COLOURS, TODAY)
        formats = popup.calendar.dateTextFormat()
        self.assertEqual(set(formats), {classes_ui.to_qdate(d) for d in DAYS})


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class Bar(unittest.TestCase):
    def test_switch_shows_the_mode_and_tells_the_app(self):
        bar = classes_ui.ClassesBar("day", lambda: COLOURS)
        modes = []
        bar.by_changed.connect(modes.append)
        self.assertTrue(bar.buttons["day"].isChecked())
        bar.buttons["subject"].click()
        self.assertEqual(modes, ["subject"])
        self.assertTrue(bar.buttons["subject"].isChecked())
        self.assertFalse(bar.buttons["day"].isChecked())
        bar.buttons["subject"].click()      # clicking the one that is on keeps it on
        self.assertTrue(bar.buttons["subject"].isChecked())


if __name__ == "__main__":
    unittest.main()
