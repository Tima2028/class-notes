"""Homework, tests and other deadlines found in the notes, kept on this computer in tasks.json.

Each summary lists what the teacher asked for. They are shown in the app (Study) and stay
here: nothing is sent anywhere.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = ROOT / "tasks.json"


def load_tasks():
    try:
        data = json.loads(TASKS.read_text()) if TASKS.exists() else []
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def save_tasks(tasks):
    tmp = TASKS.with_name(TASKS.name + ".tmp")
    tmp.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(TASKS)


def add_from_summary(source, found, recorded):
    """Replace this recording's tasks with the ones found in its new notes."""
    tasks = [t for t in load_tasks() if t.get("source") != source]
    seen = set()
    for item in found:
        title = " ".join(str(item.get("title", "")).split())
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        due = item.get("due") or ""
        try:
            if due and datetime.strptime(due, "%Y-%m-%d") < recorded - timedelta(days=1):
                due = ""   # a date before the class is a misheard one, not a deadline
        except ValueError:
            due = ""
        tasks.append({"source": source, "title": title, "kind": item.get("kind", "other"),
                      "subject": item.get("subject", ""), "due": due,
                      "details": item.get("details", "")})
    save_tasks(tasks)
    return {"total": len(tasks)}
