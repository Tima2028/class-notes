"""The app learns from its mistakes.

Three kinds of memory, all in learned.json (private, gitignored):

- words: misheard -> meant ("equal and grain" -> "equilibrium"). From the student's "Fix a
  word" (trusted at once) and from the fixes the summarizer reports (trusted once the
  same fix shows up in two recordings). Trusted words become hotwords for the speech
  model, so it hears them right next time, and go to the summarizer as known mishearings.
- lessons: what the student said was wrong in a summary ("Mr. Okafor teaches business, not
  history"). Every future summary gets them as rules.
- both stay small and editable; nothing here is ever sent anywhere except inside the
  prompt to the AI that writes the summaries.
"""
import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEARNED = ROOT / "learned.json"
TRUST_AFTER = 2       # an AI-reported fix becomes a learned word after this many recordings
MAX_LESSONS = 40
MAX_HOTWORDS = 40


def load():
    if LEARNED.exists():
        return json.loads(LEARNED.read_text())
    return {"words": {}, "lessons": []}


def save(db):
    LEARNED.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n")


def _key(text):
    return " ".join(text.lower().split())


def add_word(heard, meant, source, by_user=False):
    heard, meant = " ".join(heard.split()), " ".join(meant.split())
    if not heard or not meant or _key(heard) == _key(meant):
        return
    db = load()
    entry = db["words"].setdefault(_key(heard), {"heard": heard, "meant": meant,
                                                  "sources": [], "by_user": False})
    if entry["meant"] != meant and not by_user and entry["by_user"]:
        return   # the student's own correction wins over the AI's guess
    entry["meant"] = meant
    entry["by_user"] = entry["by_user"] or by_user
    if source not in entry["sources"]:
        entry["sources"].append(source)
    save(db)


def trusted_words(db=None):
    db = db or load()
    return [w for w in db["words"].values()
            if w["by_user"] or len(w["sources"]) >= TRUST_AFTER]


def hotwords():
    """Words the speech model should listen for (what was meant, newest first)."""
    seen, out = set(), []
    for word in reversed(trusted_words()):
        if _key(word["meant"]) not in seen:
            seen.add(_key(word["meant"]))
            out.append(word["meant"])
    return out[:MAX_HOTWORDS]


def add_lesson(text, source):
    text = " ".join(text.split())[:400]
    if not text:
        return
    db = load()
    db["lessons"].append({"text": text, "source": source,
                          "added": time.strftime("%Y-%m-%d")})
    db["lessons"] = db["lessons"][-MAX_LESSONS:]
    save(db)


def remember_ai_fixes(fixes, source):
    for fix in fixes or []:
        add_word(fix.get("heard", ""), fix.get("meant", ""), source)


def prompt_part():
    """What the summarizer should know from earlier mistakes."""
    db = load()
    parts = []
    words = trusted_words(db)
    if words:
        parts.append("Words the speech-to-text is known to mishear (heard -> meant):\n" +
                     "\n".join(f"- {w['heard']} -> {w['meant']}" for w in words[-60:]))
    if db["lessons"]:
        parts.append("LESSONS from the student's corrections of earlier summaries — follow "
                     "them:\n" + "\n".join(f"- {l['text']}" for l in db["lessons"]))
    return "\n\n".join(parts)


def fix_transcript(path, heard, meant):
    """Replace a misheard word or phrase everywhere in one transcript. Returns count."""
    text = path.read_text(errors="replace")
    pattern = re.compile(rf"(?<!\w){re.escape(heard)}(?!\w)", re.IGNORECASE)
    new, count = pattern.subn(lambda _m: meant, text)   # meant is plain text, not a regex template
    if count:
        path.write_text(new)
    return count
