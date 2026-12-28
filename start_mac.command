#!/bin/bash
# AI Video Pro - One-Click macOS Local Launcher
set -e
cd "$(dirname "$0")"

echo "=========================================="
echo "  AI Video Pro - Starting Local Studio..."
echo "=========================================="

# Find Python 3.10+
PY_BIN=""
for cand in python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    PY_BIN="$(command -v "$cand")"
    break
  fi
done

if [ -z "$PY_BIN" ]; then
  echo "ERROR: Python 3 is not installed. Download Python 3.12 from https://www.python.org/downloads/"
  read -p "Press Enter to close..."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[1/3] Creating local Python virtual environment (.venv)..."
  "$PY_BIN" -m venv .venv
fi

echo "[2/3] Checking & installing required packages..."
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt

# Symlink bundled imageio-ffmpeg binary into .venv/bin/ffmpeg for zero-setup FFmpeg
FFMPEG_SRC="$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')"
if [ -n "$FFMPEG_SRC" ] && [ -f "$FFMPEG_SRC" ] && [ ! -e ".venv/bin/ffmpeg" ]; then
  ln -sf "$FFMPEG_SRC" ".venv/bin/ffmpeg"
fi

export PATH="$(pwd)/.venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

echo "[3/3] Launching AI Video Pro at http://127.0.0.1:5001 ..."
(sleep 2 && open "http://127.0.0.1:5001") &
exec .venv/bin/flask --app main run --host 0.0.0.0 --port 5001
