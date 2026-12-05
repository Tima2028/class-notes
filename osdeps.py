"""What differs between Linux, Windows and macOS, in one place.

Linux keeps its tried tools (pw-record, systemd-inhibit, notify-send, the systemd service).
Windows and macOS record with recorder.py (PortAudio through `sounddevice`), keep the
computer awake from inside the recorder (Windows) or with `caffeinate` (macOS), and the app
starts the background service itself.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

IS_LINUX = sys.platform.startswith("linux")
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
ROOT = Path(__file__).resolve().parent

if IS_WINDOWS:   # every Python the app starts reads and writes files as UTF-8 (notes in
    os.environ.setdefault("PYTHONUTF8", "1")   # Russian, emoji…), not the old Windows code page

if IS_WINDOWS:   # helpers (ffmpeg, the AI command…) must not flash a black console window
    _popen_init = subprocess.Popen.__init__

    def _no_console(self, *args, **kwargs):
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        _popen_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = _no_console


def ffmpeg():
    """The ffmpeg program: the system's, or the copy that comes with the imageio-ffmpeg
    package (installed on Windows and macOS, so nothing else has to be installed)."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"   # not found: the call fails with a clear "No such file" error


def venv_python(root=ROOT, windowless=False):
    """The app's own Python (.venv). windowless: pythonw.exe on Windows (no console)."""
    if IS_WINDOWS:
        return Path(root) / ".venv" / "Scripts" / ("pythonw.exe" if windowless else "python.exe")
    return Path(root) / ".venv" / "bin" / "python"


def detached():
    """Popen arguments for a process that lives on by itself (no console window on Windows)."""
    if IS_WINDOWS:
        flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
                 | subprocess.CREATE_NO_WINDOW)
        return {"creationflags": flags}
    return {"start_new_session": True}


def hidden():
    """Popen/run arguments for a short helper: no console window flashing on Windows."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}


def restart_hint():
    """What to tell the student when the background service is not answering."""
    if IS_LINUX:
        return "Run: systemctl --user restart class-notes"
    return "Close Class Notes completely (tray icon → Quit) and open it again."


# ---- recording --------------------------------------------------------------------------

def stop_flag(audio):
    return Path(str(audio) + ".stop")


def alive_flag(audio):
    return Path(str(audio) + ".alive")


def start_recorder(audio):
    """Start recording 16 kHz mono into `audio` (a .wav). Returns the Popen."""
    audio = Path(audio)
    if IS_LINUX:
        return subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1", str(audio)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
    stop_flag(audio).unlink(missing_ok=True)
    python = venv_python() if venv_python().exists() else Path(sys.executable)
    log = open(str(audio) + ".log", "w")   # why a recording failed, if it does
    return subprocess.Popen([str(python), str(ROOT / "recorder.py"), str(audio)],
                            stdout=log, stderr=subprocess.STDOUT, **detached())


def is_recorder(pid, audio=None):
    """True when our recorder is still running. Linux: the pid really is pw-record (a pid
    number alone can be reused after a reboot). Elsewhere: recorder.py touches
    <audio>.alive every second while it records."""
    if IS_LINUX:
        try:
            os.kill(pid, 0)
            return b"pw-record" in Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return False
    if not audio:
        return False
    try:
        return time.time() - alive_flag(audio).stat().st_mtime < 6
    except OSError:
        return False


def stop_recorder(pid, audio):
    """Ask the recorder to finish the file and quit."""
    if IS_LINUX:
        import signal
        os.kill(pid, signal.SIGINT)   # SIGINT lets pw-record finish the file header
        return
    stop_flag(audio).write_text("stop")


def keep_awake(pid):
    """Block sleep for as long as the recorder process lives (Windows: recorder.py does it)."""
    if IS_MAC and shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-i", "-s", "-w", str(pid)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return
    if not IS_LINUX:
        return
    wait = ["tail", f"--pid={pid}", "-f", "/dev/null"]
    for wrapper in (
        ["systemd-inhibit", "--what=sleep", "--mode=block", "--who=Class notes",
         "--why=Recording a class"],
        ["kde-inhibit", "--power"],  # tells Plasma too, so the battery icon shows it
    ):
        if shutil.which(wrapper[0]):
            subprocess.Popen(wrapper + wait, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)


def notify(text):
    """A desktop notification; silently nothing where there is no simple way."""
    try:
        if IS_LINUX and shutil.which("notify-send"):
            subprocess.run(["notify-send", "-a", "Class notes", "Class notes", text],
                           stderr=subprocess.DEVNULL, check=False, timeout=5)
        elif IS_MAC:
            safe = text.replace("\\", "").replace('"', "'")
            subprocess.run(["osascript", "-e", f'display notification "{safe}" with title "Class Notes"'],
                           stderr=subprocess.DEVNULL, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def free_mb():
    """Free memory in MB (10**6 when unknown: assume enough)."""
    try:
        if IS_LINUX:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
        elif IS_WINDOWS:
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("page_total", ctypes.c_ulonglong), ("page_avail", ctypes.c_ulonglong),
                            ("virt_total", ctypes.c_ulonglong), ("virt_avail", ctypes.c_ulonglong),
                            ("ext", ctypes.c_ulonglong)]
            status = Status()
            status.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return int(status.avail // 2**20)
    except (OSError, ValueError, AttributeError):
        pass
    return 10 ** 6


def make_link(link, target):
    """A folder link (Documents/Class Notes/<Subject>/<recording> → classes/<recording>).
    Windows: a directory junction (needs no admin rights). False when it cannot be made."""
    try:
        Path(link).symlink_to(target, target_is_directory=True)
        return True
    except OSError:
        if IS_WINDOWS:
            try:
                import _winapi
                _winapi.CreateJunction(str(target), str(link))
                return True
            except OSError:
                return False
        return False


def is_link(path):
    """A symlink, or a Windows directory junction (what make_link makes there)."""
    path = Path(path)
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def remove_link(path):
    """Remove a link made by make_link, never what it points to."""
    path = Path(path)
    if path.is_symlink():
        path.unlink()
    elif hasattr(path, "is_junction") and path.is_junction():
        os.rmdir(path)   # removes only the junction itself
