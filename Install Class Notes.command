#!/bin/bash
# Class Notes for macOS: double-click this file to install (or update) the app.
# (If macOS says it can't be opened: right-click it → Open → Open.)
cd "$(dirname "$0")"
if [ -f install-mac.sh ]; then
  bash install-mac.sh "$@"
else
  curl -fsSL https://raw.githubusercontent.com/Tima2028/class-notes/main/install-mac.sh | bash
fi
echo
read -r -p "Press Enter to close this window."
