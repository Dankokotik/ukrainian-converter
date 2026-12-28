@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>nul || (
  echo ffmpeg not found. Run: winget install Gyan.FFmpeg
  echo Then open this file again.
  pause
  exit /b 1
)
if not exist .env (
  copy .env.example .env >nul
  notepad .env
)
if not exist .venv py -3 -m venv .venv
.venv\Scripts\python -m pip install -q -U -r requirements.txt
.venv\Scripts\python -m bot
pause
