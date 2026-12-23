"""The weekly collection: switching it on and off on a Mac, and telling when one is overdue."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import settings
from .models import Run, utcnow

LABEL = "com.paperscraper.weekly"
DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]  # launchd counts from Sunday = 0
OVERDUE_DAYS = 8
# Mergers and closures first, then the papers, then national figures, then the summary of what changed.
STEPS = (["registry", "refresh"], ["run"], ["national"], ["digest"])


def supported() -> bool:
    return sys.platform == "darwin"


def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def job(day: int = 1, hour: int = 7) -> dict:
    """The launchd job. If the Mac is asleep at the time, launchd runs it at the next wake."""
    log = str(settings.LOG_DIR / "weekly.log")
    return {
        "Label": LABEL, "WorkingDirectory": str(settings.ROOT),
        "ProgramArguments": [sys.executable, "-m", "paperscraper.cli", "weekly"],
        "StartCalendarInterval": {"Weekday": day, "Hour": hour, "Minute": 0},
        "StandardOutPath": log, "StandardErrorPath": log, "ProcessType": "Background",
    }


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, check=False)


def _domain() -> str:
    return f"gui/{os.getuid()}"


def turn_on(day: int = 1, hour: int = 7) -> None:
    settings.ensure_dirs()
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _launchctl("bootout", f"{_domain()}/{LABEL}")  # replace an earlier schedule; fails harmlessly if there is none
    path.write_bytes(plistlib.dumps(job(day, hour)))
    done = _launchctl("bootstrap", _domain(), str(path))
    if done.returncode:
        path.unlink(missing_ok=True)
        raise RuntimeError(done.stderr.strip() or "macOS did not accept the schedule")


def turn_off() -> None:
    _launchctl("bootout", f"{_domain()}/{LABEL}")
    plist_path().unlink(missing_ok=True)


def status() -> dict | None:
    """When the weekly collection runs, or None if it is off. `here` is False if it belongs to another copy of the tool."""
    if not supported() or not plist_path().exists():
        return None
    if _launchctl("print", f"{_domain()}/{LABEL}").returncode:
        return None
    try:
        p = plistlib.loads(plist_path().read_bytes())
        when = p["StartCalendarInterval"]
        return {"day": DAYS[int(when.get("Weekday", 1)) % 7], "hour": int(when.get("Hour", 0)),
                "here": Path(p.get("WorkingDirectory", "")) == settings.ROOT}
    except Exception:
        return None


def last_full_run(session) -> datetime | None:
    """When a collection covering every organisation last finished (UTC)."""
    for r in session.query(Run).filter(Run.command == "run", Run.finished.isnot(None)).order_by(Run.finished.desc()).limit(50):
        if (r.summary or {}).get("full", True):  # runs recorded before this was noted are taken as full
            return r.finished
    return None


def days_overdue(session) -> int | None:
    """Days since the last full collection if that is longer than a week and a day, otherwise None."""
    last = last_full_run(session)
    days = (utcnow() - last).days if last else 0
    return days if days >= OVERDUE_DAYS else None


# ----------------------------------------------------------------------- one collection at a time --
def pid_file() -> Path:
    return settings.DATA_DIR / "dashboard-run.pid"


@contextmanager
def only_one():
    """Record this process where the dashboard looks for a run in progress. Raises RuntimeError if one is already going."""
    f = pid_file()
    try:
        pid, age = int(f.read_text()), time.time() - f.stat().st_mtime
    except (OSError, ValueError):
        pid, age = None, 0
    if pid and pid != os.getpid() and age < 12 * 3600 and sys.platform != "win32":  # an older file is a leftover
        try:
            os.kill(pid, 0)
            raise RuntimeError("another collection is already running")
        except (ProcessLookupError, PermissionError):  # finished, or the number now belongs to someone else's program
            pass
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(os.getpid()))
    try:
        yield
    finally:
        f.unlink(missing_ok=True)
