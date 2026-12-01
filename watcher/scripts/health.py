"""Daily health check (WATCHER.md section 8). Emails a short warning if:
  - any job failed the last time it ran, or hasn't run when it should have;
  - no strategic body has returned anything for 3 days;
  - the last read stopped at the Claude plan's usage limit.
At most one warning email a day. Says nothing when all is well.

Usage: .venv/bin/python scripts/health.py [--dry-run]
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import mailer                       # noqa: E402
from watcher.sources import ROOT, load_settings  # noqa: E402

STATE = ROOT / "state"
# How long each job can go without running before it counts as missed.
EXPECTED = {"fetch": dt.timedelta(hours=26), "read-night": dt.timedelta(hours=26), "read": dt.timedelta(hours=26), "read-weekend": dt.timedelta(days=8), "digest": dt.timedelta(days=8)}
NAMES = {"fetch": "Fetching papers", "read-night": "Overnight reading", "read": "Reading papers", "read-weekend": "Weekend reading", "digest": "The weekly digest"}


def problems(now: dt.datetime) -> list:
    out = []
    installed = STATE / "installed"
    since = dt.datetime.fromisoformat(installed.read_text().strip()) if installed.exists() else None
    for job, gap in EXPECTED.items():
        f = STATE / f"{job}.json"
        if not f.exists():
            if since and now - since > gap:
                out.append(f"{NAMES[job]} hasn't run since the schedule was installed.")
            continue
        s = json.loads(f.read_text())
        started = dt.datetime.fromisoformat(s["started"])
        if s.get("ok") is False:
            bad = [f"{x['step'].split('/')[-1]} ({x['result']})" for x in s["steps"] if x["result"] != 0]
            out.append(f"{NAMES[job]} failed on {started:%d %b at %H:%M}: {', '.join(bad)}. "
                       f"See ~/Library/Logs/watcher/{job}.log")
        elif s.get("finished") is None and now - started > dt.timedelta(hours=5):
            out.append(f"{NAMES[job]} started {started:%d %b at %H:%M} and never finished.")
        elif now - started > gap:
            out.append(f"{NAMES[job]} last ran {started:%d %b at %H:%M}: it seems to have missed a run.")
    # The scheduled jobs run whatever code is in this folder. If GitHub Desktop has switched it to another
    # branch (it does when you open a pull request's branch), they run that branch's code instead of main's.
    try:
        branch = subprocess.run(["/usr/bin/git", "branch", "--show-current"], cwd=str(ROOT), capture_output=True,
                                text=True, timeout=30).stdout.strip()
        if branch and branch != "main":
            out.append(f"This folder is on the branch '{branch}', not main, so the jobs are running that branch's "
                       f"code. In GitHub Desktop, choose Current Branch > main.")
    except (OSError, subprocess.SubprocessError):
        pass
    conn = sqlite3.connect(ROOT / "watcher.db")
    last_ok = conn.execute("SELECT MAX(last_ok) FROM sources WHERE tier=1").fetchone()[0]
    if last_ok and now - dt.datetime.fromisoformat(last_ok) > dt.timedelta(days=3):
        out.append(f"No strategic body has returned anything since {dt.datetime.fromisoformat(last_ok):%d %b}.")
    note = conn.execute("SELECT started, notes FROM runs WHERE job='read' AND finished IS NOT NULL "
                        "ORDER BY id DESC LIMIT 1").fetchone()
    if note and note[1] and "USAGE LIMIT" in note[1] and now - dt.datetime.fromisoformat(note[0]) < dt.timedelta(hours=26):
        out.append("This morning's reading stopped at your Claude plan's usage limit; the rest carries over "
                   "and local council reads are cut back next run.")
    return out


def main() -> int:
    now = dt.datetime.now()
    found = problems(now)
    if not found:
        print("All well.")
        return 0
    text = "\n".join(f"- {p}" for p in found)
    print(text)
    if "--dry-run" in sys.argv:
        return 0
    sent_flag = STATE / "health_sent"
    if sent_flag.exists() and sent_flag.read_text().strip() == now.date().isoformat():
        print("A warning has already gone today.")
        return 0
    subject = "Council watcher: " + (found[0] if len(found) == 1 and len(found[0]) < 90 else f"{len(found)} problems")
    html = ("<div style=\"font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:1.45;color:#0b0c0c;\">"
            "<p>The council papers watcher needs a look:</p><ul>"
            + "".join(f"<li>{p}</li>" for p in found) + "</ul>"
            "<p style=\"color:#505a5f;font-size:14px;\">Run <code>make status</code> in the watcher folder for "
            "details.</p></div>")
    try:
        mailer.send(load_settings(), subject, "The council papers watcher needs a look:\n\n" + text, html,
                    mailer.recipients("alerts"))
    except mailer.MailNotSetUp as e:
        print(f"Not sent: {e}")
        return 1
    sent_flag.write_text(now.date().isoformat())
    return 0


if __name__ == "__main__":
    sys.exit(main())
