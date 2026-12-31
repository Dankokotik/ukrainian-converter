#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! command -v ffmpeg >/dev/null; then
  echo "ffmpeg is required. Mac: brew install ffmpeg. Ubuntu: sudo apt install ffmpeg."
  exit 1
fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Paste the token from @BotFather into the .env file and run this again."
  exit 1
fi
[ -d .venv ] || python3 -m venv .venv || exit 1
.venv/bin/python -m pip install -q -U -r requirements.txt
exec .venv/bin/python -m bot
