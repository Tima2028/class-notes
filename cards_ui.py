"""The Cards screen of the desktop app: decks, a card editor with "Fill with AI", cards made from
your class notes, and three ways to practise (flip, multiple choice, match).

It only talks to the page service through `api(path, body=None, timeout=20)` (the app passes its
own `call`), and every colour comes from the app's stylesheet through object names, so all
themes just work. Backend: cards.py + study.py (spaced repetition: a card you know waits longer).
"""
import random
import threading
import time
import urllib.parse

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMenu, QMessageBox, QProgressBar, QPushButton,
                             QScrollArea, QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

MODES = (("flip", "Flip cards", "See the word, think, flip, say if you knew it."),
         ("quiz", "Multiple choice", "Pick the right meaning out of four."),
         ("match", "Match game", "Join words with their meanings, as fast as you can."))
QUIZ_MIN, MATCH_MIN = 4, 3          # cards you need in the library for these games


def q(text):
    return urllib.parse.quote(text, safe="")


def label(text="", name="", wrap=True, align=None):
    item = QLabel(text)
    if name:
        item.setObjectName(name)
    item.setWordWrap(wrap and name != "heading")   # small caps headings are one line
    if align:
        item.setAlignment(align)
    return item


def button(text, name="tab", slot=None, tip=""):
    item = QPushButton(text)
    item.setObjectName(name)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # keys go to the game, not to a button
    if tip:
        item.setToolTip(tip)
    if slot:
        item.clicked.connect(lambda _=False: slot())
    return item


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


class Job(QObject):
    """Runs fn() in a thread; `done(result, error)` arrives on the screen's thread."""
    done = pyqtSignal(object, object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def start(self):
        def run():
            try:
                result, error = self.fn(), None
            except Exception as exc:  # noqa: BLE001 — shown to the student, never raised
                result, error = None, exc
            self.done.emit(result, error)
        threading.Thread(target=run, daemon=True).start()


def reply_error(reply):
    """The service answers {"error": "..."} for things the student can fix."""
    return reply.get("error") if isinstance(reply, dict) else None


# ---------------------------------------------------------------- the card editor

class CardDialog(QDialog):
    """New card / edit card. 'Fill with AI' writes the meaning (and an example) for you; nothing
    is saved until you press Save, and you can change every field."""

    def __init__(self, parent, api, subjects, card=None, subject=""):
        super().__init__(parent)
        self.api, self.card, self.saved = api, card, []
        self.setWindowTitle("Edit card" if card else "New card")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        # the window is exactly as tall as its content (wrapped text would otherwise get squeezed
        # into the space of the fields below it)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)
        layout.addWidget(label("Edit card" if card else "New card", "docTitle", wrap=False))
        layout.addWidget(label("Type the word, then press “Fill with AI” and it writes the "
                               "meaning for you — or type the meaning yourself.", "subtitle"))
        layout.addWidget(label("SUBJECT", "heading"))
        self.subject = QComboBox()
        self.subject.setEditable(True)
        self.subject.addItems(subjects)
        self.subject.setCurrentText((card or {}).get("subject") or subject or "General")
        self.subject.setMinimumWidth(500)      # sets how wide the whole window is
        layout.addWidget(self.subject)
        layout.addWidget(label("FRONT — the word, term or question", "heading"))
        row = QHBoxLayout()
        self.front = QLineEdit((card or {}).get("front", ""))
        self.front.setPlaceholderText("e.g. firewall")
        self.fill = button("Fill with AI", "action", self.ask_ai,
                           "The AI writes the meaning and an example. It uses your own class "
                           "notes when the word was in one.")
        row.addWidget(self.front, stretch=1)
        row.addWidget(self.fill)
        layout.addLayout(row)
        layout.addWidget(label("BACK — what it means", "heading"))
        self.back = QTextEdit()
        self.back.setObjectName("field")
        self.back.setAcceptRichText(False)
        self.back.setFixedHeight(104)
        self.back.setMinimumWidth(300)
        self.back.setPlainText((card or {}).get("back", ""))
        layout.addWidget(self.back)
        layout.addWidget(label("EXAMPLE (optional)", "heading"))
        self.example = QLineEdit((card or {}).get("example", ""))
        layout.addWidget(self.example)
        layout.addWidget(label("TRANSLATION (optional)", "heading"))
        self.translation = QLineEdit((card or {}).get("translation", ""))
        layout.addWidget(self.translation)
        self.note = label("", "hint")
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.another = None
        if not card:
            self.another = button("Save and add another", "tab", lambda: self.save(again=True))
            buttons.addWidget(self.another)
        buttons.addWidget(button("Cancel", "ghost", self.reject))
        self.save_button = button("Save", "action", self.save)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self.front.returnPressed.connect(lambda: self.ask_ai() if not self.back_text() else None)
        self.front.setFocus()

    def back_text(self):
        return self.back.toPlainText().strip()

    def say(self, text, bad=False):
        self.note.setText(text)
        self.note.setStyleSheet("color: #e5534b;" if bad else "")

    def ask_ai(self):
        front, subject = self.front.text().strip(), self.subject.currentText().strip()
        if not front:
            return self.say("Type the word first.", bad=True)
        self.fill.setEnabled(False)
        self.fill.setText("Writing…")
        self.say("The AI is writing the card — a few seconds.")
        job = Job(lambda: self.api("/api/cards/fill", {"front": front, "subject": subject},
                                   timeout=120), self)
        job.done.connect(self.got_ai)
        self._job = job
        job.start()

    def got_ai(self, reply, error):
        self.fill.setEnabled(True)
        self.fill.setText("Fill with AI")
        problem = str(error) if error else reply_error(reply)
        if problem:
            return self.say(problem, bad=True)
        found = reply["suggestion"]
        self.back.setPlainText(found["back"])
        self.example.setText(found["example"])
        self.example.setCursorPosition(0)      # show the start of the sentence, not its end
        if found["translation"]:
            self.translation.setText(found["translation"])
            self.translation.setCursorPosition(0)
        self.say("Written from your class notes — check it, change anything, then Save."
                 if found["from_notes"] else
                 "Written from general knowledge (this word was not in your notes). Check it, "
                 "then Save.")

    def save(self, again=False):
        body = {"subject": self.subject.currentText(), "front": self.front.text(),
                "back": self.back_text(), "example": self.example.text(),
                "translation": self.translation.text()}
        try:
            if self.card:
                reply = self.api("/api/cards/update", {"id": self.card["id"], "fields": body})
            else:
                reply = self.api("/api/cards/add", body)
        except Exception as exc:  # noqa: BLE001
            return self.say(f"Could not save: {exc}", bad=True)
        if reply_error(reply):
            return self.say(reply["error"], bad=True)
        self.saved.append(reply["card"])
        if again:
            for field in (self.front, self.example, self.translation):
                field.clear()
            self.back.clear()
            self.say(f"Saved “{reply['card']['front']}”. Next one:")
            self.front.setFocus()
        else:
            self.accept()


# ---------------------------------------------------------------- cards from notes / typed words

class BulkDialog(QDialog):
    """Many cards at once: the vocabulary your class notes already contain (instant, no AI), or a
    list of words you type that the AI explains."""

    def __init__(self, parent, api, subject="", subjects=()):
        super().__init__(parent)
        self.api, self.subject, self.added = api, subject, 0
        self.setWindowTitle("Cards from my notes")
        self.setMinimumSize(620, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(label("Add many cards", "docTitle", wrap=False))
        modes = QHBoxLayout()
        self.from_notes = button("Words from my class notes", "tab", lambda: self.mode(0))
        self.typed = button("I type the words, AI explains", "tab", lambda: self.mode(1))
        for item in (self.from_notes, self.typed):
            item.setCheckable(True)
            modes.addWidget(item)
        modes.addStretch(1)
        layout.addLayout(modes)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, stretch=1)
        notes = QWidget()
        nl = QVBoxLayout(notes)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.addWidget(label("Every class you recorded has a vocabulary table. Tick the words you "
                           "want as cards — the meanings are already written.", "subtitle"))
        self.filter = QComboBox()
        self.filter.addItem("All subjects", "")
        for name in subjects:
            self.filter.addItem(name, name)
        self.filter.setCurrentIndex(max(self.filter.findData(subject), 0))
        self.filter.currentIndexChanged.connect(lambda _i: self.load_notes())
        nl.addWidget(self.filter)
        self.notes_list = QListWidget()
        self.notes_list.setObjectName("pickList")
        nl.addWidget(self.notes_list, stretch=1)
        self.pages.addWidget(notes)
        typed = QWidget()
        tl = QVBoxLayout(typed)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(label("One word or term per line (up to 25). The AI writes a meaning and an "
                           "example for each, using your notes when it can. You choose which to "
                           "keep.", "subtitle"))
        self.words = QTextEdit()
        self.words.setObjectName("field")
        self.words.setAcceptRichText(False)
        self.words.setPlaceholderText("firewall\nphishing\nencryption")
        self.words.setFixedHeight(120)
        tl.addWidget(self.words)
        self.explain = button("Let the AI write the meanings", "action", self.ask_ai)
        tl.addWidget(self.explain, alignment=Qt.AlignmentFlag.AlignLeft)
        self.typed_list = QListWidget()
        self.typed_list.setObjectName("pickList")
        tl.addWidget(self.typed_list, stretch=1)
        self.pages.addWidget(typed)
        self.note = label("", "hint")
        layout.addWidget(self.note)
        row = QHBoxLayout()
        self.all_button = button("Select all", "ghost", self.toggle_all)
        row.addWidget(self.all_button)
        row.addStretch(1)
        row.addWidget(button("Close", "ghost", self.accept))
        self.add_button = button("Add 0 cards", "action", self.add)
        row.addWidget(self.add_button)
        layout.addLayout(row)
        self.candidates, self.suggested = [], []
        self.mode(0)

    def current_list(self):
        return self.notes_list if self.pages.currentIndex() == 0 else self.typed_list

    def mode(self, index):
        self.pages.setCurrentIndex(index)
        self.from_notes.setChecked(index == 0)
        self.typed.setChecked(index == 1)
        if index == 0 and not self.candidates:
            self.load_notes()
        self.count()

    def fill_list(self, widget, rows):
        widget.setWordWrap(True)
        widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        widget.blockSignals(True)
        widget.clear()
        for row in rows:
            extra = f"  ·  {row['subject']}" if widget is self.notes_list else ""
            item = QListWidgetItem(f"{row['front']} — {row['back']}{extra}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if widget is self.typed_list
                               else Qt.CheckState.Unchecked)
            item.setToolTip(row["back"])
            widget.addItem(item)
        widget.blockSignals(False)
        widget.itemChanged.connect(lambda _=None: self.count())

    def load_notes(self, keep_note=False):
        subject = self.filter.currentData() or ""
        try:
            reply = self.api("/api/cards/vocab" + (f"?subject={q(subject)}" if subject else ""))
        except Exception as exc:  # noqa: BLE001
            return self.say(f"Could not read your notes: {exc}", bad=True)
        self.candidates = reply.get("words", [])
        self.fill_list(self.notes_list, self.candidates)
        if not keep_note:   # just after "Added N cards", that message stays
            self.say("" if self.candidates else
                     "No new words found. Words that already have a card are left out; record "
                     "or summarize a class to get more.")
        self.count()

    def say(self, text, bad=False):
        self.note.setText(text)
        self.note.setStyleSheet("color: #e5534b;" if bad else "")

    def checked(self, widget, rows):
        return [rows[i] for i in range(widget.count())
                if widget.item(i).checkState() == Qt.CheckState.Checked]

    def count(self):
        rows = self.candidates if self.pages.currentIndex() == 0 else self.suggested
        n = len(self.checked(self.current_list(), rows)) if rows else 0
        self.add_button.setText(f"Add {n} card{'s' if n != 1 else ''}")
        self.add_button.setEnabled(n > 0)

    def toggle_all(self):
        widget = self.current_list()
        rows = widget.count()
        on = any(widget.item(i).checkState() != Qt.CheckState.Checked for i in range(rows))
        widget.blockSignals(True)
        for i in range(rows):
            widget.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        widget.blockSignals(False)
        self.count()

    def ask_ai(self):
        terms = [t.strip() for t in self.words.toPlainText().splitlines() if t.strip()]
        if not terms:
            return self.say("Type at least one word.", bad=True)
        self.explain.setEnabled(False)
        self.explain.setText("Writing…")
        self.say("The AI is writing the cards — about 10 to 30 seconds.")
        subject = self.filter.currentData() or self.subject
        job = Job(lambda: self.api("/api/cards/fill_many", {"terms": terms, "subject": subject},
                                   timeout=200), self)
        job.done.connect(self.got_ai)
        self._job = job
        job.start()

    def got_ai(self, reply, error):
        self.explain.setEnabled(True)
        self.explain.setText("Let the AI write the meanings")
        problem = str(error) if error else reply_error(reply)
        if problem:
            return self.say(problem, bad=True)
        self.suggested = reply["cards"]
        self.fill_list(self.typed_list, self.suggested)
        missing = reply.get("missing") or []
        self.say("Untick any you don't want." + (
            f"  No meaning came back for: {', '.join(missing)}." if missing else ""))
        self.count()

    def add(self):
        subject = self.filter.currentData() or self.subject or "General"
        if self.pages.currentIndex() == 0:
            chosen = self.checked(self.notes_list, self.candidates)
            by_subject = {}
            for row in chosen:
                by_subject.setdefault(row["subject"], []).append(row["front"])
            added = 0
            for name, fronts in by_subject.items():
                reply = self.api("/api/cards/import_vocab", {"subject": name, "fronts": fronts})
                added += reply.get("added", 0)
        else:
            added = 0
            for row in self.checked(self.typed_list, self.suggested):
                reply = self.api("/api/cards/add", {
                    "subject": subject, "front": row["front"], "back": row["back"],
                    "example": row["example"], "translation": row["translation"]})
                added += 0 if reply_error(reply) else 1
        self.added += added
        self.say(f"Added {added} card{'s' if added != 1 else ''}.")
        if self.pages.currentIndex() == 0:
            self.load_notes(keep_note=True)
        else:
            self.suggested = []
            self.typed_list.clear()
            self.words.clear()
            self.count()


# ---------------------------------------------------------------- practice

class Session(QWidget):
    """Base of the three games. Emits finished(list of (card_id, knew)) once."""
    finished = pyqtSignal(list)

    def __init__(self, api, cards, parent=None):
        super().__init__(parent)
        self.api, self.cards = api, cards
        self.results = []            # first answer of every card: (card id, knew)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def grade(self, card_id, knew):
        if card_id in {c for c, _ in self.results}:
            return
        self.results.append((card_id, knew))
        try:
            self.api("/api/study/grade", {"id": card_id, "knew": knew})
        except Exception:  # noqa: BLE001 — practising never stops for a saving problem
            pass

    def done(self):
        self.finished.emit(self.results)


class FlipSession(Session):
    def __init__(self, api, cards, parent=None):
        super().__init__(api, cards, parent)
        self.queue, self.flipped = list(cards), False
        self.total = len(cards)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.bar = QProgressBar()
        self.bar.setObjectName("deckBar")
        self.bar.setTextVisible(False)
        self.bar.setMaximum(max(self.total, 1))
        layout.addWidget(self.bar)
        self.counter = label("", "hint", wrap=False, align=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.counter)
        self.panel = QFrame()
        self.panel.setObjectName("bigCard")
        self.panel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.panel.mousePressEvent = lambda _e: self.flip()
        inner = QVBoxLayout(self.panel)
        inner.setContentsMargins(32, 28, 32, 28)
        inner.addStretch(1)
        self.front = label("", "cardFront", align=Qt.AlignmentFlag.AlignCenter)
        self.front.setStyleSheet("font-size: 28px; font-weight: 700;")
        self.divider = QFrame()
        self.divider.setFrameShape(QFrame.Shape.HLine)
        self.back = label("", "", align=Qt.AlignmentFlag.AlignCenter)
        self.back.setStyleSheet("font-size: 19px;")
        self.extra = label("", "hint", align=Qt.AlignmentFlag.AlignCenter)
        self.tip = label("Click the card or press Space to flip", "hint",
                         align=Qt.AlignmentFlag.AlignCenter)
        for item in (self.front, self.divider, self.back, self.extra, self.tip):
            inner.addWidget(item)
        inner.addStretch(1)
        layout.addWidget(self.panel, stretch=1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.miss = button("Not yet  (1)", "tab", lambda: self.answer(False))
        self.got = button("I knew it  (2)", "action", lambda: self.answer(True))
        for item in (self.miss, self.got):
            item.setMinimumHeight(40)
            item.setMinimumWidth(150)
            row.addWidget(item)
        row.addStretch(1)
        layout.addLayout(row)
        self.show_card()

    def show_card(self):
        if not self.queue:
            return self.done()
        card = self.queue[0]
        self.flipped = False
        self.bar.setValue(len({c for c, _ in self.results}))
        self.counter.setText(f"{len({c for c, _ in self.results}) + 1 if len(self.results) < self.total else self.total} of {self.total}")
        self.front.setText(card["front"])
        for item in (self.divider, self.back, self.extra):
            item.setVisible(False)
        self.tip.setVisible(True)
        self.miss.setVisible(False)
        self.got.setVisible(False)

    def flip(self):
        if self.flipped or not self.queue:
            return
        card = self.queue[0]
        self.flipped = True
        self.back.setText(card["back"])
        extras = [card.get("example") and f"“{card['example']}”", card.get("translation")]
        self.extra.setText("\n".join(e for e in extras if e))
        self.divider.setVisible(True)
        self.back.setVisible(True)
        self.extra.setVisible(bool(self.extra.text()))
        self.tip.setVisible(False)
        self.miss.setVisible(True)
        self.got.setVisible(True)

    def answer(self, knew):
        if not self.flipped or not self.queue:
            return
        card = self.queue.pop(0)
        self.grade(card["id"], knew)
        if not knew and not any(c["id"] == card["id"] for c in self.queue):
            self.queue.append(card)     # once more at the end, so it sticks (graded only once)
        self.show_card()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.flip()
        elif key == Qt.Key.Key_1:
            self.answer(False)
        elif key == Qt.Key.Key_2:
            self.answer(True)
        else:
            super().keyPressEvent(event)


class QuizSession(Session):
    def __init__(self, api, cards, parent=None):
        super().__init__(api, cards, parent)
        self.index, self.locked, self.quiz = 0, False, None
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.bar = QProgressBar()
        self.bar.setObjectName("deckBar")
        self.bar.setTextVisible(False)
        self.bar.setMaximum(max(len(cards), 1))
        layout.addWidget(self.bar)
        self.counter = label("", "hint", wrap=False, align=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.counter)
        self.panel = QFrame()
        self.panel.setObjectName("bigCard")
        inner = QVBoxLayout(self.panel)
        inner.setContentsMargins(32, 24, 32, 24)
        self.ask = label("", "cardFront", align=Qt.AlignmentFlag.AlignCenter)
        self.ask.setStyleSheet("font-size: 26px; font-weight: 700;")
        self.what = label("", "hint", align=Qt.AlignmentFlag.AlignCenter)
        inner.addStretch(1)
        inner.addWidget(self.what)
        inner.addWidget(self.ask)
        inner.addStretch(1)
        layout.addWidget(self.panel, stretch=1)
        self.options = QVBoxLayout()
        self.options.setSpacing(8)
        layout.addLayout(self.options)
        self.next = button("Next  (Space)", "action", self.advance)
        self.next.setMinimumHeight(38)
        layout.addWidget(self.next, alignment=Qt.AlignmentFlag.AlignCenter)
        self.buttons = []
        self.load()

    def load(self):
        if self.index >= len(self.cards):
            return self.done()
        card = self.cards[self.index]
        self.bar.setValue(self.index)
        self.counter.setText(f"{self.index + 1} of {len(self.cards)}")
        reverse = (self.index % 3 == 2)      # every third question asks for the word
        try:
            reply = self.api(f"/api/cards/quiz?id={q(card['id'])}&reverse={1 if reverse else 0}")
            self.quiz = reply["quiz"]
        except Exception:  # noqa: BLE001 — this card is skipped, the game goes on
            self.index += 1
            return self.load()
        if len(self.quiz["options"]) < 2:
            self.index += 1
            return self.load()
        self.locked = False
        self.what.setText("Which word is this?" if self.quiz["reverse"] else "What does it mean?")
        self.ask.setText(self.quiz["question"])
        clear(self.options)
        self.buttons = []
        for number, text in enumerate(self.quiz["options"]):
            item = button(f"{number + 1}   {text}", "tab", lambda n=number: self.choose(n))
            item.setMinimumHeight(40)
            item.setStyleSheet("text-align: left; padding: 8px 14px;")
            self.options.addWidget(item)
            self.buttons.append(item)
        self.next.setVisible(False)

    def choose(self, number):
        if self.locked:
            return
        self.locked = True
        right = number == self.quiz["answer"]
        self.grade(self.cards[self.index]["id"], right)
        for n, item in enumerate(self.buttons):
            item.setEnabled(False)
            if n == self.quiz["answer"]:
                item.setStyleSheet("text-align: left; padding: 8px 14px; border: 2px solid #2fb67c;"
                                   "color: #2fb67c; font-weight: 700;")
            elif n == number:
                item.setStyleSheet("text-align: left; padding: 8px 14px; border: 2px solid #e5534b;"
                                   "color: #e5534b;")
        self.next.setVisible(True)

    def advance(self):
        if self.locked:
            self.index += 1
            self.load()

    def keyPressEvent(self, event):
        key = event.key()
        if Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            number = key - Qt.Key.Key_1
            if not self.locked and number < len(self.buttons):
                self.choose(number)
        elif key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.advance()
        else:
            super().keyPressEvent(event)


class MatchSession(Session):
    def __init__(self, api, cards, parent=None):
        super().__init__(api, cards, parent)
        self.misses, self.left_pick, self.matched = {}, None, 0
        self.started = time.monotonic()
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.counter = label("Pick a word, then its meaning.", "hint", wrap=False,
                             align=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.counter)
        grid = QHBoxLayout()
        grid.setSpacing(24)
        words, meanings = QVBoxLayout(), QVBoxLayout()
        for column in (words, meanings):
            column.setSpacing(8)
        order = list(cards)
        random.shuffle(order)
        self.word_buttons, self.meaning_buttons = {}, {}
        for card in cards:
            item = button(card["front"], "tab", lambda c=card["id"]: self.pick_word(c))
            item.setMinimumHeight(48)
            words.addWidget(item)
            self.word_buttons[card["id"]] = item
        for card in order:
            item = button(card["back_short"], "tab", lambda c=card["id"]: self.pick_meaning(c))
            item.setMinimumHeight(48)
            item.setStyleSheet("text-align: left; padding: 6px 12px;")
            meanings.addWidget(item)
            self.meaning_buttons[card["id"]] = item
        grid.addLayout(words, stretch=2)
        grid.addLayout(meanings, stretch=3)
        layout.addLayout(grid)
        layout.addStretch(1)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(500)

    def later(self, ms, fn):
        """Run fn after ms — on a timer that belongs to this game, so it vanishes with the game
        (a timer left over after Stop would touch deleted buttons and abort the whole app)."""
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(fn)
        timer.timeout.connect(timer.deleteLater)
        timer.start(ms)

    def tick(self):
        self.counter.setText(f"{int(time.monotonic() - self.started)} s  ·  "
                             f"{self.matched} of {len(self.cards)} matched")

    def mark(self, item, colour):
        item.setStyleSheet(f"border: 2px solid {colour}; color: {colour}; text-align: left;"
                           "padding: 6px 12px;" if colour else "text-align: left; padding: 6px 12px;")

    def pick_word(self, card_id):
        if card_id in self.results_ids():
            return
        if self.left_pick:
            self.word_buttons[self.left_pick].setStyleSheet("")
        self.left_pick = card_id
        self.word_buttons[card_id].setStyleSheet("border: 2px solid #7c6cf0;")

    def results_ids(self):
        return {c for c, _ in self.results}

    def pick_meaning(self, card_id):
        if self.left_pick is None or card_id in self.results_ids():
            return
        word = self.left_pick
        if word == card_id:
            self.matched += 1
            self.word_buttons[word].setEnabled(False)
            self.meaning_buttons[card_id].setEnabled(False)
            self.word_buttons[word].setStyleSheet("border: 2px solid #2fb67c; color: #2fb67c;")
            self.mark(self.meaning_buttons[card_id], "#2fb67c")
            self.grade(word, self.misses.get(word, 0) == 0)
            self.left_pick = None
            self.tick()
            if self.matched == len(self.cards):
                self.clock.stop()
                self.later(700, self.done)
        else:
            self.misses[word] = self.misses.get(word, 0) + 1
            self.misses[card_id] = self.misses.get(card_id, 0) + 1
            bad = self.meaning_buttons[card_id]
            self.mark(bad, "#e5534b")
            self.later(450, lambda: bad.isEnabled() and self.mark(bad, ""))
            self.word_buttons[word].setStyleSheet("")
            self.left_pick = None

    def seconds(self):
        return int(time.monotonic() - self.started)


# ---------------------------------------------------------------- the screen

class CardsPage(QWidget):
    HOME, BROWSE, PLAY, DONE = range(4)

    def __init__(self, api, parent=None):
        super().__init__(parent)
        self.api, self.data, self.session, self.deck = api, {}, None, ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)
        self.home = self.build_home()
        self.browse = self.build_browse()
        self.play = QWidget()
        self.play_layout = QVBoxLayout(self.play)
        self.done = QWidget()
        self.done_layout = QVBoxLayout(self.done)
        for page in (self.home, self.browse, self.play, self.done):
            self.stack.addWidget(page)

    # ---- home: decks
    def build_home(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        top = QHBoxLayout()
        self.stats = label("", "subtitle")
        top.addWidget(self.stats, stretch=1)
        top.addWidget(button("Add from my notes", "tab", self.open_bulk,
                             "Words your classes already explained, or a list the AI explains"))
        top.addWidget(button("+  New card", "action", self.new_card))
        layout.addLayout(top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.deck_box = QWidget()
        self.deck_layout = QVBoxLayout(self.deck_box)
        self.deck_layout.setContentsMargins(0, 0, 8, 0)
        self.deck_layout.setSpacing(10)
        scroll.setWidget(self.deck_box)
        layout.addWidget(scroll, stretch=1)
        self.note = label("", "hint")
        layout.addWidget(self.note)
        return page

    def say(self, text):
        self.note.setText(text)

    def refresh(self):
        """Reload decks from the service and redraw the home screen."""
        if self.stack.currentIndex() == self.PLAY:
            return        # do not pull the cards away in the middle of a game
        try:
            self.data = self.api("/api/cards")
        except Exception as exc:  # noqa: BLE001
            self.data = {"decks": [], "cards": [], "activity": {}, "subjects": []}
            self.say(f"Could not load your cards: {exc}")
        self.draw_home()
        if self.stack.currentIndex() in (self.PLAY, self.DONE):
            return
        self.stack.setCurrentIndex(self.BROWSE if self.deck and self.stack.currentIndex() ==
                                   self.BROWSE else self.HOME)
        if self.stack.currentIndex() == self.BROWSE:
            self.draw_browse()

    def subject_names(self):
        names = [s["subject"] for s in self.data.get("subjects", [])]
        names += [d["subject"] for d in self.data.get("decks", []) if d["subject"] not in names]
        return names

    def draw_home(self):
        clear(self.deck_layout)
        decks = self.data.get("decks", [])
        info = self.data.get("activity", {})
        today = info.get("today", {})
        due = sum(d["due"] for d in decks)
        total = sum(d["total"] for d in decks)
        parts = [f"{total} card{'s' if total != 1 else ''}", f"{due} to review today"]
        if today.get("reviewed"):
            parts.append(f"{today['reviewed']} practised today")
        if info.get("streak", 0) >= 2:
            parts.append(f"{info['streak']}-day streak")
        self.stats.setText("  ·  ".join(parts) if total else "Your flashcards")
        if not decks:
            self.deck_layout.addWidget(self.empty_state())
        for deck in decks:
            self.deck_layout.addWidget(self.deck_row(deck))
        self.deck_layout.addStretch(1)

    def empty_state(self):
        box = QFrame()
        box.setObjectName("answer")
        layout = QVBoxLayout(box)
        layout.setSpacing(10)
        layout.addWidget(label("Make your first flashcards", "docTitle"))
        layout.addWidget(label(
            "A card has a word on the front and its meaning on the back. The app practises them "
            "with spaced repetition: a card you know comes back later and later, one you miss "
            "comes back tomorrow.", "subtitle"))
        for text, slot, name in (("Add words from my class notes  —  already explained, instant",
                                  self.open_bulk, "action"),
                                 ("Type a word and let the AI write the meaning",
                                  self.new_card, "tab")):
            layout.addWidget(button(text, name, slot), alignment=Qt.AlignmentFlag.AlignLeft)
        return box

    def deck_row(self, deck):
        box = QFrame()
        box.setObjectName("answer")
        row = QHBoxLayout(box)
        row.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label(deck["subject"], "cardFront", wrap=False))
        done = deck["mastered"]
        text.addWidget(label(f"{deck['total']} cards  ·  {deck['due']} due today  ·  "
                             f"{deck['new']} new  ·  {deck['learning']} learning  ·  "
                             f"{done} well known", "subtitle"))
        bar = QProgressBar()
        bar.setObjectName("deckBar")
        bar.setTextVisible(False)
        bar.setMaximum(max(deck["total"], 1))
        bar.setValue(done)
        text.addWidget(bar)
        row.addLayout(text, stretch=1)
        subject = deck["subject"]
        row.addWidget(button("Browse", "ghost", lambda s=subject: self.open_browse(s)))
        study = button("Study  ▾", "action")
        menu = QMenu(study)
        for key, name, about in MODES:
            menu.addAction(f"{name} — {about}").triggered.connect(
                lambda _=False, k=key, s=subject: self.start(s, k, everything=False))
        menu.addSeparator()
        menu.addAction("Practise all cards, ignore the schedule").triggered.connect(
            lambda _=False, s=subject: self.start(s, "flip", everything=True))
        study.setMenu(menu)
        study.setStyleSheet("padding: 9px 20px;")
        study.setEnabled(deck["total"] > 0)
        study.clicked.connect(lambda: study.showMenu())
        row.addWidget(study)
        return box

    # ---- editing
    def new_card(self, subject=""):
        dialog = CardDialog(self, self.api, self.subject_names(), subject=subject or self.deck)
        dialog.exec()
        self.after_edit(dialog.saved)

    def edit_card(self, card):
        dialog = CardDialog(self, self.api, self.subject_names(), card=card)
        dialog.exec()
        self.after_edit(dialog.saved)

    def after_edit(self, saved):
        if saved:
            self.say(f"Saved {len(saved)} card{'s' if len(saved) != 1 else ''}.")
        self.refresh()

    def open_bulk(self):
        dialog = BulkDialog(self, self.api, subject=self.deck, subjects=self.subject_names())
        dialog.exec()
        if dialog.added:
            self.say(f"Added {dialog.added} card{'s' if dialog.added != 1 else ''}.")
        self.refresh()

    # ---- browse one deck
    def build_browse(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(button("←  All decks", "ghost", self.close_browse))
        self.browse_title = label("", "cardFront", wrap=False)
        top.addWidget(self.browse_title, stretch=1)
        top.addWidget(button("+  New card", "action", lambda: self.new_card(self.deck)))
        layout.addLayout(top)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search this deck")
        self.search.textChanged.connect(lambda _=None: self.draw_browse())
        layout.addWidget(self.search)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        box = QWidget()
        self.browse_layout = QVBoxLayout(box)
        self.browse_layout.setContentsMargins(0, 0, 8, 0)
        self.browse_layout.setSpacing(8)
        scroll.setWidget(box)
        layout.addWidget(scroll, stretch=1)
        return page

    def open_browse(self, subject):
        self.deck = subject
        self.search.clear()
        self.refresh_cards()
        self.stack.setCurrentIndex(self.BROWSE)
        self.draw_browse()

    def refresh_cards(self):
        try:
            self.data = self.api("/api/cards?subject=" + q(self.deck))
        except Exception as exc:  # noqa: BLE001
            self.say(f"Could not load the cards: {exc}")

    def close_browse(self):
        self.deck = ""
        self.refresh()
        self.stack.setCurrentIndex(self.HOME)

    def draw_browse(self):
        clear(self.browse_layout)
        needle = self.search.text().strip().lower()
        cards = [c for c in self.data.get("cards", []) if c["subject"] == self.deck and
                 (not needle or needle in c["front"].lower() or needle in c["back"].lower())]
        self.browse_title.setText(f"{self.deck}  ·  {len(cards)} card{'s' if len(cards) != 1 else ''}")
        if not cards:
            self.browse_layout.addWidget(label("No cards match." if needle else
                                               "This deck is empty. Press “New card”.", "subtitle"))
        for card in cards:
            box = QFrame()
            box.setObjectName("answer")
            row = QHBoxLayout(box)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(label(card["front"], "cardFront"))
            text.addWidget(label(card["back"], ""))
            extra = "  ·  ".join(x for x in (card.get("translation"),
                                              card.get("example") and f"“{card['example']}”") if x)
            if extra:
                text.addWidget(label(extra, "subtitle"))
            row.addLayout(text, stretch=1)
            row.addWidget(button("Edit", "ghost", lambda c=card: self.edit_card(c)))
            row.addWidget(button("Delete", "ghost", lambda c=card: self.delete_card(c)))
            self.browse_layout.addWidget(box)
        self.browse_layout.addStretch(1)

    def delete_card(self, card):
        if QMessageBox.question(self, "Delete card", f"Delete the card “{card['front']}”?"
                                ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.api("/api/study/delete_card", {"id": card["id"]})
        except Exception as exc:  # noqa: BLE001
            self.say(f"Could not delete: {exc}")
        self.refresh_cards()
        self.draw_browse()

    # ---- practising
    def start(self, subject, mode, everything=False):
        if mode == "quiz" and sum(d["total"] for d in self.data.get("decks", [])) < QUIZ_MIN:
            return self.say(f"Multiple choice needs at least {QUIZ_MIN} cards in total, so there "
                            f"are wrong answers to choose from. Add a few more cards.")
        try:
            if everything or mode == "match":
                cards = self.api("/api/cards?subject=" + q(subject))["cards"]
                random.shuffle(cards)
                if mode == "match":
                    cards = self.api("/api/cards/match?subject=" + q(subject))["cards"]
                    for card in cards:
                        card["back_short"] = card["back"]
            else:
                cards = self.api("/api/study/due?subject=" + q(subject))["cards"]
        except Exception as exc:  # noqa: BLE001
            return self.say(f"Could not start: {exc}")
        if mode == "match" and len(cards) < MATCH_MIN:
            return self.say(f"The match game needs at least {MATCH_MIN} cards in this deck.")
        if not cards:
            return self.say(f"Nothing to review in {subject} today — well done. Use "
                            f"“Practise all cards” to go through the deck anyway.")
        cards = cards[:30] if mode != "match" else cards
        kind = {"flip": FlipSession, "quiz": QuizSession, "match": MatchSession}[mode]
        self.deck = subject
        self.session = kind(self.api, cards, self.play)
        self.session.finished.connect(self.finish)
        clear(self.play_layout)
        head = QHBoxLayout()
        head.addWidget(button("←  Stop", "ghost", self.stop))
        head.addWidget(label(f"{subject}  ·  " + dict((k, n) for k, n, _ in MODES)[mode], "subtitle",
                             wrap=False), stretch=1)
        self.play_layout.addLayout(head)
        self.play_layout.addWidget(self.session, stretch=1)
        self.stack.setCurrentIndex(self.PLAY)
        self.session.setFocus()

    def stop(self):
        finished = self.stack.currentIndex() == self.DONE   # "Back to decks" after a round
        results = self.session.results if self.session else []
        self.session = None
        self.deck = ""
        self.refresh()
        self.stack.setCurrentIndex(self.HOME)
        if results and not finished:
            self.say(f"Stopped. {len(results)} card{'s' if len(results) != 1 else ''} saved.")

    def finish(self, results):
        clear(self.done_layout)
        knew = sum(1 for _, ok in results if ok)
        missed = [c for c, ok in results if not ok]
        seconds = self.session.seconds() if isinstance(self.session, MatchSession) else None
        self.done_layout.addStretch(1)
        self.done_layout.addWidget(label("Nice work" if results and knew == len(results)
                                         else "Round finished", "docTitle",
                                         align=Qt.AlignmentFlag.AlignCenter))
        detail = f"{knew} of {len(results)} right the first time"
        if seconds is not None:
            detail += f"  ·  {seconds} s"
        self.done_layout.addWidget(label(detail, "subtitle", align=Qt.AlignmentFlag.AlignCenter))
        try:
            info = self.api("/api/cards")
            streak = info.get("activity", {}).get("streak", 0)
            if streak >= 2:
                self.done_layout.addWidget(label(f"{streak}-day streak — come back tomorrow to keep "
                                                 f"it going.", "hint",
                                                 align=Qt.AlignmentFlag.AlignCenter))
        except Exception:  # noqa: BLE001
            pass
        row = QHBoxLayout()
        row.addStretch(1)
        if missed:
            row.addWidget(button(f"Practise the {len(missed)} I missed", "tab",
                                 lambda: self.practise_missed(missed)))
        row.addWidget(button("Back to decks", "action", self.stop))
        row.addStretch(1)
        self.done_layout.addSpacing(8)
        self.done_layout.addLayout(row)
        self.done_layout.addStretch(1)
        self.stack.setCurrentIndex(self.DONE)

    def practise_missed(self, ids):
        subject = self.deck
        try:
            cards = [c for c in self.api("/api/cards?subject=" + q(subject))["cards"]
                     if c["id"] in ids]
        except Exception as exc:  # noqa: BLE001
            return self.say(f"Could not start: {exc}")
        self.session = FlipSession(self.api, cards, self.play)
        self.session.finished.connect(self.finish)
        clear(self.play_layout)
        head = QHBoxLayout()
        head.addWidget(button("←  Stop", "ghost", self.stop))
        head.addWidget(label(f"{subject}  ·  the cards I missed", "subtitle", wrap=False), stretch=1)
        self.play_layout.addLayout(head)
        self.play_layout.addWidget(self.session, stretch=1)
        self.stack.setCurrentIndex(self.PLAY)
        self.session.setFocus()
