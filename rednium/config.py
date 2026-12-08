"""Where Rednium keeps its data: ~/.rednium (or $REDNIUM_HOME).

  rednium.db         runs, attempts, targets, connections, goals, learned stats
  sites/*.yaml       browser site profiles (taught or detected)
  browser-profile/   the browser's saved logins
  reports/           exported reports
"""
from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    p = Path(os.environ.get("REDNIUM_HOME") or (Path.home() / ".rednium"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return home() / "rednium.db"


def package_dir() -> Path:
    return Path(__file__).resolve().parent
