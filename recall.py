"""recall.py — "search first, then answer" for the assistant.

The problem: the assistant used to send the AI the whole library (hundreds of thousands of
characters) with every question. That was slow, it timed out, and the answers got worse as
the library grew.

Now every transcript and summary is cut into small pieces and put in a full-text index
(SQLite FTS5, BM25 ranking). A question finds the best pieces, and only those go to the AI,
each with the date, subject and [mm:ss] it came from.

The index (.recall.db) is DERIVED data: delete it any time and it is rebuilt from
classes/*/transcript.txt and summary.md. Nothing in this file calls an AI or the network.
Run `python3 recall.py stats` to see what is in it.
"""
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / ".recall.db"

VERSION = "1"        # bump when pieces are cut differently: every recording is re-indexed
SCHEMA_VERSION = 1   # bump when the table layout changes: the index is dropped and rebuilt
SAY_CHARS = 900      # a transcript piece = whole lines until it is about this long
NOTE_CHARS = 1600    # a piece of a summary
STEM = 6             # words match by their first letters: "derivative" ~ "derivatives"

PIECES_CHARS = 16000   # how much found text goes to the AI with one question
PEOPLE_CHARS = 6000
THREADS_CHARS = 5000
DIGEST_CHARS = 3000

# words that say nothing about WHAT the question is about
STOP = set("""a an and are as at be but by can did do does for from had has have how i in is it
its me my of on or so that the their them then there these they this to was we were what when
where which who why will with you your about into just like not our out up explain tell mean
means meaning define describe example please help know show give could would should need want
think say said get some any much many more most very class lesson today yesterday last time
teacher asked ask talk talked told remind remember
что как на по про это был была было были мне мы кто где когда почему какой какая какое какие
сегодня вчера учитель учительница урок сказал сказала расскажи объясни там тут есть
que qué como cómo cuando cuándo donde dónde quien quién por para los las el la un una es son
fue del en con se me mi mis explica dijo dijeron profesor profesora clase hoy ayer
""".split())

# name words that are roles, not names: they would match half of the people
GENERIC_NAME_WORDS = set("teacher class student classmate friend unknown speaker other voice "
                         "mister miss mrs".split())

SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS piece USING fts5(
    text, who, shown UNINDEXED, rec UNINDEXED, kind UNINDEXED, stamp UNINDEXED,
    subject UNINDEXED, tokenize = 'unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS seen (rec TEXT PRIMARY KEY, sig TEXT NOT NULL);
"""

LINE = re.compile(r"^\[(\d{1,3}):(\d{2})\]\s*(.*)$")
REC_NAME = re.compile(r"^(\d{4}-\d\d-\d\d)_(\d\d)(\d\d)")


# ---- words ----

def fold(text):
    """Lower case without accents, for comparing ("Exámenes" == "examenes")."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def terms(text):
    """The words of a question that carry meaning, cut to their stem, without repeats."""
    out = []
    for word in re.findall(r"[^\W_]{2,}", text.lower()):
        if word in STOP:
            continue
        word = word[:STEM]
        if word not in out:
            out.append(word)
    return out


def match_query(words):
    """FTS5 query: any of the words, words of 4+ letters also as a prefix. Words only hold
    letters and digits, so they are safe inside the quotes."""
    return " OR ".join(f'"{w}"*' if len(w) >= 4 else f'"{w}"' for w in words)


def follow_up_query(question, previous):
    """A short follow-up ("and the second one?") has no words to search for: borrow the
    ones from the question before it."""
    return question if len(terms(question)) >= 3 or not previous else f"{question} {previous}"


# ---- the index ----

def connect(db=None):
    """Open the index, creating it when missing. A damaged or old-layout file is thrown
    away and rebuilt once: it only holds copies."""
    path = Path(db) if db else DB
    for attempt in (1, 2):
        con = None
        try:
            con = sqlite3.connect(path, timeout=30)
            con.execute("PRAGMA busy_timeout=30000")
            if con.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                con.executescript("DROP TABLE IF EXISTS piece; DROP TABLE IF EXISTS seen;")
                con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            con.executescript(SCHEMA)
            return con
        except sqlite3.OperationalError:
            # busy (another process is writing), disk full, no permission…: the file is fine
            if con is not None:
                con.close()
            raise
        except sqlite3.DatabaseError:   # "file is not a database", "malformed": it is damaged
            if con is not None:
                con.close()
            if attempt == 2:
                raise
            path.unlink(missing_ok=True)


def _meta(folder):
    try:
        data = json.loads((folder / "meta.json").read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _signature(folder, meta):
    parts = [VERSION, str(meta.get("subject") or ""), str(meta.get("title") or ""),
             str(meta.get("kind") or "")]
    for name in ("transcript.txt", "summary.md"):
        try:
            info = (folder / name).stat()
            parts.append(f"{info.st_size}:{info.st_mtime_ns}")
        except OSError:
            parts.append("-")
    return "|".join(parts)


def say_pieces(text, size=SAY_CHARS):
    """[(stamp, plain text, text as shown)] from a transcript. A piece is whole lines, about
    `size` characters; its last line starts the next piece so nothing is cut off from its
    context. Header lines (#…) are skipped."""
    pieces, lines = [], []   # lines: (stamp, body, raw)
    length, fresh, clock = 0, 0, "00:00"

    def emit():
        if lines and fresh:
            body = " ".join(b for _, b, _ in lines)
            shown = "\n".join(r for _, _, r in lines)
            pieces.append((lines[0][0], body, shown[:size * 2]))

    for raw in text.splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        found = LINE.match(raw)
        if found:
            clock, body = f"{int(found[1]):02d}:{found[2]}", found[3]
        else:
            body = raw
        if lines and length + len(raw) > size:
            emit()
            last = lines[-1]   # carried into the next piece, unless it is a huge line
            lines = [last] if len(last[2]) <= size // 2 else []
            length, fresh = sum(len(item[2]) for item in lines), 0
        lines.append((clock, body, raw))
        length += len(raw)
        fresh += 1
    emit()
    return pieces


def note_pieces(text, size=NOTE_CHARS):
    """[(heading, text)] from a summary: one piece per "## " section, long ones cut at
    blank lines."""
    out = []
    for part in re.split(r"\n(?=## )", text.strip()):
        part = part.strip()
        if not part:
            continue
        head = part.splitlines()[0].lstrip("# ").strip()[:60] or "notes"
        buf = ""
        for paragraph in part.split("\n\n"):
            if buf and len(buf) + len(paragraph) > size:
                out.append((head, buf.strip()))
                buf = ""
            buf += paragraph + "\n\n"
        if buf.strip():
            out.append((head, buf.strip()[:size * 2]))
    return out


def _index(con, folder, meta, sig):
    name = folder.name
    subject = str(meta.get("subject") or "")
    who = f"{subject} {meta.get('title') or ''}".strip()
    con.execute("DELETE FROM piece WHERE rec = ?", (name,))
    rows = []
    try:
        summary = (folder / "summary.md").read_text(errors="replace")
    except OSError:
        summary = ""
    for head, text in note_pieces(summary):
        rows.append((text, who, text, name, "notes", head, subject))
    try:
        transcript = (folder / "transcript.txt").read_text(errors="replace")
    except OSError:
        transcript = ""
    for stamp, body, shown in say_pieces(transcript):
        rows.append((body, who, shown, name, "say", stamp, subject))
    con.executemany("INSERT INTO piece (text, who, shown, rec, kind, stamp, subject) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute("INSERT OR REPLACE INTO seen (rec, sig) VALUES (?, ?)", (name, sig))


def sync(folders, db=None):
    """Bring the index in line with the recordings: new or changed ones are cut up again,
    deleted ones are dropped, untouched ones cost one stat() call. -> (indexed, removed)."""
    con = connect(db)
    try:
        have = dict(con.execute("SELECT rec, sig FROM seen"))
        names, indexed = set(), 0
        for folder in folders:
            names.add(folder.name)
            meta = _meta(folder)
            sig = _signature(folder, meta)
            if have.get(folder.name) != sig:
                _index(con, folder, meta, sig)
                indexed += 1
        gone = set(have) - names
        for name in gone:
            con.execute("DELETE FROM piece WHERE rec = ?", (name,))
            con.execute("DELETE FROM seen WHERE rec = ?", (name,))
        con.commit()
        return indexed, len(gone)
    finally:
        con.close()


def stats(db=None):
    con = connect(db)
    try:
        say = con.execute("SELECT count(*) FROM piece WHERE kind = 'say'").fetchone()[0]
        notes = con.execute("SELECT count(*) FROM piece WHERE kind = 'notes'").fetchone()[0]
        recs = con.execute("SELECT count(*) FROM seen").fetchone()[0]
        return {"recordings": recs, "transcript_pieces": say, "note_pieces": notes}
    finally:
        con.close()


# ---- searching ----

def _seconds(stamp):
    found = re.match(r"(\d+):(\d\d)$", str(stamp))
    return int(found[1]) * 60 + int(found[2]) if found else 0


def search(question, limit_chars=PIECES_CHARS, per_rec=3, max_recs=8, db=None):
    """The pieces that best answer the question: [{rec, kind, stamp, subject, shown, score}],
    in the order they happened. Empty when nothing really matches (a general question)."""
    want = terms(question)
    if not want:
        return []
    con = connect(db)
    try:
        rows = con.execute(
            "SELECT rec, kind, stamp, subject, shown, text || ' ' || who, "
            "bm25(piece, 1.0, 0.3) AS score "
            "FROM piece WHERE piece MATCH ? ORDER BY score LIMIT 80",
            (match_query(want),)).fetchall()
        total = con.execute("SELECT count(*) FROM piece").fetchone()[0]
        # a word that is in only a few pieces says a lot; one that is everywhere says little
        rare = {w for w in want if 0 < con.execute(
            "SELECT count(*) FROM piece WHERE piece MATCH ?", (match_query([w]),)
        ).fetchone()[0] <= max(5, total * 0.01)}
    finally:
        con.close()
    patterns = [(w, re.compile(r"(?<![^\W_])" + re.escape(fold(w)))) for w in want]
    ranked = []
    for rec, kind, stamp, subject, shown, text, score in rows:
        plain = fold(text)   # what was said, plus the subject and title of its class
        matched = {w for w, p in patterns if p.search(plain)}
        coverage = len(matched) / len(want)
        # a piece counts when it has half of the question's words, or one distinctive word
        if len(want) >= 2 and coverage < 0.5 and not matched & rare:
            continue
        ranked.append((-score * (0.4 + 0.6 * coverage), rec, kind, stamp, subject, shown))
    ranked.sort(key=lambda row: row[0], reverse=True)
    chosen, used, per, recs = [], 0, {}, set()
    for score, rec, kind, stamp, subject, shown in ranked:
        if per.get(rec, 0) >= per_rec or (rec not in recs and len(recs) >= max_recs):
            continue
        if used + len(shown) > limit_chars:
            continue
        per[rec] = per.get(rec, 0) + 1
        recs.add(rec)
        used += len(shown)
        chosen.append({"rec": rec, "kind": kind, "stamp": stamp, "subject": subject,
                       "shown": shown, "score": round(score, 3)})
    chosen.sort(key=lambda h: (h["rec"], h["kind"] != "notes", _seconds(h["stamp"])))
    return chosen


def when(rec):
    """('2026-11-04', '12:31') from a recording folder name."""
    found = REC_NAME.match(rec)
    return (found[1], f"{found[2]}:{found[3]}") if found else (rec, "")


def label(hit):
    date, clock = when(hit["rec"])
    who = hit["subject"] or "class"
    where = f"said at [{hit['stamp']}]" if hit["kind"] == "say" else f"notes: {hit['stamp']}"
    return f"[{date} {clock} · {who} · {where}]".replace("  ", " ")


def format_hits(hits):
    return "\n\n".join(f"{label(h)}\n{h['shown']}" for h in hits)


# ---- people, situations, newest classes ----

def _name_words(person):
    names = [person.get("name") or ""] + list(person.get("aliases") or [])
    words = set()
    for name in names:
        words.add(fold(name).strip())
        for word in re.findall(r"[^\W_]{4,}", fold(name)):
            if word not in GENERIC_NAME_WORDS:
                words.add(word)
    words.discard("")
    return words


def _mentions(words, text):
    return any(re.search(r"(?<![^\W_])" + re.escape(w) + r"(?![^\W_])", text) for w in words)


def relevant_people(people_db, question, found_text, found_recs, limit=14, chars=PEOPLE_CHARS):
    """Only the people this question touches: named in it, named in the passages found, or
    noted in the same recordings. The student ("you") is always there."""
    people = [p for p in (people_db or {}).get("people", []) if isinstance(p, dict)]
    asked, seen_in, shared = fold(question), fold(found_text), set(found_recs)
    scored = []
    for person in people:
        if person.get("role") == "not_a_person":
            continue
        words = _name_words(person)
        facts = person.get("facts") or person.get("notes") or []
        score = 0
        if person.get("id") == "you":
            score = 100
        elif _mentions(words, asked):
            score = 30
        elif _mentions(words, seen_in):
            score = 20
        elif any(isinstance(f, dict) and f.get("source") in shared for f in facts):
            score = 5
        if score:
            scored.append((score, person, facts))
    scored.sort(key=lambda row: -row[0])
    lines, ids, used = [], {}, 0
    for score, person, facts in scored[:limit]:
        notes = "; ".join(f"{f.get('text')} ({str(f.get('source') or '')[:10]})"
                          for f in facts[-6:] if isinstance(f, dict) and f.get("text"))
        line = (f"- {person.get('name') or person.get('id')}"
                f"{' (' + person['role'] + ')' if person.get('role') else ''}"
                f"{' — ' + person['about'] if person.get('about') else ''}"
                f"{'. Notes: ' + notes if notes else ''}")[:700]
        if used + len(line) > chars:
            break
        lines.append(line)
        used += len(line)
        ids[person.get("id")] = person.get("name") or person.get("id")
    for link in (people_db or {}).get("links", []):
        if isinstance(link, dict) and link.get("a") in ids and link.get("b") in ids:
            lines.append(f"- link: {ids[link['a']]} — {link.get('how')} — {ids[link['b']]}")
    return "\n".join(lines)[:chars]


def relevant_threads(threads_db, question, found_recs, limit=8, chars=THREADS_CHARS):
    """Only the situations (projects, tests, problems…) this question touches."""
    want, shared = set(terms(question)), set(found_recs)
    scored = []
    for thread in (threads_db or {}).get("threads", []):
        if not isinstance(thread, dict):
            continue
        events = [e for e in thread.get("events", []) if isinstance(e, dict)]
        words = set(terms(str(thread.get("title") or "") + " "
                          + " ".join(str(e.get("text") or "") for e in events[-6:])))
        score = len(want & words) + min(2, len({e.get("source") for e in events} & shared))
        if score:
            scored.append((score, thread, events))
    scored.sort(key=lambda row: -row[0])
    lines = []
    for score, thread, events in scored[:limit]:
        steps = "; ".join(f"{str(e.get('source') or '')[:10]}: {e.get('text')}"
                          for e in events[-5:])
        lines.append(f"- {thread.get('title')} ({thread.get('status')}): {steps}"[:900])
    return "\n".join(lines)[:chars]


def recent_digest(folders, n=5, chars=DIGEST_CHARS):
    """The newest real classes in one or two sentences each, for "what did we do last time?"."""
    lines = []
    for folder in reversed(list(folders)):
        meta = _meta(folder)
        if meta.get("kind") in ("break", "conversation", "quiet"):
            continue
        try:
            text = (folder / "summary.md").read_text(errors="replace")
        except OSError:
            continue
        body = re.sub(r"^#[^\n]*\n", "", text.strip(), count=1)   # drop the title line
        body = re.sub(r"^##[^\n]*\n", "", body.strip(), count=1)   # and the first heading
        gist = " ".join(body.split("\n## ")[0].split())[:450]
        date, clock = when(folder.name)
        lines.append(f"- {date} {clock} · {meta.get('subject') or 'class'}"
                     f"{' · ' + str(meta['title']) if meta.get('title') else ''}: {gist}")
        if len(lines) >= n:
            break
    return "\n".join(lines)[:chars]


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 2 and sys.argv[1] == "stats":
        print(stats())
    else:
        print("usage: recall.py stats   (to search: python3 brain.py search \"<question>\")")
