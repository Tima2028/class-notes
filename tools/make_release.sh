#!/usr/bin/env bash
# Build the three downloads for a GitHub release from the committed code (git archive:
# only tracked files, so no recordings, notes or settings can end up in them). Each one
# carries only its own installer.
#   tools/make_release.sh   ->  dist/ClassNotes-Windows.zip, ClassNotes-macOS.zip, ClassNotes-Linux.tar.gz
set -euo pipefail
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first."; exit 1; }
rm -rf dist && mkdir -p dist
dev=(':!tests' ':!tools' ':!docs' ':!.gitattributes' ':!.gitignore')
linux=(':!install.sh' ':!*.service' ':!*.timer')
win=(':!install-windows.ps1' ':!Install Class Notes.bat' ':!icon.ico')
mac=(':!install-mac.sh' ':!Install Class Notes.command' ':!icon.icns')
git archive --format=zip    --prefix="Class Notes/" -o dist/ClassNotes-Windows.zip HEAD -- . "${dev[@]}" "${linux[@]}" "${mac[@]}"
git archive --format=zip    --prefix="Class Notes/" -o dist/ClassNotes-macOS.zip   HEAD -- . "${dev[@]}" "${linux[@]}" "${win[@]}"
git archive --format=tar.gz --prefix="class-notes/" -o dist/ClassNotes-Linux.tar.gz HEAD -- . "${dev[@]}" "${win[@]}" "${mac[@]}"
ls -lh dist
