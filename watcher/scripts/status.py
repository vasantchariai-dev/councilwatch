"""`make status`: the last run of each scheduled job and how it went, plus whether the schedule is loaded."""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
JOBS = ["read-night", "fetch", "read", "read-weekend", "digest", "health"]
WHEN = {"read-night": "daily 01:00", "fetch": "daily 05:30", "read": "daily 06:15", "read-weekend": "Sat, Sun 14:00", "digest": "Mondays 07:00", "health": "daily 08:00"}


def main() -> None:
    loaded = subprocess.run(["/bin/launchctl", "print", f"gui/{os.getuid()}"], capture_output=True, text=True).stdout
    print(f"{'Job':<14}{'Runs':<15}{'Scheduled':<11}{'Last run':<20}{'Took':<8}Result")
    for job in JOBS:
        sched = "yes" if f"uk.org.cpc.council-watcher.{job}" in loaded else "NO"
        f = STATE / f"{job}.json"
        if not f.exists():
            print(f"{job:<14}{WHEN[job]:<15}{sched:<11}{'never':<20}")
            continue
        s = json.loads(f.read_text())
        start = dt.datetime.fromisoformat(s["started"])
        took = ""
        if s.get("finished"):
            took = f"{round((dt.datetime.fromisoformat(s['finished']) - start).total_seconds() / 60)} min"
        result = ("running (or stopped part-way)" if s.get("ok") is None else "ok" if s["ok"] else
                  "FAILED: " + ", ".join(f"{x['step'].split('/')[-1].split()[0]} ({x['result']})"
                                         for x in s["steps"] if x["result"] != 0))
        print(f"{job:<14}{WHEN[job]:<15}{sched:<11}{start:%a %d %b %H:%M}{'':<4}{took:<8}{result}")
    conn = sqlite3.connect(ROOT / "watcher.db")
    last = conn.execute("SELECT notes FROM runs WHERE job='read' AND notes IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    if last:
        print("\nLast read: " + last[0].splitlines()[0])
    print(f"Logs: ~/Library/Logs/watcher/")


if __name__ == "__main__":
    main()
