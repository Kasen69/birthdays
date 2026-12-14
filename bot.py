"""Backward-compatible launcher for running the bot via `python bot.py`."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from birthday_bot.main import run  # noqa: E402

if __name__ == "__main__":
    run()
