"""Automatic check of an INSTALLED copy of Class Notes on a fresh computer (GitHub's Windows
and macOS machines run it; see .github/workflows/check.yml).

    <installed folder>/.venv/.../python tools/check_install.py <report folder> [speech audio]

Starts the background service the way the app does, measures how fast it answers, checks
the per-system helpers (ffmpeg, folder links, memory, notifications), tries Start recording
(those machines have no microphone: it must fail with a clear message, not hang), and, given
an audio file with speech, turns it into text with the real speech model. Writes
report.md + the service log into the report folder. Exit code 1 if something is broken.
Never use it on a computer with real classes: it adds a test recording to the library.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPORT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "check-report"
SPEECH = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
REPORT.mkdir(parents=True, exist_ok=True)
lines, broken = [], []


def say(ok, what, detail=""):
    mark = "OK " if ok else "BAD"
    lines.append(f"- {'✅' if ok else '❌'} **{what}** {detail}".rstrip())
    print(f"[{mark}] {what} {detail}", flush=True)
    if not ok:
        broken.append(what)


def post(path, body):
    import app
    req = urllib.request.Request(app.API + path, data=json.dumps(body).encode(), headers={
        "content-type": "application/json", "x-classnote": "1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def step(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 — every step is reported, the rest still run
        say(False, name, f"— crashed: {type(exc).__name__}: {exc}")


import osdeps  # noqa: E402

lines.append(f"# Class Notes install check — {sys.platform}, Python {sys.version.split()[0]}\n")
lines.append(f"Folder: `{ROOT}`\n")


def service():
    import app
    started = time.time()
    app.ensure_service()
    state = app.call("/api/state", timeout=5)
    say(True, "Background service starts", f"({time.time() - started:.1f} s)")
    times = []
    for _ in range(5):
        begin = time.time()
        app.call("/api/state", timeout=10)
        times.append(time.time() - begin)
    slow = max(times)
    say(slow < 0.5, "Service answers quickly", f"(slowest of 5: {slow * 1000:.0f} ms)")
    say(state.get("setup_done") is False, "Welcome setup will be shown on first start",
        f"(setup_done={state.get('setup_done')!r})")
    say(not state.get("recording"), "Not recording at start")


def helpers():
    ffmpeg = osdeps.ffmpeg()
    out = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=60)
    say(out.returncode == 0, "ffmpeg works", f"(`{ffmpeg}`)")
    base = Path(tempfile.mkdtemp())
    (base / "target").mkdir()
    (base / "target" / "file.txt").write_text("x")
    made = osdeps.make_link(base / "link", base / "target")
    say(made and osdeps.is_link(base / "link") and (base / "link" / "file.txt").exists(),
        "Folder links (Documents/Class Notes)")
    osdeps.remove_link(base / "link")
    say((base / "target" / "file.txt").exists() and not (base / "link").exists(),
        "Removing a link keeps the real files")
    free = osdeps.free_mb()
    say(0 < free < 10 ** 6, "Free memory is read", f"({free} MB)")
    osdeps.notify("Class Notes check")
    say(True, "Notification does not crash")
    import sounddevice
    try:
        devices = [d["name"] for d in sounddevice.query_devices() if d["max_input_channels"] > 0]
    except Exception as exc:  # noqa: BLE001
        devices = [f"(could not list: {exc})"]
    say(True, "Sound library loads", f"(microphones here: {devices or 'none'})")


def record():
    begin = time.time()
    state = post("/api/start", {"subject": "check"})
    took = time.time() - begin
    if state.get("recording"):
        time.sleep(4)
        state = post("/api/stop", {})
        say(True, "Start + Stop recording", f"(start took {took:.1f} s)")
    else:
        message = state.get("error") or ""
        say(bool(message) and took < 20, "No microphone → clear message, no hang",
            f"({took:.1f} s: “{message[:90]}”)")


def transcribe():
    if not SPEECH:
        lines.append("- ⏭ Speech-to-text skipped (no audio given)")
        return
    begin = time.time()
    done = subprocess.run([sys.executable, str(ROOT / "classnote.py"), "file", str(SPEECH),
                           "check"], capture_output=True, text=True, timeout=1800)
    (REPORT / "transcribe-output.txt").write_text(done.stdout + "\n" + done.stderr,
                                                  encoding="utf-8")
    texts = sorted((ROOT / "classes").glob("*_check*/transcript.txt"))
    text = texts[-1].read_text(encoding="utf-8") if texts else ""
    (REPORT / "transcript.txt").write_text(text, encoding="utf-8")
    words = [w for w in ("photosynthesis", "plants", "light", "oxygen") if w in text.lower()]
    say(done.returncode == 0 and len(words) >= 2, "Speech turned into text",
        f"({time.time() - begin:.0f} s, heard: {', '.join(words) or 'nothing expected'})")


for name, fn in (("Service", service), ("Helpers", helpers), ("Recording", record),
                 ("Speech to text", transcribe)):
    step(name, fn)

log = ROOT / ".service.log"
if log.exists():
    (REPORT / "service.log").write_text(log.read_text(encoding="utf-8", errors="replace"),
                                        encoding="utf-8")
lines.append("\n" + ("**Everything passed.**" if not broken else
                     f"**Broken: {', '.join(broken)}**"))
(REPORT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
sys.exit(1 if broken else 0)
