"""Offline tests for classes_view.py (the Classes list: days, headers, row text, view.json).
Made-up recordings only; no Qt, no service, nothing written outside a temp folder."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classes_view as cv  # noqa: E402

TODAY = dt.date(2026, 12, 5)   # a Saturday


def rec(date, clock, subject="cybersecurity", group="Cybersecurity", title="A topic",
        transcript=True, summary=False, **extra):
    return {"id": f"{date}_{clock.replace(':', '')}_{subject}", "date": date, "time": clock,
            "subject": subject, "group": group, "title": title, "transcript": transcript,
            "summary": summary, "mb": 1.0, "health": "", **extra}


# newest first, like the service sends them
CLASSES = [
    rec("2026-12-05", "14:00", "break", "Break", "Hallway talk"),
    rec("2026-12-05", "09:00", "math", "AP Calculus", "Limits and continuity", summary=True),
    rec("2026-12-04", "10:30", "class", "", "", transcript=False),
    rec("2026-12-04", "08:15", "business", "Business", "Market research", summary=True),
    rec("2026-11-18", "17:56", "conversation", "Conversation", "Friends talk"),
    rec("2025-12-24", "11:00", "history", "History", "Old class"),
]


class ByDay(unittest.TestCase):
    def test_newest_day_first_and_each_day_in_time_order(self):
        groups = cv.group_by_day(CLASSES)
        self.assertEqual([d for d, _ in groups],
                         ["2026-12-05", "2026-12-04", "2026-11-18", "2025-12-24"])
        self.assertEqual([c["time"] for c in groups[0][1]], ["09:00", "14:00"])
        self.assertEqual([c["time"] for c in groups[1][1]], ["08:15", "10:30"])

    def test_every_recording_appears_once(self):
        groups = cv.group_by_day(CLASSES)
        self.assertEqual(sorted(c["id"] for _, members in groups for c in members),
                         sorted(c["id"] for c in CLASSES))

    def test_a_bad_date_goes_last_and_never_crashes(self):
        odd = rec("", "10:00", "x", "", "")
        groups = cv.group_by_day(CLASSES + [odd])
        self.assertEqual(groups[-1][0], "")
        self.assertEqual(cv.day_label("", TODAY), "Date unknown")

    def test_nothing_recorded(self):
        self.assertEqual(cv.group_by_day([]), [])
        self.assertEqual(cv.group_by_subject([]), [])


class Headers(unittest.TestCase):
    def test_today_and_yesterday_and_older(self):
        self.assertEqual(cv.day_label("2026-12-05", TODAY), "Today · Saturday, 5 December")
        self.assertEqual(cv.day_label("2026-12-04", TODAY), "Yesterday · Friday, 4 December")
        self.assertEqual(cv.day_label("2026-12-03", TODAY), "Thursday, 3 December")

    def test_year_shown_only_when_not_this_year(self):
        self.assertEqual(cv.day_label("2025-12-24", TODAY), "Wednesday, 24 December 2025")
        self.assertEqual(cv.short_date("2025-12-24", TODAY), "Wed 24 Dec 2025")
        self.assertEqual(cv.short_date("2026-12-03", TODAY), "Thu 3 Dec")

    def test_yesterday_across_a_year_end(self):
        self.assertEqual(cv.day_label("2025-12-31", dt.date(2026, 1, 1)),
                         "Yesterday · Wednesday, 31 December")

    def test_names_are_english_whatever_the_computer_language(self):
        # built from tables, not strftime, so a Russian or Spanish desktop cannot change them
        self.assertEqual(cv.long_date(dt.date(2026, 3, 9), TODAY), "Monday, 9 March")


class GoToDate(unittest.TestCase):
    def test_marked_days(self):
        days = cv.days_with_recordings(CLASSES)
        self.assertIn(dt.date(2026, 12, 4), days)
        self.assertNotIn(dt.date(2026, 12, 3), days)
        self.assertEqual(len(days), 4)

    def test_first_recording_of_a_day_is_the_earliest(self):
        self.assertEqual(cv.first_of_day(CLASSES, dt.date(2026, 12, 4)), "2026-12-04_0815_business")
        self.assertEqual(cv.first_of_day(CLASSES, dt.date(2026, 12, 5)), "2026-12-05_0900_math")

    def test_a_day_with_nothing_gives_none_and_a_plain_message(self):
        self.assertIsNone(cv.first_of_day(CLASSES, dt.date(2026, 11, 12)))
        self.assertEqual(cv.no_recordings_message(dt.date(2026, 11, 12), TODAY),
                         "No recordings on 12 November")
        self.assertEqual(cv.no_recordings_message(dt.date(2025, 11, 12), TODAY),
                         "No recordings on 12 November 2025")


class BySubject(unittest.TestCase):
    def test_keeps_the_old_grouping(self):
        names = [n for n, _ in cv.group_by_subject(CLASSES)]
        self.assertEqual(names, ["Break", "AP Calculus", "Not sorted yet", "Business",
                                 "Conversation", "History"])

    def test_the_recording_being_summarized_has_its_own_group(self):
        names = [n for n, _ in cv.group_by_subject(CLASSES, "2026-12-04_1030_class")]
        self.assertIn("Being summarized…", names)
        self.assertNotIn("Not sorted yet", names)


class Rows(unittest.TestCase):
    def parts(self, info, outcome=None, **kw):
        return cv.row_parts(info, outcome, TODAY, **kw)

    def test_a_class_shows_topic_subject_time_and_status(self):
        got = self.parts(CLASSES[1])
        self.assertEqual(got["title"], "Limits and continuity")
        self.assertEqual(got["facts"], "AP Calculus · 09:00")
        self.assertEqual(got["status"], "Notes ready")
        self.assertFalse(got["dim"])

    def test_breaks_and_conversations_are_dimmed_not_hidden(self):
        self.assertTrue(self.parts(CLASSES[0])["dim"])
        self.assertTrue(self.parts(CLASSES[4])["dim"])
        self.assertEqual(cv.kind_of(CLASSES[0]), "break")

    def test_a_part_the_recorder_called_break_but_the_notes_sorted_into_a_subject_is_a_class(self):
        self.assertEqual(cv.kind_of(rec("2026-12-05", "10:00", "break", "Business")), "class")
        self.assertEqual(cv.kind_of(rec("2026-12-05", "10:00", "break", "Unsorted")), "break")
        self.assertEqual(cv.kind_of(rec("2026-12-05", "10:00", "break", "")), "break")

    def test_status_in_plain_words(self):
        text_only = rec("2026-12-05", "10:00", summary=False)
        self.assertEqual(self.parts(text_only)["status"], "Only text")
        self.assertEqual(self.parts(text_only, {"notes": "no-speech"})["status"], "No speech")
        self.assertEqual(self.parts(text_only, {"notes": "failed", "notes_error": "x"})["status"],
                         "Notes failed")
        self.assertEqual(self.parts(text_only, summarizing=text_only["id"])["status"],
                         "Writing the notes…")
        self.assertEqual(self.parts(CLASSES[2])["status"], "Text not ready yet")
        # a summary that exists wins over an old failure mark
        self.assertEqual(self.parts(CLASSES[1], {"notes": "failed"})["status"], "Notes ready")

    def test_no_title_falls_back_to_the_subject_never_to_an_empty_line(self):
        self.assertEqual(self.parts(CLASSES[2])["title"], "Class")
        self.assertEqual(self.parts(CLASSES[2])["facts"], "Not sorted yet · 10:30")

    def test_by_subject_rows_name_the_date_instead_of_the_subject(self):
        got = self.parts(CLASSES[3], with_date=True)
        self.assertEqual(got["facts"], "Fri 4 Dec · 08:15")

    def test_length_only_when_known(self):
        self.assertEqual(self.parts(rec("2026-12-05", "10:00", seconds=45 * 60))["facts"],
                         "Cybersecurity · 10:00 · 45 min")
        self.assertEqual(cv.length_text({"seconds": 80 * 60}), "1 h 20 min")
        self.assertEqual(cv.length_text({"minutes": 50}), "50 min")
        for nothing in ({}, {"seconds": None}, {"seconds": 5}, {"seconds": "long"}):
            self.assertEqual(cv.length_text(nothing), "")

    def test_odd_input_does_not_crash(self):
        got = self.parts({"id": "x", "date": "garbage"})
        self.assertEqual(got["title"], "Recording")
        self.assertEqual(got["status"], "Text not ready yet")


class ViewFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "view.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_default_is_by_day_when_there_is_no_file(self):
        self.assertEqual(cv.classes_by(self.path), "day")

    def test_choice_is_remembered_and_other_keys_stay(self):
        self.path.write_text(json.dumps({"simple": False}))
        cv.save_classes_by("subject", self.path)
        self.assertEqual(cv.classes_by(self.path), "subject")
        self.assertEqual(json.loads(self.path.read_text()), {"simple": False, "classes_by": "subject"})
        cv.save_classes_by("day", self.path)
        self.assertEqual(json.loads(self.path.read_text())["simple"], False)
        self.assertEqual(cv.classes_by(self.path), "day")

    def test_unknown_values_and_damaged_files_fall_back_to_day(self):
        self.path.write_text(json.dumps({"classes_by": "week"}))
        self.assertEqual(cv.classes_by(self.path), "day")
        for broken in ("{not json", "[1, 2]", ""):
            self.path.write_text(broken)
            self.assertEqual(cv.classes_by(self.path), "day")
        cv.save_classes_by("week", self.path)          # nonsense is never written
        self.assertEqual(self.path.read_text(), "")

    def test_no_temp_file_left_behind(self):
        cv.save_classes_by("subject", self.path)
        self.assertEqual([p.name for p in Path(self.dir.name).iterdir()], ["view.json"])


if __name__ == "__main__":
    unittest.main()
