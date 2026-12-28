#!/bin/bash
# Refresh the language card, push it if it changed, and update the Blood line counts. Run daily by launchd.
set -euo pipefail
cd "$(dirname "$0")"
git pull -q --rebase
python3 languages.py
if ! git diff --quiet -- '*.svg'; then
  git commit -qm "Update language card" -- '*.svg'
  git push -q
fi
python3 blood_label.py
