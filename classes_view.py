"""The Classes list: grouping, day headers, row text and the saved "By day / By subject" choice.

Pure Python (no Qt, no service calls) so it can be tested with made-up data. app.py turns the
result into list items. Input is what the service already sends in GET /api/state:

    state["classes"]  newest first; each {id, date "YYYY-MM-DD", time "HH:MM", subject (the folder
                      hint), group (the subject the notes were sorted into, "" if not yet),
                      title (the main topic, "" if none), transcript, summary, mb, health}
    state["notes"]    {folder id: {"notes": "no-speech" | "failed", "notes_error": ...}}

Optional: a class may carry "seconds" (or "minutes") - the length is shown only when known.
"""
import datetime as dt
import json
import os
from pathlib import Path

VIEW_FILE = Path(__file__).resolve().parent / "view.json"   # next to app.py, private to this app
BY_KEY = "classes_by"
MODES = ("day", "subject")

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")

# Recordings that are not a lesson: shown smaller and dimmer, never hidden.
LESS_IMPORTANT = {"break", "conversation", "quiet"}

# status keys -> plain words (the colour is chosen by the app from its theme)
STATUS_WORDS = {
    "ready": "Notes ready",
    "text": "Only text",
    "silent": "No speech",
    "failed": "Notes failed",
    "writing": "Writing the notes…",
    "waiting": "Text not ready yet",
}


# ---------- the saved choice (view.json keeps other keys, e.g. {"simple": true}) ----------

def read_view(path=None):
    try:
        data = json.loads(Path(path or VIEW_FILE).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def update_view(key, value, path=None):
    """Set one key in view.json and keep every other key. Written in one step so a crash
    cannot leave half a file."""
    path = Path(path or VIEW_FILE)
    data = read_view(path)
    data[key] = value
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data) + "\n")
    os.replace(tmp, path)


def classes_by(path=None):
    """"day" (default) or "subject"."""
    value = read_view(path).get(BY_KEY)
    return value if value in MODES else "day"


def save_classes_by(mode, path=None):
    if mode in MODES:
        update_view(BY_KEY, mode, path)


# ---------- dates ----------

def parse_date(text):
    try:
        return dt.date.fromisoformat(str(text))
    except ValueError:
        return None


def long_date(day, today):
    """Thursday, 3 December (the year only when it is not this year)."""
    text = f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"
    return text + (f" {day.year}" if day.year != today.year else "")


def day_label(date_text, today):
    """Header over a day: "Today · Saturday, 5 December", "Yesterday · …", or just the date."""
    day = parse_date(date_text)
    if day is None:
        return str(date_text or "") or "Date unknown"
    if day == today:
        return f"Today · {long_date(day, day)}"
    if day == today - dt.timedelta(days=1):
        return f"Yesterday · {long_date(day, day)}"   # no year, even across New Year
    return long_date(day, today)


def short_date(date_text, today):
    """Thu 3 Dec (the year only when it is not this year)."""
    day = parse_date(date_text)
    if day is None:
        return str(date_text)
    text = f"{WEEKDAYS[day.weekday()][:3]} {day.day} {MONTHS[day.month - 1][:3]}"
    return text + (f" {day.year}" if day.year != today.year else "")


def no_recordings_message(day, today=None):
    """"No recordings on 12 November" (with the year when it is not this year)."""
    today = today or dt.date.today()
    text = f"{day.day} {MONTHS[day.month - 1]}" + (f" {day.year}" if day.year != today.year else "")
    return f"No recordings on {text}"


# ---------- grouping ----------

def by_time(infos):
    return sorted(infos, key=lambda c: (c.get("time") or "", c.get("id") or ""))


def group_by_day(classes):
    """[(date, [recordings in time order])], newest day first. Recordings with no valid date
    are collected last under an empty date."""
    days = {}
    for info in classes:
        days.setdefault(info.get("date") or "", []).append(info)
    dated = sorted((d for d in days if parse_date(d)), reverse=True)
    odd = [d for d in days if not parse_date(d)]
    return [(d, by_time(days[d])) for d in dated + odd]


def group_by_subject(classes, summarizing=None):
    """[(name, [recordings])] as the list always was: a subject with the newest recording
    first, recordings newest first inside it."""
    groups = {}
    for info in classes:   # already newest first
        name = info.get("group") or ("Being summarized…" if summarizing and summarizing == info.get("id")
                                     else "Not sorted yet")
        groups.setdefault(name, []).append(info)
    return list(groups.items())


def days_with_recordings(classes):
    return {d for d in (parse_date(c.get("date")) for c in classes) if d}


def first_of_day(classes, day):
    """The id of the earliest recording on that day (a datetime.date), or None."""
    same = [c for c in classes if parse_date(c.get("date")) == day]
    return by_time(same)[0]["id"] if same else None


# ---------- one row ----------

def kind_of(info):
    """"break", "conversation", "quiet" or "class". The subject the notes were sorted into
    decides; while there is none (or it is "Unsorted") the name the recorder gave the part does."""
    group = (info.get("group") or "").strip().lower()
    name = group if group and group != "unsorted" else (info.get("subject") or "").strip().lower()
    return name if name in LESS_IMPORTANT else "class"


def length_text(info):
    seconds = info.get("seconds")
    if not isinstance(seconds, (int, float)):
        minutes = info.get("minutes")
        seconds = minutes * 60 if isinstance(minutes, (int, float)) else None
    if not seconds or seconds < 30:
        return ""
    minutes = max(1, round(seconds / 60))
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"


def status_key(info, outcome=None, summarizing=None):
    """What state the notes are in, in one word (see STATUS_WORDS)."""
    notes = (outcome or {}).get("notes")
    if info.get("summary"):
        return "ready"
    if notes == "failed":
        return "failed"
    if notes == "no-speech":
        return "silent"
    if summarizing and summarizing == info.get("id"):
        return "writing"
    return "text" if info.get("transcript") else "waiting"


def subject_name(info):
    return info.get("group") or ("Not sorted yet" if info.get("subject") in ("", "class", None)
                                 else info["subject"].capitalize())


def row_parts(info, outcome=None, today=None, summarizing=None, with_date=False):
    """What one row says: the main topic, a line of facts, the notes status in plain words.

    with_date: By-subject mode names the date instead of the subject (the header has it)."""
    today = today or dt.date.today()
    title = info.get("title") or (info.get("group") or info.get("subject") or "Recording").capitalize()
    facts = [short_date(info.get("date"), today) if with_date else subject_name(info),
             info.get("time") or "", length_text(info)]
    key = status_key(info, outcome, summarizing)
    return {"title": title, "facts": " · ".join(f for f in facts if f),
            "status": STATUS_WORDS[key], "status_key": key, "dim": kind_of(info) != "class"}
