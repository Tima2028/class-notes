#!/usr/bin/env bash
# Class Notes - installer for macOS (Apple silicon and Intel, macOS 12 or newer).
#
# Easiest: double-click "Install Class Notes.command" (it runs this file).
# Or in Terminal:  bash install-mac.sh
#   --uninstall   remove the app from Applications (your recordings and notes stay)
#
# What it does: finds Python 3.10+ (installs it with Homebrew, or from python.org, if there
# is none), copies the app to ~/ClassNotes, installs its packages into a private .venv
# folder there, puts "Class Notes" in ~/Applications, and opens it.
set -euo pipefail

TARGET="$HOME/ClassNotes"
APP="$HOME/Applications/Class Notes.app"
ZIP="https://github.com/Tima2028/class-notes/archive/refs/heads/main.zip"
PY_PKG="https://www.python.org/ftp/python/3.12.8/python-3.12.8-macos11.pkg"

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || fail "This installer is for macOS. On Linux use install.sh."

if [ "${1:-}" = "--uninstall" ]; then
  rm -rf "$APP"
  echo "Removed Class Notes from Applications. Your recordings and notes are still in $TARGET."
  echo "To delete everything: rm -rf \"$TARGET\""
  exit 0
fi

# ---- 1. the app's files ----------------------------------------------------------------------
say "1/4  Getting Class Notes..."
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$HERE" ] && [ -f "$HERE/app.py" ]; then
  SOURCE="$HERE"
else   # run as a one-liner from the internet: download the app
  TMP="$(mktemp -d)"
  curl -fsSL "$ZIP" -o "$TMP/app.zip"
  unzip -q "$TMP/app.zip" -d "$TMP"
  SOURCE="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -1)"
fi
mkdir -p "$TARGET"
if [ "$(cd "$SOURCE" && pwd)" != "$(cd "$TARGET" && pwd)" ]; then
  # only the app's own files; recordings, notes and settings already in $TARGET stay
  rsync -a --exclude .git --exclude .venv "$SOURCE/" "$TARGET/"
fi
echo "OK  ($TARGET)"

# ---- 2. Python -------------------------------------------------------------------------------
say "2/4  Checking Python..."
find_python() {
  for p in python3.12 python3.13 python3.11 python3.10 \
           /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 \
           /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 python3; do
    if command -v "$p" >/dev/null 2>&1 &&
       "$p" -c 'import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] < (3, 14) else 1)' 2>/dev/null; then
      command -v "$p"; return 0
    fi
  done
  return 1
}
PY="$(find_python || true)"
if [ -z "$PY" ]; then
  if command -v brew >/dev/null 2>&1; then
    echo "Installing Python 3.12 with Homebrew..."
    brew install python@3.12
  else
    echo "Installing Python 3.12 from python.org (it asks for your Mac password)..."
    curl -fsSL "$PY_PKG" -o /tmp/class-notes-python.pkg
    sudo installer -pkg /tmp/class-notes-python.pkg -target /
  fi
  PY="$(find_python || true)"
  [ -n "$PY" ] || fail "Python did not install. Install Python 3.12 from https://www.python.org/downloads/ and run this again."
fi
echo "OK  ($PY)"

# ---- 3. packages (only inside ~/ClassNotes/.venv) ----------------------------------------------
say "3/4  Installing the app's packages (about 250 MB, only the first time)..."
[ -x "$TARGET/.venv/bin/python" ] || "$PY" -m venv "$TARGET/.venv"
"$TARGET/.venv/bin/python" -m pip install --quiet --upgrade pip
"$TARGET/.venv/bin/python" -m pip install --quiet -r "$TARGET/requirements.txt" ||
  fail "Installing the packages failed (see above). Check the internet connection and run this again."
echo "OK"

# ---- 4. the app in Applications -----------------------------------------------------------------
say "4/4  Adding Class Notes to Applications..."
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$TARGET/icon.icns" "$APP/Contents/Resources/icon.icns"
cat > "$APP/Contents/MacOS/Class Notes" <<EOF
#!/bin/bash
cd "$TARGET"
exec "$TARGET/.venv/bin/python" "$TARGET/app.py"
EOF
chmod +x "$APP/Contents/MacOS/Class Notes"
cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Class Notes</string>
  <key>CFBundleDisplayName</key><string>Class Notes</string>
  <key>CFBundleIdentifier</key><string>io.github.tima2028.classnotes</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>Class Notes</string>
  <key>CFBundleIconFile</key><string>icon.icns</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Class Notes records your classes so it can turn them into text and notes.</string>
</dict>
</plist>
EOF
echo "OK"

say "Done! Class Notes is opening. Next time, open it from Applications or Launchpad."
echo "The first recording also downloads the speech-to-text model once (about 500 MB)."
echo "When macOS asks whether Class Notes may use the microphone, click Allow."
[ -n "${CLASSNOTES_NO_START:-}" ] || open "$APP"   # automatic checks: install only
