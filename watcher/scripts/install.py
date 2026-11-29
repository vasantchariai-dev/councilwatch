"""Set up (or remove) the watcher's daily schedule with launchd. Used by `make install` and `make uninstall`.

Writes four files to ~/Library/LaunchAgents and loads them:
  fetch   every day at 05:30    read    every day at 06:15
  digest  Mondays at 07:00      health  every day at 08:00
launchd runs a job that was missed while the Mac was asleep as soon as it wakes.
"""
from __future__ import annotations

import datetime as dt
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = Path.home() / "Library" / "LaunchAgents"
LOGS = Path.home() / "Library" / "Logs" / "watcher"
LABEL = "uk.org.cpc.council-watcher.{}"
SCHEDULE = {
    "fetch": {"Hour": 5, "Minute": 30},
    "read": {"Hour": 6, "Minute": 15},
    "digest": {"Weekday": 1, "Hour": 7, "Minute": 0},
    "health": {"Hour": 8, "Minute": 0},
}


def launchctl(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/launchctl", *args], capture_output=True, text=True)


def install() -> int:
    python = ROOT / ".venv" / "bin" / "python"
    if not python.exists():
        print("The watcher's Python isn't set up (.venv is missing). See SETUP.md.")
        return 1
    AGENTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    (ROOT / "state").mkdir(exist_ok=True)
    domain = f"gui/{os.getuid()}"
    for job, when in SCHEDULE.items():
        label = LABEL.format(job)
        path = AGENTS / f"{label}.plist"
        plist = {"Label": label,
                 "ProgramArguments": [str(python), str(ROOT / "scripts" / "job.py"), job],
                 "WorkingDirectory": str(ROOT),
                 "StartCalendarInterval": when,
                 "StandardOutPath": str(LOGS / "launchd.log"),
                 "StandardErrorPath": str(LOGS / "launchd.log"),
                 "ProcessType": "Background",
                 "LowPriorityIO": True}
        launchctl("bootout", domain, str(path))          # replace any earlier version
        path.write_bytes(plistlib.dumps(plist))
        r = launchctl("bootstrap", domain, str(path))
        print(f"  {job:<7} {'installed' if r.returncode == 0 else 'FAILED: ' + r.stderr.strip()}")
    contact = os.environ.get("WATCHER_CONTACT_EMAIL", "").strip()
    local = ROOT / "config" / "local.env"
    if contact and not local.exists():
        local.write_text(f"WATCHER_CONTACT_EMAIL={contact}\n")
        print("  saved the contact address for the scheduled jobs in config/local.env (not put in the repo)")
    marker = ROOT / "state" / "installed"
    if not marker.exists():
        marker.write_text(dt.datetime.now().isoformat(timespec="seconds"))
    print("Done. `make status` shows each job's last run.")
    return 0


def uninstall() -> int:
    domain = f"gui/{os.getuid()}"
    for job in SCHEDULE:
        path = AGENTS / f"{LABEL.format(job)}.plist"
        launchctl("bootout", domain, str(path))
        if path.exists():
            path.unlink()
        print(f"  {job:<7} removed")
    (ROOT / "state" / "installed").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(uninstall() if sys.argv[1:] == ["--uninstall"] else install())
