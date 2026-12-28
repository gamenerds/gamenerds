#!/bin/bash
# Refresh the language card and push it if it changed. Run daily by launchd.
set -euo pipefail
cd "$(dirname "$0")"
git pull -q --rebase
python3 languages.py
git diff --quiet -- '*.svg' && exit 0
git commit -qm "Update language card" -- '*.svg'
git push -q
