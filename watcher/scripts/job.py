"""Run one scheduled job: its steps in order, with a log and a status record (WATCHER.md section 8).

launchd starts this at the set times (see scripts/install.py). You can also run a job by hand:
  .venv/bin/python scripts/job.py fetch|read|digest|health

Logs: ~/Library/Logs/watcher/<job>.log, started afresh each week (last week's kept as <job>.log.1).
Status: state/<job>.json (when it last ran, how long it took, whether every step worked).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
LOGS = Path.home() / "Library" / "Logs" / "watcher"
STATE = ROOT / "state"

JOBS = {
    # Each step runs even if the one before failed; the job counts as failed if any step did.
    "fetch": [["scripts/refresh_watch_terms.py", "--scheduled"], ["scripts/fetch.py"], ["scripts/scan_tier2.py"]],
    "read-night": [["scripts/read.py"]],                    # 01:00; no alert, so the day's one alert comes after the morning read
    "read": [["scripts/read.py"], ["scripts/alert.py", "--send"]],
    "read-weekend": [["scripts/read.py", "--backlog-only"]],   # Sat and Sun 14:00, only while a backlog boost is on
    "digest": [["scripts/map_updates.py"], ["scripts/digest.py", "--send"]],   # updates first, so the digest can say where they are
    "health": [["scripts/health.py"]],
}
# Jobs that use Claude or send email. While config/settings.json has "pause": {"until": "YYYY-MM-DD"} and today
# is before that date, they log that they're paused and stop. Fetching carries on (it uses no Claude), so
# nothing is missed: the papers wait and are read, a capped amount per run, once the pause ends.
PAUSABLE = {"read-night", "read", "read-weekend", "digest"}


def paused_until() -> str:
    try:
        until = json.loads((ROOT / "config" / "settings.json").read_text()).get("pause", {}).get("until", "")
    except (OSError, ValueError):
        return ""
    return until if until and dt.date.today().isoformat() < until else ""


TIMEOUTS = {"fetch": 3 * 3600, "read-night": 4 * 3600, "read": 4 * 3600, "read-weekend": 4 * 3600, "digest": 3600, "health": 600}


def environment() -> dict:
    """launchd starts jobs with almost no settings, so add what the steps need."""
    env = dict(os.environ)
    home = Path.home()
    env["PATH"] = ":".join([str(home / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin",
                            "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    env.setdefault("LANG", "en_GB.UTF-8")
    env["PYTHONUNBUFFERED"] = "1"
    local = ROOT / "config" / "local.env"            # e.g. WATCHER_CONTACT_EMAIL=...; stays on this Mac
    if local.exists():
        for line in local.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"'))
    return env


def open_log(job: str):
    LOGS.mkdir(parents=True, exist_ok=True)
    path = LOGS / f"{job}.log"
    if path.exists():
        st = path.stat()
        born = getattr(st, "st_birthtime", st.st_mtime)
        if time.time() - born > 7 * 86400:            # weekly rotation
            path.replace(LOGS / f"{job}.log.1")
    return path.open("a", encoding="utf-8")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in JOBS:
        print(f"Usage: job.py {'|'.join(JOBS)}")
        return 2
    job = sys.argv[1]
    STATE.mkdir(exist_ok=True)
    started = dt.datetime.now()
    status = {"job": job, "started": started.isoformat(timespec="seconds"), "finished": None, "ok": None, "steps": []}
    (STATE / f"{job}.json").write_text(json.dumps(status, indent=2))
    until = paused_until() if job in PAUSABLE else ""
    if until:
        with open_log(job) as log:
            log.write(f"===== {job} paused until {until} ({status['started']}): nothing read or sent =====\n")
        status.update(finished=dt.datetime.now().isoformat(timespec="seconds"), ok=True, paused_until=until)
        (STATE / f"{job}.json").write_text(json.dumps(status, indent=2))
        return 0
    env = environment()
    deadline = time.monotonic() + TIMEOUTS[job]
    with open_log(job) as log:
        log.write(f"\n===== {job} started {status['started']} =====\n")
        log.flush()
        for step in JOBS[job]:
            t0 = time.monotonic()
            left = max(60, deadline - time.monotonic())
            try:
                rc = subprocess.run([PY, *step], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=left).returncode
            except subprocess.TimeoutExpired:
                rc = "timed out"
            except Exception as e:                    # noqa: BLE001 - record any failure to start
                rc = f"couldn't start: {e}"
            status["steps"].append({"step": " ".join(step), "result": rc, "seconds": round(time.monotonic() - t0)})
            log.write(f"----- {' '.join(step)}: {'ok' if rc == 0 else rc} -----\n")
            log.flush()
        status["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        status["ok"] = all(s["result"] == 0 for s in status["steps"])
        log.write(f"===== {job} {'finished' if status['ok'] else 'FAILED'} {status['finished']} =====\n")
    (STATE / f"{job}.json").write_text(json.dumps(status, indent=2))
    return 0 if status["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
