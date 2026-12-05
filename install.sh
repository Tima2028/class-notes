#!/usr/bin/env bash
# Class Notes — install in one step.
#
#   ./install.sh               install (or update) and open the app
#   ./install.sh --full        also the extras: Claude API mode, speaker labels, voice chat
#   ./install.sh --uninstall   remove the service and the menu entry (your notes stay)
#
# What it does, in order: checks the system tools (and offers to install the missing ones),
# makes a private Python folder (.venv) with the app's packages, starts the background
# service, adds "Class Notes" to your app menu, and opens the app.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$DIR/.venv/bin/python"
UNIT="$HOME/.config/systemd/user/class-notes.service"
DESKTOP="$HOME/.local/share/applications/class-notes.desktop"
FULL=0

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

for arg in "$@"; do
  case "$arg" in
    --full) FULL=1 ;;
    --uninstall)
      systemctl --user disable --now class-notes 2>/dev/null || true
      rm -f "$UNIT" "$DESKTOP"
      systemctl --user daemon-reload 2>/dev/null || true
      echo "Removed the service and the menu entry. Your recordings and notes are still in $DIR."
      echo "To delete everything: rm -rf \"$DIR\""
      exit 0 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) fail "Unknown option: $arg (try --help)" ;;
  esac
done

[ "$(uname -s)" = Linux ] || fail "This installer is for Linux. Windows: double-click \"Install Class Notes.bat\". macOS: double-click \"Install Class Notes.command\"."

# ---- 1. system tools ------------------------------------------------------------------
say "1/4  Checking system tools…"
missing=()
command -v python3   >/dev/null || missing+=(python3)
command -v ffmpeg    >/dev/null || missing+=(ffmpeg)
command -v pw-record >/dev/null || missing+=(pw-record)
python3 -c 'import venv, ensurepip' 2>/dev/null || missing+=(venv)
if [ ${#missing[@]} -gt 0 ]; then
  if   command -v apt-get >/dev/null; then cmd="sudo apt-get install -y python3 python3-venv ffmpeg pipewire-bin libnotify-bin"
  elif command -v dnf     >/dev/null; then cmd="sudo dnf install -y python3 ffmpeg-free pipewire-utils libnotify"
  elif command -v pacman  >/dev/null; then cmd="sudo pacman -S --needed python ffmpeg pipewire libnotify"
  elif command -v zypper  >/dev/null; then cmd="sudo zypper install -y python3 ffmpeg pipewire-tools libnotify-tools"
  else fail "Missing: ${missing[*]}. Install them with your package manager, then run this again."
  fi
  echo "Missing: ${missing[*]}"
  echo "This command installs them:  $cmd"
  read -r -p "Run it now? (it asks for your password) [Y/n] " answer
  case "${answer:-y}" in [Yy]*) $cmd ;; *) fail "Install them, then run ./install.sh again." ;; esac
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail "Python 3.10 or newer is needed."
echo "OK"

# ---- 2. Python packages (only inside $DIR/.venv) ----------------------------------------
say "2/4  Installing the app's Python packages (about 250 MB download, only the first time)…"
[ -x "$PY" ] || python3 -m venv "$DIR/.venv"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r "$DIR/requirements.txt"
if [ "$FULL" = 1 ]; then
  echo "…and the extras for the full app"
  "$PY" -m pip install --quiet -r "$DIR/requirements-full.txt"
fi
echo "OK"

# ---- 3. the background service ----------------------------------------------------------
say "3/4  Starting the background service…"
mkdir -p "$(dirname "$UNIT")"
if [ -f "$UNIT" ] && ! grep -q "$DIR/ui.py" "$UNIT"; then
  echo "Another Class Notes is already installed ($UNIT)."
  echo "Not touching it. To try this copy next to it, see \"Try a second copy\" in README.md."
else
  cat > "$UNIT" <<EOF
[Unit]
Description=Class Notes service (localhost:8790)
After=graphical-session.target

[Service]
ExecStart="$PY" "$DIR/ui.py"
Restart=on-failure
# a recording must survive a restart of the service
KillMode=process

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now class-notes >/dev/null 2>&1
  systemctl --user restart class-notes
  echo "OK"
fi

# ---- 4. app menu entry ------------------------------------------------------------------
say "4/4  Adding Class Notes to your app menu…"
mkdir -p "$(dirname "$DESKTOP")"
if [ -f "$DESKTOP" ] && ! grep -q "$DIR/app.py" "$DESKTOP"; then
  echo "A Class Notes menu entry for another copy exists already: not touching it."
else
  cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Class Notes
Comment=Record your classes and get study notes
Exec="$PY" "$DIR/app.py"
Icon=$DIR/icon.svg
Terminal=false
Categories=Education;Office;
EOF
  echo "OK"
fi

say "Done! Class Notes is opening. Next time, find it in your app menu."
echo "The first recording also downloads the speech-to-text model once (about 500 MB)."
echo "AI notes: in the app, pick an AI at the bottom left (see \"AI modes\" in README.md)."
nohup "$PY" "$DIR/app.py" >/dev/null 2>&1 &
