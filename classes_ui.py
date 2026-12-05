"""The small controls above the Classes list: the "By day | By subject" switch and "Go to date…"
(a calendar where days with recordings are marked). Qt only; what the list says and how it is
grouped lives in classes_view.py. Colours come from the app's stylesheet (object names) and
from `theme()`, a function the app gives us that returns its current colour dict.
"""
import datetime as dt

from PyQt6.QtCore import QDate, QLocale, QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QTextCharFormat
from PyQt6.QtWidgets import (QCalendarWidget, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QWidget)

import classes_view as cv


def to_date(qdate):
    return dt.date(qdate.year(), qdate.month(), qdate.day())


def to_qdate(day):
    return QDate(day.year, day.month, day.day)


class DatePopup(QDialog):
    """A calendar under the button. Marked days have recordings: click one and the list jumps
    there. A day with none says so in a line below the calendar (and the calendar stays open)."""
    chosen = pyqtSignal(object)    # a datetime.date that has recordings

    def __init__(self, parent, days, colours, today=None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("datePopup")
        self.days = set(days)
        self.today = today or dt.date.today()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        self.calendar = QCalendarWidget()
        self.calendar.setLocale(QLocale(QLocale.Language.English))   # the app speaks English
        self.calendar.setGridVisible(False)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setHorizontalHeaderFormat(
            QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        self.calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        if self.days:   # no wandering into years with nothing in them
            self.calendar.setMinimumDate(to_qdate(min(self.days)))
            self.calendar.setMaximumDate(to_qdate(max(max(self.days), self.today)))
            self.calendar.setSelectedDate(to_qdate(max(self.days)))
        # weekends are not red, only days with recordings stand out
        plain = QTextCharFormat()
        plain.setForeground(QColor(colours["text"]))
        for weekday in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.calendar.setWeekdayTextFormat(weekday, plain)
        marked = QTextCharFormat()
        marked.setFontWeight(QFont.Weight.Bold)
        marked.setForeground(QColor(colours["accent_text"]))
        marked.setBackground(QColor(colours["accent_soft"]))
        for day in self.days:
            self.calendar.setDateTextFormat(to_qdate(day), marked)
        self.calendar.clicked.connect(self.choose)
        self.calendar.activated.connect(self.choose)   # Enter on the keyboard
        layout.addWidget(self.calendar)

        self.note = QLabel("Marked days have recordings." if self.days else "No recordings yet.")
        self.note.setObjectName("hint")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(self.note.fontMetrics().height() + 4)
        layout.addWidget(self.note)

    def choose(self, qdate):
        day = to_date(qdate)
        if day in self.days:
            self.chosen.emit(day)
            self.close()
        else:
            self.note.setText(cv.no_recordings_message(day, self.today))


class ClassesBar(QWidget):
    """"By day | By subject" and "Go to date…", stacked so they fit the 245 px list column."""
    by_changed = pyqtSignal(str)       # "day" or "subject"
    date_chosen = pyqtSignal(object)   # a datetime.date that has recordings

    def __init__(self, mode, theme):
        super().__init__()
        self.theme = theme
        self.days = set()
        self.popup = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.buttons = {}
        for key, text, tip in (("day", "By day", "Newest day first, each day in time order"),
                               ("subject", "By subject", "One group for each subject")):
            button = QPushButton(text)
            button.setObjectName("tab")
            button.setCheckable(True)
            button.setToolTip(tip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # no focus ring; the list keeps the keys
            button.clicked.connect(lambda _=False, key=key: self.pick(key))
            self.buttons[key] = button
            row.addWidget(button, stretch=1)
        layout.addLayout(row)
        self.date_button = QPushButton("Go to date…")
        self.date_button.setObjectName("tab")
        self.date_button.setToolTip("Pick a day on a calendar and jump to its recordings")
        self.date_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.date_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.date_button.clicked.connect(self.open_calendar)
        layout.addWidget(self.date_button)
        self.show_mode(mode)

    def show_mode(self, mode):
        for key, button in self.buttons.items():
            button.setChecked(key == mode)

    def pick(self, mode):
        self.show_mode(mode)    # clicking the one already on keeps it on
        self.by_changed.emit(mode)

    def open_calendar(self):
        if self.popup is not None:
            self.popup.close()
        self.popup = DatePopup(self, self.days, self.theme())
        self.popup.chosen.connect(self.date_chosen.emit)
        self.popup.move(self.date_button.mapToGlobal(QPoint(0, self.date_button.height() + 4)))
        self.popup.show()
