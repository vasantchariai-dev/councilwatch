"""Proposed updates for the regional intelligence map (WATCHER.md section 7.2, CLAUDE.md section 8).

For each verified finding about a tracked scheme (a decision or new money), and each possible new scheme,
write a proposed change to updates/YYYY-MM-DD-<region>.json. The files are committed on a branch named
watcher/YYYY-MM-DD and pushed. Never to main, and schemes.json is never touched: you review and merge.

The branch is made in a separate folder (a git "worktree"), so your own copy of the repo is left alone.
If the push fails (for example, git on this Mac can't sign in to GitHub), the branch stays on this Mac and
shows up in GitHub Desktop, where you can publish it.

Plain code: no AI. Nothing is guessed: no stages, locations or figures that the papers didn't state.

Usage (from the watcher folder):
  .venv/bin/python scripts/map_updates.py             write, commit and push
  .venv/bin/python scripts/map_updates.py --dry-run   show what would be written
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher.db import connect, now                            # noqa: E402
from watcher.digest import ROUTINE, Builder, nice_date, title_of  # noqa: E402
from watcher.sources import ROOT, load_settings                 # noqa: E402

PROJECT = ROOT.parent
WORKTREE = Path.home() / "Library" / "Application Support" / "council-watcher" / "map-branch"
SCHEMA = "CREATE TABLE IF NOT EXISTS map_log (finding_id TEXT PRIMARY KEY, file TEXT, branch TEXT, created TEXT)"


def git(*args, cwd=PROJECT, check=True) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")      # never sit waiting for a password
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=check, env=env,
                          timeout=300)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48]


def source_of(f) -> dict:
    return {"title": f"{f.body}, {nice_date(f.meeting_date, year=True)}: {title_of(f)}", "url": f.link}


def evidence_of(f) -> dict:
    return {"quote": f.quote, "page": f.page, "summary": f.summary, "finding_id": f.id}


def build(conn, settings) -> dict:
    """{region: {"patches": [...], "new": [...]}} from findings not yet proposed."""
    b = Builder(conn, settings)
    rows = conn.execute("SELECT * FROM findings WHERE status='verified' AND id NOT IN (SELECT finding_id FROM map_log)"
                        ).fetchall()
    found = [b._enrich(r) for r in rows]
    out: dict = {}
    # Patches: newest decision or money finding per scheme, only if newer than what the map already says.
    best: dict = {}
    for f in found:
        if ROUTINE.match(f.item or "") or not (f.kind == "decision" or f.money_m):
            continue
        for sid in f.schemes:
            cur = best.get(sid)
            if not cur or (f.meeting_date or "", f.kind == "decision", f.score) > \
                    (cur.meeting_date or "", cur.kind == "decision", cur.score):
                best[sid] = f
    for sid, f in best.items():
        info = b.scheme_info[sid]
        if (f.meeting_date or "") <= (info.get("status_date") or ""):
            continue
        changes = {"status": (f.decision or f.summary).strip(), "status_date": f.meeting_date}
        patch = {"id": sid, "changes": changes, "source": source_of(f), "evidence": evidence_of(f),
                 "note": "Proposed by the council papers watcher. Stage and value are not changed: check the "
                         "paper and update them by hand if needed."}
        if f.exempt_parts:
            patch["note"] += " Part of this item is exempt: record it in unknowns as exempt."
        out.setdefault(info["region"], {"patches": [], "new": []})["patches"].append(patch)
    # New schemes: one record per name per region, with only what the paper states.
    seen = set()
    existing = {s["name"].lower() for s in b.scheme_info.values()}
    for f in sorted(found, key=lambda f: -f.score):
        name = (f.new_scheme or "").strip()
        region = f.region or ""
        if not name or name.lower() in ("null", "none") or name.lower() in existing or (region, name.lower()) in seen:
            continue
        seen.add((region, name.lower()))
        out.setdefault(region, {"patches": [], "new": []})["new"].append({
            "id": f"{region}-{slug(name)}", "name": name, "region": region,
            "status": (f.decision or f.summary).strip(), "status_date": f.meeting_date,
            "sources": [source_of(f)], "confidence": "medium",
            "unknowns": "Spotted by the council papers watcher. Type, stage, value and location not yet checked.",
            "evidence": evidence_of(f)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test", action="store_true", help="make a watcher/test-<date> branch; don't push or record")
    args = ap.parse_args()
    conn = connect(ROOT / "watcher.db")
    conn.execute(SCHEMA)
    proposals = build(conn, load_settings())
    today = dt.date.today().isoformat()
    n_p = sum(len(v["patches"]) for v in proposals.values())
    n_n = sum(len(v["new"]) for v in proposals.values())
    print(f"{n_p} scheme updates and {n_n} possible new schemes, across {len(proposals)} regions.")
    if not proposals and not args.dry_run:
        (ROOT / "state").mkdir(exist_ok=True)
        (ROOT / "state" / "map_updates.json").write_text(json.dumps(
            {"date": today, "branch": None, "patches": 0, "new": 0, "pushed": False}, indent=2))
    if args.dry_run or not proposals:
        for region, v in proposals.items():
            print(f"  {region}: " + ", ".join([p["id"] for p in v["patches"]] + [f"NEW {n['name']}" for n in v["new"]]))
        return 0

    branch = f"watcher/{'test-' if args.test else ''}{today}"
    WORKTREE.parent.mkdir(parents=True, exist_ok=True)
    if WORKTREE.exists():
        git("worktree", "remove", "--force", str(WORKTREE), check=False)
    git("worktree", "prune", check=False)
    exists = git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False).returncode == 0
    git("worktree", "add", *([str(WORKTREE), branch] if exists else ["-b", branch, str(WORKTREE), "main"]))
    try:
        written = []
        for region, v in proposals.items():
            path = WORKTREE / "updates" / f"{today}-{region or 'local'}.json"
            path.parent.mkdir(exist_ok=True)
            doc = {"_meta": {"generated_by": "council papers watcher", "date": today, "region": region,
                             "how_to_review": "Each change has a source link and the quote it rests on. "
                                              "Merge the ones you agree with; nothing here is in schemes.json yet."},
                   "patches": v["patches"], "new": v["new"]}
            if path.exists():                      # a second run on the same day adds to the file
                old = json.loads(path.read_text())
                doc["patches"] = old.get("patches", []) + doc["patches"]
                doc["new"] = old.get("new", []) + doc["new"]
            path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
            written.append(path.relative_to(WORKTREE).as_posix())
        git("add", *written, cwd=WORKTREE)
        git("commit", "-m", f"Watcher: proposed map updates {today}\n\n{n_p} scheme updates, {n_n} possible new "
                            f"schemes. For review; not merged.", cwd=WORKTREE)
        if args.test:
            push, pushed = None, False
        else:
            push = git("push", "-u", "origin", f"refs/heads/{branch}:refs/heads/{branch}", cwd=WORKTREE, check=False)
            pushed = push.returncode == 0
    finally:
        git("worktree", "remove", "--force", str(WORKTREE), check=False)

    print(f"Committed on branch {branch}: {', '.join(written)}")
    if args.test:
        print("Test only: not pushed, nothing recorded.")
        return 0
    stamp = now()
    for region, v in proposals.items():
        for item in v["patches"] + v["new"]:
            conn.execute("INSERT OR IGNORE INTO map_log VALUES (?,?,?,?)",
                         (item["evidence"]["finding_id"], f"{today}-{region}", branch, stamp))
    # Scheme patches cover only the newest finding per scheme; mark the older ones as seen too.
    conn.execute("""INSERT OR IGNORE INTO map_log SELECT id, '', ?, ? FROM findings WHERE status='verified'
                    AND id NOT IN (SELECT finding_id FROM map_log)""", (branch, stamp))
    conn.commit()
    (ROOT / "state").mkdir(exist_ok=True)
    (ROOT / "state" / "map_updates.json").write_text(json.dumps(
        {"date": today, "branch": branch, "patches": n_p, "new": n_n, "pushed": pushed}, indent=2))
    print("Pushed to GitHub." if pushed else
          "Not pushed (git on this Mac can't sign in to GitHub): publish the branch from GitHub Desktop.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
