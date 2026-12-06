#!/usr/bin/env python3
"""Class Notes — desktop app: record a class, read the notes and the full text, study with
the Study and Cards tabs. Home has the Start recording button (the full app adds the chat,
people and situations).

Talks to the class-notes service (ui.py, localhost:8790), so the app and
the `classnote` command always show the same state.

    python3 app.py                         open the window
    python3 app.py --shot out.png [tab]    save a picture of the window and quit (testing);
                                           tab: people, situations or ask
"""
import json
import os
import textwrap
import re
from pathlib import Path
import math
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QDialog, QMessageBox, QApplication, QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMenu, QPushButton,
                             QStackedWidget, QSystemTrayIcon, QTextBrowser, QVBoxLayout,
                             QWidget)

# 127.0.0.1, not "localhost": Windows tries IPv6 (::1) first, where the service does not listen,
# and waits ~2 s on every request before falling back.
API = f"http://127.0.0.1:{int(os.environ.get('CLASSNOTE_PORT') or 8790)}"   # same port as ui.py
# SIMPLE APP (2026-12-05: "make the app as simple and convenient as possible"; kept: recording + text,
# AI notes, Study + Cards). Hidden in simple mode: the chat box / Talk / photo, Quiz me, New chat, People,
# Situations, Subjects and their options. Nothing is deleted: Options -> "Simple app" brings it all back.
# Stored only for this app in view.json (git-ignored), so the service does not need a restart.
VIEW_FILE = Path(__file__).resolve().parent / "view.json"
SIMPLE_HIDDEN_TABS = ("people", "situations", "subjects")


def simple_mode():
    try:
        return json.loads(VIEW_FILE.read_text()).get("simple", True) is not False
    except (OSError, ValueError, AttributeError):
        return True   # simple unless the student turned it off


def save_simple_mode(on):
    import classes_view   # keeps the other choices in view.json (e.g. classes_by)
    classes_view.update_view("simple", bool(on), VIEW_FILE)
AI_CHOICES = (("claude", "AI: Claude plan"), ("api", "AI: Claude API"),
              ("local", "AI: Free (this PC)"), ("off", "AI: Off"))
# ---- Looks (themes) --------------------------------------------------------------------
# Each look has a dark and a light set of colours, plus its shape: corner sizes r1..r4
# (small, buttons/fields, cards, panels), border width, text size, fonts, the app mark's
# colours and how the talking circle is drawn. Colours may be #aarrggbb (see-through).
# Layers, back to front: side (the window) -> canvas (the open page) -> surface (cards)
# -> raised (hover, fields). Depth comes from these small steps, not from heavy borders.
SHAPE = {"r1": 6, "r2": 8, "r3": 12, "r4": 16, "bw": 1, "fs": 14, "title": 22,
         "weight": 700, "fonts": ("Adwaita Sans", "Inter", "Noto Sans"), "head_font": "",
         "logo": ("#8a88ff", "#6461f2", "#7a3fe0"), "logo_ink": "#ffffff", "orb_style": "liquid", "orb": None,
         "nav_colours": None, "backdrop": ""}
LOOKS = {
    "clean": {
        "name": "Clean", "about": "Black on white, one quiet accent, no decoration. The default.",
        "shape": {"r1": 4, "r2": 6, "r3": 8, "r4": 10, "weight": 650, "logo_style": "flat",
                  "logo": ("#1c1c1c", "#1c1c1c", "#1c1c1c"), "orb_style": "matte",
                  "orb": {"idle": ("#cfcfcf", "#8a8a8a", "#3a3a3a"),
                          "listening": ("#f2b8b2", "#d93025", "#7a1a14"),
                          "thinking": ("#e2e2e2", "#a8a8a8", "#555555"),
                          "speaking": ("#d0d0d0", "#6f6f6f", "#262626"),
                          "starting": ("#e6e6e6", "#b5b5b5", "#6b6b6b")}},
        "dark": {"bg": "#111111", "side": "#111111", "canvas": "#181818", "surface": "#1e1e1e",
                 "raised": "#262626", "border": "#2a2a2a", "line": "#3a3a3a", "text": "#ececec",
                 "muted": "#a3a3a3", "faint": "#6e6e6e", "accent": "#ececec",
                 "accent_hover": "#ffffff", "accent_press": "#cfcfcf", "accent_soft": "#2a2a2a",
                 "accent_text": "#ececec", "on_accent": "#111111", "ok": "#5cc28a",
                 "red": "#ef5a4c", "red_soft": "#3a1c19", "amber": "#e6b24a",
                 "amber_soft": "#33280f", "bubble": "#262626", "bubble_text": "#ececec"},
        "light": {"nav_on": "#ffffff", "bg": "#f5f5f4", "side": "#f5f5f4", "canvas": "#ffffff",
                  "surface": "#fafaf9", "raised": "#f0f0ee", "border": "#e7e7e4", "line": "#d6d6d2",
                  "text": "#111111", "muted": "#5c5c58", "faint": "#9b9b96", "accent": "#111111",
                  "accent_hover": "#2e2e2e", "accent_press": "#000000", "accent_soft": "#ececea",
                  "accent_text": "#111111", "on_accent": "#ffffff", "ok": "#2f7d4f",
                  "red": "#d93025", "red_soft": "#fdeceb", "amber": "#9a6a10",
                  "amber_soft": "#fbf1dc", "bubble": "#f0f0ee", "bubble_text": "#111111"},
    },
    "modern": {
        "name": "Modern", "about": "Calm layers and one iris accent.",
        "dark": {"bg": "#0e0f12", "side": "#0e0f12", "canvas": "#15161a", "surface": "#1b1c21",
                 "raised": "#24262c", "border": "#25272d", "line": "#33363e", "text": "#ececf1",
                 "muted": "#8f939d", "faint": "#61656e", "accent": "#6b69f5",
                 "accent_hover": "#7c7aff", "accent_press": "#5957dd", "accent_soft": "#212147",
                 "accent_text": "#aaa9ff", "on_accent": "#ffffff", "ok": "#4cc38a",
                 "red": "#f0564a", "red_soft": "#341a1a", "amber": "#f0b44a",
                 "amber_soft": "#30260f", "bubble": "#25254d", "bubble_text": "#ecebff"},
        "light": {"nav_on": "#ffffff", "bg": "#f1f1f4", "side": "#f1f1f4", "canvas": "#ffffff", "surface": "#f7f7f9",
                  "raised": "#ededf1", "border": "#e4e4e9", "line": "#d0d1d9", "text": "#17181c",
                  "muted": "#61646e", "faint": "#9a9da6", "accent": "#5a56e6",
                  "accent_hover": "#6965f0", "accent_press": "#4a46cf", "accent_soft": "#ececfd",
                  "accent_text": "#4741cc", "on_accent": "#ffffff", "ok": "#16885a",
                  "red": "#d93a2f", "red_soft": "#fdecea", "amber": "#a86a10",
                  "amber_soft": "#fdf3e1", "bubble": "#ececfd", "bubble_text": "#1d1b4a"},
    },
    "paper": {
        "name": "Paper", "about": "Minimal: warm paper tones and serif titles.",
        "shape": {"r1": 4, "r2": 6, "r3": 8, "r4": 10, "title": 24, "weight": 600,
                  "head_font": "Noto Serif", "logo": ("#d98a68", "#c96442", "#a9502f"),
                  "orb_style": "matte",
                  "orb": {"idle": ("#f0b89c", "#d07a56", "#8f4329"),
                          "listening": ("#f3c8a6", "#dc8a5f", "#9a4d2c"),
                          "thinking": ("#e3d3bf", "#b39878", "#6b5640"),
                          "speaking": ("#f0b090", "#cf6f4b", "#8a3a22"),
                          "starting": ("#d6d2c8", "#a6a39a", "#5a5852")}},
        "dark": {"bg": "#1f1e1c", "side": "#1f1e1c", "canvas": "#262522", "surface": "#2c2b28",
                 "raised": "#34332f", "border": "#33322e", "line": "#45433e", "text": "#f0eee6",
                 "muted": "#a6a39a", "faint": "#77746c", "accent": "#d97757",
                 "accent_hover": "#e3876a", "accent_press": "#c4664a", "accent_soft": "#3d2c24",
                 "accent_text": "#eba283", "on_accent": "#1f1410", "ok": "#8fbf7a",
                 "red": "#e5705f", "red_soft": "#3a2622", "amber": "#e6b35a",
                 "amber_soft": "#3a2f1a", "bubble": "#3a3935", "bubble_text": "#f5f3ec"},
        "light": {"nav_on": "#ffffff", "bg": "#f3f1ea", "side": "#f3f1ea", "canvas": "#faf9f5", "surface": "#ffffff",
                  "raised": "#efede5", "border": "#e5e2d8", "line": "#d6d2c5", "text": "#1f1e1d",
                  "muted": "#6e6b63", "faint": "#a19d92", "accent": "#c15f3c",
                  "accent_hover": "#cf6b47", "accent_press": "#a9502f", "accent_soft": "#f6e6dc",
                  "accent_text": "#a9502f", "on_accent": "#ffffff", "ok": "#4f7d3a",
                  "red": "#c2412f", "red_soft": "#fae7e3", "amber": "#9a6512",
                  "amber_soft": "#f8ecd4", "bubble": "#efede5", "bubble_text": "#1f1e1d"},
    },
    "aurora": {
        "name": "Aurora", "about": "Glass panels on a pink, violet and blue glow.",
        "shape": {"r1": 8, "r2": 10, "r3": 14, "r4": 20, "orb_style": "halo",
                  "logo": ("#ec4899", "#a855f7", "#22b8e0"),
                  "orb": {"idle": ("#e9c6ff", "#a855f7", "#5b21b6"),
                          "listening": ("#a5f3fc", "#22b8e0", "#0e5f86"),
                          "thinking": ("#fbcfe8", "#ec4899", "#86195a"),
                          "speaking": ("#bae6fd", "#6d8cff", "#4c1d95"),
                          "starting": ("#d8d4f0", "#8f88c0", "#433c78")}},
        "dark": {"bg": "#160f3a", "side": "#00000000", "canvas": "#14ffffff",
                 "surface": "#12ffffff", "raised": "#24ffffff", "border": "#22ffffff",
                 "line": "#33ffffff", "text": "#f6f4ff", "muted": "#beb8e6", "faint": "#8a83b8",
                 "accent": "#a855f7", "accent_hover": "#b86ef9", "accent_press": "#9333ea",
                 "accent_soft": "#40a855f7", "accent_text": "#dcbcff", "on_accent": "#ffffff",
                 "ok": "#5eead4", "red": "#ff5c93", "red_soft": "#40ff5c93", "amber": "#fcd34d",
                 "amber_soft": "#33fcd34d", "bubble": "#7c3aed", "bubble_text": "#ffffff",
                 "backdrop": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2a1470, "
                             "stop:0.5 #3d1260, stop:1 #0b3f63)"},
        "light": {"bg": "#efe8ff", "side": "#00000000", "canvas": "#8cffffff",
                  "surface": "#b3ffffff", "raised": "#e6ffffff", "border": "#336e46c8",
                  "line": "#4d6e46c8", "text": "#1d1538", "muted": "#5d5482", "faint": "#9189b3",
                  "accent": "#8b3fe8", "accent_hover": "#9a52f0", "accent_press": "#7429d0",
                  "accent_soft": "#268b3fe8", "accent_text": "#6d23c9", "on_accent": "#ffffff",
                  "ok": "#0d8a78", "red": "#de2f6e", "red_soft": "#26de2f6e", "amber": "#a15c00",
                  "amber_soft": "#33f59e0b", "bubble": "#8b3fe8", "bubble_text": "#ffffff",
                  "backdrop": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #fde2f3, "
                              "stop:0.5 #e6defe, stop:1 #d4f1fb)"},
    },
    "sunny": {
        "name": "Sunny", "about": "Bright and round, with a friendly face.",
        "shape": {"r1": 8, "r2": 14, "r3": 18, "r4": 24, "bw": 2, "fs": 15, "title": 24,
                  "weight": 800, "fonts": ("Cantarell", "Adwaita Sans", "Noto Sans"),
                  "logo": ("#ffd25a", "#ffa41b", "#ff7a1b"), "logo_ink": "#2b1d00",
                  "orb_style": "face",
                  "orb": {"idle": ("#ffe28a", "#ffb627", "#e07a00"),
                          "listening": ("#a6f6cf", "#2fcf8a", "#0d7a4f"),
                          "thinking": ("#ddd0ff", "#9b7cff", "#5a3bd1"),
                          "speaking": ("#b5dcff", "#4c9bff", "#2153c9"),
                          "starting": ("#e4e2f0", "#a9a6c4", "#6e6b8c")},
                  "nav_colours": {"chat": "#4c8dff", "classes": "#ff9f1c", "people": "#ff5c9a",
                                  "situations": "#22c58b", "study": "#a477ff"}},
        "dark": {"bg": "#17162e", "side": "#17162e", "canvas": "#1f1e3b", "surface": "#29284c",
                 "raised": "#34335c", "border": "#34335c", "line": "#46457a", "text": "#f7f6ff",
                 "muted": "#b3b1d6", "faint": "#7f7da8", "accent": "#ffb627",
                 "accent_hover": "#ffc857", "accent_press": "#f0a000", "accent_soft": "#463a28",
                 "accent_text": "#ffcf6b", "on_accent": "#2b1d00", "ok": "#3ddc97",
                 "red": "#ff6178", "red_soft": "#4a2440", "amber": "#ffb627",
                 "amber_soft": "#463a28", "bubble": "#4c6fff", "bubble_text": "#ffffff"},
        "light": {"nav_on": "#ffffff", "bg": "#fff3e0", "side": "#fff3e0", "canvas": "#fffaf3", "surface": "#ffffff",
                  "raised": "#fff0d6", "border": "#f3dfc0", "line": "#ead1a8", "text": "#2b2340",
                  "muted": "#6f6585", "faint": "#a69cb8", "accent": "#ff9f1c",
                  "accent_hover": "#ffb03f", "accent_press": "#ef8b00", "accent_soft": "#ffe9c2",
                  "accent_text": "#a35400", "on_accent": "#2b1d00", "ok": "#12965c",
                  "red": "#e83e5f", "red_soft": "#ffe0e6", "amber": "#a35400",
                  "amber_soft": "#ffe9c2", "bubble": "#4c6fff", "bubble_text": "#ffffff"},
    },
    "contrast": {
        "name": "High contrast", "about": "Black and white, bold lines, bigger text.",
        "shape": {"r1": 4, "r2": 6, "r3": 8, "r4": 10, "bw": 2, "fs": 15, "title": 24,
                  "weight": 800, "orb_style": "bold", "logo": ("#ffd400", "#ffd400", "#ffd400"),
                  "logo_ink": "#000000",
                  "orb": {"idle": ("#ffe34d", "#ffd400", "#b39500"),
                          "listening": ("#7dffb0", "#00e676", "#00a152"),
                          "thinking": ("#ffffff", "#ffffff", "#bdbdbd"),
                          "speaking": ("#7fd6ff", "#33bbff", "#0088cc"),
                          "starting": ("#bdbdbd", "#9e9e9e", "#616161")}},
        "dark": {"bg": "#000000", "side": "#000000", "canvas": "#000000", "surface": "#0d0d0d",
                 "raised": "#262626", "border": "#ffffff", "line": "#ffffff", "text": "#ffffff",
                 "muted": "#e0e0e0", "faint": "#bdbdbd", "accent": "#ffd400",
                 "accent_hover": "#ffe34d", "accent_press": "#e6bf00", "accent_soft": "#332b00",
                 "accent_text": "#ffd400", "on_accent": "#000000", "ok": "#00e676",
                 "red": "#ff5252", "red_soft": "#3d0000", "amber": "#ffd400",
                 "amber_soft": "#332b00", "bubble": "#00315c", "bubble_text": "#ffffff"},
        "light": {"bg": "#ffffff", "side": "#ffffff", "canvas": "#ffffff", "surface": "#ffffff",
                  "raised": "#e8e8e8", "border": "#000000", "line": "#000000", "text": "#000000",
                  "muted": "#1f1f1f", "faint": "#4d4d4d", "accent": "#0040c0",
                  "accent_hover": "#0050e0", "accent_press": "#002f8f", "accent_soft": "#dce6ff",
                  "accent_text": "#0036a8", "on_accent": "#ffffff", "ok": "#006b2e",
                  "red": "#c00000", "red_soft": "#ffe0e0", "amber": "#7a4d00",
                  "amber_soft": "#fff0c2", "bubble": "#dce6ff", "bubble_text": "#000000"},
    },
}
DEFAULT_LOOK = "clean"
LOOK = DEFAULT_LOOK
THEMES = {mode: {**SHAPE, **LOOKS[LOOK].get("shape", {}), **LOOKS[LOOK][mode]}
          for mode in ("dark", "light")}
T = THEMES["dark"]
RED, GREEN = T["red"], T["ok"]
LINK, BUBBLE, MUTED = T["accent_text"], T["bubble"], T["muted"]


def look_choice(saved):
    """The saved setting -> (look id, mode). "" = automatic; "paper" = Paper following the
    computer; "paper-dark" / "paper-light" = Paper, always dark / light."""
    saved = (saved or "").strip().lower()
    for mode in ("dark", "light"):
        if saved.endswith("-" + mode) and saved[:-len(mode) - 1] in LOOKS:
            return saved[:-len(mode) - 1], mode
    return (saved if saved in LOOKS else DEFAULT_LOOK), "auto"


def use_theme(dark, look=None):
    """Switch every colour the app draws by hand to the light or dark set (of a look)."""
    global T, RED, GREEN, LINK, BUBBLE, MUTED, LOOK, THEMES
    LOOK = look if look in LOOKS else LOOK
    THEMES = {mode: {**SHAPE, **LOOKS[LOOK].get("shape", {}), **LOOKS[LOOK][mode]}
              for mode in ("dark", "light")}
    T = THEMES["dark" if dark else "light"]
    RED, GREEN = T["red"], T["ok"]
    LINK, BUBBLE, MUTED = T["accent_text"], T["bubble"], T["muted"]


def line_icon(name, colour, size=20):
    """Thin line icons drawn in code, so they look the same on every computer."""
    from PyQt6.QtGui import QPainterPath
    scale = 3   # draw big, then let Qt shrink it: crisp on any screen
    pix = QPixmap(size * scale, size * scale)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size * scale / 24, size * scale / 24)
    pen = QPen(QColor(colour), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    if name == "chat":
        p.drawRoundedRect(QRectF(3, 4, 18, 13), 4, 4)
        path.moveTo(8, 17); path.lineTo(7, 21); path.lineTo(12.5, 17)
    elif name == "classes":
        p.drawRoundedRect(QRectF(4.5, 3, 15, 18), 2, 2)
        path.moveTo(8.5, 3); path.lineTo(8.5, 21)
        path.moveTo(11.5, 8); path.lineTo(16.5, 8); path.moveTo(11.5, 12); path.lineTo(15.5, 12)
    elif name == "people":
        p.drawEllipse(QPointF(9, 8), 3.3, 3.3)
        path.moveTo(3, 20); path.cubicTo(3, 13.5, 15, 13.5, 15, 20)
        p.drawEllipse(QPointF(16.8, 9), 2.5, 2.5)
        path.moveTo(15.5, 14.2); path.cubicTo(19, 13.8, 21, 16, 21, 19.5)
    elif name == "situations":
        path.moveTo(6, 5); path.lineTo(6, 19)
        for y, end in ((6, 20), (12, 18), (18, 16)):
            path.moveTo(10, y); path.lineTo(end, y)
        p.setBrush(QColor(colour))
        for y in (6, 12, 18):
            p.drawEllipse(QPointF(6, y), 1.8, 1.8)
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "study":
        path.moveTo(12, 4); path.lineTo(22, 9); path.lineTo(12, 14); path.lineTo(2, 9)
        path.closeSubpath()
        path.moveTo(6, 11); path.lineTo(6, 16); path.cubicTo(9, 19, 15, 19, 18, 16)
        path.lineTo(18, 11); path.moveTo(22, 9); path.lineTo(22, 15)
    elif name == "cards":
        p.drawRoundedRect(QRectF(7, 3.5, 14, 11), 2.5, 2.5)
        path.moveTo(4.5, 8); path.lineTo(4.5, 17.5); path.cubicTo(4.5, 19, 5.5, 20, 7, 20)
        path.lineTo(16, 20)
    elif name == "mic":
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        path.moveTo(5.5, 10.5); path.cubicTo(5.5, 19, 18.5, 19, 18.5, 10.5)
        path.moveTo(12, 17.5); path.lineTo(12, 21)
    elif name == "stop":
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(6, 6, 12, 12), 2.5, 2.5)
    elif name == "send":
        path.moveTo(12, 19); path.lineTo(12, 5); path.moveTo(6, 11); path.lineTo(12, 5)
        path.lineTo(18, 11)
    elif name == "talk":
        for x, half in ((5, 2.5), (9, 6), (13, 8), (17, 5), (21, 2)):
            path.moveTo(x - 1, 12 - half); path.lineTo(x - 1, 12 + half)
    elif name == "settings":
        for y, x in ((7, 9), (17, 15)):
            path.moveTo(3.5, y); path.lineTo(20.5, y)
        p.drawPath(path)
        path = QPainterPath()
        p.setBrush(QColor(colour))
        for y, x in ((7, 9), (17, 15)):
            p.drawEllipse(QPointF(x, y), 2.6, 2.6)
    elif name == "clip":
        path.moveTo(15.5, 7); path.lineTo(8.5, 14.5)
        path.cubicTo(7, 16, 8.5, 18.5, 10.5, 16.8); path.lineTo(18, 9.2)
        path.cubicTo(21, 6, 17, 1.8, 14, 5); path.lineTo(6.2, 13)
        path.cubicTo(2.5, 17, 8, 22.5, 12, 18.5); path.lineTo(18.5, 12)
    elif name == "close":
        path.moveTo(7, 7); path.lineTo(17, 17); path.moveTo(17, 7); path.lineTo(7, 17)
    elif name == "plus":
        path.moveTo(12, 5); path.lineTo(12, 19); path.moveTo(5, 12); path.lineTo(19, 12)
    elif name == "trash":
        path.moveTo(4, 7); path.lineTo(20, 7); path.moveTo(9.5, 7); path.lineTo(10, 4)
        path.lineTo(14, 4); path.lineTo(14.5, 7)
        path.moveTo(6, 7); path.lineTo(7, 20); path.lineTo(17, 20); path.lineTo(18, 7)
        path.moveTo(10, 11); path.lineTo(10, 16); path.moveTo(14, 11); path.lineTo(14, 16)
    elif name == "pen":
        path.moveTo(4, 20); path.lineTo(4.8, 16); path.lineTo(15.5, 5.3)
        path.cubicTo(16.5, 4.3, 18.2, 4.3, 19, 5.2); path.cubicTo(19.8, 6, 19.8, 7.6, 18.8, 8.6)
        path.lineTo(8, 19.3); path.closeSubpath(); path.moveTo(13.5, 7.3); path.lineTo(16.8, 10.6)
    elif name == "spark":   # a four-point star: quiz, the assistant
        path.moveTo(12, 3); path.cubicTo(12.6, 8.6, 15.4, 11.4, 21, 12)
        path.cubicTo(15.4, 12.6, 12.6, 15.4, 12, 21); path.cubicTo(11.4, 15.4, 8.6, 12.6, 3, 12)
        path.cubicTo(8.6, 11.4, 11.4, 8.6, 12, 3); path.closeSubpath()
    elif name == "flag":
        path.moveTo(5, 21); path.lineTo(5, 4); path.cubicTo(9, 2, 12, 6.5, 19, 4.5)
        path.lineTo(19, 13.5); path.cubicTo(12, 15.5, 9, 11, 5, 13)
    elif name == "play":
        path.moveTo(8, 5.5); path.lineTo(19, 12); path.lineTo(8, 18.5); path.closeSubpath()
    elif name == "refresh":
        path.moveTo(19.5, 12); path.arcTo(QRectF(4.5, 4.5, 15, 15), 0, 290)
        path.moveTo(19.5, 5); path.lineTo(19.5, 9.5); path.lineTo(15, 9.5)
    elif name == "check":
        path.moveTo(5, 12.5); path.lineTo(10, 17.5); path.lineTo(19, 7)
    elif name == "chevron":
        path.moveTo(7, 10); path.lineTo(12, 15); path.lineTo(17, 10)
    p.drawPath(path)
    p.end()
    pix.setDevicePixelRatio(scale)
    return pix


def icon(name, colour, checked_colour=None):
    result = QIcon()
    result.addPixmap(line_icon(name, colour), QIcon.Mode.Normal, QIcon.State.Off)
    result.addPixmap(line_icon(name, checked_colour or colour), QIcon.Mode.Normal, QIcon.State.On)
    result.addPixmap(line_icon(name, T["muted"]), QIcon.Mode.Disabled, QIcon.State.Off)
    return result


def flat_logo(size=34, scale=3, tile="#1c1c1c"):
    """The app mark (Clean look, and the app icon): a dark tile with three lines of notes,
    the last one ending in a red recording dot. Same drawing as icon.svg."""
    pix = QPixmap(size * scale, size * scale)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    u = size * scale / 64   # icon.svg is drawn on a 64 x 64 grid
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(tile))
    p.drawRoundedRect(QRectF(0, 0, 64 * u, 64 * u), 14 * u, 14 * u)
    pen = QPen(QColor("#ffffff"), 4.5 * u)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    for y, end in ((21, 47), (32, 47), (43, 33)):
        p.drawLine(QPointF(17 * u, y * u), QPointF(end * u, y * u))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#e5483b"))
    p.drawEllipse(QPointF(44 * u, 43 * u), 5 * u, 5 * u)
    p.end()
    pix.setDevicePixelRatio(scale)
    return pix


def logo():
    """The app mark: the flat notes tile (Clean), or a microphone on a lit tile (other looks)."""
    if T.get("logo_style") == "flat":   # a lighter tile on a dark window, so it stays visible
        return flat_logo(tile="#3a3a3a" if QColor(T["bg"]).lightness() < 128 else "#1c1c1c")
    from PyQt6.QtGui import QLinearGradient
    size, scale = 34, 3
    pix = QPixmap(size * scale, size * scale)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    full = QRectF(0, 0, size * scale, size * scale)
    fill = QLinearGradient(0, 0, size * scale, size * scale)
    for at, colour in zip((0.0, 0.55, 1.0), T["logo"]):
        fill.setColorAt(at, QColor(colour))
    p.setBrush(fill)
    p.drawRoundedRect(full, 10 * scale, 10 * scale)
    shine = QLinearGradient(0, 0, 0, size * scale)     # light from above, like glass
    shine.setColorAt(0.0, QColor(255, 255, 255, 70))
    shine.setColorAt(0.5, QColor(255, 255, 255, 0))
    p.setBrush(shine)
    p.drawRoundedRect(full, 10 * scale, 10 * scale)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 60), 1.0 * scale))
    p.drawRoundedRect(full.adjusted(0.5 * scale, 0.5 * scale, -0.5 * scale, -0.5 * scale),
                      9.5 * scale, 9.5 * scale)
    p.drawPixmap(QRectF(7 * scale, 7 * scale, 20 * scale, 20 * scale).toRect(),
                 line_icon("mic", T["logo_ink"], 20 * scale // 3))
    p.end()
    pix.setDevicePixelRatio(scale)
    return pix


def call(path, body=None, timeout=20):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, headers={
        "content-type": "application/json", "x-classnote": "1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:   # "busy", "empty question"… come back as a reply
        try:
            return json.loads(exc.read())
        except ValueError:
            raise exc from None


def dot_icon(colour, ring=False):
    """Round tray/window icon drawn in code, so it works with any icon theme."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    if ring:
        painter.setBrush(QColor(colour).lighter(160))
        painter.drawEllipse(2, 2, 60, 60)
    painter.setBrush(QColor(colour))
    inset = 12 if ring else 6
    painter.drawEllipse(inset, inset, 64 - 2 * inset, 64 - 2 * inset)
    painter.end()
    return QIcon(pix)


def clock(seconds):
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def linked_times(markdown):
    """[12:30] stamps and the time column of the tone table -> links to that moment."""
    import re
    markdown = re.sub(r"(?<!\])\[(\d{1,3}:\d\d)\](?!\()", r"[\1](cn://t/\1)", markdown)
    return re.sub(r"(?m)^\| (\d{1,3}:\d\d) \|", r"| [\1](cn://t/\1) |", markdown)


SAFE_MD_LINK = re.compile(r"(?:https?://|cn://(?:t|open|study|pack)/|explain:)", re.I)


def safe_markdown(text):
    """Markdown from the AI or a recording is shown, never obeyed: a link in it may only go to
    a web page or jump inside the app (a time, a recording, a study page). Links that would
    change or delete something (cn://fact-delete …), open files (file:) or other programs,
    and raw HTML links or pictures are turned into plain text. The app's own action links
    are made in HTML (setHtml) and are not touched."""
    text = re.sub(r"(?is)<\s*(a|img|iframe|object|embed|link|meta|script)\b[^>]*>", "", text)
    text = re.sub(r"(?i)<\s*/\s*a\s*>", "", text)
    return re.sub(r"(!?)\[([^\]]*)\]\(\s*<?([^)\s>]*)>?[^)]*\)",
                  lambda m: m.group(0) if not m.group(1) and SAFE_MD_LINK.match(m.group(3))
                  else m.group(2), text)


def refused(result):
    """The service said no ({"error": "..."}). A normal reply is the whole app state, which
    always has an "error" field too (usually empty) — so look for the state, not the word."""
    return "recording" not in result and bool(result.get("error"))


def speakable(markdown):
    """A piece of a written answer -> words worth hearing (no markdown, no time stamps)."""
    import re
    text = re.sub(r"\[(\d{1,3}):(\d\d)\]", "", markdown)
    text = re.sub(r"[*#_`>|]+", "", text)
    return re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)


def busy_label(progress):
    """The recorder's progress ("voices 40%", "sounds 71%", "35%") in plain words: which of
    the three steps it is on, and that the text is already safe in the later ones."""
    text = str(progress).strip()
    percent = text.split()[-1] if text else ""
    if text.startswith("sounds"):
        return (f"Step 3 of 3: adding tone of voice (optional) {percent}. The text is already "
                "saved — notes come right after this.")
    if text.startswith("voices"):
        return f"Step 2 of 3: working out who spoke {percent}. The text is already saved."
    return f"Step 1 of 3: turning speech into text {percent}. Keep the laptop on."


def person_when(person):
    """First and last time someone came up, and how often — from their notes' sources."""
    days = sorted({f.get("source", "")[:10] for f in person.get("facts", []) if f.get("source")})
    if not days:
        return ""
    times = len({f.get("source") for f in person.get("facts", [])})
    span = days[0] if days[0] == days[-1] else f"{days[0]} → {days[-1]}"
    return (f"<p style='color:gray'>Came up in {times} recording{'s' if times != 1 else ''}"
            f" · {span}</p>")


def promise_html(items, show_who=True):
    """Promises as a list with "done" and "✕" links (Situations page and person cards)."""
    rows = []
    for p in items:
        key = urllib.parse.quote(p["key"], safe="")
        who = f"{esc(p.get('who') or p.get('person') or '')} · " if show_who else ""
        due = f" — by {esc(p['due'])}" if p.get("due") else ""
        when = (f"<a href='cn://open/{urllib.parse.quote(p['source'])}'>"
                f"{esc(p['source'][:10])}</a>")
        text = f"<s>{esc(p['what'])}</s>" if p.get("done") else f"<b>{esc(p['what'])}</b>"
        toggle = ("<a href='cn://promise-undo/{0}'>not done</a>" if p.get("done")
                  else "<a href='cn://promise-done/{0}'>✓ done</a>").format(key)
        rows.append(f"<li>{text}{due} <span style='color:gray'>({who}{when} · {toggle} · "
                    f"<a href='cn://promise-delete/{key}'>✕</a>)</span></li>")
    return "<ul>" + "".join(rows) + "</ul>"


def calm_title(markdown):
    """The notes' headings, one step smaller: the "# Title" fits a narrow window and the
    parts under it ("## The idea") read as parts, not as more titles."""
    import re
    markdown = re.sub(r"(?m)^(#{2,5}) ", r"\1# ", markdown)
    return re.sub(r"(?m)^# ", "## ", markdown)


def calm_headings(markdown):
    """Answers may use big # headings; in a chat they read better as small bold ones."""
    import re
    return re.sub(r"(?m)^#{1,3} ", "#### ", markdown)


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


EVENTS = Path(__file__).resolve().parent / "chat_events.json"   # recording news in the chat


def load_events():
    try:
        return json.loads(EVENTS.read_text())
    except (OSError, ValueError):
        return []


def save_events(events):
    EVENTS.write_text(json.dumps(events[-60:], indent=1, ensure_ascii=False) + "\n")


def add_event(text, waiting=""):
    import time
    save_events(load_events() + [{"at": time.time(), "text": text, "waiting": waiting}])


class LevelMeter(QWidget):
    """Moving bars that show the microphone is hearing sound."""
    BARS = 37

    def __init__(self):
        super().__init__()
        self.levels = [0.0] * self.BARS
        self.low, self.high = 0.0, -90.0
        self.setFixedHeight(46)

    def push(self, decibels):
        # Rooms and microphones differ a lot, so the scale follows this recording:
        # the quiet floor creeps up, the loud ceiling creeps down, and each new sound
        # is placed between them.
        self.low = min(self.low + 0.03, decibels)
        self.high = max(self.high - 0.03, decibels)
        span = max(10.0, self.high - self.low)
        value = max(0.0, min(1.0, (decibels - self.low) / span))
        self.levels = self.levels[1:] + [value ** 1.5]   # makes speech stand out from hum
        self.update()

    def clear(self):
        self.levels = [0.0] * self.BARS
        self.low, self.high = 0.0, -90.0
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        step = self.width() / self.BARS
        width = max(2.0, step * 0.55)
        middle = self.height() / 2
        for index, value in enumerate(self.levels):
            height = max(3.0, value * (self.height() - 4))
            colour = QColor(RED)
            colour.setAlphaF(0.35 + 0.65 * (index + 1) / self.BARS)   # older bars fade
            painter.setBrush(colour)
            painter.drawRoundedRect(QRectF(index * step + (step - width) / 2,
                                           middle - height / 2, width, height),
                                    width / 2, width / 2)
        painter.end()


ROLE_STYLE = {   # who someone is to you: label and colour (readable on light and dark)
    "teacher": ("Teacher", "#e5a03b"), "classmate": ("Classmate", "#2fb59a"),
    "friend": ("Friend", "#4f98f2"), "family": ("Family", "#d274c4"),
    "other": ("Other", "#8f939d"), "not_a_person": ("Not a person", "#6a6e78"),
}
NOT_PLACES = ("Conversation", "Break", "Unsorted", "", None)


def unsure(person):
    """A name the speech-to-text may have got wrong."""
    about = person.get("about", "").lower()
    return not person.get("name_known", True) or any(
        w in about for w in ("misheard", "unclear", "may be", "not sure"))


class PeopleTree(QWidget):
    """You -> where you met them (a class or a conversation) -> the people there.
    Colour = role, size = how much the app knows, dashed = the name may be misheard.
    Click someone to see their card; their lines light up."""
    CHIP_W, CHIP_H, PLACE_W = 152, 48, 190

    def __init__(self, on_select):
        super().__init__()
        self.on_select = on_select
        self.people, self.links, self.places = [], [], []
        self.selected, self.hover, self.filter = None, None, ""
        self.chips, self.pills = {}, {}
        self.setMouseTracking(True)

    def set_data(self, db, classes):
        recordings = {c["id"]: c for c in classes}
        months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

        def place_of(source):
            info = recordings.get(source, {})
            group = info.get("group")
            if group not in NOT_PLACES:
                return group, f"{group} class"
            title = info.get("title") or "A conversation"
            date = source[:10]
            when = f"{months[int(date[5:7]) - 1]} {int(date[8:10])}" if len(date) == 10 else ""
            short = title if len(title) <= 34 else title[:33].rsplit(" ", 1)[0] + "…"
            return source, f"{short} · {when}"

        self.people = [p for p in db.get("people", []) if p["id"] != "you"]
        self.links = db.get("links", [])
        places, homes = {}, {}
        for person in self.people:
            counts = {}
            for fact in person.get("facts", []):
                key, label = place_of(fact.get("source", ""))
                counts[key] = counts.get(key, 0) + 1
                places.setdefault(key, {"key": key, "label": label, "people": [],
                                        "is_class": key in {c.get("group") for c in classes},
                                        "newest": ""})
                places[key]["newest"] = max(places[key]["newest"], fact.get("source", ""))
            if not counts:
                counts = {"other": 1}
                places.setdefault("other", {"key": "other", "label": "Other", "people": [],
                                            "is_class": False, "newest": ""})
            ranked = sorted(counts, key=lambda k: -counts[k])
            homes[person["id"]] = ranked
            places[ranked[0]]["people"].append(person)
        for place in places.values():
            place["people"].sort(key=lambda p: (-len(p.get("facts", [])), p["name"]))
        self.homes = homes
        self.labels = {key: place["label"] for key, place in places.items()}
        self.places = sorted((p for p in places.values() if p["people"]),
                             key=lambda p: (not p["is_class"], -len(p["people"])
                                            if p["is_class"] else 0,
                                            "" if p["is_class"] else
                                            "".join(chr(255 - ord(c)) for c in p["newest"])))
        self.layout_tree()
        self.update()

    def layout_tree(self):
        """Top-down like a file tree: You, then each place, its people in rows under it."""
        self.chips, self.pills = {}, {}
        width = max(self.width(), 360)
        indent = 84                                   # people start here
        per_row = max(1, (width - indent - 8) // self.CHIP_W)
        self.you = QPointF(34, 34)
        y = 80
        for place in self.places:
            self.pills[place["key"]] = QRectF(60, y, min(self.PLACE_W + 170, width - 70), 38)
            y += 38 + 10
            for index, person in enumerate(place["people"]):
                row, col = divmod(index, per_row)
                self.chips[person["id"]] = QRectF(indent + col * self.CHIP_W,
                                                  y + row * (self.CHIP_H + 8),
                                                  self.CHIP_W - 10, self.CHIP_H)
            rows = (len(place["people"]) + per_row - 1) // per_row
            y += rows * (self.CHIP_H + 8) + 16
        self.setMinimumHeight(int(y + 10))

    def resizeEvent(self, event):
        self.layout_tree()
        super().resizeEvent(event)

    def matches(self, person):
        text = self.filter.lower()
        return not text or text in person["name"].lower() or \
            text in person.get("about", "").lower()

    def curve(self, painter, a, b):
        from PyQt6.QtGui import QPainterPath
        path = QPainterPath(a)
        middle = (a.x() + b.x()) / 2
        path.cubicTo(QPointF(middle, a.y()), QPointF(middle, b.y()), b)
        painter.drawPath(path)

    def paintEvent(self, event):
        from PyQt6.QtGui import QLinearGradient, QPainterPath
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        focus = self.selected or self.hover
        line, strong = QColor(T["line"]), QColor(T["accent_text"])
        small = QFont(self.font())
        small.setPointSizeF(max(8.0, self.font().pointSizeF() - 1.5))
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.DemiBold)

        # lines: a trunk from you to every place, a spine from each place to its rows
        def elbow(x, top, bottom, right):
            path = QPainterPath(QPointF(x, top))
            path.lineTo(x, bottom - 10)
            path.quadTo(QPointF(x, bottom), QPointF(x + 10, bottom))
            path.lineTo(right, bottom)
            painter.drawPath(path)

        top = self.you.y() + 28
        for place in self.places:
            pill = self.pills[place["key"]]
            lit = focus and any(p["id"] == focus for p in place["people"])
            painter.setPen(QPen(strong if lit else line, 1.6 if lit else 1.2))
            elbow(self.you.x(), top, pill.center().y(), pill.left())
            rows = sorted({round(self.chips[p["id"]].center().y()) for p in place["people"]})
            for row_y in rows:
                row_lit = lit and round(self.chips[focus].center().y()) == row_y
                painter.setPen(QPen(strong if row_lit else line, 1.6 if row_lit else 1.2))
                elbow(pill.left() + 16, pill.bottom(), row_y, self.chips[
                    next(p["id"] for p in place["people"]
                         if round(self.chips[p["id"]].center().y()) == row_y)].left())
        # the focused person's other places and the people they're linked to
        if focus:
            pen = QPen(strong, 1.4, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            chip = self.chips.get(focus)
            for link in self.links:
                if focus in (link["a"], link["b"]):
                    other = link["b"] if link["a"] == focus else link["a"]
                    if other in self.chips and chip:
                        painter.drawLine(chip.center(), self.chips[other].center())

        # you: the app's iris, with a soft halo
        painter.setPen(Qt.PenStyle.NoPen)
        halo = QColor(T["accent"])
        halo.setAlphaF(0.16)
        painter.setBrush(halo)
        painter.drawEllipse(self.you, 31, 31)
        fill = QLinearGradient(self.you.x() - 26, self.you.y() - 26,
                               self.you.x() + 26, self.you.y() + 26)
        for at, colour in zip((0.0, 0.55, 1.0), T["logo"]):
            fill.setColorAt(at, QColor(colour))
        painter.setBrush(fill)
        painter.drawEllipse(self.you, 25, 25)
        painter.setPen(QColor(T["logo_ink"]))
        painter.setFont(bold)
        painter.drawText(QRectF(self.you.x() - 26, self.you.y() - 26, 52, 52),
                         Qt.AlignmentFlag.AlignCenter, "You")

        # places: a quiet header for each group, with a count badge
        for place in self.places:
            pill = self.pills[place["key"]]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(T["raised"]))
            painter.drawRoundedRect(pill, 10, 10)
            painter.setPen(QColor(T["text"] if place["is_class"] else T["muted"]))
            painter.setFont(bold if place["is_class"] else self.font())
            text = painter.fontMetrics().elidedText(place["label"], Qt.TextElideMode.ElideRight,
                                                    int(pill.width() - 60))
            painter.drawText(pill.adjusted(14, 0, -48, 0), Qt.AlignmentFlag.AlignVCenter, text)
            painter.setFont(small)
            count = str(len(place["people"]))
            badge_w = max(24, painter.fontMetrics().horizontalAdvance(count) + 14)
            badge = QRectF(pill.right() - 10 - badge_w, pill.center().y() - 10, badge_w, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(T["canvas"]))
            painter.drawRoundedRect(badge, 10, 10)
            painter.setPen(QColor(T["muted"]))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, count)

        # people: a card with a round initial in their role's colour
        for place in self.places:
            for person in place["people"]:
                chip = self.chips[person["id"]]
                label, colour = ROLE_STYLE.get(person.get("role", "other"), ROLE_STYLE["other"])
                dim = not self.matches(person)
                picked = person["id"] == self.selected
                on = picked or person["id"] == self.hover
                painter.setOpacity(0.25 if dim else 1.0)
                painter.setPen(QPen(QColor(T["accent"]), 1.5) if picked else
                               QPen(QColor(T["line"] if on else T["border"]), 1))
                painter.setBrush(QColor(T["accent_soft"] if picked else
                                        T["raised"] if on else T["canvas"]))
                painter.drawRoundedRect(chip.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
                radius = 11 + min(len(person.get("facts", [])), 10) * 0.3   # more known = bigger
                centre = QPointF(chip.left() + 21, chip.center().y())
                fill = QColor(colour)
                fill.setAlphaF(0.22)
                painter.setBrush(fill)
                if unsure(person):         # dashed ring: the name may be misheard
                    ring = QPen(QColor(colour), 1.4, Qt.PenStyle.DashLine)
                    painter.setPen(ring)
                else:
                    painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(centre, radius, radius)
                painter.setPen(QColor(colour))
                painter.setFont(bold)
                painter.drawText(QRectF(centre.x() - radius, centre.y() - radius,
                                        radius * 2, radius * 2), Qt.AlignmentFlag.AlignCenter,
                                 (person["name"].strip()[:1] or "?").upper())
                name = person["name"] + (" ?" if unsure(person) else "")
                painter.setPen(QColor(T["text"]))
                text_box = QRectF(chip.left() + 40, chip.top() + 6, chip.width() - 48, 20)
                painter.drawText(text_box, Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics()
                                 .elidedText(name, Qt.TextElideMode.ElideRight,
                                             int(text_box.width())))
                painter.setPen(QColor(T["muted"]))
                painter.setFont(small)
                painter.drawText(QRectF(chip.left() + 40, chip.top() + 25, chip.width() - 48, 17),
                                 Qt.AlignmentFlag.AlignVCenter, label)
        painter.setOpacity(1.0)
        painter.end()

    def person_at(self, point):
        return next((pid for pid, rect in self.chips.items() if rect.contains(point)), None)

    def mouseMoveEvent(self, event):
        found = self.person_at(event.position())
        if found != self.hover:
            self.hover = found
            person = next((p for p in self.people if p["id"] == found), None)
            self.setToolTip(f"<b>{esc(person['name'])}</b><br>{esc(person.get('about', ''))}"
                            if person else "")
            self.setCursor(Qt.CursorShape.PointingHandCursor if found
                           else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        found = self.person_at(event.position())
        self.selected = None if found == self.selected else found
        self.update()
        self.on_select(self.selected)


class Orb(QWidget):
    """The talking circle. It breathes when idle, grows with your voice while listening,
    swirls while thinking and ripples with the voice while speaking. Click = talk / stop."""
    # state -> (highlight, body, deep edge). The theme may bring its own ("orb" in T).
    COLOURS = {"idle": ("#a3a1ff", "#605cf0", "#2f2a9c"),
               "listening": ("#86f0d4", "#22b59e", "#0b5f63"),
               "thinking": ("#e6b0ff", "#a35cf0", "#4f2399"),
               "speaking": ("#a8dcff", "#5b8cff", "#2a3cb8"),
               "starting": ("#c3c6ce", "#737782", "#3a3d45")}

    def __init__(self, on_click):
        super().__init__()
        self.on_click = on_click
        self.state, self.level, self.shown_level, self.phase = "starting", 0.0, 0.0, 0.0
        self.setMinimumSize(300, 300)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def set_state(self, state):
        self.state = state
        self.update()

    def set_level(self, value):
        self.level = max(0.0, min(1.0, float(value)))

    def start(self):
        self.timer.start(33)

    def stop(self):
        self.timer.stop()

    def tick(self):
        self.phase += 0.033
        self.shown_level += (self.level - self.shown_level) * 0.3   # smooth, not jumpy
        self.level *= 0.92
        self.update()

    def mousePressEvent(self, event):
        self.on_click()

    def paintEvent(self, event):
        from PyQt6.QtGui import QConicalGradient, QPainterPath, QRadialGradient
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colours = T.get("orb") or self.COLOURS
        hi, mid, deep = colours.get(self.state, colours["idle"])
        look = T.get("orb_style", "liquid")     # liquid | matte | halo | face | bold
        centre = QPointF(self.width() / 2, self.height() / 2)
        room = min(self.width(), self.height()) / 2
        base = room * 0.52
        level, phase = self.shown_level, self.phase
        if self.state in ("idle", "starting"):
            radius = base * (1 + 0.025 * math.sin(phase * 1.6))
        elif self.state == "thinking":
            radius = base * (1 + 0.04 * math.sin(phase * 3))
        else:
            radius = base * (1 + 0.28 * level + 0.02 * math.sin(phase * 2))
        radius = min(radius, room * 0.8)

        # 1. a wide, soft light behind it (kept inside the widget: no square edge)
        reach = room
        glow = QRadialGradient(centre, reach)
        colour = QColor(mid)
        strength = {"matte": 0.10, "bold": 0.0, "halo": 0.34}.get(look, 0.22)
        colour.setAlphaF(min(1.0, strength + 0.18 * level) if strength else 0.0)
        glow.setColorAt(radius / reach * 0.8, colour)
        colour.setAlphaF(0.0)
        glow.setColorAt(1.0, colour)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, reach, reach)

        # 2. listening: rings going out; idle: two faint rings that breathe
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.state == "listening":
            for n in range(3):
                grow = (phase * 0.55 + n / 3) % 1.0
                ring = QColor(hi)
                ring.setAlphaF(0.40 * (1 - grow))
                painter.setPen(QPen(ring, 1.6))
                r = radius * (1.06 + grow * 0.5)
                painter.drawEllipse(centre, min(r, room - 2), min(r, room - 2))
        elif look != "bold":
            for n, scale in enumerate((1.22, 1.42)):
                ring = QColor(hi)
                ring.setAlphaF(0.10 + 0.05 * math.sin(phase * 1.4 + n))
                painter.setPen(QPen(ring, 1.0))
                r = min(radius * scale, room - 2)
                painter.drawEllipse(centre, r, r)

        # 3. the body: a soft wavy edge that moves with the voice
        wobble = 0.012 + (0.06 * level if self.state in ("speaking", "listening") else
                          0.025 if self.state == "thinking" else 0.0)
        if look in ("matte", "face", "bold"):
            wobble *= 0.5
        path = QPainterPath()
        for i in range(145):
            angle = 2 * math.pi * i / 144
            r = radius * (1 + wobble * math.sin(3 * angle + phase * 2.2)
                          + wobble * 0.6 * math.sin(5 * angle - phase * 3.1))
            point = QPointF(centre.x() + r * math.cos(angle), centre.y() + r * math.sin(angle))
            path.moveTo(point) if i == 0 else path.lineTo(point)
        path.closeSubpath()
        body = QRadialGradient(QPointF(centre.x() - radius * 0.35, centre.y() - radius * 0.45),
                               radius * 1.7)
        body.setColorAt(0.0, QColor(hi))
        body.setColorAt(0.45, QColor(mid))
        body.setColorAt(1.0, QColor(deep))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(mid) if look == "bold" else body)
        painter.drawPath(path)

        painter.save()
        painter.setClipPath(path)
        if look in ("liquid", "halo"):
            # slow colour currents inside, like light moving through glass
            for n, (speed, size, tint) in enumerate(((0.7, 0.75, hi), (-0.5, 0.65, deep),
                                                     (0.4, 0.55, "#ffffff"))):
                angle = phase * speed + n * 2.1
                spot = QPointF(centre.x() + radius * 0.42 * math.cos(angle),
                               centre.y() + radius * 0.42 * math.sin(angle * 1.3))
                blob = QRadialGradient(spot, radius * size)
                c = QColor(tint)
                c.setAlphaF(0.22 if tint == "#ffffff" else 0.55)
                blob.setColorAt(0.0, c)
                c.setAlphaF(0.0)
                blob.setColorAt(1.0, c)
                painter.setBrush(blob)
                painter.drawEllipse(spot, radius * size, radius * size)
            sheen = QConicalGradient(centre, -phase * 40)
            for at, alpha in ((0.0, 0.0), (0.25, 0.16), (0.5, 0.0), (0.75, 0.10), (1.0, 0.0)):
                c = QColor("#ffffff")
                c.setAlphaF(alpha)
                sheen.setColorAt(at, c)
            painter.setBrush(sheen)
            painter.drawEllipse(centre, radius * 1.2, radius * 1.2)
        if look != "bold":   # a glassy highlight, top left
            spec = QRadialGradient(QPointF(centre.x() - radius * 0.32,
                                           centre.y() - radius * 0.42), radius * 0.55)
            spec.setColorAt(0.0, QColor(255, 255, 255, 120 if look != "matte" else 60))
            spec.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(spec)
            painter.drawEllipse(centre, radius * 1.2, radius * 1.2)
        painter.restore()

        # 4. a thin rim of light (a strong outline in the high-contrast look)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if look == "bold":
            painter.setPen(QPen(QColor(T["text"]), 3))
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 46), 1.2))
        painter.drawPath(path)

        # 5. glass look: a turning rainbow halo
        if look == "halo":
            halo = QConicalGradient(centre, -phase * 60)
            for at, tint in ((0, "#ec4899"), (0.33, "#a855f7"), (0.66, "#22d3ee"), (1, "#ec4899")):
                c = QColor(tint)
                c.setAlphaF(0.8)
                halo.setColorAt(at, c)
            painter.setPen(QPen(halo, 2.5 + 4 * level))
            r = min(radius * 1.12, room - 4)
            painter.drawEllipse(centre, r, r)

        # 6. thinking / getting ready: a small light circling just outside
        if self.state in ("thinking", "starting"):
            arc = QPen(QColor(T["text"] if look == "bold" else hi), 2.6)
            arc.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc)
            r = min(radius * 1.22, room - 3)
            box = QRectF(centre.x() - r, centre.y() - r, r * 2, r * 2)
            painter.drawArc(box, int(-phase * 260 * 16) % (360 * 16), 70 * 16)

        if look == "face":
            self.paint_face(painter, centre, radius, level)
        painter.end()

    def paint_face(self, painter, centre, radius, level):
        """Playful look: a friendly face. It blinks, looks up while thinking, talks."""
        ink = QColor("#2b1d3a")
        ink.setAlphaF(0.85)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)
        look_up = -0.10 * radius if self.state == "thinking" else 0.0
        blink = (self.phase % 4.0) > 3.86
        eye_h = radius * (0.03 if blink else 0.15 if self.state == "listening" else 0.12)
        for side in (-1, 1):
            eye = QPointF(centre.x() + side * radius * 0.30, centre.y() - radius * 0.16 + look_up)
            painter.drawEllipse(eye, radius * 0.085, eye_h)
        width = radius * 0.46
        if self.state == "speaking":   # an open smile that opens wider with the voice
            open_h = radius * (0.16 + 0.34 * level)
            painter.drawChord(QRectF(centre.x() - width / 2,
                                     centre.y() + radius * 0.10 - open_h / 2, width, open_h),
                              180 * 16, 180 * 16)
        else:
            mouth = QPen(ink, max(3.0, radius * 0.06))
            mouth.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(mouth)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(centre.x() - width / 2, centre.y() + radius * 0.02, width,
                                   radius * 0.34), 200 * 16, 140 * 16)


class SetupDialog(QDialog):
    """First start: what the app does, your language and level, which AI, and a mic test."""
    AI_TEXT = {
        "claude": ("Claude — with your Claude plan", "Best notes and answers. Needs Claude Code "
                   "installed and logged in."),
        "api": ("Claude API — pay per use", "Same quality, no subscription: about $0.05–0.15 "
                "per class. Needs a key from console.anthropic.com."),
        "local": ("Free — on this computer", "Free and fully private, runs with Ollama. Slower "
                  "and simpler notes; needs about 2 GB of free memory."),
        "off": ("Off", "Only records and writes the text. No notes and no answers."),
    }

    def __init__(self, parent, state):
        super().__init__(parent)
        from PyQt6.QtWidgets import QButtonGroup, QRadioButton
        self.state = state
        self.setWindowTitle("Welcome to Class Notes")
        self.setObjectName("setup")
        self.setFixedSize(640, 560)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 28, 34, 24)
        outer.setSpacing(14)
        self.step_label = QLabel()
        self.step_label.setObjectName("setupStep")
        outer.addWidget(self.step_label)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, stretch=1)

        def page(title, text):
            box = QWidget()
            layout = QVBoxLayout(box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(12)
            heading = QLabel(title)
            heading.setObjectName("setupTitle")
            heading.setWordWrap(True)
            layout.addWidget(heading)
            if text:
                body = QLabel(text)
                body.setObjectName("setupText")
                body.setWordWrap(True)
                layout.addWidget(body)
            self.pages.addWidget(box)
            return layout

        # 1 welcome
        simple = simple_mode()
        layout = page("Welcome to Class Notes",
                      "It records your classes and writes notes that explain the topic, so you "
                      "can learn it." if simple else
                      "Your school assistant. It records your classes, writes the notes for "
                      "you, and answers your questions — about your classes, or any homework.")
        mark = QLabel()
        mark.setPixmap(logo())
        layout.insertWidget(0, mark)
        self.mark, self.glyphs = mark, []
        middle = (("study", "<b>Learn with Cards</b> — flashcards and games from the new "
                            "words of your classes") if simple else
                  ("chat", "<b>Ask anything</b> — or add a photo of your homework, "
                           "and get it explained step by step"))
        for picture, text in (("mic", "<b>Record a class</b> — get notes, new words, "
                                      "homework and test dates"),
                              middle,
                              ("study", "<b>Study for exams</b> — guides and flashcards from "
                                        "everything you recorded")):
            card = QFrame()
            card.setObjectName("feature")
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 10, 12, 10)
            row.setSpacing(12)
            glyph = QLabel()
            glyph.setObjectName("glyph")
            glyph.setPixmap(line_icon(picture, T["accent_text"], 20))
            glyph.setFixedSize(36, 36)
            glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.glyphs.append((glyph, picture))
            row.addWidget(glyph)
            label = QLabel(text)
            label.setWordWrap(True)
            label.setStyleSheet("background: transparent;")
            row.addWidget(label, stretch=1)
            layout.addWidget(card)
        privacy = QLabel("🔒 Your recordings stay on this computer. Always ask your teacher "
                         "before you record a class.")
        privacy.setObjectName("setupText")
        privacy.setWordWrap(True)
        layout.addSpacing(8)
        layout.addWidget(privacy)
        layout.addStretch()

        # 2 about you (the full app only: the simple app has no assistant to talk to)
        mine = state.get("assistant", {})
        self.language = QComboBox()
        self.language.addItems(mine.get("languages", ["English"]))
        self.language.setCurrentText(mine.get("language", "English"))
        self.level = QComboBox()
        self.level.addItems(mine.get("levels", ["High school"]))
        self.level.setCurrentText(mine.get("level", "High school"))
        if not simple:
            layout = page("About you", "So the assistant talks to you the right way. You can "
                                       "change this later in Options.")
            for text, widget in (("Answer me in", self.language),
                                 ("My school level", self.level)):
                label = QLabel(text)
                label.setObjectName("heading")
                layout.addWidget(label)
                layout.addWidget(widget)
            layout.addStretch()

        # 3 look
        layout = page("Pick your look", "You can change it any time: Options → Theme.")
        self.look_before = SYSTEM["look"]
        self.picker = ThemePicker(self.look_before, self.try_look)
        layout.addWidget(self.picker)
        layout.addStretch()

        # 4 AI
        layout = page("Choose your AI", "It writes the notes and answers your questions.")
        available = state.get("available", {})
        self.ai_group = QButtonGroup(self)
        self.ai_buttons = {}
        for key, (title, text) in self.AI_TEXT.items():
            missing = (key == "claude" and not available.get("claude")) or \
                      (key == "local" and not available.get("local"))
            card = QFrame()
            card.setObjectName("choice")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            card_layout.setSpacing(2)
            radio = QRadioButton(title + ("   (not found on this computer)" if missing else ""))
            radio.setEnabled(not missing)
            radio.setStyleSheet("font-weight: 700;")
            self.ai_group.addButton(radio)
            self.ai_buttons[key] = radio
            note = QLabel(text)
            note.setObjectName("setupText")
            note.setWordWrap(True)
            card_layout.addWidget(radio)
            card_layout.addWidget(note)
            if key == "api":
                self.key_box = QLineEdit()
                self.key_box.setEchoMode(QLineEdit.EchoMode.Password)
                self.key_box.setPlaceholderText("Key already saved ✓" if state.get("has_api_key")
                                                else "Paste your API key (sk-ant-…)")
                self.key_box.setVisible(False)
                radio.toggled.connect(self.key_box.setVisible)
                card_layout.addWidget(self.key_box)
            layout.addWidget(card)
        current = state.get("ai", "claude")
        if not self.ai_buttons[current].isEnabled():
            current = next(k for k in ("claude", "local", "api", "off")
                           if self.ai_buttons[k].isEnabled())
        self.ai_buttons[current].setChecked(True)
        layout.addStretch()

        # 5 microphone
        layout = page("Check your microphone",
                      "Press the button and say a sentence, like you would in class.")
        self.mic_button = QPushButton("  Test my microphone (3 seconds)")
        self.mic_button.setObjectName("action")
        self.mic_button.setIcon(icon("mic", T["on_accent"]))
        self.mic_button.clicked.connect(self.test_mic)
        self.mic_result = QLabel("")
        self.mic_result.setWordWrap(True)
        self.mic_result.setObjectName("setupText")
        layout.addWidget(self.mic_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.mic_result)
        tip = QLabel("Tips: put the laptop near the teacher if you can, and don't cover the "
                     "microphone. One recording per class works best.")
        tip.setObjectName("setupText")
        tip.setWordWrap(True)
        layout.addSpacing(10)
        layout.addWidget(tip)
        layout.addStretch()
        if state.get("recording"):
            self.mic_button.setEnabled(False)
            self.mic_result.setText("A recording is running right now, so the test is skipped.")

        buttons = QHBoxLayout()
        self.back = QPushButton("Back")
        self.back.setObjectName("tab")
        self.back.clicked.connect(lambda: self.go(-1))
        self.next = QPushButton("Next")
        self.next.setObjectName("action")
        self.next.clicked.connect(lambda: self.go(1))
        later = QPushButton("Skip setup")
        later.setObjectName("ghost")
        later.clicked.connect(self.finish)
        buttons.addWidget(later)
        buttons.addStretch()
        buttons.addWidget(self.back)
        buttons.addWidget(self.next)
        outer.addLayout(buttons)
        self.go(0)

    def reject(self):     # closed without finishing: put the look back
        if self.picker.value() != self.look_before:
            apply_look(self.look_before, self.parent())
        super().reject()

    def try_look(self, value):
        """A look card was picked: show it at once, here and in the window behind."""
        apply_look(value, self.parent())
        self.mark.setPixmap(logo())
        for glyph, picture in self.glyphs:
            glyph.setPixmap(line_icon(picture, T["accent_text"], 20))
        self.mic_button.setIcon(icon("mic", T["on_accent"]))

    def go(self, step):
        index = self.pages.currentIndex() + step
        if index >= self.pages.count():
            return self.finish()
        self.pages.setCurrentIndex(index)
        self.step_label.setText(f"STEP {index + 1} OF {self.pages.count()}")
        self.back.setVisible(index > 0)
        self.next.setText("Start using Class Notes" if index == self.pages.count() - 1
                          else "Next")
        return None

    def test_mic(self):
        import subprocess
        import tempfile
        import osdeps
        self.wav = Path(tempfile.gettempdir()) / "class-notes-mic-test.wav"
        try:
            self.mic = osdeps.start_recorder(self.wav)
        except OSError:
            self.mic_result.setText("I couldn't test the microphone on this computer. The app "
                                    "will still try to record — check the first recording.")
            return
        self.mic_button.setEnabled(False)
        self.mic_button.setText("  Listening… say something")
        QTimer.singleShot(3200, self.mic_done)

    def mic_done(self):
        import array
        import subprocess
        import wave
        import osdeps
        osdeps.stop_recorder(self.mic.pid, self.wav)
        try:
            self.mic.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.mic.kill()
        self.mic_button.setEnabled(True)
        self.mic_button.setText("  Test again")
        try:
            with wave.open(str(self.wav)) as audio:
                samples = array.array("h", audio.readframes(audio.getnframes()))
            self.wav.unlink()
        except (OSError, EOFError, wave.Error):
            samples = array.array("h")
        if not samples:
            self.mic_result.setText("❌ No sound came in. Check that a microphone is connected "
                                    "and not muted.")
            return
        loud = sorted(abs(x) for x in samples)[int(len(samples) * 0.95)]   # speech peaks
        level = 20 * math.log10(max(loud, 1) / 32768)
        self.mic_result.setText(
            "✅ I can hear you clearly. You're ready to record." if level > -30 else
            "⚠️ I can hear you, but it's quiet. Sit closer to the speaker, or turn the "
            "microphone up in your sound settings." if level > -48 else
            "❌ It's almost silent. Check that the microphone is on and not muted.")

    def finish(self):
        choice = next((k for k, b in self.ai_buttons.items() if b.isChecked()), "off")
        body = {"language": self.language.currentText(), "level": self.level.currentText(),
                "ai": choice, "setup_done": True, "look": self.picker.value()}
        if choice == "api":
            if self.key_box.text().strip():
                body["api_key"] = self.key_box.text().strip()
            elif not self.state.get("has_api_key"):
                self.pages.setCurrentIndex(3)
                self.go(0)
                self.key_box.setFocus()
                return QMessageBox.information(self, "API key", "Paste your API key, or pick "
                                               "another option.")
        try:
            self.result_state = call("/api/settings", body)
        except Exception as exc:  # noqa: BLE001
            return QMessageBox.warning(self, "Couldn't save", str(exc))
        self.accept()
        return None


SYSTEM = {"dark": True, "look": ""}   # the desktop's own light/dark, and the saved look


def solid(colour, under=None):
    """A see-through #aarrggbb colour mixed onto the background: Qt's palette needs solid ones."""
    top = QColor(colour)
    if top.alpha() == 255:
        return top
    base = QColor(under or T["bg"])
    a = top.alphaF()
    return QColor(int(top.red() * a + base.red() * (1 - a)),
                  int(top.green() * a + base.green() * (1 - a)),
                  int(top.blue() * a + base.blue() * (1 - a)))


def apply_look(saved, window=None):
    """Use a look ("" = automatic, "paper", "paper-dark"…) everywhere, right now."""
    from PyQt6.QtGui import QFontDatabase, QPalette
    app = QApplication.instance()
    look, mode = look_choice(saved)
    SYSTEM["look"] = saved or ""
    use_theme(SYSTEM["dark"] if mode == "auto" else mode == "dark", look)
    palette = QPalette(app.palette())
    roles = QPalette.ColorRole
    for role, key in ((roles.Window, "canvas"), (roles.Base, "surface"), (roles.AlternateBase, "side"),
                      (roles.Button, "raised"), (roles.Mid, "border"), (roles.Text, "text"),
                      (roles.WindowText, "text"), (roles.ButtonText, "text"),
                      (roles.PlaceholderText, "muted"), (roles.Highlight, "accent"),
                      (roles.Link, "accent_text"), (roles.LinkVisited, "accent_text"),
                      (roles.ToolTipBase, "raised"), (roles.ToolTipText, "text")):
        palette.setColor(role, solid(T[key], solid(T["canvas"])))
    palette.setColor(roles.HighlightedText, QColor(T["on_accent"]))
    app.setPalette(palette)
    font = QFont(app.font())    # e.g. Adwaita Sans (Inter's design) when the computer has it
    families = QFontDatabase.families()
    font.setFamily(next((f for f in T["fonts"] if f in families), font.family()))
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyleSheet(style(T))
    if window is not None:
        window.restyle()


def look_swatch(look, width=88, height=58):
    """A tiny picture of the app in a look: the dark version on the left, the light one on
    the right, so both can be seen at once."""
    from PyQt6.QtGui import QPainterPath
    scale = 3
    pix = QPixmap(width * scale, height * scale)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(scale, scale)
    outline = QPainterPath()
    outline.addRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), 8, 8)
    for index, mode in enumerate(("dark", "light")):
        t = {**SHAPE, **LOOKS[look].get("shape", {}), **LOOKS[look][mode]}
        p.save()
        half = QPainterPath()
        half.addRect(QRectF(0 if index == 0 else width / 2, 0, width / 2, height))
        p.setClipPath(outline.intersected(half))
        p.fillRect(QRectF(0, 0, width, height), QColor(t["bg"]))
        if t["backdrop"]:
            from PyQt6.QtGui import QLinearGradient
            stops = [c.strip().split(" ")[-1].rstrip(",)") for c in t["backdrop"].split("stop:")[1:]]
            fill = QLinearGradient(0, 0, width, height)
            for at, colour in zip((0, 0.5, 1), stops):
                fill.setColorAt(at, QColor(colour))
            p.fillRect(QRectF(0, 0, width, height), fill)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t["logo"][1]))
        p.drawRoundedRect(QRectF(6, 6, 9, 9), 3, 3)
        for row in range(3):
            p.setBrush(QColor(t["accent_soft"] if row == 0 else t["raised"]))
            p.drawRoundedRect(QRectF(5, 21 + row * 8, 16, 5), 2, 2)
        panel = QRectF(26, 5, width - 31, height - 10)
        p.setBrush(QColor(t["canvas"]))
        p.setPen(QPen(QColor(t["border"]), 0.8))
        p.drawRoundedRect(panel, min(t["r4"], 12) / 2, min(t["r4"], 12) / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t["text"]))
        p.drawRoundedRect(QRectF(panel.left() + 6, panel.top() + 6, 22, 4), 2, 2)
        p.setBrush(QColor(t["bubble"]))
        p.drawRoundedRect(QRectF(panel.right() - 30, panel.top() + 15, 24, 8), 3, 3)
        p.setBrush(QColor(t["muted"]))
        for row in range(2):
            p.drawRoundedRect(QRectF(panel.left() + 6, panel.top() + 27 + row * 6,
                                     34 - row * 10, 2.5), 1, 1)
        p.setBrush(QColor(t["accent"]))
        p.drawEllipse(QPointF(panel.right() - 8, panel.bottom() - 7), 3.6, 3.6)
        p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(128, 128, 128, 90), 1))
    p.drawPath(outline)
    p.end()
    pix.setDevicePixelRatio(scale)
    return pix


class ThemePicker(QWidget):
    """The looks as cards with a small preview, and Light / Dark / Follow the computer.
    Used by the welcome setup and by Options -> Theme…, so both always match.
    on_change(value) gets the setting: "" = automatic, "paper", "paper-dark"…"""

    def __init__(self, current, on_change):
        super().__init__()
        from PyQt6.QtWidgets import QButtonGroup, QGridLayout
        self.on_change = on_change
        look, mode = look_choice(current)
        self.look = "" if not current else look
        self.mode = mode
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.cards = {}
        group = QButtonGroup(self)
        choices = [("", "Automatic", "Modern, light or dark like your computer.")] + \
                  [(key, info["name"], info["about"]) for key, info in LOOKS.items()]
        for index, (key, name, about) in enumerate(choices):
            card = QPushButton()
            card.setObjectName("lookCard")
            card.setCheckable(True)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setMinimumHeight(74)
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(12)
            picture = QLabel()
            picture.setPixmap(look_swatch(key or DEFAULT_LOOK, 72, 48))
            row.addWidget(picture)
            words = QLabel(f"<b>{esc(name)}</b><br><span style='font-size:12px'>"
                           f"{esc(about)}</span>")
            words.setObjectName("lookText")
            words.setWordWrap(True)
            row.addWidget(words, stretch=1)
            for child in (picture, words):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            card.clicked.connect(lambda _=False, k=key: self.pick(k))
            group.addButton(card)
            grid.addWidget(card, index // 2, index % 2)
            self.cards[key] = card
        outer.addLayout(grid)
        modes = QHBoxLayout()
        modes.setSpacing(6)
        label = QLabel("Light or dark")
        label.setObjectName("setupText")
        modes.addWidget(label)
        modes.addStretch()
        self.mode_buttons = {}
        mode_group = QButtonGroup(self)
        for key, text in (("auto", "Like my computer"), ("light", "Light"), ("dark", "Dark")):
            button = QPushButton(text)
            button.setObjectName("tab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.pick_mode(k))
            mode_group.addButton(button)
            modes.addWidget(button)
            self.mode_buttons[key] = button
        outer.addLayout(modes)
        self.show_choice()

    def value(self):
        if not self.look:
            return ""
        return self.look if self.mode == "auto" else f"{self.look}-{self.mode}"

    def show_choice(self):
        self.cards[self.look].setChecked(True)
        if not self.look:
            self.mode = "auto"
        self.mode_buttons[self.mode].setChecked(True)
        for button in self.mode_buttons.values():
            button.setEnabled(bool(self.look))

    def pick(self, key):
        self.look = key
        self.show_choice()
        self.on_change(self.value())

    def pick_mode(self, key):
        self.mode = key
        self.show_choice()
        self.on_change(self.value())


class TestDialog(QDialog):
    """Study → Practice tests → Start: one multiple-choice question at a time, the right
    answer and why after each click, the score at the end, and a retake of everything or
    only the missed questions. Questions and choices are shuffled every time."""

    def __init__(self, window, test, only=None):
        super().__init__(window)
        import random
        self.test, self.window_ = test, window
        self.setWindowTitle(test.get("title", "Practice test"))
        self.setObjectName("setup")
        self.setMinimumSize(720, 560)
        numbers = [n for n in range(len(test["questions"])) if only is None or n in only]
        random.shuffle(numbers)
        self.rounds = []
        for number in numbers:
            item = test["questions"][number]
            order = list(range(len(item["choices"])))
            random.shuffle(order)
            notes = item.get("notes") or []   # optional: one note per choice, AP Classroom style
            self.rounds.append({"number": number, "q": item["q"], "why": item.get("why", ""),
                                "choices": [item["choices"][i] for i in order],
                                "notes": [notes[i] for i in order] if len(notes) == len(order)
                                else [],
                                "answer": order.index(int(item["answer"]))})
        self.at, self.score, self.wrong, self.picked = 0, 0, [], None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(12)
        self.progress = QLabel("")
        self.progress.setObjectName("heading")
        self.question = QLabel("")
        self.question.setWordWrap(True)
        self.question.setStyleSheet("font-size: 18px; font-weight: 700;")
        outer.addWidget(self.progress)
        outer.addWidget(self.question)
        self.buttons = []
        for index in range(4):
            button = QPushButton("")
            button.setObjectName("tab")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet("text-align: left; padding: 10px 14px; font-size: 15px;")
            button.clicked.connect(lambda _=False, i=index: self.choose(i))
            outer.addWidget(button)
            self.buttons.append(button)
        self.feedback = QLabel("")
        self.feedback.setWordWrap(True)
        self.feedback.setStyleSheet("font-size: 15px;")
        outer.addWidget(self.feedback)
        self.report = QTextBrowser()
        self.report.setObjectName("reader")
        self.report.setVisible(False)
        outer.addWidget(self.report, stretch=1)
        outer.addStretch()
        row = QHBoxLayout()
        self.again = QPushButton("Retake all")
        self.again.setObjectName("tab")
        self.again.clicked.connect(lambda: self.restart(None))
        self.missed = QPushButton("Retake the ones I missed")
        self.missed.setObjectName("tab")
        self.missed.clicked.connect(lambda: self.restart(self.wrong))
        self.next = QPushButton("Next  →")
        self.next.setObjectName("action")
        self.next.clicked.connect(self.advance)
        close = QPushButton("Close")
        close.setObjectName("tab")
        close.clicked.connect(self.reject)
        for widget in (self.again, self.missed):
            widget.setVisible(False)
            row.addWidget(widget)
        row.addStretch()
        row.addWidget(close)
        row.addWidget(self.next)
        outer.addLayout(row)
        self.show_question()

    def keyPressEvent(self, event):
        key = event.text().lower()
        if self.picked is None and key in ("1", "2", "3", "4", "a", "b", "c", "d") \
                and self.at < len(self.rounds):
            index = "1234".find(key) if key.isdigit() else "abcd".find(key)
            if index < len(self.rounds[self.at]["choices"]):
                return self.choose(index)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.next.isEnabled() \
                and self.next.isVisible():
            return self.advance()
        return super().keyPressEvent(event)

    def show_question(self):
        current = self.rounds[self.at]
        self.picked = None
        self.progress.setText(f"QUESTION {self.at + 1} OF {len(self.rounds)} · "
                              f"{self.score} RIGHT SO FAR")
        self.question.setText(current["q"])
        for index, button in enumerate(self.buttons):
            if index < len(current["choices"]):
                # buttons don't wrap text by themselves: long AP-style answers get line breaks
                text = textwrap.fill(current["choices"][index], 95)
                button.setText(f"{'ABCD'[index]})  {text}")
                button.setVisible(True)
                button.setEnabled(True)
                button.setStyleSheet("text-align: left; padding: 10px 14px; font-size: 15px;")
            else:
                button.setVisible(False)
        self.feedback.setText("Pick an answer (or press A–D).")
        self.next.setEnabled(False)

    def choose(self, index):
        if self.picked is not None:
            return
        current = self.rounds[self.at]
        self.picked = index
        right = current["answer"]
        base = "text-align: left; padding: 10px 14px; font-size: 15px; border-radius: 8px;"
        for i, button in enumerate(self.buttons):   # stay readable; clicks are ignored now
            button.setStyleSheet(base)
            if i == right:
                button.setStyleSheet(base + f"border: 2px solid {T['ok']}; font-weight: 700;")
            elif i == index:
                button.setStyleSheet(base + f"border: 2px solid {T['red']};")
        if index == right:
            self.score += 1
            verdict = f"<b style='color:{T['ok']}'>✅ Correct.</b>"
        else:
            self.wrong.append(current["number"])
            verdict = (f"<b style='color:{T['red']}'>❌ Not quite.</b> The answer is "
                       f"<b>{'ABCD'[right]}) {current['choices'][right].rstrip('.')}</b>.")
        notes = current["notes"]
        if notes:   # AP-style: why the right answer is right, and why the picked one is not
            detail = f"<br><b>Why {'ABCD'[right]} is right:</b> {notes[right]}"
            if index != right:
                detail = (f"<br><b>Why {'ABCD'[index]} is wrong:</b> {notes[index]}" + detail)
            self.feedback.setText(f"{verdict}{detail}")
        else:
            self.feedback.setText(f"{verdict}<br>{current['why']}")
        self.next.setEnabled(True)
        self.next.setText("See my score" if self.at == len(self.rounds) - 1 else "Next  →")
        self.next.setFocus()

    def advance(self):
        self.at += 1
        if self.at < len(self.rounds):
            return self.show_question()
        self.finish()

    def finish(self):
        total = len(self.rounds)
        percent = round(100 * self.score / max(total, 1))
        for button in self.buttons:
            button.setVisible(False)
        self.question.setText(f"You got {self.score} out of {total} ({percent}%)")
        self.progress.setText("FINISHED")
        self.feedback.setText("🎉 Perfect!" if self.score == total else
                              "Here's what to look at again:")
        rows = []
        for number in self.wrong:
            item = self.test["questions"][number]
            rows.append(f"<p><b>{item['q']}</b><br>✅ {item['choices'][int(item['answer'])]}"
                        f"<br><span style='color:gray'>{item.get('why', '')}</span></p>")
        self.report.setHtml("".join(rows))
        self.report.setVisible(bool(rows))
        self.next.setVisible(False)
        self.again.setVisible(True)
        self.missed.setVisible(bool(self.wrong))
        if len(self.rounds) == len(self.test["questions"]):   # only full runs count as a score
            try:
                call("/api/study/attempt", {"id": self.test["id"], "score": self.score,
                                            "total": total, "wrong": self.wrong})
            except Exception:  # noqa: BLE001
                pass
            self.window_.load_tests()

    def restart(self, only):
        self.done(0)
        TestDialog(self.window_, self.test, only=set(only) if only else None).exec()


class LookDialog(QDialog):
    """Options -> Theme…: pick a look; the app changes right away. Cancel puts it back."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.before = SYSTEM["look"]
        self.setWindowTitle("Theme")
        self.setObjectName("setup")
        self.setMinimumWidth(640)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(12)
        title = QLabel("Pick your look")
        title.setObjectName("setupTitle")
        outer.addWidget(title)
        text = QLabel("The whole app changes right away, so you can try them all.")
        text.setObjectName("setupText")
        text.setWordWrap(True)
        outer.addWidget(text)
        self.picker = ThemePicker(self.before, lambda value: apply_look(value, window))
        outer.addWidget(self.picker)
        self.note = QLabel("")
        self.note.setObjectName("setupText")
        self.note.setWordWrap(True)
        outer.addWidget(self.note)
        outer.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("tab")
        cancel.clicked.connect(self.reject)
        done = QPushButton("Done")
        done.setObjectName("action")
        done.setDefault(True)
        done.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(done)
        outer.addSpacing(8)
        outer.addLayout(buttons)
        self.resize(self.sizeHint())

    def save(self):
        value = self.picker.value()
        try:
            result = call("/api/settings", {"look": value})
            kept = result.get("look") == value
        except Exception:  # noqa: BLE001
            kept = False
        if not kept:   # an older service ignores "look": it works now, but not after a restart
            self.note.setText("Changed for now, but the Class Notes service didn't save it, so "
                              "it will be back to Automatic next time. Restarting the service "
                              "(after any recording) fixes that.")
            self.note.setStyleSheet(f"color: {T['amber']};")
            self.before = value
            QTimer.singleShot(4500, self.accept)
            return
        self.accept()

    def reject(self):
        if self.picker.value() != self.before:
            apply_look(self.before, self.window_)
        super().reject()


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.state = {"recording": False, "seconds": 0, "transcribing": None, "classes": []}
        self.selected, self.shown, self.tab = None, None, "summary"
        self.idle_icon, self.rec_icon = QIcon(flat_logo(32, 4)), dot_icon(RED, ring=True)
        self.setWindowTitle("Class Notes")
        self.setWindowIcon(self.idle_icon)
        self.resize(1000, 680)
        self.setMinimumSize(820, 560)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- left: sections, like the sidebar in Claude ----
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(216)
        left = QVBoxLayout(side)
        left.setContentsMargins(12, 20, 12, 12)
        left.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(12)
        mark = QLabel()
        mark.setPixmap(logo())
        self.brand_mark = mark
        brand.addWidget(mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("Class Notes")
        title.setObjectName("title")
        subtitle = QLabel("School assistant")
        subtitle.setObjectName("subtitle")
        names.addWidget(title)
        names.addWidget(subtitle)
        brand.addLayout(names, stretch=1)
        left.addLayout(brand)
        left.addSpacing(24)
        self.nav_buttons = {}
        for key, label, picture in (("ask", "Chat", "chat"), ("summary", "Classes", "classes"),
                                    ("subjects", "Subjects", "situations"),
                                    ("people", "People", "people"),
                                    ("situations", "Situations", "situations"),
                                    ("study", "Study", "study"), ("cards", "Cards", "cards")):
            button = QPushButton("  " + label)
            button.setObjectName("nav")
            button.setIcon(icon(picture, T["muted"], T["accent_text"]))
            button.setIconSize(QSize(18, 18))
            button.setMinimumHeight(36)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.show_tab(k))
            left.addWidget(button)
            self.nav_buttons[key] = button
        left.addStretch(1)
        self.hint = QLabel()    # short notes: errors, what the app is busy with
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        left.addWidget(self.hint)
        settings_label = QLabel("SETTINGS")
        settings_label.setObjectName("heading")
        left.addSpacing(8)
        left.addWidget(settings_label)
        self.ai_pick = QComboBox()
        self.ai_pick.setObjectName("aiPick")
        for key, label in AI_CHOICES:
            self.ai_pick.addItem(label, key)
        self.ai_pick.setToolTip("Claude subscription: uses your Claude plan (switches to the API "
                                "key by itself if the plan stops working).\n"
                                "Claude API: same quality, pay per use with your own key "
                                "(about $0.05-0.15 per class).\n"
                                "Free: runs on this computer with Ollama (~1.7 GB RAM) — slower, simpler notes.\n"
                                "Off: only recording and full text, no summaries.")
        self.ai_pick.activated.connect(self.pick_ai)
        left.addWidget(self.ai_pick)
        self.ai_status = QLabel("")        # "Connected" / what is wrong and how to fix it
        self.ai_status.setObjectName("hint")
        self.ai_status.setWordWrap(True)
        self.ai_status.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_status.mousePressEvent = lambda _e: self.test_ai()
        left.addWidget(self.ai_status)
        self.options_button = QPushButton("  Options")
        self.options_button.setIcon(icon("settings", T["muted"]))
        self.options_button.setObjectName("aiPick")
        self.options_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.options_menu = QMenu(self)
        self.switch_actions = {}
        for key, label in (("tone", "Tone of voice (how things were said)"),
                           ("people", "Remember people"),
                           ("learn", "Learn from corrections"),
                           ("check", "Quick check after homework help")):
            action = self.options_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(True)
            action.toggled.connect(lambda on, k=key: self.set_switch(k, on))
            self.switch_actions[key] = action
        self.simple_action = self.options_menu.addAction("Simple app (hide chat, people…)")
        self.simple_action.setCheckable(True)
        self.simple_action.setChecked(simple_mode())
        self.simple_action.toggled.connect(self.set_simple)
        self.guide_action = self.options_menu.addAction("How to use this app")   # Simple app only
        self.guide_action.triggered.connect(self.show_guide)
        self.options_menu.addSeparator()
        self.speak_action = self.options_menu.addAction("🔊 Read answers aloud")
        self.speak_action.setCheckable(True)
        self.speak_action.toggled.connect(lambda on: self.set_switch("speak_answers", on))
        self.options_menu.addSeparator()
        self.full_only_actions = [self.speak_action, self.switch_actions["people"],
                                  self.switch_actions["check"], self.switch_actions["tone"]]
        self.full_only_actions.append(self.options_menu.addAction("Assistant answers in…"))
        self.full_only_actions[-1].triggered.connect(
            lambda: self.pick_assistant("language", "Assistant language",
                                        "The assistant answers in:"))
        self.options_menu.addAction("Translate vocabulary into…").triggered.connect(
            self.pick_vocab_language)
        self.full_only_actions.append(self.options_menu.addAction("My school level…"))
        self.full_only_actions[-1].triggered.connect(
            lambda: self.pick_assistant("level", "School level",
                                        "The assistant explains things for:"))
        self.options_menu.addSeparator()
        self.backup_action = self.options_menu.addAction("Back up now")
        self.backup_action.triggered.connect(self.back_up)
        self.options_menu.addAction("Back up to my PC…").triggered.connect(self.backup_target)
        self.options_menu.addSeparator()
        self.options_menu.addAction("Test the AI connection").triggered.connect(self.test_ai)
        self.options_menu.addAction("Theme…").triggered.connect(self.pick_look)
        self.options_menu.addAction("Run the welcome setup again…").triggered.connect(
            lambda: self.run_setup())
        self.options_button.setMenu(self.options_menu)
        left.addWidget(self.options_button)
        root.addWidget(side)

        # ---- right: the open section, a panel lifted off the window ----
        canvas = QFrame()
        canvas.setObjectName("canvas")
        main = QVBoxLayout(canvas)
        main.setContentsMargins(24, 20, 24, 16)
        main.setSpacing(12)

        head = QHBoxLayout()
        self.heading = QLabel("")
        self.heading.setObjectName("docTitle")
        self.heading.setMinimumWidth(80)   # a long title is cut, it never pushes buttons out
        self.tab_buttons = {}   # Summary / Full text, inside Classes
        for key, label in (("summary", "Summary"), ("transcript", "Full text"),
                           ("pack", "Pack")):
            button = QPushButton(label)
            button.setObjectName("tab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.show_tab(k))
            self.tab_buttons[key] = button
        self.sum_button = QPushButton("Summarize")
        self.sum_button.setObjectName("action")
        self.sum_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sum_button.clicked.connect(self.summarize)
        self.rebuild_button = QPushButton("  Re-read all recordings")
        self.rebuild_button.setIcon(icon("refresh", T["muted"]))
        self.rebuild_button.setObjectName("tab")
        self.rebuild_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rebuild_button.setToolTip("Summarize every recording again, oldest first, so the "
                                       "memory of situations covers all of them. Takes a few "
                                       "minutes per recording.")
        self.rebuild_button.clicked.connect(self.rebuild)
        self.quiz_button = QPushButton("  Quiz me")
        self.quiz_button.setIcon(icon("spark", T["on_accent"]))
        self.quiz_button.setObjectName("action")
        self.quiz_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quiz_button.setToolTip("5 questions from your own classes, one at a time, "
                                    "with your score at the end.")
        self.quiz_menu = QMenu(self)
        self.quiz_menu.aboutToShow.connect(self.fill_quiz_menu)
        self.quiz_button.setMenu(self.quiz_menu)
        self.clear_button = QPushButton("  New chat")
        self.clear_button.setIcon(icon("plus", T["muted"]))
        self.clear_button.setObjectName("tab")
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.clicked.connect(self.clear_chat)
        self.wrong_button = QPushButton("  Fix the notes")
        self.wrong_button.setIcon(icon("flag", T["muted"]))
        self.wrong_button.setObjectName("tab")
        self.wrong_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wrong_button.setToolTip("Tell the app what it got wrong. It redoes this summary "
                                     "and remembers the lesson for every summary after.")
        self.wrong_button.clicked.connect(self.something_wrong)
        self.fixword_button = QPushButton("  Fix a word")
        self.fixword_button.setIcon(icon("pen", T["muted"]))
        self.fixword_button.setObjectName("tab")
        self.fixword_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fixword_button.setToolTip("Correct a misheard word everywhere in this text. The "
                                       "app learns it and hears it right next time.")
        self.fixword_button.clicked.connect(self.fix_word)
        self.hear_button = QPushButton("  Play")
        self.hear_button.setIcon(icon("play", T["muted"]))
        self.hear_button.setObjectName("tab")
        self.hear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hear_button.setToolTip("Play the recording: click a line in the text first, then "
                                    "hear it from that moment — to check a word the app may "
                                    "have misheard.")
        self.hear_button.clicked.connect(self.hear_here)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(self.heading)
        self.subheading = QLabel("")
        self.subheading.setObjectName("subtitle")
        self.subheading.setWordWrap(True)     # a narrow window wraps it instead of cutting it
        titles.addWidget(self.subheading)
        head.addLayout(titles, stretch=1)
        self.delete_button = QPushButton()
        self.delete_button.setIcon(icon("trash", T["muted"]))
        self.delete_button.setObjectName("tab")
        self.delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_button.setToolTip("Delete this recording and everything the app learned "
                                      "from it")
        self.delete_button.clicked.connect(self.forget_recording)
        self.folder_button = QPushButton("Open folder")
        self.folder_button.setObjectName("tab")
        self.folder_button.setToolTip("Open this class's folder: every recording (audio, text, "
                                      "notes), the overview and the study packs")
        self.folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_button.clicked.connect(self.open_folder)
        for widget in (self.folder_button, self.rebuild_button, self.quiz_button,
                       self.clear_button):
            head.addWidget(widget)
        main.addLayout(head)
        # a recording's own buttons get a row of their own, so nothing is squeezed
        # two rows: the tabs, and under them the actions (one row was 709-737 px wide and got
        # clipped at the minimum window width of 820 px)
        self.tools = QWidget()
        tools_box = QVBoxLayout(self.tools)
        tools_box.setContentsMargins(0, 0, 0, 0)
        tools_box.setSpacing(6)
        tools = QHBoxLayout()
        tools.setSpacing(8)
        for widget in self.tab_buttons.values():
            tools.addWidget(widget)
        tools.addStretch()
        tools_box.addLayout(tools)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addStretch()
        tools_box.addLayout(actions)
        self.move_button = QPushButton("Move to…")
        self.move_button.setObjectName("tab")
        self.move_button.setToolTip("Put this recording in another class (the app remembers "
                                    "your choice)")
        self.move_button.clicked.connect(self.move_recording)
        self.pack_button = QPushButton("Make study pack")
        self.pack_button.setObjectName("action")
        self.pack_button.setToolTip("Turn this class into a mini-lesson, key terms, a worked "
                                    "example and practice questions (one AI call).")
        self.pack_button.clicked.connect(self.make_pack)
        self.listen_button = QPushButton("🔊 Listen")
        self.listen_button.setObjectName("tab")
        self.listen_button.setToolTip("Hear the mini-lesson read aloud")
        self.listen_button.clicked.connect(self.listen_pack)
        self.share_button = QPushButton("Share…")
        self.share_button.setObjectName("tab")
        self.share_button.setToolTip("Save the pack as a file you can send to classmates")
        self.share_button.clicked.connect(self.share_pack)
        for widget in (self.move_button, self.wrong_button, self.fixword_button,
                       self.hear_button, self.listen_button,
                       self.share_button, self.pack_button, self.sum_button,
                       self.delete_button):
            widget.setCursor(Qt.CursorShape.PointingHandCursor)
            actions.addWidget(widget)
        main.addWidget(self.tools)

        self.stack = QStackedWidget()
        # 0 classes: the recordings list next to the summary / full text
        classes_page = QWidget()
        classes_layout = QHBoxLayout(classes_page)
        classes_layout.setContentsMargins(0, 0, 0, 0)
        classes_layout.setSpacing(14)
        # the list column: By day / By subject, Go to date…, then the recordings
        from classes_ui import ClassesBar
        import classes_view
        left = QWidget()
        left.setMinimumWidth(230)
        left.setMaximumWidth(260)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        self.classes_by = classes_view.classes_by()
        self.classes_bar = ClassesBar(self.classes_by, lambda: T)
        self.classes_bar.by_changed.connect(self.set_classes_by)
        self.classes_bar.date_chosen.connect(self.go_to_date)
        left_layout.addWidget(self.classes_bar)
        self.list = QListWidget()
        self.list.setObjectName("classes")
        self.list.setWordWrap(True)
        self.list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self.pick)
        left_layout.addWidget(self.list)
        classes_layout.addWidget(left)
        self.reader = QTextBrowser()
        self.reader.setObjectName("reader")
        self.reader.setOpenLinks(False)
        self.reader.anchorClicked.connect(self.link)
        classes_layout.addWidget(self.reader, stretch=1)
        self.stack.addWidget(classes_page)

        people_page = QWidget()
        people_layout = QVBoxLayout(people_page)
        people_layout.setContentsMargins(0, 0, 0, 0)
        names_row = QHBoxLayout()
        self.people_search = QLineEdit()
        self.people_search.setPlaceholderText("Find a person…")
        self.people_search.setFixedWidth(180)
        self.people_search.textChanged.connect(self.filter_people)
        names_row.addWidget(self.people_search)
        legend = QLabel("&nbsp;&nbsp;".join(
            f"<span style='color:{colour}'>●</span> {label}"
            for key, (label, colour) in ROLE_STYLE.items() if key != "not_a_person")
)
        legend.setObjectName("hint")
        names_row.addSpacing(10)
        names_row.addWidget(legend)
        names_row.addStretch()
        self.names_button = QPushButton("Names I know")
        self.names_button.setObjectName("tab")
        self.names_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.names_button.clicked.connect(self.edit_names)
        names_row.addWidget(self.names_button)
        people_layout.addLayout(names_row)
        from PyQt6.QtWidgets import QScrollArea
        self.map = PeopleTree(self.pick_person)
        tree_scroll = QScrollArea()
        tree_scroll.setObjectName("treeBox")
        tree_scroll.setWidgetResizable(True)
        tree_scroll.setWidget(self.map)
        self.people_text = QTextBrowser()
        self.people_text.setObjectName("reader")
        self.people_text.setOpenLinks(False)
        self.people_text.anchorClicked.connect(self.link)
        self.people_text.setFixedWidth(300)
        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(tree_scroll, stretch=1)
        body.addWidget(self.people_text)
        people_layout.addLayout(body, stretch=1)
        self.stack.addWidget(people_page)

        # situations: what is going on across classes, each with its timeline
        self.situations = QTextBrowser()
        self.situations.setObjectName("reader")
        self.situations.setOpenLinks(False)
        self.situations.anchorClicked.connect(self.link)
        self.stack.addWidget(self.situations)

        # chat (home): ask the assistant, and record classes from the same place
        ask_page = QWidget()
        ask_layout = QVBoxLayout(ask_page)
        ask_layout.setContentsMargins(0, 0, 0, 0)
        ask_layout.setSpacing(10)
        self.ask_layout = ask_layout
        # Simple app: one big Start/Stop recording button at the top of Home. It uses the same
        # toggle() as the small Record button in the composer (which is hidden meanwhile).
        self.home_top = QWidget()
        home_row = QHBoxLayout(self.home_top)
        home_row.setContentsMargins(0, 2, 0, 0)
        self.home_record = QPushButton("  Start recording")
        self.home_record.setObjectName("bigRecord")
        self.home_record.setIconSize(QSize(24, 24))
        self.home_record.setMinimumHeight(52)
        self.home_record.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_record.setToolTip("Record a class. The app writes the text and the notes "
                                    "after you stop, and tells you here when they're ready.")
        self.home_record.clicked.connect(self.toggle)
        home_row.addWidget(self.home_record)
        ask_layout.addWidget(self.home_top)
        self.chat = QTextBrowser()
        self.chat.setObjectName("chat")
        self.chat.setOpenLinks(False)
        self.chat.anchorClicked.connect(self.link)
        self.chat_stack = QStackedWidget()   # 0 the written chat, 1 talking with the circle
        self.chat_stack.addWidget(self.chat)
        self.chat_stack.addWidget(self.build_voice_page())
        ask_layout.addWidget(self.chat_stack, stretch=1)
        self.rec_bar = QFrame()      # shows while recording or while notes are being made
        self.rec_bar.setObjectName("recBar")
        bar = QHBoxLayout(self.rec_bar)
        bar.setContentsMargins(16, 8, 8, 8)
        bar.setSpacing(12)
        self.timer_label = QLabel("00:00")
        self.timer_label.setObjectName("timer")
        self.meter = LevelMeter()
        self.meter.setVisible(False)
        self.rec_status = QLabel("")
        self.rec_status.setObjectName("hint")
        self.rec_status.setWordWrap(True)
        bar.addWidget(self.timer_label)
        bar.addWidget(self.meter, stretch=2)
        bar.addWidget(self.rec_status, stretch=3)
        self.mark_button = QPushButton("⭐  Mark this moment")
        self.mark_button.setObjectName("mark")
        self.mark_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mark_button.setToolTip("The teacher said something important? Press it (or Ctrl+M). "
                                    "The notes will explain that part in detail.")
        self.mark_button.clicked.connect(self.mark)
        self.mark_button.setVisible(False)
        bar.addWidget(self.mark_button)
        from PyQt6.QtGui import QShortcut, QKeySequence
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.mark)
        self.rec_bar.setVisible(False)
        ask_layout.addWidget(self.rec_bar)
        self.due_button = QPushButton()   # flashcards waiting today: shown, never a popup
        self.due_button.setObjectName("chip")
        self.due_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.due_button.setToolTip("Open your flashcards. Reviewing a little each day is what "
                                   "makes words stay in your head.")
        self.due_button.clicked.connect(self.review_cards)
        self.due_button.setVisible(False)
        ask_layout.addWidget(self.due_button)
        self.attachments = []    # file names in .attachments/ for the next question
        self.chips = QHBoxLayout()
        self.chips.setContentsMargins(4, 0, 4, 0)
        self.chips.setSpacing(8)
        self.chips.addStretch()
        ask_layout.addLayout(self.chips)
        composer = QFrame()     # the message on top, its buttons underneath
        composer.setObjectName("composer")
        composer_box = QVBoxLayout(composer)
        composer_box.setContentsMargins(12, 8, 8, 8)
        composer_box.setSpacing(4)
        ask_row = QHBoxLayout()
        ask_row.setContentsMargins(0, 0, 0, 0)
        ask_row.setSpacing(6)
        self.button = QPushButton("  Record class")
        self.button.setIconSize(QSize(18, 18))
        self.button.setObjectName("record")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setToolTip("Record a class. The app writes the text and the notes "
                               "after you stop, and tells you here when they're ready.")
        self.button.clicked.connect(self.toggle)
        self.ask_box = QLineEdit()
        self.ask_box.setPlaceholderText("Ask anything, or add a photo of your homework 📎")
        self.ask_box.setMaxLength(500)
        self.ask_box.returnPressed.connect(self.ask)
        self.ask_button = QPushButton()
        self.ask_button.setObjectName("send")
        self.ask_button.setIcon(icon("send", T["on_accent"]))
        self.ask_button.setIconSize(QSize(18, 18))
        self.ask_button.setFixedSize(QSize(36, 36))
        self.ask_button.setToolTip("Ask (Enter)")
        self.ask_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ask_button.clicked.connect(self.ask)
        self.talk_button = QPushButton("  Talk")
        self.talk_button.setObjectName("talk")
        self.talk_button.setIcon(icon("talk", T["accent_text"]))
        self.talk_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.talk_button.setToolTip("Talk to the assistant out loud — it answers with a voice. "
                                    "The answer is read aloud too.")
        self.talk_button.clicked.connect(self.enter_voice)
        self.attach_button = QPushButton()
        self.attach_button.setObjectName("ghost")
        self.attach_button.setIcon(icon("clip", T["muted"]))
        self.attach_button.setIconSize(QSize(19, 19))
        self.attach_button.setToolTip("Add a photo or PDF — a worksheet, the board, a "
                                      "textbook page. You can also paste a screenshot "
                                      "(Ctrl+V) or drop a file here.")
        self.attach_button.clicked.connect(self.pick_files)
        self.ask_box.installEventFilter(self)   # Ctrl+V with a picture = attach it
        self.setAcceptDrops(True)
        composer_box.addWidget(self.ask_box)
        composer_box.addLayout(ask_row)
        ask_row.addWidget(self.button)
        ask_row.addWidget(self.attach_button)
        ask_row.addStretch(1)
        ask_row.addWidget(self.talk_button)
        ask_row.addWidget(self.ask_button)
        self.queued = None       # a question typed while the last answer was still coming
        self.composer = composer
        ask_layout.addWidget(composer)
        self.stack.addWidget(ask_page)
        self.stack.addWidget(self.build_study_page())
        self.stack.addWidget(self.build_subjects_page())   # 5
        from cards_ui import CardsPage
        self.cards_page = CardsPage(call)
        self.stack.addWidget(self.cards_page)   # 6
        main.addWidget(self.stack, stretch=1)
        holder = QVBoxLayout()
        holder.setContentsMargins(0, 8, 8, 8)
        holder.addWidget(canvas)
        root.addLayout(holder, stretch=1)

        # ---- tray ----
        self.tray = QSystemTrayIcon(self.idle_icon, self)
        menu = QMenu()
        self.tray_toggle = QAction("Start recording", self)
        self.tray_toggle.triggered.connect(self.toggle)
        show = QAction("Show window", self)
        show.triggered.connect(self.show_window)
        leave = QAction("Quit", self)
        leave.triggered.connect(lambda: (self.stop_voice_process(),
                                         QApplication.instance().quit()))
        self.tray_mark = QAction("⭐ Mark this moment", self)
        self.tray_mark.triggered.connect(self.mark)
        for action in (self.tray_toggle, self.tray_mark, show, leave):
            menu.addAction(action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.show_window()
                                    if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

        self.poll = QTimer(self)
        self.poll.timeout.connect(self.refresh)
        self.poll.start(1000)
        self.meter_timer = QTimer(self)        # fast, but only while recording and visible
        self.meter_timer.timeout.connect(self.listen)
        self.refresh()
        self.apply_simple()
        self.show_tab("ask")
        if self.state.get("setup_done") is False:   # first start on this computer
            QTimer.singleShot(400, self.run_setup)

    # --- looks ---
    def paint_icons(self):
        """(Re)draw every icon in the current look's colours."""
        colours = T["nav_colours"] or {}
        for key, picture in (("ask", "chat"), ("summary", "classes"), ("subjects", "situations"),
                             ("people", "people"),
                             ("situations", "situations"), ("study", "study"),
                             ("cards", "cards")):
            own = colours.get(picture)
            self.nav_buttons[key].setIcon(icon(picture, own or T["muted"], own or T["accent_text"]))
        for button, picture, key in (
                (self.options_button, "settings", "muted"), (self.rebuild_button, "refresh", "muted"),
                (self.quiz_button, "spark", "on_accent"), (self.clear_button, "plus", "muted"),
                (self.wrong_button, "flag", "muted"), (self.fixword_button, "pen", "muted"),
                (self.delete_button, "trash", "muted"), (self.talk_button, "talk", "accent_text"),
                (self.attach_button, "clip", "muted"), (self.ask_button, "send", "on_accent"),
                (self.end_voice_button, "close", "text")):
            button.setIcon(icon(picture, T[key]))
        self.brand_mark.setPixmap(logo())
        self.idle_icon, self.rec_icon = QIcon(flat_logo(32, 4)), dot_icon(RED, ring=True)

    def restyle(self):
        """After a look change: new icons, and every page drawn again in the new colours."""
        self.paint_icons()
        from PyQt6.QtWidgets import QAbstractScrollArea, QScrollBar
        for bar in self.findChildren(QScrollBar):   # the box around a scroll bar: see-through,
            holder = bar.parentWidget()              # or it shows black on glass looks
            if holder is not None and not isinstance(holder, QAbstractScrollArea):
                holder.setObjectName("barBox")
                holder.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        for browser in (self.reader, self.people_text, self.situations, self.chat,
                        self.guide_view):
            browser.document().setDefaultStyleSheet(doc_css(T))
        self._chat_html = self._listed_key = self._people_html = None
        self._situations_html = self.shown = None
        self.show_chips()
        self.render()
        self.map.update()
        self.orb.update()
        self.show_tab(self.tab)

    def pick_look(self):
        LookDialog(self).exec()

    # --- actions ---
    def show_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def toggle(self):
        self.button.setEnabled(False)
        self.home_record.setEnabled(False)
        QApplication.processEvents()
        try:
            if self.state["recording"]:
                result = call("/api/stop", {})
            else:
                result = call("/api/start", {"subject": ""})   # the AI names the subject
            if not refused(result):
                self.state = result
        except Exception as exc:  # noqa: BLE001
            self.hint.setText(f"Could not do that: {exc}")
        self.render()

    def mark(self):
        if not self.state.get("recording"):
            return
        try:
            result = call("/api/mark", {})
        except Exception:  # noqa: BLE001
            return
        if "marked" in result:
            self.state = result
            add_event(f"⭐ Marked [{clock(result['marked'])}] — the notes will explain this part.")
            self.mark_button.setText("⭐  Marked!")
            QTimer.singleShot(1500, lambda: self.mark_button.setText("⭐  Mark this moment"))
            self.render()

    def listen(self):
        if not self.isVisible():
            return
        try:
            self.meter.push(call("/api/level")["db"])
        except Exception:  # noqa: BLE001
            pass

    def edit_names(self):
        try:
            current = call("/api/names")["names"]
        except Exception:  # noqa: BLE001
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "Names I know",
            "One person per line. Add who they are after ' - ' if you like:\n"
            "Ms Garcia - history teacher\nAlex - classmate in history\n\n"
            "The app uses this to spell names right and to know who is who.", current)
        if ok:
            try:
                call("/api/names", {"names": text})
            except Exception:  # noqa: BLE001
                pass

    def summarize(self):
        if not self.selected:
            return
        try:
            result = call("/api/summarize", {"id": self.selected})
            if not refused(result):
                self.state = result
        except Exception as exc:  # noqa: BLE001
            self.hint.setText(f"Could not summarize: {exc}")
        self.render()

    def pick_ai(self, index):
        body = {"ai": self.ai_pick.itemData(index)}
        if body["ai"] == "api" and not self.state.get("has_api_key"):
            key, ok = QInputDialog.getText(
                self, "Claude API key",
                "Paste your API key from console.anthropic.com → API Keys.\n"
                "It is saved only on this computer.", QLineEdit.EchoMode.Password)
            if not ok or not key.strip():
                return
            body["api_key"] = key.strip()
        try:
            self.state = call("/api/settings", body)
        except Exception as exc:  # noqa: BLE001
            self.hint.setText(f"Could not change AI: {exc}")
        self._chat_html = None
        self.render()
        self.load_chat()
        if body["ai"] in ("claude", "api", "local"):
            self.test_ai()      # picking an AI always checks that it really works

    def show_ai_check(self, result):
        """Under the picker: one line saying whether the chosen AI really works."""
        if not result:
            self.ai_status.setText("")
            self.ai_status.setToolTip("")
            return
        if result.get("ok"):
            self.ai_status.setText(f"● Connected · {result['seconds']} s" if result["mode"] != "off"
                                   else "")
            self.ai_status.setStyleSheet(f"color: {T['ok']};")
            self.ai_status.setToolTip("The last test message got an answer. Click to test again.")
        else:
            self.ai_status.setText(f"● {result['problem']}  {result['fix']}")
            self.ai_status.setStyleSheet(f"color: {T['red']};")
            self.ai_status.setToolTip("Click to test again.")

    def test_ai(self):
        """Send one tiny test message through the chosen AI (never your classes) and say plainly
        what happened. Runs in a thread: the AI can take up to a minute."""
        import threading
        from PyQt6.QtCore import QObject, pyqtSignal

        class Done(QObject):
            result = pyqtSignal(object)
        self._ai_done = Done(self)
        self._ai_done.result.connect(self.got_ai_check)
        self.ai_status.setStyleSheet(f"color: {T['muted']};")
        self.ai_status.setText("Testing the AI…")

        def run():
            try:
                reply = call("/api/ai/test", {"mode": self.ai_pick.currentData()}, timeout=170)
            except Exception as exc:  # noqa: BLE001
                reply = {"ok": False, "mode": "", "seconds": 0, "problem":
                         "The Class Notes service did not answer.",
                         "fix": f"{restart_hint()} ({exc})"}
            self._ai_done.result.emit(reply)
        threading.Thread(target=run, daemon=True).start()

    def got_ai_check(self, result):
        self.show_ai_check(result)
        if not result.get("ok"):
            box = QMessageBox(self)
            box.setWindowTitle("AI connection")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText(result.get("problem", "The AI did not work."))
            box.setInformativeText(result.get("fix", ""))
            if result.get("backup"):
                box.setDetailedText("A Claude API key is saved, so summaries and answers still "
                                    "work: the app switches to it by itself.")
            box.exec()

    # ---- photos and PDFs for a question ----
    ATTACH = Path(__file__).resolve().parent / ".attachments"

    def pick_files(self):
        from PyQt6.QtWidgets import QFileDialog
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add a photo or PDF", str(Path.home()),
            "Photos and PDFs (*.png *.jpg *.jpeg *.webp *.gif *.heic *.bmp *.pdf)")
        for path in paths:
            self.add_file(path)

    def add_file(self, path=None, image=None):
        """Copy a file into .attachments/ (photos shrunk to 1600 px, enough to read a page)."""
        import time
        from PyQt6.QtGui import QImage
        if len(self.attachments) >= 4:
            return QMessageBox.information(self, "Files", "Up to 4 files per question.")
        self.ATTACH.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        if image is None and path and Path(path).suffix.lower() == ".pdf":
            if Path(path).stat().st_size > 30 * 1024 * 1024:
                return QMessageBox.information(self, "Too big", "PDFs up to 30 MB, please.")
            name = f"{stamp}_{Path(path).name}"
            (self.ATTACH / name).write_bytes(Path(path).read_bytes())
        else:
            picture = image if image is not None else QImage(str(path))
            if picture.isNull():
                return QMessageBox.information(self, "Can't open it",
                                               "That file isn't a photo or PDF I can read.")
            if max(picture.width(), picture.height()) > 1600:
                picture = picture.scaled(1600, 1600, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
            base = Path(path).stem if path else "screenshot"
            name = f"{stamp}_{base}.jpg"
            picture.convertToFormat(QImage.Format.Format_RGB32).save(
                str(self.ATTACH / name), "JPG", 88)
        self.attachments.append(name)
        self.show_chips()

    def show_chips(self):
        while self.chips.count() > 1:          # keep the stretch at the end
            item = self.chips.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for index, name in enumerate(self.attachments):
            chip = QPushButton("  " + name.split("_", 1)[-1][:28] + "   ✕")
            chip.setObjectName("chip")
            chip.setIcon(icon("clip", T["accent_text"]))
            chip.setToolTip("Remove")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _=False, n=name: self.drop_file(n))
            self.chips.insertWidget(index, chip)

    def drop_file(self, name):
        if name in self.attachments:
            self.attachments.remove(name)
        self.show_chips()

    def eventFilter(self, watched, event):
        from PyQt6.QtCore import QEvent
        from PyQt6.QtGui import QKeySequence
        if (watched is self.ask_box and event.type() == QEvent.Type.KeyPress
                and event.matches(QKeySequence.StandardKey.Paste)):
            data = QApplication.clipboard().mimeData()
            if data.hasImage():
                self.add_file(image=QApplication.clipboard().image())
                return True
            if data.hasUrls() and all(u.isLocalFile() for u in data.urls()):
                for url in data.urls():
                    self.add_file(url.toLocalFile())
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasImage():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if getattr(self, "simple", False):
            return
        self.show_tab("ask")
        if event.mimeData().hasImage() and not event.mimeData().hasUrls():
            self.add_file(image=event.mimeData().imageData())
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.add_file(url.toLocalFile())

    # ---- talking with the circle ----
    VENV_PY = str(Path(__file__).resolve().parent / ".venv" / "bin" / "python")   # Talk: Linux only
    LANG_CODES = {"English": "en", "Spanish": "es", "Catalan": "ca", "Russian": "ru",
                  "Ukrainian": "uk", "French": "fr", "German": "de", "Portuguese": "pt",
                  "Italian": "it", "Arabic": "ar", "Chinese": "zh"}

    def build_voice_page(self):
        from PyQt6.QtWidgets import QCheckBox
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.addStretch(1)
        self.orb = Orb(self.orb_clicked)
        layout.addWidget(self.orb, stretch=4)
        self.voice_status = QLabel("Getting the voice ready…")
        self.voice_status.setObjectName("voiceStatus")
        self.voice_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.voice_status)
        self.voice_hint = QLabel("")
        self.voice_hint.setObjectName("hint")
        self.voice_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.voice_hint)
        self.voice_caption = QLabel("")
        self.voice_caption.setObjectName("voiceCaption")
        self.voice_caption.setWordWrap(True)
        self.voice_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.voice_caption.setMinimumHeight(70)
        layout.addWidget(self.voice_caption)
        layout.addStretch(1)
        row = QHBoxLayout()
        self.hands_free = QCheckBox("Keep listening after each answer")
        self.hands_free.setChecked(True)
        row.addWidget(self.hands_free)
        row.addStretch()
        end = QPushButton("  End voice chat")
        end.setObjectName("tab")
        end.setIcon(icon("close", T["text"]))
        end.setCursor(Qt.CursorShape.PointingHandCursor)
        end.clicked.connect(self.exit_voice)
        self.end_voice_button = end
        row.addWidget(end)
        layout.addLayout(row)
        self.voice = None            # the voice_agent.py process, kept while talking
        self.voice_ready = False
        self.voice_mode = "off"      # off | starting | idle | listening | thinking | speaking
        self.voice_sent = 0          # how much of the streaming answer went to the voice
        self.voice_lang = "en"
        self.voice_poll = QTimer(self)
        self.voice_poll.timeout.connect(self.voice_follow)
        self.voice_idle = QTimer(self)   # free ~0.6 GB of memory when voice isn't used
        self.voice_idle.setSingleShot(True)
        self.voice_idle.timeout.connect(self.stop_voice_process)
        return page

    def enter_voice(self):
        self.pending_say = None     # a 🔊 read-aloud still loading: talking wins
        self.show_tab("ask")
        self.voice_idle.stop()
        self.chat_stack.setCurrentIndex(1)
        self.composer.setVisible(False)
        self.orb.start()
        if self.voice is None:
            from PyQt6.QtCore import QProcess
            self.voice_set("starting", "Getting the voice ready…",
                           "The first time takes a few seconds.")
            self.voice = QProcess(self)
            self.voice.setWorkingDirectory(str(Path(__file__).resolve().parent))
            self.voice.readyReadStandardOutput.connect(self.voice_read)
            self.voice.finished.connect(self.voice_died)
            self.voice_ready = False
            self.voice.start(self.VENV_PY, ["voice_agent.py"])
        elif not self.voice_ready:       # still loading: "ready" will start listening
            self.voice_set("starting", "Getting the voice ready…", "")
        else:
            self.voice_listen()

    def exit_voice(self):
        self.voice_cmd(cmd="hush")
        self.voice_cmd(cmd="stop_listen")
        self.voice_mode = "off"
        self.voice_poll.stop()
        self.orb.stop()
        self.chat_stack.setCurrentIndex(0)
        self.composer.setVisible(True)
        self._chat_html = None
        self.load_chat()
        self.voice_idle.start(120000)

    def stop_voice_process(self):
        if self.voice is not None:
            self.voice.kill()

    def voice_died(self, *_):
        self.voice = None
        self.voice_ready = False
        if self.voice_mode != "off":
            self.voice_set("idle", "The voice stopped working.",
                           "Tap the circle to start it again.")
            self.voice_mode = "off"

    def voice_cmd(self, **command):
        if self.voice is not None:
            self.voice.write((json.dumps(command) + "\n").encode())

    def voice_set(self, mode, status, hint=""):
        self.voice_mode = mode
        self.orb.set_state(mode)
        self.voice_status.setText(status)
        self.voice_hint.setText(hint)

    def voice_listen(self):
        if self.state.get("ai") == "off":
            self.voice_set("idle", "AI is turned off", "Pick an AI at the bottom left to talk.")
            return
        self.voice_poll.stop()        # an interrupted answer must not keep feeding the voice
        self.voice_caption.setText("")
        self.voice_cmd(cmd="listen")
        self.voice_set("listening", "Listening…", "Talk now. I'll answer when you stop.")

    def orb_clicked(self):
        mode = self.voice_mode
        if mode == "off" and self.voice is None:
            self.enter_voice()
        elif mode == "listening":
            self.voice_cmd(cmd="stop_listen")
        elif mode == "speaking":
            self.voice_cmd(cmd="hush")        # interrupt and let them talk
            self.voice_listen()
        elif mode in ("idle", "off"):
            self.voice_listen()

    def voice_read(self):
        while self.voice is not None and self.voice.canReadLine():
            line = bytes(self.voice.readLine()).decode(errors="replace").strip()
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("ev")
            if kind == "level":
                self.orb.set_level(event.get("v", 0))
            elif kind == "ready":
                self.voice_ready = True
                code = self.LANG_CODES.get(self.state.get("assistant", {}).get("language"), "en")
                self.voice_cmd(cmd="warm", lang=code)
                if self.voice_mode != "off":     # they may have left while it loaded
                    self.voice_listen()
                elif getattr(self, "pending_say", None):   # "Listen" on a study pack
                    self.voice_cmd(cmd="say", text=self.pending_say[0], lang=self.pending_say[1])
                    self.voice_cmd(cmd="end")
                    self.pending_say = None
            elif kind == "speech":
                self.voice_set("listening", "Listening…", "")
            elif kind == "heard":
                self.voice_heard(event.get("text", ""), event.get("lang", ""))
            elif kind == "speaking" and self.voice_mode == "off":   # 🔊 read-aloud
                self.voice_idle.stop()        # never free the voice in the middle of it
            elif kind == "spoken" and self.voice_mode == "off":
                self.voice_idle.start(180000)
            elif kind == "speaking":
                self.voice_set("speaking", "Speaking…", "Tap the circle to interrupt.")
            elif kind == "spoken" and self.voice_mode == "speaking":
                if self.hands_free.isChecked():
                    self.voice_listen()
                else:
                    self.voice_set("idle", "Tap the circle to talk", "")
            elif kind == "error":
                self.voice_hint.setText(f"Voice problem: {event.get('msg', '')[:120]}")

    def voice_heard(self, text, lang):
        if self.voice_mode == "off":
            return
        if not text:
            self.voice_set("idle", "I didn't hear anything",
                           "Tap the circle and talk — a bit closer to the laptop.")
            return
        chosen = self.state.get("assistant", {}).get("language", "English")
        self.voice_lang = self.LANG_CODES.get(chosen, lang if lang else "en")
        self.voice_caption.setText(f"<span style='color:{T['muted']}'>You:</span> {esc(text)}")
        self.voice_tries = 0
        self.voice_send(text)

    def voice_send(self, text):
        if self.voice_mode == "off":
            return
        try:
            result = call("/api/ask", {"question": text, "voice": True})
        except Exception as exc:  # noqa: BLE001
            self.voice_set("idle", "Couldn't reach the assistant",
                           "Is Class Notes running? Tap the circle to try again.")
            return
        if refused(result):
            # still answering something else (a typed question): wait for it, then ask
            self.voice_tries += 1
            if self.voice_tries > 60:
                self.voice_set("idle", "The last answer is taking too long",
                               "Tap the circle to try again.")
                return
            self.voice_set("thinking", "One moment…", "Finishing the last answer first.")
            QTimer.singleShot(1000, lambda: self.voice_send(text))
            return
        self.state = result
        self.voice_sent = 0
        self.voice_set("thinking", "Thinking…", "")
        self.voice_poll.start(150)

    def voice_follow(self):
        """Pass the answer to the voice while it is still being written."""
        try:
            live = call("/api/state").get("ask") or {}
        except Exception:  # noqa: BLE001
            return
        answer = live.get("answer", "")
        if answer.startswith("Could not answer"):
            self.voice_poll.stop()
            self.voice_caption.setText(esc(answer))
            self.voice_cmd(cmd="say", text="Sorry, I couldn't answer that.", lang="en")
            self.voice_cmd(cmd="end")
            return
        if len(answer) > self.voice_sent:
            self.voice_cmd(cmd="say", text=speakable(answer[self.voice_sent:]),
                           lang=self.voice_lang)
            self.voice_sent = len(answer)
            self.voice_caption.setText(esc(answer[-600:]))
        if not live.get("busy"):
            self.voice_poll.stop()
            self.voice_cmd(cmd="end")

    def ask(self, question=None):
        question = (question or self.ask_box.text()).strip()
        if not question and not self.attachments:
            return
        files = self.attachments
        self.ask_box.clear()                    # what you typed moves into the chat at once
        self.attachments = []
        self.show_chips()
        if (self.state.get("ask") or {}).get("busy"):
            self.queued = (question, files)     # sent as soon as the last answer is done
            self._chat_html = None
            self.load_chat()
            return
        try:
            result = call("/api/ask", {"question": question, "files": files})
        except Exception as exc:  # noqa: BLE001
            add_event(f"⚠️ Couldn't send your question ({exc}). Is the Class Notes service "
                      "running?")
            self.load_chat()
            return
        if refused(result):
            add_event(f"⚠️ {result['error']}")
        else:
            self.state = result
        self.render()

    # ---- study: guides and flashcards ----
    # ---- subjects: one page per subject ----
    def build_subjects_page(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.subject_list = QListWidget()
        self.subject_list.setObjectName("classes")
        self.subject_list.setMinimumWidth(200)
        self.subject_list.setMaximumWidth(240)
        self.subject_list.currentItemChanged.connect(lambda item, _=None: self.show_subject())
        layout.addWidget(self.subject_list)
        self.subject_view = QTextBrowser()
        self.subject_view.setObjectName("reader")
        self.subject_view.setOpenLinks(False)
        self.subject_view.anchorClicked.connect(self.link)
        layout.addWidget(self.subject_view, stretch=1)
        return page

    def load_subjects(self):
        try:
            subjects = call("/api/study")["subjects"]
        except Exception:  # noqa: BLE001
            return
        current = self.subject_list.currentItem()
        keep = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.subject_list.blockSignals(True)
        self.subject_list.clear()
        for item in subjects:
            row = QListWidgetItem(f"{item['subject']}\n{item['classes']} class"
                                  f"{'es' if item['classes'] != 1 else ''}")
            row.setData(Qt.ItemDataRole.UserRole, item["subject"])
            self.subject_list.addItem(row)
            if item["subject"] == keep:
                self.subject_list.setCurrentItem(row)
        if self.subject_list.currentItem() is None and self.subject_list.count():
            self.subject_list.setCurrentRow(0)
        self.subject_list.blockSignals(False)
        if not subjects:
            self.subject_view.setHtml("<p style='color:gray'>No subjects yet. After a class is "
                                      "recorded and summarized, it shows up here.</p>")
            return
        self.show_subject()

    def show_subject(self):
        item = self.subject_list.currentItem()
        if item is None:
            return
        try:
            page = call("/api/study/subject?subject=" +
                        urllib.parse.quote(item.data(Qt.ItemDataRole.UserRole)))["page"]
        except Exception:  # noqa: BLE001
            self.subject_view.setHtml("<p style='color:gray'>Couldn't load this page. If the "
                                      "app was just updated, restart Class Notes (the "
                                      "background service too).</p>")
            return
        self.subject_view.setMarkdown(safe_markdown(calm_title(page)))

    def open_folder(self):
        base = Path(self.state.get("library") or Path.home() / "Documents" / "Class Notes")
        item = self.subject_list.currentItem()
        folder = base
        if item is not None:   # the service knows the real folder (names can differ)
            try:
                found = Path(call("/api/study/subject?subject=" + urllib.parse.quote(
                    item.data(Qt.ItemDataRole.UserRole))).get("folder") or "")
                folder = found if found.is_dir() else base
            except Exception:  # noqa: BLE001
                folder = base
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def move_recording(self):
        info = next((c for c in self.state.get("classes", []) if c["id"] == self.selected), None)
        if not info:
            return
        subjects = []
        for c in self.state.get("classes", []):
            group = c.get("group")
            if group and group not in subjects and group.lower() not in (
                    "not sorted yet", "unsorted", "being summarized…"):
                subjects.append(group)
        subjects += [s for s in ("Conversation",) if s not in subjects]
        current = info.get("group") or ""
        choice, ok = QInputDialog.getItem(
            self, "Move to another class",
            "Which class is this recording from?\n(Type a new name for a new class.)",
            subjects, subjects.index(current) if current in subjects else 0, True)
        if ok and choice.strip():
            self.control({"action": "set_subject", "class_id": self.selected,
                          "subject": choice.strip()})
            self._listed_key = None
            self.render()

    # ---- study packs ----
    def make_pack(self):
        try:
            result = call("/api/study/pack", {"class_id": self.selected})
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Study pack", str(exc))
            return
        if refused(result):
            QMessageBox.information(self, "Study pack", result["error"])
            return
        self.state["pack"] = result.get("work", {})
        self._pack_was_busy = True
        self.load_reader(force=True)
        self.render_buttons()

    def speak(self, text):
        """Read text aloud with the circle's natural voice (starts the voice if needed)."""
        text = re.sub(r"\s+", " ", speakable(text)).strip()
        if len(text) > 4000:   # about 4 minutes of speech: the rest stays on the screen
            cut = text[:4000]
            text = cut[:cut.rfind(". ") + 1 or len(cut)] + " The rest is on the screen."
        if not text:
            return
        lang = self.LANG_CODES.get(self.state.get("assistant", {}).get("language"), "en")
        self.voice_cmd(cmd="hush")
        if self.voice is not None and self.voice_ready:
            self.voice_cmd(cmd="say", text=text, lang=lang)
            self.voice_cmd(cmd="end")
        else:
            self.pending_say = (text, lang)
            if self.voice is None:
                from PyQt6.QtCore import QProcess
                self.voice = QProcess(self)
                self.voice.setWorkingDirectory(str(Path(__file__).resolve().parent))
                self.voice.readyReadStandardOutput.connect(self.voice_read)
                self.voice.finished.connect(self.voice_died)
                self.voice_ready = False
                self.voice.start(self.VENV_PY, ["voice_agent.py"])
        self.voice_idle.stop()   # restarted when the reading is done ("spoken")

    def listen_pack(self):
        pack = (getattr(self, "_pack", None) or {}).get("pack") or {}
        if not pack.get("listen"):
            return
        if self.voice is not None and self.listen_button.text().startswith("⏹"):
            self.voice_cmd(cmd="hush")
            self.pending_say = None       # still loading: don't start talking after Stop
            self.listen_button.setText("🔊 Listen")
            return
        lang = self.LANG_CODES.get(self.state.get("assistant", {}).get("language"), "en")
        self.listen_button.setText("⏹ Stop")
        QTimer.singleShot(int(len(pack["listen"]) * 70) + 8000,
                          lambda: self.listen_button.setText("🔊 Listen"))
        if self.voice is not None and self.voice_ready:
            self.voice_cmd(cmd="say", text=pack["listen"], lang=lang)
            self.voice_cmd(cmd="end")
            return
        self.pending_say = (pack["listen"], lang)
        if self.voice is None:
            from PyQt6.QtCore import QProcess
            self.voice_idle.stop()
            self.voice = QProcess(self)
            self.voice.setWorkingDirectory(str(Path(__file__).resolve().parent))
            self.voice.readyReadStandardOutput.connect(self.voice_read)
            self.voice.finished.connect(self.voice_died)
            self.voice_ready = False
            self.voice.start(self.VENV_PY, ["voice_agent.py"])
        self.voice_idle.start(180000)    # free the voice's memory a while after

    def share_pack(self):
        from PyQt6.QtWidgets import QFileDialog
        data = getattr(self, "_pack", None) or {}
        if not data.get("share"):
            return
        title = re.sub(r"[^\w -]+", "", data["pack"].get("title") or "study pack").strip()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the study pack", str(Path.home() / f"{title or 'study pack'}.md"),
            "Markdown (*.md);;Web page (*.html)")
        if not path:
            return
        if path.endswith(".html"):
            from PyQt6.QtGui import QTextDocument
            doc = QTextDocument()
            doc.setMarkdown(data["share"])
            Path(path).write_text(doc.toHtml())
        else:
            Path(path).write_text(data["share"])
        QMessageBox.information(self, "Saved", f"Saved: {path}")

    def build_study_page(self):
        from PyQt6.QtCore import QDate
        from PyQt6.QtWidgets import QCheckBox, QDateEdit
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.study_subject = QComboBox()
        self.study_subject.setObjectName("aiPick")
        self.study_subject.setMinimumWidth(180)
        self.study_subject.currentIndexChanged.connect(lambda _: self.load_study(full=True))
        self.exam_on = QCheckBox("Exam on")
        self.exam_date = QDateEdit(QDate.currentDate().addDays(7))
        self.exam_date.setCalendarPopup(True)
        self.study_focus = QLineEdit()
        self.study_focus.setPlaceholderText("Focus (optional): e.g. units 2-3")
        self.study_focus.setMinimumWidth(200)
        self.make_guide = QPushButton("Make study guide")
        self.make_guide.setObjectName("action")
        self.make_guide.setCursor(Qt.CursorShape.PointingHandCursor)
        self.make_guide.clicked.connect(self.make_study_guide)
        row.addWidget(self.study_subject, stretch=1)
        row.addWidget(self.exam_on)
        row.addWidget(self.exam_date)
        layout.addLayout(row)
        second = QHBoxLayout()
        second.addWidget(self.study_focus, stretch=1)
        second.addWidget(self.make_guide)
        layout.addLayout(second)
        body = QHBoxLayout()
        self.guide_view = QTextBrowser()
        self.guide_view.setObjectName("reader")
        self.guide_view.setOpenLinks(False)
        self.guide_view.anchorClicked.connect(self.link)
        body.addWidget(self.guide_view, stretch=3)
        cards = QFrame()
        cards.setObjectName("answer")
        card_layout = QVBoxLayout(cards)
        self.card_count = QLabel("")
        self.card_count.setObjectName("heading")
        self.card_front = QLabel("")
        self.card_front.setWordWrap(True)
        self.card_front.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.card_back = QLabel("")
        self.card_back.setWordWrap(True)
        self.show_answer = QPushButton("Show answer")
        self.show_answer.setObjectName("tab")
        self.show_answer.clicked.connect(lambda: (self.card_back.setVisible(True),
                                                  self.knew.setVisible(True),
                                                  self.missed.setVisible(True),
                                                  self.show_answer.setVisible(False)))
        self.knew = QPushButton("✅ I knew it")
        self.knew.setObjectName("action")
        self.knew.clicked.connect(lambda: self.grade_card(True))
        self.missed = QPushButton("🔁 Not yet")
        self.missed.setObjectName("tab")
        self.missed.clicked.connect(lambda: self.grade_card(False))
        card_layout.addWidget(self.card_count)
        card_layout.addWidget(self.card_front)
        card_layout.addWidget(self.card_back)
        card_layout.addStretch()
        card_layout.addWidget(self.show_answer)
        card_layout.addWidget(self.knew)
        card_layout.addWidget(self.missed)
        body.addWidget(cards, stretch=2)
        layout.addLayout(body, stretch=1)
        tests = QHBoxLayout()
        label = QLabel("📝 Practice tests")
        label.setObjectName("heading")
        self.test_pick = QComboBox()
        self.test_pick.setObjectName("aiPick")
        self.test_pick.setMinimumWidth(240)
        self.test_pick.currentIndexChanged.connect(lambda _: self.show_test_score())
        self.test_score = QLabel("")
        self.start_test = QPushButton("▶  Start test")
        self.start_test.setObjectName("action")
        self.start_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_test.clicked.connect(self.run_test)
        tests.addWidget(label)
        tests.addWidget(self.test_pick, stretch=1)
        tests.addWidget(self.test_score)
        tests.addWidget(self.start_test)
        layout.addLayout(tests)
        self.study_cards, self._study_busy, self.tests = [], False, []
        self.load_tests()
        return page

    def load_tests(self):
        try:
            self.tests = call("/api/study/tests").get("tests", [])
        except Exception:  # noqa: BLE001
            self.tests = []
        current = self.test_pick.currentData()
        self.test_pick.blockSignals(True)
        self.test_pick.clear()
        for test in self.tests:
            self.test_pick.addItem(f"{test['title']} ({test['count']} questions)", test["id"])
        index = self.test_pick.findData(current)
        self.test_pick.setCurrentIndex(max(index, 0))
        self.test_pick.blockSignals(False)
        if not self.tests:
            self.test_pick.addItem("No practice tests yet", None)
        self.start_test.setEnabled(bool(self.tests))
        self.show_test_score()

    def show_test_score(self):
        test = next((t for t in self.tests if t["id"] == self.test_pick.currentData()), None)
        if not test or not test["times"]:
            self.test_score.setText("not taken yet" if test else "")
            return
        last = test["last"]
        self.test_score.setText(f"last {last['score']}/{last['total']} · best {test['best']}/"
                                f"{last['total']} · taken {test['times']}×")

    def run_test(self):
        test_id = self.test_pick.currentData()
        if not test_id:
            return
        try:
            test = call("/api/study/test?id=" + urllib.parse.quote(test_id)).get("test")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Practice test", str(exc))
            return
        if test:
            TestDialog(self, test).exec()
            self.load_tests()

    def load_study(self, full=False):
        try:
            data = call("/api/study")
        except Exception:  # noqa: BLE001
            return
        busy = data["work"].get("busy")
        subjects = data["subjects"]
        if full or self.study_subject.count() != len(subjects):
            current = self.study_subject.currentData()
            self.study_subject.blockSignals(True)
            self.study_subject.clear()
            for item in subjects:
                exam = f" · exam {item['exam']['due']}" if item.get("exam") else ""
                self.study_subject.addItem(f"{item['subject']} ({item['classes']} class{'es' if item['classes'] != 1 else ''}"
                                           f"{exam})", item["subject"])
            index = self.study_subject.findData(current)
            self.study_subject.setCurrentIndex(max(index, 0))
            self.study_subject.blockSignals(False)
        self.make_guide.setEnabled(not busy and bool(subjects))
        self.make_guide.setText("Making the guide…" if busy else "Make study guide")
        subject = self.study_subject.currentData()
        if not subjects:
            self.guide_view.setHtml("<p style='color:gray'>No summarized classes yet. After a "
                                    "few classes are summarized, each subject shows up here."
                                    "</p>")
            return
        if full or (self._study_busy and not busy):
            guide = call("/api/study/guide?subject=" + urllib.parse.quote(subject))["guide"]
            note = data["work"].get("error") or ""
            self.guide_view.setMarkdown(
                (f"*{note}*\n\n" if note else "") + (linked_times(guide) if guide else
                "*No study guide for this subject yet. Set the exam date if you know it, "
                "then press **Make study guide**. It reads every class of this subject, "
                "the hints the teacher gave, and your tasks, and also makes flashcards.*"))
            self.study_cards = call("/api/study/due?subject=" +
                                    urllib.parse.quote(subject))["cards"]
            self.show_card()
        self._study_busy = busy

    def make_study_guide(self):
        body = {"subject": self.study_subject.currentData(),
                "exam_date": self.exam_date.date().toString("yyyy-MM-dd")
                if self.exam_on.isChecked() else "",
                "focus": self.study_focus.text()}
        try:
            call("/api/study/make", body)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Study guide", str(exc))
            return
        self.guide_view.setMarkdown("*Reading every class of this subject and writing your "
                                    "guide and flashcards… (about a minute)*")
        self._study_busy = True
        self.load_study()

    def show_card(self):
        for widget in (self.card_back, self.knew, self.missed):
            widget.setVisible(False)
        if not self.study_cards:
            self.card_count.setText("FLASHCARDS")
            self.card_front.setText("No cards due today 🎉" if self.study_subject.count()
                                    else "")
            self.card_back.setText("")
            self.show_answer.setVisible(False)
            return
        card = self.study_cards[0]
        self.card_count.setText(f"FLASHCARDS · {len(self.study_cards)} DUE TODAY")
        self.card_front.setText(card["front"])
        self.card_back.setText(f"{card['back']}\n\n(from {card.get('source', '')[:10]})")
        self.show_answer.setVisible(True)

    def grade_card(self, knew):
        if not self.study_cards:
            return
        card = self.study_cards.pop(0)
        try:
            call("/api/study/grade", {"id": card["id"], "knew": knew})
        except Exception:  # noqa: BLE001
            pass
        if not knew:
            self.study_cards.append(card)   # once more at the end of today's round
        self.show_card()

    def review_cards(self):
        if getattr(self, "due_subject", ""):
            self.open_study(self.due_subject, "")

    def open_study(self, subject, due):
        from PyQt6.QtCore import QDate
        self.show_tab("study")
        index = self.study_subject.findData(subject)
        if index < 0:   # task subjects are free text: match loosely
            for i in range(self.study_subject.count()):
                name = (self.study_subject.itemData(i) or "").lower()
                if name and (name in subject.lower() or subject.lower() in name):
                    index = i
        if index >= 0:
            self.study_subject.setCurrentIndex(index)
        if due:
            self.exam_on.setChecked(True)
            self.exam_date.setDate(QDate.fromString(due, "yyyy-MM-dd"))

    # ---- links and control ----
    def link(self, url):
        text = url.toString()
        if text.startswith("explain:"):
            return self.explain(url)
        if not text.startswith("cn://"):
            if url.scheme() in ("http", "https"):   # web pages only: never file:, smb:, apps…
                return QDesktopServices.openUrl(url)
            return None
        kind, _, rest = text[5:].partition("/")
        parts = [urllib.parse.unquote(p) for p in rest.split("/")]
        if kind == "t":
            return self.jump_to(parts[0])
        if kind == "study":
            return self.open_study(parts[0], parts[1] if len(parts) > 1 else "")
        if kind == "open":
            return self.open_recording(parts[0])
        if kind == "pack":
            self.open_recording(parts[0])
            return self.show_tab("pack")
        if kind == "check":   # 🧠 under an answer: make sure I understood it
            asks = getattr(self, "_asks", [])
            if parts[0].isdigit() and int(parts[0]) < len(asks):
                self.show_tab("ask")
                return self.ask("Check my understanding of: " + asks[int(parts[0])]["question"][:200])
            return None
        if kind == "say":   # 🔊 under an answer in the chat
            asks = getattr(self, "_asks", [])
            if parts[0].isdigit() and int(parts[0]) < len(asks):
                self.speak(asks[int(parts[0])]["answer"])
            return None
        if kind == "person-edit":
            return self.edit_person(parts[0])
        if kind == "person-merge":
            return self.merge_person(parts[0])
        actions = {
            "person-delete": ("Delete this person and everything noted about them?",
                              {"action": "delete_person", "id": parts[0]}),
            "fact-delete": (None, {"action": "delete_fact", "id": parts[0],
                                   "index": int(parts[-1]) if parts[-1].isdigit() else -1}),
            "thread-status": (None, {"action": "thread_status", "id": parts[0],
                                     "status": parts[-1]}),
            "thread-delete": ("Delete this situation and its timeline?",
                              {"action": "delete_thread", "id": parts[0]}),
            "promise-done": (None, {"action": "promise_done", "done": True,
                                    "key": urllib.parse.unquote(rest)}),
            "promise-undo": (None, {"action": "promise_done", "done": False,
                                    "key": urllib.parse.unquote(rest)}),
            "promise-delete": ("Remove this promise?",
                               {"action": "delete_promise", "key": urllib.parse.unquote(rest)}),
            "task-delete": ("Remove this task from the app?",
                            {"action": "delete_task", "key": rest and
                             urllib.parse.unquote(rest)}),
        }
        if kind not in actions:
            return
        question, body = actions[kind]
        if question and QMessageBox.question(self, "Are you sure?", question) != \
                QMessageBox.StandardButton.Yes:
            return
        self.control(body)

    def control(self, body):
        try:
            self.state = call("/api/control", body)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Couldn't change it", str(exc))
            return
        self._people_html = self._situations_html = self._people_key = None
        self.render()
        if self.tab == "people":
            self.load_people()
        elif self.tab == "situations":
            self.load_situations()

    def merge_person(self, person_id):
        """Two cards that are one person: pick the other one, everything moves here."""
        people = call("/api/people").get("people", [])
        person = next((p for p in people if p["id"] == person_id), None)
        others = [p for p in people if p["id"] not in ("you", person_id)]
        if not person or not others:
            return
        names = [f"{p['name']}  ({p.get('about', '')[:40]})" for p in others]
        choice, ok = QInputDialog.getItem(
            self, "Same person", f"Which card is also {person['name']}?\nEverything from it "
            f"moves to {person['name']}, and its name is kept as another name.", names, 0, False)
        if ok:
            other = others[names.index(choice)]
            self.control({"action": "merge_people", "keep": person_id, "other": other["id"]})

    def edit_person(self, person_id):
        people = call("/api/people").get("people", [])
        person = next((p for p in people if p["id"] == person_id), None)
        if not person:
            return
        name, ok = QInputDialog.getText(self, "Edit person", "Name:", text=person["name"])
        if not ok:
            return
        about, ok = QInputDialog.getText(self, "Edit person", "Who they are:",
                                         text=person.get("about", ""))
        if not ok:
            return
        labels = [label for label, _ in ROLE_STYLE.values()]
        current = ROLE_STYLE.get(person.get("role", "other"), ROLE_STYLE["other"])[0]
        role, ok = QInputDialog.getItem(self, "Edit person", f"{name} is your…", labels,
                                        labels.index(current), False)
        if ok:
            self.control({"action": "edit_person", "id": person_id, "name": name,
                          "about": about,
                          "role": next(k for k, (l, _) in ROLE_STYLE.items() if l == role)})

    def open_recording(self, class_id):
        if not any(c["id"] == class_id for c in self.state.get("classes", [])):
            QMessageBox.information(self, "Not found", "That recording was deleted.")
            return
        self.selected = class_id
        self.show_tab("summary")
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == class_id:
                self.list.setCurrentItem(item)

    def jump_to(self, stamp):
        """Open the full text at a [minutes:seconds] moment (the nearest line before)."""
        self.show_tab("transcript")
        import re
        text = self.reader.toPlainText()
        want = int(stamp.split(":")[0]) * 60 + int(stamp.split(":")[1])
        best = None
        for match in re.finditer(r"\[(\d{1,3}):(\d\d)\]", text):
            at = int(match.group(1)) * 60 + int(match.group(2))
            if at <= want:
                best = match
            else:
                break
        if best:
            from PyQt6.QtGui import QTextCursor
            cursor = self.reader.textCursor()
            cursor.setPosition(best.start())
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                                QTextCursor.MoveMode.KeepAnchor)
            self.reader.setTextCursor(cursor)
            self.reader.ensureCursorVisible()

    note_text, note_until = "", 0.0

    def flash_hint(self, text, seconds=8):
        """A message that stays for a few seconds (render() would clear it in one)."""
        import time
        self.note_text, self.note_until = text, time.monotonic() + seconds
        self.hint.setText(text)

    def hearing(self):
        proc = getattr(self, "hear_proc", None)
        return bool(proc) and proc.state() != proc.ProcessState.NotRunning

    def stop_hearing(self):
        proc = getattr(self, "hear_proc", None)
        if proc and self.hearing():
            proc.kill()
        self.hear_button.setText("  Play")

    def stamp_at_cursor(self):
        """Seconds of the [mm:ss] line the cursor is on (else the next one below, else 0)."""
        block = self.reader.textCursor().block()
        scan = block
        while scan.isValid():                      # this line, then the ones above
            found = re.search(r"\[(\d{1,3}):(\d\d)\]", scan.text())
            if found:
                return int(found.group(1)) * 60 + int(found.group(2))
            scan = scan.previous()
        scan = block.next()
        while scan.isValid():                      # the cursor is above the first stamp
            found = re.search(r"\[(\d{1,3}):(\d\d)\]", scan.text())
            if found:
                return int(found.group(1)) * 60 + int(found.group(2))
            scan = scan.next()
        return 0

    def hear_here(self):
        """Play the recording from the line the cursor is on, so a doubtful word can be
        checked by ear. Press again to stop."""
        if self.hearing():
            return self.stop_hearing()
        if not self.selected:
            return
        if self.state.get("recording"):
            return self.flash_hint("A class is being recorded — play the audio after you stop.")
        import os
        import shutil
        from PyQt6.QtCore import QProcess
        folder = Path(__file__).resolve().parent / "classes" / self.selected
        audio = next((p for p in (folder / "audio.wav", folder / "audio.ogg") if p.exists()), None)
        if not audio:
            self.flash_hint("The audio of this recording is gone, so there is nothing to play.")
            return
        if not shutil.which("ffplay"):
            self.flash_hint("Playing sound needs ffplay (it comes with ffmpeg).")
            return
        start = max(0, self.stamp_at_cursor() - 1)   # a second early, so no word is cut
        args = ["-nodisp", "-autoexit", "-loglevel", "quiet", "-ss", str(start), str(audio)]
        self.hear_for = self.selected
        if os.environ.get("CLASSNOTE_VOICE_MUTE") == "1":   # tests: no sound out
            return
        self.hear_proc = QProcess(self)
        self.hear_proc.finished.connect(lambda *_: self.hear_button.setText("  Play"))
        self.hear_proc.start("ffplay", args)
        self.hear_button.setText("  Stop")

    def forget_recording(self):
        info = next((c for c in self.state["classes"] if c["id"] == self.selected), None)
        if not info:
            return
        if QMessageBox.question(
                self, "Delete this recording?",
                f"{info.get('title') or info['subject']} ({info['date']} {info['time']})\n\n"
                "The audio, text and summary are deleted, and so is everything the app "
                "learned from it: notes about people, situations, tasks and learned words. "
                "This can't be undone.") != QMessageBox.StandardButton.Yes:
            return
        self.control({"action": "forget_recording", "class_id": self.selected})
        self.selected = None
        self.load_reader(force=True)

    def back_up(self):
        try:
            self.state = call("/api/backup", {})
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Backup", str(exc))
            return
        self.hint.setText("Backing up…")
        QTimer.singleShot(8000, self.backup_report)

    def backup_report(self):
        info = self.state.get("backup", {})
        if info.get("running"):
            QTimer.singleShot(4000, self.backup_report)
            return
        results = info.get("last", {}).get("results", [])
        self.hint.setText("")
        QMessageBox.information(self, "Backup", "\n".join(results) or "Done.")

    def backup_target(self):
        current = self.state.get("backup", {}).get("to", "")
        text, ok = QInputDialog.getText(
            self, "Back up to my PC",
            "Your recordings and notes are copied to another computer once a day, over SSH.\n"
            "Type its login and address, e.g.  you@192.168.1.20  (leave empty to turn off).\n"
            "The PC needs SSH set up with this laptop's key first.", text=current)
        if ok:
            self.set_switch("backup_to", text.strip())

    def run_setup(self):
        if getattr(self, "shot", False):
            return
        dialog = SetupDialog(self, self.state)
        if dialog.exec() and getattr(dialog, "result_state", None):
            self.state = dialog.result_state
            self._chat_html = None
            self.render()
            self.load_chat()

    def pick_assistant(self, key, title, label):
        """Language and level of the assistant, so any student can use it."""
        mine = self.state.get("assistant", {})
        choices = mine.get(key + "s") or []
        if not choices:
            return
        current = mine.get(key)
        value, ok = QInputDialog.getItem(self, title, label, choices,
                                         choices.index(current) if current in choices else 0,
                                         False)
        if ok:
            self.set_switch(key, value)

    def pick_vocab_language(self):
        """The language of the extra column in vocabulary tables (new summaries and packs)."""
        mine = self.state.get("assistant", {})
        choices = ["No translation"] + list(mine.get("vocab_languages") or [])
        if len(choices) < 2:
            return
        current = mine.get("vocab_language") or "No translation"
        value, ok = QInputDialog.getItem(
            self, "Vocabulary translation",
            "Add a translation column to new vocabulary tables, in:", choices,
            choices.index(current) if current in choices else 0, False)
        if ok:
            self.set_switch("vocab_language", "" if value == "No translation" else value)

    def apply_simple(self):
        """Show or hide everything that is not recording, notes, Study or Cards."""
        simple = simple_mode()
        self.simple = simple
        for key in SIMPLE_HIDDEN_TABS:
            self.nav_buttons[key].setVisible(not simple)
        self.nav_buttons["ask"].setText("  Home" if simple else "  Chat")
        for widget in (self.ask_box, self.ask_button, self.talk_button, self.attach_button):
            widget.setVisible(not simple)
        import osdeps
        if not osdeps.IS_LINUX:   # voice chat records with pw-record: Linux only for now
            self.talk_button.setVisible(False)
        for action in self.full_only_actions:
            action.setVisible(not simple)
        self.guide_action.setVisible(simple)
        # Home in the Simple app: the big button + the guide replace the composer; the red
        # recording bar moves up under the button so the timer sits next to Stop.
        self.home_top.setVisible(simple)
        self.composer.setVisible(not simple)
        self.ask_layout.removeWidget(self.rec_bar)
        self.ask_layout.insertWidget(1 if simple else self.ask_layout.indexOf(self.chat_stack) + 1,
                                     self.rec_bar)
        if simple and getattr(self, "tab", "ask") in SIMPLE_HIDDEN_TABS:
            self.show_tab("ask")
        elif hasattr(self, "tab"):
            self.show_tab(self.tab)

    def set_simple(self, on):
        save_simple_mode(on)
        self.apply_simple()

    def set_switch(self, key, on):
        try:
            self.state = call("/api/settings", {key: on})
        except Exception:  # noqa: BLE001
            pass

    # ---- learning from mistakes ----
    def something_wrong(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "What did it get wrong?",
            "Say it plainly — the app redoes this summary and remembers it for the next ones.\n"
            "e.g. \"Mr. Okafor teaches business, not history\", \"the homework is due "
            "Thursday\", \"don't count the break as a class\"")
        if ok and text.strip():
            try:
                self.state = call("/api/lesson", {"class_id": self.selected, "text": text})
            except Exception:  # noqa: BLE001
                return
            self.render()

    def fix_word(self):
        heard, ok = QInputDialog.getText(self, "Fix a word",
                                         "What does the text say? (the wrong word or words)")
        if not ok or not heard.strip():
            return
        meant, ok = QInputDialog.getText(self, "Fix a word",
                                         f"What should \"{heard.strip()}\" be?")
        if not ok or not meant.strip():
            return
        try:
            result = call("/api/fixword", {"class_id": self.selected, "heard": heard,
                                           "meant": meant})
        except Exception:  # noqa: BLE001
            return
        self.state = result
        self.load_reader(force=True)
        QMessageBox.information(
            self, "Learned", f"Fixed {result.get('fixed', 0)} place(s). From now on the app "
            f"listens for \"{meant.strip()}\" and knows it was misheard as "
            f"\"{heard.strip()}\".")

    def explain(self, url):
        """'Explain' link on a situation: ask the AI to tell the whole story."""
        if url.scheme() != "explain":
            return
        title = urllib.parse.unquote(url.path())
        self.show_tab("ask")
        self.ask(f"What exactly happened with \"{title}\"? Tell the whole story in order.")

    def fill_quiz_menu(self):
        self.quiz_menu.clear()
        subjects = []
        for info in self.state.get("classes", []):   # newest first
            group = info.get("group")
            if info.get("summary") and group not in NOT_PLACES and group not in subjects:
                subjects.append(group)
        latest = next((c for c in self.state.get("classes", []) if c.get("summary")
                       and c.get("group") not in NOT_PLACES), None)
        if latest:
            name = latest.get("title") or latest["group"]
            short = name if len(name) <= 40 else name[:39].rsplit(" ", 1)[0] + "…"
            self.quiz_menu.addAction(f"My last class — {short}").triggered.connect(
                lambda: self.start_quiz(f"Quiz me on my last class ({latest['group']}, "
                                        f"{latest['date']}: {name})."))
            self.quiz_menu.addSeparator()
        for subject in subjects:
            self.quiz_menu.addAction(f"All my {subject} classes").triggered.connect(
                lambda _=False, sub=subject: self.start_quiz(f"Quiz me on my {sub} classes."))
        if not subjects:
            self.quiz_menu.addAction("No summarized classes yet").setEnabled(False)

    def start_quiz(self, question):
        self.show_tab("ask")
        self.ask(question)

    def clear_chat(self):
        self.queued = None              # a waiting question belongs to the old chat
        try:
            result = call("/api/asks/clear", {})
        except Exception:  # noqa: BLE001
            return
        if refused(result):             # an answer is still being written
            add_event(f"⏳ {result['error']}")
            self.load_chat()
            return
        save_events([])
        self._chat_html = None
        self.load_chat()

    def rebuild(self):
        try:
            result = call("/api/rebuild", {})
            if not refused(result):
                self.state = result
        except Exception as exc:  # noqa: BLE001
            self.hint.setText(f"Could not start: {exc}")
        self.render()

    def pick(self, item, _previous=None):
        if item is None or not item.data(Qt.ItemDataRole.UserRole):
            return
        self.selected = item.data(Qt.ItemDataRole.UserRole)
        if self.tab == "people":
            self.show_tab("summary")
        else:
            self.load_reader(force=True)

    def show_tab(self, key):
        self.tab = key
        if key == "ask" and self.state.get("ai") == "local":
            try:   # load the free model now, so the first answer comes faster
                call("/api/warm", {})
            except Exception:  # noqa: BLE001
                pass
        for name, button in self.tab_buttons.items():
            button.setChecked(name == key)
        self.tools.setVisible(key in ("summary", "transcript", "pack"))
        for name, button in self.nav_buttons.items():
            button.setChecked(name == key or (name == "summary" and key in ("transcript", "pack")))
        self.render_buttons()
        self.subheading.setText({
            "ask": ("Press Start recording when a class starts. Your notes appear in Classes."
                    if getattr(self, "simple", False) else
                    "Record a class, or ask about your classes — or anything else."),
            "summary": "Your recordings, with notes and the full text.",
            "transcript": "Your recordings, with notes and the full text.",
            "pack": "A class turned into a mini-lesson, key terms and practice questions.",
            "subjects": "Each subject on one page: teacher, classmates, classes, homework, hints.",
            "people": "Who was mentioned in your classes, and how they connect.",
            "situations": "Homework, projects and tests that run across classes.",
            "study": "Study guides and flashcards from everything you recorded.",
            "cards": "Your flashcards: make your own, let the AI write them, practise with games.",
        }.get(key, ""))
        if key == "people":
            self.stack.setCurrentIndex(1)
            self.heading.setText("People")
            self.people_search.clear()
            self.load_people()
        elif key == "situations":
            self.stack.setCurrentIndex(2)
            self.heading.setText("Situations")
            self.load_situations()
        elif key == "subjects":
            self.stack.setCurrentIndex(5)
            self.heading.setText("Subjects")
            self.load_subjects()
        elif key == "cards":
            self.stack.setCurrentIndex(6)
            self.heading.setText("Cards")
            self.cards_page.refresh()
        elif key == "study":
            self.stack.setCurrentIndex(4)
            self.heading.setText("Study")
            self.load_study(full=True)
        elif key == "ask":
            self.stack.setCurrentIndex(3)
            self.heading.setText("Home" if getattr(self, "simple", False) else "Chat")
            self.load_chat()
            if not getattr(self, "simple", False):
                self.ask_box.setFocus()
        else:
            self.stack.setCurrentIndex(0)
            self.load_reader(force=True)

    def load_reader(self, force=False):
        if self.tab not in ("summary", "transcript", "pack"):
            return
        info = next((c for c in self.state["classes"] if c["id"] == self.selected), None)
        if not info:
            self.heading.setText("")
            self.reader.setHtml(
                "<p style='color:gray'>No recordings yet. Go to <b>Home</b> and press "
                "<b>Start recording</b> when your class starts.</p>" if simple_mode() else
                "<p style='color:gray'>No recordings yet. Go to <b>Chat</b> "
                "and press <b>🎙 Record</b> when your class starts.</p>")
            self.shown = None
            return
        try:
            data = call("/api/class/" + urllib.parse.quote(self.selected))
        except Exception:  # noqa: BLE001
            return
        if self.tab == "pack":
            try:
                data = call("/api/study/pack?class_id=" + urllib.parse.quote(self.selected))
            except Exception:  # noqa: BLE001
                return
            self._pack = data
        key = (self.selected, self.tab, json.dumps(data, sort_keys=True)[:200000])
        if key == self.shown and not force:
            return
        self.shown = key
        self.heading.setText(f"{info.get('group') or info['subject'].capitalize()}  ·  "
                             f"{info['date']}  {info['time']}")
        scroll = self.reader.verticalScrollBar().value() if not force else 0
        if self.tab == "pack":
            working = (data.get("work") or {})
            if data.get("markdown"):
                self.reader.setMarkdown(calm_title(data["markdown"]))
            elif working.get("busy") and working.get("class_id") == self.selected:
                self.reader.setHtml("<p style='color:gray'>Making the study pack… (about a "
                                    "minute)</p>")
            else:
                note = esc(working.get("error") or "") if working.get("class_id") == \
                    self.selected else ""
                self.reader.setHtml(
                    (f"<p style='color:#e5534b'>{note}</p>" if note else "") +
                    "<h3>Turn this class into a study pack</h3><p style='color:gray'>A "
                    "mini-lesson in simple words, the key terms, a worked example and "
                    "practice questions with answers — to learn from, to listen to, or to "
                    "share with a classmate who missed it.</p><p>Press <b>Make study pack</b> "
                    "at the top.</p>")
        elif self.tab == "summary":
            if data.get("summary"):
                self.reader.setMarkdown(linked_times(calm_title(data["summary"])))
            elif (self.state.get("notes") or {}).get(self.selected, {}).get("notes") == "no-speech":
                self.reader.setHtml("<p style='color:gray'>No speech was heard in this "
                                    "recording, so there are no notes.<br><br>Open <b>Full "
                                    "text</b> to check, or delete it.</p>")
            elif (self.state.get("notes") or {}).get(self.selected, {}).get("notes") == "failed":
                why = (self.state.get("notes") or {})[self.selected].get("notes_error") or ""
                self.reader.setHtml(
                    "<p style='color:#e5534b'>The notes could not be made.</p>"
                    f"<p style='color:gray'>{esc(why)}</p><p>Press <b>Summarize</b> at the top "
                    "right to try again.</p>")
            else:
                self.reader.setHtml(
                    "<p style='color:gray'>No summary yet.<br><br>" +
                    ("AI is off, so there are no summaries. Open <b>Full text</b>, or "
                     "turn AI on at the bottom left.</p>" if self.state.get("ai") == "off"
                     else "Press <b>Summarize</b> at the top right.</p>" if data.get("transcript")
                     else "The text is not ready yet. It appears after you press Stop.</p>"))
        else:
            if data.get("transcript"):
                self.reader.setPlainText(data["transcript"])
            else:
                self.reader.setHtml("<p style='color:gray'>The text is not ready yet.</p>")
        self.reader.verticalScrollBar().setValue(scroll)

    def load_people(self):
        try:
            db = call("/api/people")
        except Exception:  # noqa: BLE001
            return
        key = json.dumps(db, sort_keys=True) + str(len(self.state.get("classes", [])))
        if key != getattr(self, "_people_key", None):
            self._people_key = key
            self._people_db = db
            self.map.set_data(db, self.state.get("classes", []))
        self.show_person(self.map.selected)

    def filter_people(self, text):
        self.map.filter = text.strip()
        self.map.update()
        found = [p for p in self.map.people if self.map.matches(p)]
        if text.strip() and len(found) == 1:
            self.pick_person(found[0]["id"])
            self.map.selected = found[0]["id"]

    def pick_person(self, person_id):
        self.show_person(person_id)

    def show_person(self, person_id):
        db = getattr(self, "_people_db", {"people": [], "links": []})
        people, links = db.get("people", []), db.get("links", [])
        names = {p["id"]: p["name"] for p in people}
        person = next((p for p in people if p["id"] == person_id), None)
        if person is None:
            counts = {}
            for p in people:
                if p["id"] != "you":
                    counts[p.get("role", "other")] = counts.get(p.get("role", "other"), 0) + 1
            rows = "".join(
                f"<p><span style='color:{ROLE_STYLE[r][1]}'>●</span> {ROLE_STYLE[r][0]}: "
                f"<b>{counts[r]}</b></p>" for r in ROLE_STYLE if counts.get(r))
            html = (f"<h3>{sum(counts.values())} people remembered</h3>{rows}"
                    "<p style='color:gray'>Click someone in the tree to see everything the app "
                    "remembers about them, fix their name or role, or delete them.</p>"
                    if counts else
                    "<p style='color:gray'>No people yet. Names said in your recordings show "
                    "up here after the notes are written.</p>")
        else:
            pid = urllib.parse.quote(person["id"])
            label, colour = ROLE_STYLE.get(person.get("role", "other"), ROLE_STYLE["other"])
            parts = [f"<h2>{esc(person['name'])}</h2>"
                     f"<p><span style='color:{colour}; font-weight:700'>● {label}</span>"
                     + (" &nbsp;<span style='color:gray'>· name may be misheard (?)</span>"
                        if unsure(person) else "") + "</p>"
                     f"<p style='color:gray'>{esc(person.get('about', ''))}</p>"
                     + (f"<p><b>Also called:</b> {esc(', '.join(person['aliases']))}</p>"
                        if person.get("aliases") else "")
                     + person_when(person)
                     + f"<p><a href='cn://person-edit/{pid}'>Edit name or role</a> · "
                     f"<a href='cn://person-merge/{pid}'>Same person as…</a> · "
                     f"<a href='cn://person-delete/{pid}'>Delete</a></p>"]
            try:
                theirs = [p for p in call("/api/promises")["promises"]
                          if p.get("person") == person["id"]]
            except Exception:  # noqa: BLE001
                theirs = []
            for direction, title in (("you_promised", "You promised them"),
                                     ("promised_to_you", "They promised you")):
                group = [p for p in theirs if p["direction"] == direction]
                if group:
                    parts.append(f"<b>{title}</b>{promise_html(group, show_who=False)}")
            seen_in = [self.map.labels.get(k, k) for k in self.map.homes.get(person["id"], [])]
            if seen_in:
                parts.append("<b>Seen in</b><ul>" + "".join(f"<li>{esc(label)}</li>"
                                                           for label in seen_in) + "</ul>")
            mine = [l for l in links if person["id"] in (l["a"], l["b"])]
            if mine:
                parts.append("<b>Connections</b><ul>" + "".join(
                    f"<li>{esc(names.get(l['a'], l['a']))} → {esc(names.get(l['b'], l['b']))}: "
                    f"{esc(l['how'])}</li>" for l in mine) + "</ul>")
            for kind, title in (("interest", "What they're into"),
                                ("plan", "What they're working on"),
                                ("action", "What they did"), ("tone", "How they sounded"),
                                ("fact", "Facts")):
                notes = [(i, f) for i, f in enumerate(person.get("facts", []))
                         if f.get("kind", "fact") == kind]
                if notes:
                    parts.append(f"<b>{title}</b><ul>" + "".join(
                        f"<li>{esc(f['text'])} <span style='color:gray'>"
                        f"(<a href='cn://open/{urllib.parse.quote(f.get('source', ''))}'>"
                        f"{esc(f.get('source', '')[:10])}</a> · "
                        f"<a href='cn://fact-delete/{pid}/{i}'>✕</a>)</span></li>"
                        for i, f in notes) + "</ul>")
            html = "".join(parts)
        if html != getattr(self, "_people_html", None):
            self._people_html = html
            self.people_text.setHtml(html)

    def load_situations(self):
        try:
            threads = call("/api/threads")["threads"]
            names = {p["id"]: p["name"] for p in call("/api/people")["people"]}
        except Exception:  # noqa: BLE001
            return
        names["you"] = "you"
        kinds = {"project": "Project", "homework": "Homework", "test": "Test",
                 "event": "Event", "story": "Story", "problem": "Problem", "plan": "Plan"}
        parts = []
        try:
            promises = call("/api/promises")["promises"]
        except Exception:  # noqa: BLE001
            promises = []
        recent = [p for p in promises if not p.get("done")] + \
            [p for p in promises if p.get("done")][:5]       # a few ticked ones stay visible
        for direction, title in (("you_promised", "YOU PROMISED"),
                                 ("promised_to_you", "PROMISED TO YOU")):
            group = [p for p in recent if p["direction"] == direction]
            if group:
                parts.append(f"<p style='color:gray; font-size:12px; font-weight:700'>{title}"
                             f"</p>{promise_html(group)}")
        try:
            todo = call("/api/tasks")["tasks"]
        except Exception:  # noqa: BLE001
            todo = []
        if todo:
            parts.append("<p style='color:gray; font-size:12px; font-weight:700'>TO DO</p><ul>")
            for task in todo:
                due = f" — due {esc(task['due'])}" if task.get("due") else ""
                parts.append(
                    f"<li><b>{esc(task['title'])}</b>{due} <span style='color:gray'>"
                    f"({esc(task.get('subject', ''))} · "
                    + f"<a href='cn://open/{urllib.parse.quote(task['source'])}'>source</a> · "
                    + (f"<a href='cn://study/{urllib.parse.quote(task.get('subject') or '', safe='')}/"
                       f"{task.get('due') or ''}'>prepare →</a> · "
                       if task.get("kind") == "exam" else "")
                    + f"<a href='cn://task-delete/{urllib.parse.quote(task['key'])}'>✕</a>)"
                    f"</span></li>")
            parts.append("</ul>")
        for status, title in (("open", "STILL GOING ON"), ("done", "FINISHED")):
            group = [t for t in threads if t.get("status") == status]
            if not group:
                continue
            parts.append(f"<p style='color:gray; font-size:12px; font-weight:700'>{title}</p>")
            for thread in group:
                who = ", ".join(esc(names.get(p, p)) for p in thread.get("people", []))
                link = "explain:" + urllib.parse.quote(thread["title"])
                parts.append(
                    f"<h3>{esc(thread['title'])} <span style='color:{GREEN}; font-size:13px'>"
                    f"· {kinds.get(thread.get('kind'), '')}</span></h3>"
                    + (f"<p style='color:gray'>{who}</p>" if who else "")
                    + "<ul>" + "".join(
                        f"<li><b><a href='cn://open/{urllib.parse.quote(e['source'])}'>"
                        f"{esc(e['source'][:10])}</a></b> — {esc(e['text'])}</li>"
                        for e in thread.get("events", [])) + "</ul>"
                    f"<p><a href='{link}'>Explain what happened →</a> · "
                    f"<a href='cn://thread-status/{urllib.parse.quote(thread['id'])}/"
                    f"{'done' if status == 'open' else 'open'}'>"
                    f"{'mark finished' if status == 'open' else 'reopen'}</a> · "
                    f"<a href='cn://thread-delete/{urllib.parse.quote(thread['id'])}'>delete</a>"
                    f"</p>")
        html = "".join(parts) or (
            "<p style='color:gray'>No situations yet.<br><br>Projects, homework, tests, events "
            "and stories that run across your classes show up here after a summary.<br>"
            "To fill this from the recordings you already have, press "
            "<b>Re-read all recordings</b> at the top right.</p>")
        if html != getattr(self, "_situations_html", None):
            self._situations_html = html
            self.situations.setHtml(html)

    def load_chat(self):
        if getattr(self, "simple", False):   # Home of the Simple app: the guide + recording news
            news = [(event["at"], "news", event) for event in load_events()]
            if self.state.get("ai") == "off":
                news.append((float("inf"), "news", {
                    "text": "AI is turned off, so no notes are written. Pick **Claude** or "
                            "**Free** in the AI menu at the bottom left."}))
            return self.show_home(sorted(news, key=lambda row: row[0]))
        try:
            asks = call("/api/asks")["asks"]
        except Exception:  # noqa: BLE001
            return
        live = self.state.get("ask") or {}
        self._asks = asks
        timeline = [(item.get("at", 0), "qa", {**item, "index": i}) for i, item in enumerate(asks)]
        timeline += [(event["at"], "news", event) for event in load_events()]
        timeline.sort(key=lambda row: row[0])
        if live.get("busy") or live.get("answer", "").startswith("Could not answer"):
            note = (f"{live['answer']}\n\n*writing…*" if live.get("busy") and live.get("answer")
                    else f"*{live.get('step') or 'Thinking…'}*" if live.get("busy")
                    else live["answer"])
            timeline.append((float("inf"), "qa", {"question": live["question"], "answer": note,
                                                  "files": live.get("files", [])}))
        if self.queued:
            timeline.append((float("inf"), "qa", {
                "question": self.queued[0], "files": self.queued[1],
                "answer": "*Waiting — I'll answer this right after the last question.*"}))
        if self.state.get("ai") == "off":
            timeline.append((float("inf"), "news", {
                "text": "AI is turned off, so questions can't be answered. Pick **Claude** "
                        "or **Free** in the AI menu at the bottom left."}))
        quizzing = bool(asks) and asks[-1].get("quiz") and "🏁" not in asks[-1]["answer"]
        checking = (self.state.get("check") or {}).get("active")
        self.ask_box.setPlaceholderText(
            "Type your answer — or \"stop\" to end the quiz" if quizzing
            else "Your answer, in your own words — or \"skip\" / \"stop\"" if checking
            else "Ask anything, or add a photo of your homework 📎")
        if not timeline:
            timeline = [(0, "hello", {})]
        key = repr(timeline)
        if key == getattr(self, "_chat_html", None):
            return
        self._chat_html = key
        self.chat.clear()
        cursor = self.chat.textCursor()
        for _, kind, item in timeline:
            if kind == "hello":
                cursor.insertMarkdown(
                    "### Hi! I'm your school assistant.\n\n"
                    "Press **Talk** to speak with me out loud — I answer with a voice.\n\n"
                    "Press **Record class** when a class starts — after you stop, I write the "
                    "text and the notes and tell you here when they're ready.\n\n"
                    "Ask me anything about your recorded classes, or any homework question. "
                    "For example:\n\n"
                    "- What homework is due this week?\n"
                    "- What did the teacher say about the startup budget?\n"
                    "- Who is the business teacher?\n"
                    "- Explain photosynthesis simply.\n\n"
                    "Before a test, press **🎯 Quiz me** — I ask you 5 questions from your "
                    "own classes and give you a score.\n\n"
                    "Stuck on homework? Press **📎**, paste a screenshot (Ctrl+V) or drop a "
                    "photo or PDF here, and I'll explain it step by step.\n\n"
                    "After I explain something, I ask 1–3 quick questions to make sure **you** "
                    "understood it — not just me. What you miss becomes flashcards, and I "
                    "explain it better next time. Press **🧠 Check my understanding** under "
                    "any answer to do it on demand.\n")
            elif kind == "news":
                self.chat_line(cursor, item["text"])
            else:
                self.chat_bubble(cursor, item["question"], item.get("files", []))
                cursor.insertHtml(f"<p style='color:{MUTED}; font-size:12px; font-weight:600'>"
                                  f"<span style='color:{LINK}'>✦</span>&nbsp; Assistant</p>")
                cursor.insertBlock()
                cursor.insertMarkdown(calm_headings(item["answer"]) + "\n")
                if "index" in item:
                    cursor.insertBlock()
                    cursor.insertHtml(f"<a href='cn://say/{item['index']}' style='font-size:12px'>"
                                      "🔊 Listen</a>")
                    if not (item.get("check") or item.get("quiz") or item.get("has_check")
                            or item.get("voice")):
                        cursor.insertHtml(
                            f"&nbsp;&nbsp;<a href='cn://check/{item['index']}' "
                            "style='font-size:12px'>🧠 Check my understanding</a>")
            cursor.insertBlock()
        calm_tables(self.chat.document())
        self.chat.setTextCursor(cursor)
        bar = self.chat.verticalScrollBar()
        bar.setValue(bar.maximum())

    def chat_bubble(self, cursor, text, files=()):
        """Your question: a rounded-looking green bubble on the right, like a chat app."""
        from PyQt6.QtGui import QTextFrameFormat, QTextLength, QTextTableFormat
        fmt = QTextTableFormat()
        fmt.setAlignment(Qt.AlignmentFlag.AlignRight)
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_None)
        fmt.setCellPadding(14)
        fmt.setTopMargin(20)
        fmt.setBottomMargin(8)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 70))
        table = cursor.insertTable(1, 1, fmt)
        cell = table.cellAt(0, 0)
        cell_format = cell.format()
        cell_format.setBackground(QColor(BUBBLE))
        cell.setFormat(cell_format)
        from PyQt6.QtGui import QImageReader
        pictures = []
        for name in files:
            path = self.ATTACH / name
            if path.suffix.lower() == ".jpg" and path.exists():
                size = QImageReader(str(path)).size()
                height = int(150 * size.height() / max(size.width(), 1))
                pictures.append(f"<img src='{path.as_uri()}' width='150' height='{height}'> ")
            else:
                pictures.append(f"<span style='color:{T['bubble_text']}'>📄 "
                                f"{esc(name.split('_', 1)[-1])}</span><br>")
        if pictures:
            cursor.insertHtml("".join(pictures) + "<br>")
        cursor.insertHtml(f"<span style='color:{T['bubble_text']}'>{esc(text)}</span>")
        cursor.movePosition(cursor.MoveOperation.End)

    def news_html(self, text):
        """News about a recording as one small grey line (html)."""
        import re
        html = esc(text)
        html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html)
        html = re.sub(r"\[(.+?)\]\((cn://[^)]+)\)", r"<a href='\2'>\1</a>", html)
        return f"<p style='color:{MUTED}; font-size:13px'>{html}</p>"

    def chat_line(self, cursor, text):
        """News about a recording: one small grey line."""
        cursor.insertHtml(self.news_html(text))

    HOME_NEWS = 5   # how many recording news lines Home keeps under the guide

    def show_home(self, news):
        """Home of the Simple app: the guide first, then what happened to your recordings
        (newest first). `news` = timeline rows (at, "news", {"text": ...}), oldest first."""
        from home_guide import guide_html
        key = repr(("home", news))
        before = getattr(self, "_chat_html", None)
        if key == before:
            return
        self._chat_html = key
        latest = [item["text"] for _, _, item in reversed(news)][:self.HOME_NEWS]
        html = guide_html(T)
        if latest:
            html += ("<a name='latest'></a><h3>Latest</h3>"
                     + "".join(self.news_html(text) for text in latest))
        bar = self.chat.verticalScrollBar()
        keep = bar.value()
        self.chat.setHtml(html)
        # keep the place the student scrolled to; news that arrives later and is a result (notes
        # ready, no speech, a failure) brings the news into view, "started"/"saved" lines do not
        if before and latest and not latest[0].startswith(("🔴", "⏹")):
            self.chat.scrollToAnchor("latest")
        else:
            bar.setValue(keep)

    def show_guide(self):
        """Options -> "How to use this app": Home, from the top."""
        self.show_tab("ask")
        self.chat.verticalScrollBar().setValue(0)

    def render_buttons(self):
        state = self.state
        info = next((c for c in state["classes"] if c["id"] == self.selected), None)
        working = state.get("summarizing")
        ai_on = state.get("ai") != "off"
        self.sum_button.setVisible(self.tab in ("summary", "transcript") and ai_on
                                   and bool(info and info["transcript"]))
        self.sum_button.setEnabled(not working)
        self.sum_button.setText("Summarizing…" if working == self.selected and working
                                else "Summarize again" if info and info["summary"] else "Summarize")
        self.rebuild_button.setVisible(self.tab == "situations" and ai_on)
        self.folder_button.setVisible(self.tab == "subjects")
        self.rebuild_button.setEnabled(not working and not state.get("rebuilding"))
        self.rebuild_button.setText(f"Re-reading {state['rebuilding'].split(' ')[0]}…"
                                    if state.get("rebuilding") else "Re-read all recordings")
        full = not getattr(self, "simple", False)
        self.clear_button.setVisible(self.tab == "ask" and full)
        self.quiz_button.setVisible(self.tab == "ask" and state.get("ai") != "off" and full)
        self.wrong_button.setVisible(self.tab == "summary" and bool(info and info["summary"])
                                     and ai_on)
        self.wrong_button.setEnabled(not working)
        self.fixword_button.setVisible(self.tab == "transcript" and bool(info and info["transcript"]))
        hearing = self.hearing()
        if hearing and (self.tab != "transcript" or self.hear_for != self.selected
                        or state.get("recording")):
            self.stop_hearing()   # another recording or tab: the sound must not go on
            hearing = False
        self.hear_button.setVisible(self.tab == "transcript" and bool(info and info["transcript"]))
        self.hear_button.setText("  Stop" if hearing else "  Play")
        self.delete_button.setVisible(self.tab in ("summary", "transcript") and bool(info))
        self.move_button.setVisible(self.tab == "summary" and bool(info))
        pack_work = state.get("pack") or {}
        has_pack = bool((getattr(self, "_pack", None) or {}).get("markdown")) and \
            (getattr(self, "_pack", None) or {}).get("pack", {}).get("source") == self.selected
        making = pack_work.get("busy") and pack_work.get("class_id") == self.selected
        self.pack_button.setVisible(self.tab == "pack" and ai_on and bool(info and info["summary"]))
        self.pack_button.setEnabled(not pack_work.get("busy"))
        self.pack_button.setText("Making…" if making else "Redo" if has_pack
                                 else "Make study pack")
        self.listen_button.setVisible(self.tab == "pack" and has_pack)
        self.share_button.setVisible(self.tab == "pack" and has_pack)
        if getattr(self, "_pack_was_busy", False) and not pack_work.get("busy") \
                and self.tab == "pack":
            QTimer.singleShot(0, lambda: self.load_reader(force=True))   # the pack is ready
        self._pack_was_busy = bool(pack_work.get("busy"))
        last = state.get("backup", {}).get("last", {})
        if last.get("at"):
            import time as _time
            when = _time.strftime("%d %b %H:%M", _time.localtime(last["at"]))
            self.backup_action.setText(f"Back up now   (last: {when})")
        self.speak_action.blockSignals(True)
        self.speak_action.setChecked(bool(state.get("speak_answers")))
        self.speak_action.blockSignals(False)
        for key, action in self.switch_actions.items():
            action.blockSignals(True)
            action.setChecked(state.get("switches", {}).get(key, True))
            action.blockSignals(False)

    def refresh(self):
        try:
            self.state = call("/api/state")
        except Exception:  # noqa: BLE001
            self.hint.setText("Can't reach the Class Notes service.\n" + restart_hint())
            self.button.setEnabled(False)
            self.home_record.setEnabled(False)
            return
        self.render()
        if self.isVisible():
            if self.tab == "people":
                self.load_people()
            elif self.tab == "situations":
                self.load_situations()
            elif self.tab == "ask":
                self.load_chat()
            elif self.tab == "study":
                self.load_study()
            else:
                self.load_reader()

    def render(self):
        state = self.state
        recording, busy = state["recording"], state.get("transcribing")
        self.button.setText("  Stop" if recording else "  Record class")
        self.button.setIcon(icon("stop" if recording else "mic",
                                 "#ffffff" if recording else T["red"]))
        self.button.setProperty("on", recording)
        self.button.style().unpolish(self.button)
        self.button.style().polish(self.button)
        self.button.setEnabled(recording or not busy)
        self.home_record.setText("  Stop recording" if recording else "  Start recording")
        self.home_record.setIcon(icon("stop" if recording else "mic",
                                      "#ffffff" if recording else T["red"]))
        self.home_record.setProperty("on", recording)
        self.home_record.style().unpolish(self.home_record)
        self.home_record.style().polish(self.home_record)
        self.home_record.setEnabled(recording or not busy)
        self.timer_label.setText(clock(state["seconds"]) if recording else "")
        self.timer_label.setVisible(recording)
        if recording != self.meter.isVisible():
            self.meter.setVisible(recording)
            self.meter.clear()
            if recording:
                self.meter_timer.start(110)
            else:
                self.meter_timer.stop()
        self.mark_button.setVisible(recording)
        self.tray_mark.setVisible(recording)
        marks = state.get("marks", 0)
        status = (("🔴 Recording" + (f" · ⭐ {marks} marked" if marks else
                                    " — press ⭐ when the teacher says something important"))
                  if recording
                  else busy_label(busy) if busy
                  else f"Re-reading all recordings ({state['rebuilding'].split(' ')[0]})…"
                  if state.get("rebuilding")
                  else "Writing the notes and sorting them into their class…"
                  if state.get("summarizing") else "")
        self.rec_status.setText(status)
        self.rec_bar.setVisible(bool(status))
        due = state.get("cards_due") or {}
        total = sum(due.values())
        self.due_subject = max(due, key=due.get) if due else ""
        self.due_button.setText(f"📚  {total} flashcard{'s' if total != 1 else ''} to review "
                                f"today — {self.due_subject}{' and more' if len(due) > 1 else ''}"
                                if total else "")
        self.due_button.setVisible(bool(total) and not recording)
        import time
        self.hint.setText(state["error"] if state.get("error") and not recording and not busy
                          else self.note_text if time.monotonic() < self.note_until else "")
        self.render_buttons()
        self.chat_news(state)
        if self.queued and not (state.get("ask") or {}).get("busy"):
            question, files = self.queued
            self.queued = None
            self.attachments = files
            self.ask(question)
        # ask: the chat reloads whenever the live question moves on
        asked = state.get("ask") or {}
        index = self.ai_pick.findData(state.get("ai", "claude"))
        if index >= 0 and index != self.ai_pick.currentIndex():
            self.ai_pick.setCurrentIndex(index)
        if state.get("ai") == "off":
            self.show_ai_check(None)   # nothing to be connected to
        elif state.get("ai_check") and not self.ai_status.text().startswith("Testing"):
            self.show_ai_check(state["ai_check"])
        self.ask_button.setEnabled(state.get("ai") != "off")   # busy: it waits its turn
        self.ask_button.setToolTip("Thinking…" if asked.get("busy") else "Ask (Enter)")
        shown = (asked.get("question"), asked.get("answer"), asked.get("busy"), asked.get("step"),
                 len(load_events()))
        if shown != getattr(self, "_asked", None):
            was = getattr(self, "_asked", None)
            if (was and was[2] and not asked.get("busy") and state.get("speak_answers")
                    and not asked.get("voice") and self.voice_mode == "off"
                    and self.chat_stack.currentIndex() == 0
                    and not str(asked.get("answer", "")).startswith("Could not answer")):
                self.speak(asked.get("answer", ""))   # a typed question just got its answer
            self._asked = shown
            if self.tab == "ask":
                self.load_chat()
        tray_icon = self.rec_icon if recording else self.idle_icon
        self.tray.setIcon(tray_icon)
        self.setWindowIcon(tray_icon)
        self.tray.setToolTip("Class Notes — recording " + clock(state["seconds"])
                             if recording else "Class Notes")
        self.tray_toggle.setText("Stop recording" if recording else "Start recording")

        self.fill_classes(state)

    # --- the Classes list: by day or by subject (grouping and wording: classes_view.py) ---
    def fill_classes(self, state):
        import datetime
        import classes_view as cv
        today = datetime.date.today()
        mode, classes = self.classes_by, state["classes"]
        notes, summarizing = state.get("notes") or {}, state.get("summarizing")
        shown = (classes, summarizing, notes, mode, today)
        if shown == getattr(self, "_listed_key", None):
            return
        was_mode = getattr(self, "_listed_mode", None)
        self._listed_key, self._listed_mode = shown, mode
        scroll = self.list.verticalScrollBar().value()
        self.classes_bar.days = cv.days_with_recordings(classes)
        self.classes_bar.show_mode(mode)
        if mode == "day":
            groups = [(day, cv.day_label(day, today), members)
                      for day, members in cv.group_by_day(classes)]
        else:
            groups = [("", f"{name.upper()}  ·  {len(members)}", members)
                      for name, members in cv.group_by_subject(classes, summarizing)]
        self.list.blockSignals(True)
        self.list.clear()
        for day, heading, members in groups:
            header = QListWidgetItem(heading)
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setData(Qt.ItemDataRole.UserRole + 2, "header")
            header.setData(Qt.ItemDataRole.UserRole + 3, day)   # the date a day header stands for
            self.list.addItem(header)
            for info in members:
                self.add_class_row(info, notes.get(info["id"]), summarizing, today, mode == "subject")
        ids = [c["id"] for c in classes]
        if self.selected not in ids:
            self.selected = ids[0] if ids else None  # newest first
        chosen = None
        for row in range(self.list.count()):
            if self.selected and self.list.item(row).data(Qt.ItemDataRole.UserRole) == self.selected:
                chosen = self.list.item(row)
                self.list.setCurrentRow(row)
        if was_mode == mode:                       # the same list drawn again: stay where you were
            self.list.verticalScrollBar().setValue(scroll)
        elif chosen is not None and was_mode is not None:   # switched view: show the open one
            self.list.scrollToItem(chosen, QListWidget.ScrollHint.PositionAtCenter)
        self.list.blockSignals(False)

    def add_class_row(self, info, outcome, summarizing, today, with_date):
        import classes_view as cv
        row = cv.row_parts(info, outcome, today, summarizing, with_date)
        colour = {"ready": T["ok"], "text": MUTED, "silent": T["amber"], "failed": T["red"],
                  "writing": LINK, "waiting": T["faint"]}[row["status_key"]]
        status = ("✓ " if row["status_key"] == "ready" else "") + row["status"]
        if row["dim"]:    # breaks and conversations: quieter and smaller, still there
            html = (f"<span style='color:{MUTED}; font-size:12px'>{esc(row['title'])}</span><br>"
                    f"<span style='color:{T['faint']}; font-size:11px'>{esc(row['facts'])} · "
                    f"{esc(row['status'])}</span>")
        else:
            html = (f"<b>{esc(row['title'])}</b><br>"
                    f"<span style='color:{MUTED}; font-size:12px'>{esc(row['facts'])}</span><br>"
                    f"<span style='color:{colour}; font-size:12px'>{esc(status)}</span>")
        # a label inside the row: plain multi-line item text gets cut off by Qt
        label = QLabel(html)
        label.setObjectName("rowText")
        label.setWordWrap(True)
        label.setFixedWidth(196)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        item = QListWidgetItem()
        height = max(label.sizeHint().height(), label.heightForWidth(196))
        item.setSizeHint(QSize(0, height + (16 if row["dim"] else 22)))
        item.setData(Qt.ItemDataRole.UserRole, info["id"])
        self.list.addItem(item)
        self.list.setItemWidget(item, label)

    def set_classes_by(self, mode):
        import classes_view as cv
        self.classes_by = mode
        try:
            cv.save_classes_by(mode)
        except OSError:
            pass   # the choice just is not remembered
        self.fill_classes(self.state)

    def go_to_date(self, day):
        """Scroll to a day's first recording and open it (the calendar only offers days that have one)."""
        import classes_view as cv
        wanted = cv.first_of_day(self.state.get("classes", []), day)
        if wanted is None:
            return
        target = header = None
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.data(Qt.ItemDataRole.UserRole + 2) == "header" \
                    and item.data(Qt.ItemDataRole.UserRole + 3) == day.isoformat():
                header = item
            if item.data(Qt.ItemDataRole.UserRole) == wanted:
                target = item
                break
        if target is None:
            return
        self.list.scrollToItem(header or target, QListWidget.ScrollHint.PositionAtTop)
        self.list.setCurrentItem(target)   # opens it exactly like a click (pick)

    def chat_news(self, state):
        """Tell the chat what happened to a recording: started, stopped, notes ready."""
        recording = state["recording"]
        was = getattr(self, "_was_recording", None)
        self._was_recording = recording
        if recording and state.get("folder"):
            self._folder = state["folder"]
        if was is None:          # first look after the app opened: nothing new yet
            return
        if recording and not was:
            add_event("🔴 Recording started.")
        elif was and not recording:
            add_event(f"⏹ Recording saved ({clock(getattr(self, '_last_seconds', 0))}). "
                      "I'm turning it into text and notes — I'll tell you here when they're "
                      "ready.", waiting=getattr(self, "_folder", ""))
        self._last_seconds = state["seconds"] if recording else getattr(self, "_last_seconds", 0)
        events = load_events()
        waiting = [e for e in events if e.get("waiting")]
        # "processing": a split day is still between two of its parts
        if not waiting or state.get("summarizing") or state.get("transcribing") \
                or state.get("processing"):
            return
        classes = {c["id"]: c for c in state["classes"]}
        notes = state.get("notes") or {}   # silence and failures: the notes never come
        for event in waiting:
            folder = event["waiting"]
            info = classes.get(folder)
            outcome = notes.get(folder) or {}
            if info and not info["summary"] and state.get("ai") != "off" \
                    and outcome.get("notes") not in ("no-speech", "failed"):
                continue           # text ready, notes not yet
            event["waiting"] = ""
            if outcome.get("notes") == "no-speech":
                text = "No speech was heard in this recording." + \
                    (f"\n\n{info['health']}" if info and info.get("health") else "")
            elif outcome.get("notes") == "failed":
                text = (f"⚠️ Couldn't write the notes: {outcome.get('notes_error') or 'unknown error'}"
                        " — open it in Classes and press Summarize.")
            elif info and info["summary"]:
                name = info.get("title") or info["subject"].capitalize()
                text = (f"📝 Notes ready: **{name}** ({info.get('group') or ''}) — "
                        f"[open the summary](cn://open/{urllib.parse.quote(folder)})")
            elif info:
                text = (f"📄 The text is ready — [open it](cn://open/"
                        f"{urllib.parse.quote(folder)}). AI is off, so no notes.")
            else:   # a long day is split into its classes
                text = "📝 Notes ready — the long recording was split into its classes. See **Classes**."
            if info and info.get("health") and outcome.get("notes") != "no-speech":
                text += f"\n\n{info['health']}"   # plain facts about the mic, no alarm
            events.append({"at": __import__("time").time(), "text": text})
        save_events(events)

    def closeEvent(self, event):
        # closing the window keeps the app in the tray, so a recording is never lost sight of
        if self.tray.isVisible() and not getattr(self, "shot", False):
            event.ignore()
            self.hide()


def ui_image(name, colour, size=16):
    """A small line icon saved as a file, for the parts of the stylesheet that need an image
    (check box tick, drop-down arrow). Kept in the temp folder, made once per colour."""
    import tempfile
    folder = Path(tempfile.gettempdir()) / "class-notes-ui"
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}-{colour.lstrip('#')}-{size}.png"
    if not path.exists():
        pix = line_icon(name, colour, size)
        pix.setDevicePixelRatio(1)
        pix.save(str(path))
    return path.as_posix()


def style(t):
    """The whole look. Spacing steps 4/8/12/16/24; corners 6 (small), 8 (fields, buttons),
    12 (cards, rows), 16 (panels, composer)."""
    tick = ui_image("check", t["on_accent"], 14)
    arrow = ui_image("chevron", t["muted"], 14)
    head = f"font-family: '{t['head_font']}';" if t["head_font"] else ""
    return f"""
QWidget {{ font-size: {t['fs']}px; color: {t['text']}; }}
Window {{ background: {t['backdrop'] or t['bg']}; }}
QToolTip {{ background: {t['raised']}; color: {t['text']}; border: {t['bw']}px solid {t['line']};
            padding: 6px 10px; border-radius: {t['r1']}px; }}
QMenu {{ background: {t['surface']}; border: {t['bw']}px solid {t['line']}; border-radius: {t['r3']}px;
         padding: 6px; }}
QMenu::item {{ padding: 8px 20px 8px 12px; border-radius: {t['r2']}px; }}
QMenu::item:selected {{ background: {t['raised']}; color: {t['text']}; }}
QMenu::item:disabled {{ color: {t['faint']}; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 8px; border-radius: 4px; }}
QMenu::indicator:checked {{ background: {t['accent']}; image: url({tick}); }}
QMenu::indicator:unchecked {{ border: {t['bw']}px solid {t['line']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 6px 8px; }}

/* ---- sidebar ---- */
#side {{ background: transparent; border: none; }}
#title {{ font-size: 15px; font-weight: {t['weight']}; {head} }}
#subtitle {{ color: {t['muted']}; font-size: 13px; }}
#nav {{ text-align: left; border: none; border-radius: {t['r2']}px; padding: 8px 10px;
        background: transparent; color: {t['muted']}; font-weight: 500; font-size: 14px; }}
#nav:hover {{ background: {t['surface']}; color: {t['text']}; }}
#nav:pressed {{ background: {t['raised']}; }}
#nav:checked {{ background: {t.get('nav_on', t['raised'])}; color: {t['text']}; font-weight: 600; }}
#heading {{ color: {t['faint']}; font-size: 11px; font-weight: 700; padding: 4px 4px; }}
#hint {{ color: {t['muted']}; font-size: 13px; }}
#aiPick {{ border: {t['bw']}px solid transparent; border-radius: {t['r2']}px; padding: 7px 10px;
           background: transparent; color: {t['muted']}; font-weight: 500; text-align: left; }}
#aiPick:hover {{ background: {t['surface']}; color: {t['text']}; border-color: {t['border']}; }}
#aiPick:on {{ background: {t['raised']}; color: {t['text']}; }}
#aiPick::menu-indicator {{ image: none; width: 0; }}
#aiPick::drop-down {{ border: none; width: 24px; }}
#aiPick::down-arrow {{ image: url({arrow}); width: 14px; height: 14px; }}
#canvas #aiPick {{ border: {t['bw']}px solid {t['line']}; background: {t['surface']};
                   color: {t['text']}; padding: 7px 12px; }}
#canvas #aiPick:hover {{ border-color: {t['muted']}; }}

/* ---- the open page: one lifted panel ---- */
#canvas {{ background: {t['canvas']}; border: {t['bw']}px solid {t['border']}; border-radius: {t['r4']}px; }}
#docTitle {{ font-size: {t['title']}px; font-weight: {t['weight']}; {head} }}
#canvas #subtitle {{ font-size: 13px; }}
#reader {{ border: {t['bw']}px solid {t['border']}; border-radius: {t['r3']}px; background: {t['surface']};
           padding: 12px 20px; font-size: 15px; selection-background-color: {t['accent']};
           selection-color: {t['on_accent']}; }}
#chat {{ border: none; background: transparent; padding: 0px 12px; font-size: 15px;
         selection-background-color: {t['accent']}; selection-color: {t['on_accent']}; }}
#answer {{ border: {t['bw']}px solid {t['border']}; border-radius: {t['r3']}px; background: {t['surface']};
           padding: 16px; }}
#cardFront {{ font-size: 18px; font-weight: 700; }}

/* ---- buttons ---- */
QPushButton {{ outline: none; }}
#action {{ border: none; border-radius: {t['r2']}px; padding: 8px 16px; background: {t['accent']};
           color: {t['on_accent']}; font-weight: 600; }}
#action:hover {{ background: {t['accent_hover']}; }}
#action:pressed {{ background: {t['accent_press']}; }}
#action:focus {{ border: 2px solid {t['accent_text']}; padding: 6px 14px; }}
#action::menu-indicator {{ image: none; width: 0; }}
#action:disabled {{ background: {t['raised']}; color: {t['faint']}; }}
#tab {{ border: {t['bw']}px solid {t['border']}; border-radius: {t['r2']}px; padding: 7px 14px;
        background: {t['surface']}; color: {t['text']}; font-weight: 500; }}
#tab:hover {{ background: {t['raised']}; border-color: {t['line']}; }}
#tab:pressed {{ background: {t['border']}; }}
#tab:checked {{ background: {t['accent_soft']}; border-color: {t['accent_soft']};
                color: {t['accent_text']}; font-weight: 600; }}
#tab:focus {{ border-color: {t['accent']}; }}
#tab:disabled {{ color: {t['faint']}; background: transparent; }}
#ghost {{ border: none; border-radius: {t['r2']}px; padding: 8px 12px; background: transparent;
          color: {t['muted']}; font-weight: 500; }}
#ghost:hover {{ background: {t['raised']}; color: {t['text']}; }}
#ghost:pressed {{ background: {t['line']}; }}

/* ---- chat composer ---- */
#composer {{ background: {t['surface']}; border: {t['bw']}px solid {t['line']}; border-radius: {t['r4']}px; }}
#composer QLineEdit {{ border: none; background: transparent; padding: 8px 4px;
                       font-size: 15px; }}
#composer QLineEdit:focus {{ border: none; }}
#record {{ border: none; border-radius: {t['r2']}px; background: {t['red_soft']}; color: {t['red']};
           padding: 8px 14px; font-weight: 600; }}
#record:hover {{ background: {t['red']}; color: #ffffff; }}
#record[on="true"] {{ background: {t['red']}; color: #ffffff; }}
#record[on="true"]:hover {{ background: {t['red_soft']}; color: {t['red']}; }}
#record:disabled {{ background: {t['raised']}; color: {t['faint']}; }}
#bigRecord {{ border: {t['bw']}px solid {t['line']}; border-radius: {t['r3']}px;
              background: {t['canvas']}; color: {t['text']};
              padding: 10px 22px; font-size: 17px; font-weight: 700; }}
#bigRecord:hover {{ background: {t['raised']}; border-color: {t['red']}; }}
#bigRecord[on="true"] {{ background: {t['red']}; color: #ffffff; }}
#bigRecord[on="true"]:hover {{ background: {t['red_soft']}; color: {t['red']}; }}
#bigRecord:disabled {{ background: {t['raised']}; color: {t['faint']}; }}
#talk {{ border: none; border-radius: {t['r2']}px; padding: 8px 14px;
         background: {t['raised']}; color: {t['accent_text']}; font-weight: 600; }}
#talk:hover {{ background: {t['accent']}; color: {t['on_accent']}; }}
#talk:pressed {{ background: {t['accent_press']}; color: {t['on_accent']}; }}
#send {{ border: none; border-radius: {t['r2']}px; background: {t['accent']}; }}
#send:hover {{ background: {t['accent_hover']}; }}
#send:pressed {{ background: {t['accent_press']}; }}
#send:disabled {{ background: {t['raised']}; }}
#chip {{ border: {t['bw']}px solid {t['line']}; border-radius: {t['r2']}px; padding: 6px 10px;
         background: {t['surface']}; color: {t['text']}; font-weight: 500; }}
#chip:hover {{ border-color: {t['red']}; color: {t['red']}; }}

/* ---- recording bar ---- */
#recBar {{ background: {t['surface']}; border: {t['bw']}px solid {t['border']}; border-radius: {t['r3']}px; }}
#timer {{ font-size: 17px; font-weight: 700; color: {t['red']}; }}
#mark {{ border: none; border-radius: {t['r2']}px; padding: 8px 14px; background: {t['amber_soft']};
         color: {t['amber']}; font-weight: 600; }}
#mark:hover {{ background: {t['amber']}; color: #1b1405; }}

/* ---- voice ---- */
#voiceStatus {{ font-size: 24px; font-weight: {t['weight']}; {head} }}
#voiceCaption {{ font-size: 16px; color: {t['text']}; padding: 8px 48px; }}

/* ---- fields ---- */
QLineEdit {{ padding: 8px 12px; border-radius: {t['r2']}px; border: {t['bw']}px solid {t['line']};
             background: {t['surface']}; selection-background-color: {t['accent']};
             selection-color: {t['on_accent']}; }}
QLineEdit:hover {{ border-color: {t['muted']}; }}
QLineEdit:focus {{ border: {t['bw']}px solid {t['accent']}; background: {t['canvas']}; }}
QComboBox, QDateEdit {{ padding: 7px 12px; border-radius: {t['r2']}px; border: {t['bw']}px solid {t['line']};
                        background: {t['surface']}; }}
QComboBox:hover, QDateEdit:hover {{ border-color: {t['muted']}; }}
QComboBox:focus, QDateEdit:focus {{ border-color: {t['accent']}; }}
QComboBox:disabled, QDateEdit:disabled {{ color: {t['faint']}; border-color: {t['border']}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({arrow}); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: {t['bw']}px solid {t['line']};
                               border-radius: {t['r2']}px; padding: 4px; outline: none;
                               selection-background-color: {t['raised']};
                               selection-color: {t['text']}; }}
QCheckBox, QRadioButton {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
                        border: {t['bw']}px solid {t['line']}; background: {t['surface']}; }}
QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']};
                                image: url({tick}); }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px;
                           border: {t['bw']}px solid {t['line']}; background: {t['surface']}; }}
QRadioButton::indicator:hover {{ border-color: {t['accent']}; }}
QRadioButton::indicator:checked {{ border: 5px solid {t['accent']}; width: 8px; height: 8px;
                                   background: #ffffff; }}
QRadioButton::indicator:disabled {{ background: {t['raised']}; border-color: {t['border']}; }}
QRadioButton:disabled, QCheckBox:disabled {{ color: {t['faint']}; }}
QCalendarWidget QWidget {{ background: {t['surface']}; }}
QCalendarWidget QToolButton {{ background: transparent; border-radius: {t['r1']}px; padding: 4px 8px; }}
QCalendarWidget QToolButton:hover {{ background: {t['raised']}; }}
QCalendarWidget QAbstractItemView {{ selection-background-color: {t['accent']};
                                     selection-color: {t['on_accent']}; }}

/* ---- flashcards ---- */
#pickList {{ border: {t['bw']}px solid {t['border']}; border-radius: {t['r2']}px;
            background: {t['surface']}; outline: none; padding: 4px; }}
#pickList::item {{ padding: 7px 6px; border-radius: {t['r1']}px; }}
#pickList::item:hover {{ background: {t['raised']}; }}
#pickList::indicator {{ width: 16px; height: 16px; border-radius: 5px;
                        border: {t['bw']}px solid {t['line']}; background: {t['canvas']}; }}
#pickList::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']};
                                image: url({tick}); }}
#bigCard {{ border: {t['bw']}px solid {t['border']}; border-radius: {t['r4']}px;
            background: {t['surface']}; }}
#deckBar {{ background: {t['raised']}; border: none; border-radius: 4px; max-height: 8px;
            min-height: 8px; }}
#deckBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QTextEdit#field {{ padding: 8px 12px; border-radius: {t['r2']}px; border: {t['bw']}px solid {t['line']};
             background: {t['surface']}; selection-background-color: {t['accent']};
             selection-color: {t['on_accent']}; }}
QTextEdit#field:focus {{ border: {t['bw']}px solid {t['accent']}; }}

/* ---- recordings list ---- */
#classes {{ border: none; background: transparent; outline: none; }}
#classes::item {{ padding: 6px 4px; margin-bottom: 4px; border-radius: {t['r3']}px;
                  border: {t['bw']}px solid transparent; background: transparent; color: {t['text']}; }}
#classes::item:disabled {{ border: none; background: transparent; padding: 16px 4px 4px 12px;
                           margin-bottom: 0; color: {t['faint']}; font-size: 11px;
                           font-weight: 700; }}
#classes::item:hover {{ background: {t['surface']}; }}
#classes::item:selected {{ border: {t['bw']}px solid {t['border']}; background: {t['raised']};
                           color: {t['text']}; }}
#rowText {{ padding: 4px 12px 6px 12px; background: transparent; font-size: 13px; }}
#datePopup {{ background: {t['surface']}; border: {t['bw']}px solid {t['line']};
              border-radius: {t['r3']}px; }}

/* ---- people ---- */
#treeBox {{ border: {t['bw']}px solid {t['border']}; border-radius: {t['r3']}px; background: transparent; }}
#treeBox > QWidget > QWidget {{ background: transparent; }}

/* ---- welcome setup ---- */
#setup {{ background: {t['backdrop'] or t['canvas']}; }}
#setupTitle {{ font-size: 26px; font-weight: {t['weight']}; {head} }}
#setupText {{ color: {t['muted']}; font-size: 14px; }}
#setupStep {{ color: {t['accent_text']}; font-size: 12px; font-weight: 700; }}
#choice {{ background: {t['surface']}; border: {t['bw']}px solid {t['border']}; border-radius: {t['r3']}px; }}
#choice:hover {{ border-color: {t['line']}; }}
#feature {{ background: {t['surface']}; border: {t['bw']}px solid {t['border']}; border-radius: {t['r3']}px; }}
#glyph {{ background: {t['accent_soft']}; border-radius: {t['r2']}px; }}
#lookCard {{ background: {t['surface']}; border: 2px solid {solid(t['border']).name()};
              border-radius: {t['r3']}px; text-align: left; }}
#lookCard:hover {{ border-color: {solid(t['line']).name()}; background: {t['raised']}; }}
#lookCard:checked {{ border-color: {t['accent']}; background: {t['accent_soft']}; }}
#lookText {{ background: transparent; font-size: 14px; }}

/* ---- scroll bars: thin, quiet until you touch them ---- */
#barBox {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; border: none; }}
QScrollBar::handle:vertical {{ background: {t['line']}; border-radius: 3px; min-height: 32px;
                               margin: 0 1px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; border: none; }}
QScrollBar::handle:horizontal {{ background: {t['line']}; border-radius: 3px; min-width: 32px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}
"""


def doc_css(t):
    """How notes, answers and cards look inside the text panes."""
    head = f"font-family: '{t['head_font']}';" if t["head_font"] else ""
    return f"""
h1, h2, h3 {{ {head} }}
h1 {{ font-size: 21px; font-weight: 700; margin-top: 4px; margin-bottom: 8px; }}
h2 {{ font-size: 17px; font-weight: 700; margin-top: 20px; margin-bottom: 6px; }}
h3 {{ font-size: 15px; font-weight: 700; margin-top: 16px; margin-bottom: 4px; }}
p {{ margin-top: 6px; margin-bottom: 6px; line-height: 145%; }}
li {{ margin-top: 3px; margin-bottom: 3px; line-height: 130%; }}
table {{ border-collapse: collapse; margin-top: 10px; margin-bottom: 10px; }}
th {{ background: {t['raised']}; font-weight: 600; text-align: left; }}
th, td {{ border: {t['bw']}px solid {t['line']}; padding: 6px 10px; }}
a {{ color: {t['accent_text']}; text-decoration: none; font-weight: 600; }}
code {{ background: {t['raised']}; font-family: monospace; }}
pre {{ background: {t['raised']}; padding: 10px; font-family: monospace; }}
blockquote {{ color: {t['muted']}; margin-left: 12px; }}
"""


def room_above_headings(document):
    """Headings get space above them, so each part of the notes stands on its own."""
    from PyQt6.QtGui import QTextCursor
    block = document.begin()
    while block.isValid():
        fmt = block.blockFormat()
        if fmt.headingLevel() >= 2 and block.blockNumber() > 0:
            fmt.setTopMargin(16 if fmt.headingLevel() <= 3 else 10)
            fmt.setBottomMargin(4)
            cursor = QTextCursor(block)
            cursor.setBlockFormat(fmt)
        block = block.next()


def calm_tables(document):
    """Markdown tables come in with thick default borders: give them hairlines, room inside
    and a tinted header row. Tables without a border (the chat bubbles) are left alone."""
    from PyQt6.QtGui import QTextFrameFormat, QTextTable
    stack = [document.rootFrame()]
    while stack:
        frame = stack.pop()
        stack.extend(frame.childFrames())
        if not isinstance(frame, QTextTable):
            continue
        fmt = frame.format()
        if fmt.borderStyle() == QTextFrameFormat.BorderStyle.BorderStyle_None:
            continue
        fmt.setBorder(1)
        fmt.setBorderBrush(QColor(T["line"]))
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
        fmt.setBorderCollapse(True)
        fmt.setCellSpacing(0)
        fmt.setCellPadding(7)
        fmt.setTopMargin(8)
        fmt.setBottomMargin(8)
        frame.setFormat(fmt)
        for column in range(frame.columns()):
            cell = frame.cellAt(0, column)
            cell_format = cell.format()
            cell_format.setBackground(QColor(T["raised"]))
            cell.setFormat(cell_format)


def restart_hint():
    import osdeps
    return osdeps.restart_hint()


def ensure_service():
    """Windows and macOS have no systemd service: the app starts the background service
    (ui.py) itself, once. It keeps running when the window closes, so a recording goes on."""
    import osdeps
    if osdeps.IS_LINUX:
        return
    try:
        call("/api/state", timeout=2)
        return
    except Exception:  # noqa: BLE001 — not running yet
        pass
    root = Path(__file__).resolve().parent
    python = osdeps.venv_python(root, windowless=True)
    if not python.exists():
        python = Path(sys.executable)
    log = open(root / ".service.log", "a")
    subprocess.Popen([str(python), str(root / "ui.py")], cwd=str(root), stdout=log,
                     stderr=subprocess.STDOUT, **osdeps.detached())
    for _ in range(40):   # up to 10 s
        time.sleep(0.25)
        try:
            call("/api/state", timeout=1)
            return
        except Exception:  # noqa: BLE001
            continue


def main():
    if os.name == "nt" and not sys.flags.utf8_mode:   # Windows: files are UTF-8, not cp1252
        sys.exit(subprocess.run([sys.executable, "-X", "utf8", *sys.argv]).returncode)
    ensure_service()
    app = QApplication(sys.argv)
    app.setApplicationName("Class Notes")
    app.setDesktopFileName("class-notes")
    app.setQuitOnLastWindowClosed(False)
    from PyQt6.QtGui import QPalette
    # follow the desktop: a dark desktop gets a look's dark colours (unless a look says otherwise)
    SYSTEM["dark"] = app.palette().color(QPalette.ColorRole.Window).lightness() < 128
    try:
        saved = call("/api/state").get("look", "") or ""
    except Exception:  # noqa: BLE001  (the service may be down: just use Automatic)
        saved = ""
    if "--look" in sys.argv:          # testing: python3 app.py --look paper-dark --shot …
        saved = sys.argv[sys.argv.index("--look") + 1]
    apply_look(saved)
    window = Window()
    for browser in (window.reader, window.people_text, window.situations, window.chat,
                    window.guide_view):
        # notes written with 'color:gray' use the theme's own soft grey instead
        browser.setHtml = (lambda html, original=browser.setHtml:
                           original(html.replace("color:gray", f"color:{T['muted']}")))
        browser.setMarkdown = (lambda text, original=browser.setMarkdown, b=browser:
                               (original(safe_markdown(text)), calm_tables(b.document()),
                                room_above_headings(b.document())))
    window.restyle()
    window.load_reader(force=True)
    shots = os.environ.get("CLASSNOTE_SHOTS")
    if shots:   # automatic check (CI): save every open window, the welcome included, then quit
        def save_all():
            for number, widget in enumerate(QApplication.topLevelWidgets()):
                if widget.isVisible():
                    name = widget.__class__.__name__
                    widget.grab().save(str(Path(shots) / f"{number:02d}-{name}.png"))
            os._exit(0)   # a modal welcome dialog would keep app.quit() from ending the loop
        QTimer.singleShot(int(os.environ.get("CLASSNOTE_SHOTS_AFTER") or 8000), save_all)
    if "--shot" in sys.argv:
        window.shot = True
        window.tray.hide()
        window.show()
        index = sys.argv.index("--shot")
        target = sys.argv[index + 1]
        if len(sys.argv) > index + 2:
            window.show_tab(sys.argv[index + 2])
        QTimer.singleShot(4200, lambda: (window.grab().save(target), app.quit()))
    else:
        window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    import os
    os.umask(0o077)   # recordings, notes and keys: readable only by you, also on shared PCs
    main()
