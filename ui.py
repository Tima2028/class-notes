#!/usr/bin/env python3
"""The Class Notes service: http://localhost:8790

The app (app.py) talks to it: recording, the class list, notes, study and cards.
Local only (127.0.0.1). Drives classnote.py, so the app and the commands agree.
"""
import json
import os
import shutil
import subprocess
import urllib.parse
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import threading  # noqa: E402

import osdeps  # noqa: E402  (first: on Windows it hides helper console windows)
import brain  # noqa: E402
import checkme  # noqa: E402
import classnote  # noqa: E402

PORT = int(os.environ.get("CLASSNOTE_PORT") or 8790)   # another port = a second, separate copy
LOG = ROOT / ".transcribe.log"
SUMMARY_LOG = ROOT / ".autosummary.log"
jobs = []  # running `classnote stop` processes (they transcribe after stopping)
waiting = []      # stopped recordings whose text waits for the running transcription
processing = []   # recordings between Stop and their last summary (a split day has several)
queue_lock = threading.Lock()


def run_classnote(*args):
    # only a job that makes text starts a fresh log: "start" or "stop --later" must not
    # wipe the log of a transcription that is still running
    makes_text = args[0] in ("redo", "file") or args == ("stop",)
    log = LOG.open("w" if makes_text else "a")
    return subprocess.Popen([sys.executable, str(ROOT / "classnote.py"), *args],
                            stdout=log, stderr=subprocess.STDOUT, **osdeps.detached())


def note(text):
    """Summary errors used to live only in memory: keep every step in .autosummary.log."""
    with open(SUMMARY_LOG, "a") as log:
        log.write(f"{time.strftime('%F %T')} {text}\n")


def set_notes(folder, outcome, error=""):
    """How a recording's notes ended ("ready", "no-speech", "failed"), kept in its
    meta.json, so the chat can say so instead of waiting forever."""
    meta = brain.read_meta(folder)
    meta["notes"] = outcome
    if error:
        meta["notes_error"] = error[:300]
    else:
        meta.pop("notes_error", None)
    (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


def notes_outcomes():
    """{folder: {notes, notes_error}} for recordings whose notes did not come (split days
    included, they are not in the class list)."""
    out = {}
    for folder in classnote.CLASSES.iterdir() if classnote.CLASSES.exists() else []:
        meta = brain.read_meta(folder) if folder.is_dir() else {}
        if meta.get("notes") in ("no-speech", "failed"):
            out[folder.name] = {"notes": meta["notes"], "notes_error": meta.get("notes_error", "")}
    return out


def why_text_failed(code):
    """A plain reason for a transcription that did not finish, from its log."""
    if code < 0:
        return "turning it into text was stopped half-way (maybe the laptop ran out of memory)"
    lines = [line.strip() for line in
             LOG.read_text(errors="replace").replace("\r", "\n").splitlines()
             if line.strip() and not line.strip().endswith("%")] if LOG.exists() else []
    return f"turning it into text failed ({lines[-1][:200] if lines else f'exit code {code}'})"


work = {"summarizing": None, "error": None, "rebuilding": None,
        "study": {"busy": False, "subject": "", "error": ""},
        "pack": {"busy": False, "class_id": "", "error": ""},
        "ask": {"busy": False, "question": "", "answer": "", "step": ""},
        "ai_check": None}   # the last "Test AI" result, shown under the picker


def start_summary(class_id):
    def run():
        folder = classnote.CLASSES / class_id
        try:
            brain.summarize(class_id)
            work["error"] = None
            set_notes(folder, "ready")
            note(f"{class_id}: summary written")
        except Exception as exc:  # noqa: BLE001
            problem, fix = brain.explain_ai_error(brain.settings().get("ai", ""), exc)
            work["error"] = f"Summary failed: {problem} {fix}"
            set_notes(folder, "failed", f"{problem} {fix}")
            note(f"{class_id}: summary failed: {exc}")
        finally:
            work["summarizing"] = None
    note(f"{class_id}: summarizing")
    work["summarizing"], work["error"] = class_id, None
    threading.Thread(target=run, daemon=True).start()


def queued_text(folder):
    """Stopped while another recording was still being turned into text: wait for it, so
    only one Whisper runs at a time (two don't fit in this laptop's memory)."""
    with queue_lock:
        try:
            while transcribing():
                time.sleep(5)
            job = run_classnote("redo", folder.name)
            jobs.append(job)
        finally:
            waiting.remove(folder.name)
    return job


def summarize_when_ready(job, folder):
    """After Stop: wait for the text, then summarize and file it under its subject.
    A long day that was split gets each of its parts summarized, one after another.
    `processing` holds the recording until its last part is done, so "Notes ready"
    is not said between two parts."""
    try:
        code = (job or queued_text(folder)).wait()
        if code != 0:   # a killed or crashed transcription leaves a half transcript
            why = why_text_failed(code)
            work["error"] = f"{folder.name}: {why}"
            set_notes(folder, "failed", why)
            note(f"{folder.name}: {why}")
            return
        meta = brain.read_meta(folder)
        # an empty split_into (all parts deleted later) still means "split": never the day
        parts = meta["split_into"] if "split_into" in meta else [folder.name]
        failed = []
        for name in parts:
            transcript = classnote.CLASSES / name / "transcript.txt"
            if not transcript.exists() or "(No speech was heard" in transcript.read_text(errors="replace"):
                set_notes(classnote.CLASSES / name, "no-speech")
                note(f"{name}: no speech, not summarized")
                continue
            if brain.settings()["ai"] == "off":
                continue
            while work["summarizing"]:
                time.sleep(2)
            start_summary(name)
            time.sleep(1)
            while work["summarizing"] == name:
                time.sleep(2)
            if brain.read_meta(classnote.CLASSES / name).get("notes") == "failed":
                failed.append(name)
        if parts != [folder.name] and failed:
            set_notes(folder, "failed", f"{len(failed)} of its {len(parts)} parts failed")
        elif parts != [folder.name] and brain.settings()["ai"] != "off":
            set_notes(folder, "ready")
    except Exception as exc:  # noqa: BLE001 — never leave the chat waiting
        work["error"] = f"{folder.name}: {exc}"
        set_notes(folder, "failed", str(exc))
        note(f"{folder.name}: {exc}")
    finally:
        processing.remove(folder.name)


def start_ask(question, files=(), voice=False):
    def step(text):
        work["ask"]["step"] = text

    def live(text):   # free AI: the answer so far, shown while it is written
        work["ask"]["answer"] = text

    def run():
        try:
            work["ask"]["answer"] = brain.ask(question, progress=step, on_text=live,
                                              files=files, voice=voice)
        except Exception as exc:  # noqa: BLE001
            work["ask"]["answer"] = f"Could not answer: {exc}"
        finally:
            work["ask"]["busy"] = False
    work["ask"] = {"busy": True, "question": question, "answer": "", "step": "Thinking…",
                   "files": list(files), "voice": voice}
    threading.Thread(target=run, daemon=True).start()


def start_study_guide(subject, exam_date, focus):
    import study

    def run():
        try:
            done = study.guide(subject, exam_date, focus)
            work["study"]["error"] = ""
            work["study"]["note"] = f"{done['cards_added']} new flashcards"
        except Exception as exc:  # noqa: BLE001
            work["study"]["error"] = f"Couldn't make the guide: {exc}"
        finally:
            work["study"]["busy"] = False
    work["study"] = {"busy": True, "subject": subject, "error": "", "note": ""}
    threading.Thread(target=run, daemon=True).start()


pack_lock = threading.Lock()


def start_pack(class_id):
    """A study pack for one class (one AI call), in the background."""
    import study

    def run():
        try:
            study.make_pack(class_id)
            brain.rebuild_subject_folders()   # the pack also goes into the class folder
            work["pack"]["error"] = ""
        except Exception as exc:  # noqa: BLE001
            work["pack"]["error"] = f"Couldn't make the study pack: {exc}"
        finally:
            work["pack"]["busy"] = False
    work["pack"] = {"busy": True, "class_id": class_id, "error": ""}
    threading.Thread(target=run, daemon=True).start()


def start_rebuild():
    """Re-summarize everything oldest first, so old recordings get situations too."""
    def step(text):
        work["rebuilding"] = text
        work["summarizing"] = text.split(" ", 1)[1]

    def run():
        try:
            brain.rebuild(progress=step)
            work["error"] = None
        except Exception as exc:  # noqa: BLE001
            work["error"] = f"Rebuild stopped: {exc}"
        finally:
            work["rebuilding"] = work["summarizing"] = None
    work["rebuilding"], work["error"] = "starting", None
    threading.Thread(target=run, daemon=True).start()


REMIND_EVERY_HOURS = 2


def recover_interrupted():
    """A recording whose recorder died without Stop (mic unplugged, PipeWire restart, reboot):
    turn the audio it already has into text and notes, like a normal Stop would."""
    st = classnote.read_state()
    if st and Path(st["folder"]).name in processing:   # a Stop is in progress right now
        return
    folder = classnote.interrupted()
    if not folder:
        return
    processing.append(folder.name)
    waiting.append(folder.name)
    note(f"{folder.name}: the recording was interrupted — recovering what was saved")
    threading.Thread(target=summarize_when_ready, args=(None, folder), daemon=True).start()


def long_recording_reminder():
    """A notification every 2 hours of one recording, so a forgotten Stop is noticed.
    (A whole day still works — it is split into classes afterwards.)"""
    told = {}
    while True:
        try:
            recover_interrupted()
        except Exception as exc:  # noqa: BLE001 — the reminder loop must keep running
            note(f"recovering an interrupted recording failed: {exc}")
        rec = classnote.recording()
        if rec:
            hours = int((time.time() - rec["started"]) // 3600)
            if hours >= REMIND_EVERY_HOURS and hours % REMIND_EVERY_HOURS == 0 \
                    and told.get(rec["folder"]) != hours:
                told[rec["folder"]] = hours
                classnote.notify(f"Still recording: {hours} hours. Press Stop if the class "
                                 "is over.")
        time.sleep(60)


def transcribing():
    jobs[:] = [job for job in jobs if job.poll() is None]
    if not jobs:
        # also notice a transcription this service did not start (or started before a restart)
        found = subprocess.run(["pgrep", "-f", r"classnote(\.py)? (stop|redo|file)"],
                               capture_output=True).returncode == 0
        if not found:
            return None
    tail = LOG.read_text(errors="replace").replace("\r", "\n").strip().splitlines()
    percent = next((line.strip() for line in reversed(tail) if line.strip().endswith("%")), "")
    return percent or "starting…"


def level():
    """How loud the microphone is right now, in decibels (about -70 silent .. -10 loud),
    read from the end of the growing file."""
    rec = classnote.recording()
    if not rec:
        return -90.0
    import array
    import math
    try:
        with open(Path(rec["folder"]) / "audio.wav", "rb") as handle:
            handle.seek(0, 2)
            size = handle.tell()
            take = min(size - 4096, 3840)        # last 0.12 s of 16 kHz 16-bit mono
            if take < 320:
                return -90.0
            handle.seek(size - take - (size - take) % 2)
            samples = array.array("h", handle.read(take - take % 2))
    except OSError:
        return -90.0
    rms = math.sqrt(sum(x * x for x in samples) / len(samples)) or 1.0
    return round(20 * math.log10(rms / 32768), 1)


def recording_health(folder):
    try:
        return json.loads((folder / "health.json").read_text()).get("text", "")
    except (OSError, ValueError):
        return ""


def cards_due():
    """{subject: how many flashcards are due today}, for the banner on the chat home."""
    try:
        import study
        counts = {}
        for card in study.due(limit=100000):
            counts[card["subject"]] = counts.get(card["subject"], 0) + 1
        return counts
    except Exception:  # noqa: BLE001 — a damaged cards file must not break the state
        return {}


def class_list():
    if not classnote.CLASSES.exists():
        return []
    out = []
    for folder in reversed(brain.recordings()):
        date, _, rest = folder.name.partition("_")
        clock, _, subject = rest.partition("_")
        size = sum(f.stat().st_size for f in folder.iterdir() if f.is_file())
        meta = brain.read_meta(folder)
        out.append({
            "group": meta.get("subject") or "",
            "title": meta.get("title") or "",
            "id": folder.name, "date": date, "time": f"{clock[:2]}:{clock[2:]}",
            "subject": subject.replace("-", " "),
            "transcript": (folder / "transcript.txt").exists(),
            "summary": (folder / "summary.md").exists(),
            "mb": round(size / 2**20, 1),
            "health": recording_health(folder),
        })
    return out


def state():
    rec = classnote.recording()
    has_key = bool(brain.api_key())
    return {
        "recording": bool(rec),
        "seconds": int(time.time() - rec["started"]) if rec else 0,
        "marks": len(json.loads((Path(rec["folder"]) / "marks.json").read_text()))
        if rec and (Path(rec["folder"]) / "marks.json").exists() else 0,
        "folder": Path(rec["folder"]).name if rec else None,
        "transcribing": transcribing(),
        "summarizing": work["summarizing"],
        "processing": list(processing),
        "notes": notes_outcomes(),
        "rebuilding": work["rebuilding"],
        "pack": work["pack"],
        "error": work["error"],
        "ask": work["ask"],
        "check": checkme.status(),   # an understanding check waits for an answer
        "ai": brain.settings()["ai"], "has_api_key": has_key,
        "ai_check": work.get("ai_check"),
        "setup_done": brain.settings()["setup_done"],
        "look": brain.settings()["look"],
        "library": str(brain.library_folder()),
        "backup": {"running": bool(work.get("backup")), "to": brain.settings()["backup_to"],
                   "last": __import__("backup").load_state().get("last", {})},
        "available": {"claude": bool(brain.claude_binary()),
                      "local": bool(shutil.which("ollama")
                                    or (Path.home() / ".local/bin/ollama").exists())},
        "switches": {k: brain.settings()[k] for k in brain.SWITCHES},
        "speak_answers": brain.settings()["speak_answers"],
        "assistant": {"language": brain.settings()["language"], "languages": brain.LANGUAGES,
                      "level": brain.settings()["level"], "levels": brain.LEVELS,
                      "vocab_language": brain.settings()["vocab_language"],
                      "vocab_languages": list(brain.VOCAB_LANGUAGES)},
        "cards_due": cards_due(),
        "classes": class_list(),
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, kind="application/json", status=200):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(data)))
        self.send_header("cache-control", "no-store")
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("x-frame-options", "DENY")   # no other page may wrap the Start button
        self.send_header("content-security-policy", "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        # refuse other sites' pages and DNS-rebinding: this page controls the microphone
        host = (self.headers.get("host") or "").split(":")[0]
        return host in ("localhost", "127.0.0.1")

    def do_GET(self):
        if not self.local():
            return self.send({"error": "local only"}, status=403)
        if self.path == "/":
            return self.send(b"Class Notes is running. Open the Class Notes app to use it.\n",
                             "text/plain; charset=utf-8")
        if self.path == "/api/level":
            return self.send({"db": level()})
        if self.path == "/api/state":
            return self.send(state())
        if self.path == "/api/names":
            path = ROOT / "names.txt"
            return self.send({"names": path.read_text() if path.exists() else ""})
        if self.path.startswith("/api/cards"):
            import cards
            import study
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            subject = (query.get("subject") or [""])[0]
            route = urllib.parse.urlparse(self.path).path
            if route == "/api/cards/vocab":
                return self.send({"words": cards.vocab_candidates(subject or None)})
            if route == "/api/cards/quiz":
                option = cards.quiz_options((query.get("id") or [""])[0],
                                            reverse=(query.get("reverse") or ["0"])[0] == "1")
                return self.send({"quiz": option} if option else {"error": "no such card"},
                                 status=200 if option else 404)
            if route == "/api/cards/match":
                return self.send({"cards": cards.match_set(subject or None)})
            return self.send({"decks": cards.deck_list(), "cards": cards.all_cards(subject or None),
                              "activity": study.activity(), "subjects": study.subjects()})
        if self.path.startswith("/api/study"):
            import study
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            subject = (query.get("subject") or [""])[0]
            if self.path.startswith("/api/study/subject"):
                return self.send({"page": study.subject_page(subject),
                                  "folder": str(brain.subject_folder(subject))})
            if self.path.startswith("/api/study/pack"):
                pack = study.read_pack((query.get("class_id") or [""])[0])
                return self.send({"pack": pack,
                                  "markdown": study.pack_md(pack) if pack else "",
                                  "share": study.pack_md(pack, for_sharing=True) if pack else "",
                                  "work": work["pack"]})
            if self.path.startswith("/api/study/guide"):
                return self.send({"guide": study.read_guide(subject)})
            if self.path.startswith("/api/study/due"):
                return self.send({"cards": study.due(subject or None)})
            if self.path.startswith("/api/study/tests"):
                return self.send({"tests": study.list_tests(subject or None)})
            if self.path.startswith("/api/study/test"):
                try:
                    test = study.read_test((query.get("id") or [""])[0])
                except ValueError:
                    test = None
                return self.send({"test": test} if test else {"error": "no such test"},
                                 status=200 if test else 404)
            return self.send({"subjects": study.subjects(), "work": work["study"]})
        if self.path == "/api/promises":
            import control
            return self.send({"promises": control.promises()})
        if self.path == "/api/tasks":
            import control
            return self.send({"tasks": control.tasks()})
        if self.path == "/api/threads":
            return self.send(brain.load_threads())
        if self.path == "/api/asks":
            return self.send({"asks": brain.load_asks()})
        if self.path == "/api/people":
            path = ROOT / "people.json"
            return self.send(json.loads(path.read_text()) if path.exists()
                             else {"people": [], "links": []})
        if self.path.startswith("/api/class/"):
            folder = brain.recording_folder(self.path.split("/api/class/", 1)[1], classnote.CLASSES)
            if folder is None:
                return self.send({"error": "not found"}, status=404)
            read = lambda name: (folder / name).read_text(errors="replace") \
                if (folder / name).exists() else ""  # noqa: E731
            return self.send({"transcript": read("transcript.txt"), "summary": read("summary.md")})
        self.send({"error": "not found"}, status=404)

    def do_POST(self):
        # the custom header forces a CORS preflight, which we never approve
        if not self.local() or self.headers.get("x-classnote") != "1":
            return self.send({"error": "forbidden"}, status=403)
        try:
            length = int(self.headers.get("content-length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= 4_000_000:
            return self.send({"error": "request too big"}, status=413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self.send({"error": "bad request"}, status=400)
        if not isinstance(body, dict):
            return self.send({"error": "bad request"}, status=400)
        if self.path == "/api/start":
            if classnote.recording():
                return self.send({"error": "already recording"}, status=409)
            subject = str(body.get("subject") or "class")[:60]
            recover_interrupted()   # a crashed recording must not be lost under the new one
            code = run_classnote("start", subject).wait(timeout=15)
            if code != 0 or not classnote.recording():
                work["error"] = ("The microphone could not be opened, so nothing is being "
                                 "recorded. Check that a microphone is connected and not "
                                 "used by another program, then press Start again.")
            else:
                work["error"] = None
            return self.send(state())
        if self.path.startswith("/api/cards/"):
            import cards
            text = lambda key: str(body.get(key) or "")  # noqa: E731
            try:
                if self.path == "/api/cards/add":
                    return self.send({"card": cards.make_card(
                        text("subject"), text("front"), text("back"), text("example"),
                        text("translation"))})
                if self.path == "/api/cards/update":
                    card = cards.update_card(text("id"), body.get("fields") or {})
                    return self.send({"card": card} if card else {"error": "no such card"},
                                     status=200 if card else 404)
                if self.path == "/api/cards/fill":   # one AI call, a few seconds; saves nothing
                    return self.send({"suggestion": cards.fill(text("front"), text("subject"))})
                if self.path == "/api/cards/fill_many":
                    terms = body.get("terms") or []
                    return self.send(cards.fill_many([str(t) for t in terms][:100],
                                                     text("subject")))
                if self.path == "/api/cards/import_vocab":
                    fronts = body.get("fronts")
                    return self.send(cards.import_vocab(
                        text("subject") or None,
                        [str(f) for f in fronts] if isinstance(fronts, list) else None))
            except ValueError as exc:   # something the student can fix: say what
                return self.send({"error": str(exc)}, status=400)
            except Exception as exc:  # noqa: BLE001 — the AI side: timeouts, logged out, off
                return self.send({"error": f"The AI could not help right now: {exc}"},
                                 status=502)
        if self.path.startswith("/api/study/"):
            import study
            if self.path == "/api/study/make":
                if work["study"]["busy"]:
                    return self.send({"error": "already making a guide"}, status=409)
                start_study_guide(str(body.get("subject") or ""),
                                  str(body.get("exam_date") or "")[:10],
                                  str(body.get("focus") or "")[:300])
                return self.send({"work": work["study"]})
            if self.path == "/api/study/pack":
                class_id = str(body.get("class_id") or "")
                if brain.recording_folder(class_id, classnote.CLASSES) is None:
                    return self.send({"error": "no such recording"}, status=404)
                with pack_lock:
                    if work["pack"]["busy"]:
                        return self.send({"error": "Already making a study pack."}, status=409)
                    if not (classnote.CLASSES / class_id / "summary.md").exists():
                        return self.send({"error": "This class has no notes yet."}, status=400)
                    start_pack(class_id)
                return self.send({"work": work["pack"]})
            if self.path == "/api/study/grade":
                return self.send({"card": study.grade(str(body.get("id")), bool(body.get("knew")))})
            if self.path == "/api/study/delete_card":
                return self.send({"ok": study.delete_card(str(body.get("id")))})
            if self.path == "/api/study/attempt":
                try:
                    attempt = study.save_attempt(str(body.get("id") or ""), body.get("score", 0),
                                                 body.get("total", 0), body.get("wrong") or [])
                except (ValueError, TypeError):
                    attempt = None
                return self.send({"attempt": attempt} if attempt else {"error": "no such test"},
                                 status=200 if attempt else 404)
        if self.path == "/api/control":   # edit / delete what the app remembers
            import control
            action, arg = str(body.get("action") or ""), body
            done = {
                "edit_person": lambda: control.edit_person(arg["id"], arg.get("name"),
                                                           arg.get("about"), arg.get("role")),
                "delete_person": lambda: control.delete_person(arg["id"]),
                "delete_fact": lambda: control.delete_fact(arg["id"], int(arg["index"])),
                "thread_status": lambda: control.set_thread_status(arg["id"], arg["status"]),
                "delete_thread": lambda: control.delete_thread(arg["id"]),
                "delete_task": lambda: control.delete_task(arg["key"]),
                "set_subject": lambda: control.set_subject(Path(str(arg["class_id"])).name,
                                                           str(arg.get("subject") or "")),
                "merge_people": lambda: control.merge_people(str(arg["keep"]),
                                                             str(arg["other"])),
                "promise_done": lambda: control.promise_done(str(arg["key"]),
                                                             arg.get("done", True)),
                "delete_promise": lambda: control.delete_promise(str(arg["key"])),
                "forget_recording": lambda: control.forget_recording(
                    Path(str(arg["class_id"])).name),
            }.get(action)
            if not done:
                return self.send({"error": "unknown action"}, status=400)
            return self.send({**state(), "ok": bool(done())})
        if self.path in ("/api/fixword", "/api/lesson"):
            import learning
            folder = brain.recording_folder(body.get("class_id"), classnote.CLASSES)
            if folder is None:
                return self.send({"error": "no such recording"}, status=404)
            if self.path == "/api/fixword":
                heard = str(body.get("heard") or "").strip()[:80]
                meant = str(body.get("meant") or "").strip()[:80]
                count = learning.fix_transcript(folder / "transcript.txt", heard, meant)
                learning.add_word(heard, meant, folder.name, by_user=True)
                return self.send({**state(), "fixed": count})
            learning.add_lesson(str(body.get("text") or ""), folder.name)
            if brain.settings()["ai"] != "off" and not work["summarizing"]:
                start_summary(folder.name)   # redo this summary with the lesson
            return self.send(state())
        if self.path == "/api/ai/test":   # one tiny message through the chosen AI, ~5-60 s
            result = brain.check_ai(str(body.get("mode") or "") or None)
            work["ai_check"] = {**result, "at": time.time()}
            return self.send(result)
        if self.path == "/api/settings":
            work["ai_check"] = None   # the old result belongs to the old AI
            brain.save_settings(body)
            return self.send(state())
        if self.path == "/api/names":
            (ROOT / "names.txt").write_text(str(body.get("names") or "")[:8000].strip() + "\n")
            return self.send({"ok": True})
        if self.path == "/api/summarize":
            folder = brain.recording_folder(body.get("id"), classnote.CLASSES)
            if folder is None or not (folder / "transcript.txt").exists():
                return self.send({"error": "no text for that recording yet"}, status=409)
            if "(No speech was heard" in (folder / "transcript.txt").read_text(errors="replace"):
                return self.send({"error": "no speech was heard in this recording"}, status=409)
            if work["summarizing"] or work["rebuilding"]:
                return self.send({"error": "already summarizing"}, status=409)
            start_summary(folder.name)
            return self.send(state())
        if self.path == "/api/ask":
            files = [Path(str(f)).name for f in (body.get("files") or [])][:4]
            question = str(body.get("question") or "").strip()[:500] or (
                "Help me with this: explain it, and solve it step by step." if files else "")
            if not question:
                return self.send({"error": "empty question"}, status=400)
            if work["ask"]["busy"]:
                return self.send({"error": "still answering the last question"}, status=409)
            start_ask(question, files, bool(body.get("voice")))
            return self.send(state())
        if self.path == "/api/mark":   # ⭐ during a recording: "this part matters"
            rec = classnote.recording()
            if not rec:
                return self.send({"error": "not recording"}, status=409)
            marks_file = Path(rec["folder"]) / "marks.json"
            try:
                marks = json.loads(marks_file.read_text())
            except (OSError, ValueError):
                marks = []
            at = round(time.time() - rec["started"], 1)
            marks.append({"at": at})
            marks_file.write_text(json.dumps(marks) + "\n")
            return self.send({**state(), "marked": at})
        if self.path == "/api/backup":   # "Back up now" in the app
            def run_backup():
                import backup
                work["backup"] = "running"
                try:
                    backup.run()
                finally:
                    work["backup"] = ""
            if not work.get("backup"):
                threading.Thread(target=run_backup, daemon=True).start()
            work["backup"] = "running"
            return self.send(state())
        if self.path == "/api/warm":   # the Ask tab was opened: get the free model ready
            threading.Thread(target=brain.warm_up, daemon=True).start()
            return self.send({"ok": True})
        if self.path == "/api/asks/clear":
            if work["ask"]["busy"]:   # the answer would land in the new chat when it ends
                return self.send({"error": "An answer is still being written — start a new "
                                           "chat when it's done."}, status=409)
            if brain.ASKS.exists():
                brain.ASKS.unlink()
            checkme.drop()   # a question nobody answered goes with the old chat
            work["ask"] = {"busy": False, "question": "", "answer": "", "step": ""}
            return self.send(state())
        if self.path == "/api/rebuild":
            if work["summarizing"] or work["rebuilding"]:
                return self.send({"error": "already summarizing"}, status=409)
            start_rebuild()
            return self.send(state())
        if self.path == "/api/stop":
            if not classnote.recording():
                return self.send({"error": "not recording"}, status=409)
            folder = Path(classnote.recording()["folder"])
            if folder.name in processing:   # a second Stop (tray, voice) must not queue twice
                return self.send({"error": "already stopping"}, status=409)
            processing.append(folder.name)
            if transcribing() or waiting:   # one transcription at a time: this one queues
                waiting.append(folder.name)
                try:
                    run_classnote("stop", "--later").wait(timeout=15)
                except subprocess.TimeoutExpired:
                    pass   # (cmd_stop itself waits at most 5 s) the queue must still run
                job = None
            else:
                job = run_classnote("stop")
                jobs.append(job)
            threading.Thread(target=summarize_when_ready, args=(job, folder),
                             daemon=True).start()
            time.sleep(1.5)
            return self.send(state())
        self.send({"error": "not found"}, status=404)


if __name__ == "__main__":
    import os
    os.umask(0o077)   # recordings, notes and keys: readable only by you, also on shared PCs
    print(f"class-notes page: http://localhost:{PORT}")
    threading.Thread(target=long_recording_reminder, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
