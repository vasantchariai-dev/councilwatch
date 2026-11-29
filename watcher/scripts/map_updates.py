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
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48].strip("-")


def source_of(f) -> dict:
    return {"title": f"{f.body}, {nice_date(f.meeting_date, year=True)}: {title_of(f)}", "url": f.link}


def evidence_of(f, summary: bool = True) -> dict:
    ev = {"quote": f.quote, "page": f.page if isinstance(f.page, int) and f.page > 0 else None, "finding_id": f.id}
    if summary:
        ev["summary"] = f.summary
    return ev


# What the map accepts (AGENT.md section 4, and scripts/updates-lib.ts in the map repository).
PATCHABLE = {"name", "aliases", "type", "themes", "value_gbp_m", "value_note", "funding", "stage", "status",
             "status_date", "unknowns", "lat", "lng", "loc_precision", "place", "confidence", "parent", "corridor"}
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NEW_ID = re.compile(r"^[a-z]+-[a-z0-9-]+$")
FILE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+\.json$")


def bare(name: str) -> str:
    """A name for comparing: lower case, without bracketed qualifiers like "(DfI)", spacing tidied."""
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", name.lower())).strip(" ,.-")


def _source_ok(src: dict) -> bool:
    return bool(src.get("title")) and str(src.get("url", "")).startswith(("http://", "https://"))


def _evidence_ok(ev: dict) -> bool:
    q = ev.get("quote") or ""
    return 0 < len(q) <= 400 and len(q.split()) <= 25 and (ev.get("page") is None or isinstance(ev["page"], int))


def problems_with_patch(p: dict, known_ids: set) -> list:
    out = []
    ch = p.get("changes") or {}
    if p.get("id") not in known_ids:
        out.append("unknown scheme id")
    if not ch:
        out.append("no changes")
    if set(ch) - PATCHABLE:
        out.append("changes a field the map doesn't allow: " + ", ".join(sorted(set(ch) - PATCHABLE)))
    if "status_date" in ch and not ISO.match(str(ch["status_date"])):
        out.append("status_date isn't a date")
    if not _source_ok(p.get("source") or {}):
        out.append("source needs a title and a web address")
    if not _evidence_ok(p.get("evidence") or {}):
        out.append("evidence quote missing or over 25 words")
    return out


def problems_with_new(n: dict, regions: set, taken_ids: set) -> list:
    out = []
    if n.get("region") not in regions:
        out.append("unknown region")
    if not NEW_ID.match(n.get("id", "")) or not n["id"].startswith(f"{n.get('region')}-"):
        out.append("id must be the region id, a hyphen, then lower-case letters, numbers and hyphens")
    if n.get("id") in taken_ids:
        out.append("id already exists")
    for k in ("name", "status", "unknowns"):
        if not str(n.get(k) or "").strip():
            out.append(f"no {k}")
    if not ISO.match(str(n.get("status_date") or "")):
        out.append("no meeting date")
    if not n.get("sources") or not all(_source_ok(x) for x in n["sources"]):
        out.append("source needs a title and a web address")
    if n.get("confidence") not in ("high", "medium", "low"):
        out.append("confidence must be high, medium or low")
    if not _evidence_ok(n.get("evidence") or {}):
        out.append("evidence quote missing or over 25 words")
    return out


def build(conn, settings, report: list = None) -> dict:
    """{region: {"patches": [...], "new": [...]}} from findings not yet proposed. Anything the map would
    refuse is left out and listed in `report`."""
    report = report if report is not None else []
    b = Builder(conn, settings)
    regions = set(b.regions)
    # Ids a patch may use: our data, plus watch terms that have a map scheme id.
    watch_ids = {k for k, t in b.watch_info.items() if t.get("scheme_id")}
    known_ids = set(b.scheme_info) | watch_ids
    rows = conn.execute("SELECT * FROM findings WHERE status='verified' AND id NOT IN (SELECT finding_id FROM map_log)"
                        ).fetchall()
    found = [b._enrich(r) for r in rows]
    out: dict = {}

    def add(region, kind, item):
        out.setdefault(region, {"patches": [], "new": []})[kind].append(item)

    # Patches: the newest decision or money finding per scheme. For our own schemes, only if newer than the
    # status we already hold; for watch-term schemes we don't hold a status, so the map shows was/now.
    best: dict = {}
    for f in found:
        if ROUTINE.match(f.item or "") or not (f.kind == "decision" or f.money_m) or not f.meeting_date:
            continue
        for sid in f.schemes + [w for w in f.watch if w in watch_ids]:
            cur = best.get(sid)
            if not cur or (f.meeting_date, f.kind == "decision", f.score) > \
                    (cur.meeting_date, cur.kind == "decision", cur.score):
                best[sid] = f
    for sid, f in best.items():
        info = b.scheme_info.get(sid) or b.watch_info[sid]
        if sid in b.scheme_info and f.meeting_date <= (info.get("status_date") or ""):
            continue
        patch = {"id": sid, "changes": {"status": (f.decision or f.summary).strip(), "status_date": f.meeting_date},
                 "source": source_of(f), "evidence": evidence_of(f),
                 "note": "Proposed by the council papers watcher. Stage and value are not changed: check the "
                         "paper and update them by hand if needed."}
        if sid in watch_ids:
            patch["note"] += " Matched through the watcher's watch list (a scheme the map tracks)."
        if f.exempt_parts:
            patch["note"] += " Part of this item is exempt: record it in unknowns as exempt."
        bad = problems_with_patch(patch, known_ids)
        if bad:
            report.append(f"left out update to {sid}: {'; '.join(bad)}")
            continue
        add(info["region"], "patches", patch)

    # New schemes: one per name per region, only what the paper states. Not if the name (or an alias) is
    # already a tracked scheme or watch term in that region: the map would refuse it, and it should be a patch.
    taken = set(known_ids)
    seen = set()
    names = {}                       # (region, name or alias without brackets) -> id
    for sch in b.scheme_info.values():
        for n in [sch["name"]] + list(sch.get("aliases") or []):
            names.setdefault((sch["region"], bare(n)), sch["id"])
    for k in watch_ids:
        t = b.watch_info[k]
        for n in [t["name"]] + list(t.get("aliases") or []):
            names.setdefault((t["region"], bare(n)), k)
    for f in sorted(found, key=lambda f: -f.score):
        name = re.sub(r"\s+", " ", (f.new_scheme or "")).strip()
        region = f.region or ""
        if not name or name.lower() in ("null", "none") or (region, name.lower()) in seen:
            continue
        seen.add((region, name.lower()))
        exact = names.get((region, bare(name)))
        if exact:
            report.append(f"left out new scheme '{name}' ({region}): it's the same as {exact}")
            continue
        hit = b.rules.scan(name, region) if region in regions else None
        overlaps = sorted(set(hit.schemes) | {k for k in hit.watch if k in watch_ids}) if hit else []
        sid = f"{region}-{slug(name)}"
        n = 2
        while sid in taken:
            sid, n = f"{region}-{slug(name)}-{n}", n + 1
        unknowns = "Spotted by the council papers watcher. Type, stage, value and location not yet checked."
        if overlaps:
            unknowns += f" Its name overlaps {', '.join(overlaps)}: it may be part of that (set parent) or the same."
        if f.exempt_parts:
            unknowns += " Part of the item is exempt."
        new = {"id": sid, "name": name, "region": region,
               "status": (f.decision or f.summary or "").strip(), "status_date": f.meeting_date or "",
               "sources": [source_of(f)], "confidence": "medium", "unknowns": unknowns,
               "evidence": evidence_of(f, summary=False)}
        bad = problems_with_new(new, regions, taken)
        if bad:
            report.append(f"left out new scheme '{name}' ({region or 'no region'}): {'; '.join(bad)}")
            continue
        taken.add(sid)
        add(region, "new", new)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test", action="store_true", help="make a watcher/test-<date> branch; don't push or record")
    args = ap.parse_args()
    conn = connect(ROOT / "watcher.db")
    conn.execute(SCHEMA)
    report: list = []
    proposals = build(conn, load_settings(), report)
    today = dt.date.today().isoformat()
    n_p = sum(len(v["patches"]) for v in proposals.values())
    n_n = sum(len(v["new"]) for v in proposals.values())
    print(f"{n_p} scheme updates and {n_n} possible new schemes, across {len(proposals)} regions.")
    for line in report:
        print(f"  {line}")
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
            path = WORKTREE / "updates" / f"{today}-{region}.json"
            assert FILE_NAME.match(path.name), path.name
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
