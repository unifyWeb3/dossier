#!/usr/bin/env bash
# Render video/out/dossier.mp4. Voiceover: drop video/public/voiceover.mp3 (or .m4a); without it, captions only.
set -euo pipefail
cd "$(dirname "$0")/../video"
cp ../results/summary.json src/summary.json
VOICE=""; for f in voiceover.mp3 voiceover.m4a; do [ -f "public/$f" ] && VOICE="$f" && break; done
BROWSER="${BROWSER:-$(ls -d $HOME/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell | tail -1)}"
mkdir -p out
npx remotion render src/index.ts Dossier out/dossier.mp4 --browser-executable="$BROWSER" --concurrency=2 --props="{\"voice\":\"$VOICE\"}"
