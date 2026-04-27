#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if ! command -v smartctl >/dev/null 2>&1; then
  echo "smartctl not found. Installing smartmontools via Homebrew..."
  brew install smartmontools
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt

echo
echo "Setup done."
echo "Run:  sudo ./ssd-check.py"
echo "  or: sudo ./ssd-check.py /dev/diskN"
