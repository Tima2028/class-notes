#!/usr/bin/env python3
"""Back up recordings and notes, so losing or breaking the laptop doesn't lose a year of classes.

Two kinds, both run by the daily timer (class-notes-backup.timer) or "Back up now" in the app:

1. Notes snapshot (always): every summary, transcript, people, situations, tasks, study cards
   and settings — everything except the audio — packed into one small .tar.gz in
   ~/.local/share/class-notes/backups/. The newest 14 are kept. Protects against a mistaken
   delete or a bad re-summary.
2. Copy to another computer (when "backup_to" is set in settings.json, e.g.
   "you@192.168.1.20", and that computer answers over SSH): every new or changed file,
   audio included, is sent into ~/ClassNotesBackup there. Works with a Windows PC too
   (Windows 10+ has ssh and tar). Files already sent are remembered in .backup-state.json.

    python3 backup.py          run both
    python3 backup.py status   show the last result
    python3 backup.py list     the notes snapshots you have
    python3 backup.py restore [2026-10-07]   unpack one into restored-<date>/ (never overwrites)
"""
import json
import subprocess
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SNAPSHOTS = Path.home() / ".local" / "share" / "class-notes" / "backups"
STATE = ROOT / ".backup-state.json"
KEEP = 14
FILES = ("people.json", "threads.json", "tasks.json", "names.txt", "learned.json", "asks.json",
         "settings.json", "chat_events.json")
FOLDERS = ("classes", "study")
AUDIO = (".ogg", ".wav")


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    STATE.write_text(json.dumps(state, indent=1) + "\n")


def private_files(with_audio):
    for name in FILES:
        if (ROOT / name).is_file():
            yield ROOT / name
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*")) if (ROOT / folder).exists() else []:
            if not path.is_file() or path.is_symlink():
                continue
            if path.name == "audio.wav":   # still being recorded or transcribed
                continue
            if not with_audio and path.suffix in AUDIO:
                continue
            yield path


def snapshot():
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    target = SNAPSHOTS / f"notes-{time.strftime('%Y-%m-%d_%H%M')}.tar.gz"
    count = 0
    with tarfile.open(target, "w:gz") as archive:
        for path in private_files(with_audio=False):
            archive.add(path, arcname=str(path.relative_to(ROOT)))
            count += 1
    target.chmod(0o600)   # notes about real people: only this user may read them
    for old in sorted(SNAPSHOTS.glob("notes-*.tar.gz"))[:-KEEP]:
        old.unlink()
    return f"notes snapshot: {count} files, {target.stat().st_size // 1024} KB"


def settings():
    try:
        return json.loads((ROOT / "settings.json").read_text())
    except (OSError, ValueError):
        return {}


def copy_away(state):
    host = str(settings().get("backup_to") or "").strip()
    if not host:
        return "copy to another computer: not set up (Options → Back up to my PC)"
    if host.startswith("-") or " " in host:
        return f"copy to another computer: \"{host}\" is not a valid address"
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "--", host]
    if subprocess.run(ssh + ["echo ok"], capture_output=True, timeout=30).returncode != 0:
        return f"copy to {host}: not reachable now, will try again tomorrow"
    sent = state.setdefault("sent", {})
    todo = [p for p in private_files(with_audio=True)
            if sent.get(str(p.relative_to(ROOT))) != [p.stat().st_size, int(p.stat().st_mtime)]]
    if not todo:
        return f"copy to {host}: already up to date"
    # one tar stream over ssh (Windows 10+ has tar too); mkdir fails harmlessly if it exists
    subprocess.run(ssh + ["mkdir ClassNotesBackup"], capture_output=True, timeout=30)
    pack = subprocess.Popen(["tar", "-cf", "-", "-C", str(ROOT),
                             *[str(p.relative_to(ROOT)) for p in todo]],
                            stdout=subprocess.PIPE)
    unpack = subprocess.run(ssh + ["tar -xf - -C ClassNotesBackup"],
                            stdin=pack.stdout, capture_output=True, timeout=3600)
    pack.wait()
    if unpack.returncode != 0 or pack.returncode != 0:
        detail = unpack.stderr.decode(errors="replace").strip()[-200:]
        return f"copy to {host}: failed ({detail or 'tar error'})"
    for path in todo:
        sent[str(path.relative_to(ROOT))] = [path.stat().st_size, int(path.stat().st_mtime)]
    size = sum(p.stat().st_size for p in todo) // (1024 * 1024)
    return f"copy to {host}: sent {len(todo)} files ({size} MB)"


def run():
    state = load_state()
    results = []
    for step in (snapshot, lambda: copy_away(state)):
        try:
            results.append(step())
        except Exception as exc:  # noqa: BLE001 — one failing step must not stop the other
            results.append(f"failed: {exc}")
    state["last"] = {"at": time.time(), "results": results}
    save_state(state)
    return results


def restore(name=None):
    """Unpack a notes snapshot into a NEW folder next to the app — never over current notes.
    Then copy back by hand only what you need (e.g. people.json)."""
    snaps = sorted(SNAPSHOTS.glob("notes-*.tar.gz"))
    if not snaps:
        return "No snapshots yet."
    chosen = next((s for s in snaps if name and name in s.name), None) if name else snaps[-1]
    if chosen is None:
        return "No snapshot matches that. Run: python3 backup.py list"
    target = ROOT / f"restored-{chosen.name[6:-7]}"
    target.mkdir(exist_ok=True)
    with tarfile.open(chosen) as archive:
        archive.extractall(target, filter="data")   # "data": no paths outside the folder
    return f"Unpacked {chosen.name} into {target}"


if __name__ == "__main__":
    if sys.argv[1:] == ["status"]:
        print(json.dumps(load_state().get("last", {}), indent=2))
    elif sys.argv[1:2] == ["list"]:
        print("\n".join(s.name for s in sorted(SNAPSHOTS.glob("notes-*.tar.gz"))))
    elif sys.argv[1:2] == ["restore"]:
        print(restore(sys.argv[2] if len(sys.argv) > 2 else None))
    else:
        print("\n".join(run()))
