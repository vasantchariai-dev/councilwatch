"""Tier 2 agenda title scan (phase 3): local councils, item titles only. Plain code; no AI.

For each covered council it picks the relevant committees by name (full council, cabinet or executive,
economy/regeneration/growth, transport/highways, and scrutiny), lists their meetings, and records each
agenda item's title. Titles are scanned against config/themes.yaml:
  - match: clearly on theme, so the papers are fetched and read in full later;
  - maybe: a weak signal, sent to a cheap model for a yes/no in batches of 50;
  - no:    ignored.

Usage (from the watcher folder):
    .venv/bin/python scripts/scan_tier2.py               # all covered councils, last 28 days + 14 ahead
    .venv/bin/python scripts/scan_tier2.py --days 7
    .venv/bin/python scripts/scan_tier2.py --only Leeds Bolton
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import db as dbm  # noqa: E402
from watcher.adapters.moderngov import ModernGov  # noqa: E402
from watcher.adapters.northgate import Northgate  # noqa: E402
from watcher.http import Blocked, FetchError  # noqa: E402
from watcher.sources import ROOT, make_fetcher  # noqa: E402
from watcher.themes import Rules  # noqa: E402

WANT = re.compile(r"^(full |the )?council$|council meeting|cabinet|executive|econom|regenerat|growth|transport|"
                  r"highway|infrastructure|investment|place|overview and scrutiny|scrutiny (board|commission|management)|"
                  r"city administration|policy and resources|finance and policy",
                  re.I)
SKIP = re.compile(r"planning|licens|standard|appoint|audit|pension|health|children|adult|education|school|"
                  r"foster|adopt|employ|remunerat|parish|ward |area (committee|board|forum)|police|fire|crime|"
                  r"youth|member|chief officer|disciplin|appeal|test|joint consultative|charit|trust|harbour|"
                  r"city region cabinet",   # tier 1 already covers the Glasgow City Region Cabinet
                  re.I)
RECHECK_HOURS = 20
MAYBE_WORDS = re.compile(r"strateg|plan\b|fund|programme|capital|budget|devolution|levelling|town deal|"
                         r"masterplan|development|enterprise|business|digital|skills|net zero|energy|land|site",
                         re.I)


def council_slug(name: str) -> str:
    return "t2:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def load_councils(only):
    rows = []
    for line in (ROOT / "config" / "tier2_sources.tsv").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        region, name, system, host, adapter, status, notes = (line.split("\t") + [""] * 7)[:7]
        if status != "covered" or adapter not in ("moderngov", "northgate"):
            continue
        if only and name not in only:
            continue
        rows.append(dict(region=region, name=name, host=host, adapter=adapter))
    return rows


def scan_council(c, fetcher, since, until, recent_meetings):
    """Runs in a worker thread: fetch only, no database writes. One council per thread, so per-host
    politeness is kept by the fetcher."""
    out = dict(council=c, committees=[], meetings=[], error=None)
    try:
        base = "https://" + c["host"]
        ad = ModernGov(fetcher, base) if c["adapter"] == "moderngov" else Northgate(fetcher, base)
        comms = [x for x in ad.list_committees() if x.active and WANT.search(x.title) and not SKIP.search(x.title)]
        if c["adapter"] == "northgate":
            ad.titles = {x.id: x.title for x in comms}
        out["committees"] = [(x.id, x.title) for x in comms]
        for cm in comms:
            try:
                for m in ad.list_meetings(cm.id, since, until):
                    last = recent_meetings.get((council_slug(c["name"]), m.id))
                    if last is not None and dbm_hours(last) < RECHECK_HOURS:
                        continue
                    if "cancel" in m.status.lower():
                        continue
                    try:
                        ad.get_meeting(m)
                    except (FetchError, Blocked) as e:
                        out.setdefault("meeting_errors", []).append(f"{cm.title} {m.date}: {e}")
                        continue
                    out["meetings"].append((cm.id, m))
            except (FetchError, Blocked) as e:
                out.setdefault("meeting_errors", []).append(f"{cm.title}: {e}")
    except Blocked as e:
        out["error"] = f"blocked: {e}"
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def dbm_hours(stamp: str) -> float:
    return (dt.datetime.now() - dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S")).total_seconds() / 3600


def classify(rules: Rules, title: str, region: str):
    res = rules.scan(title, region)
    ok, why = rules.worth_full_read(res)
    if ok:
        return "match", why
    if MAYBE_WORDS.search(title):
        return "maybe", "weak signal: " + MAYBE_WORDS.search(title).group(0).lower()
    return "no", ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    today = dt.date.today()
    since, until = today - dt.timedelta(days=args.days), today + dt.timedelta(days=14)

    conn = dbm.connect(ROOT / "watcher.db")
    ensure_columns(conn)
    rules = Rules()
    fetcher = make_fetcher()
    councils = load_councils(set(args.only or []))
    recent = {(r["source_id"], r["id"]): r["last_checked"]
              for r in conn.execute("SELECT source_id, id, last_checked FROM meetings WHERE source_id LIKE 't2:%'")}
    run_id = conn.execute("INSERT INTO runs (job, started) VALUES ('scan_tier2', ?)", (dbm.now(),)).lastrowid
    conn.commit()
    counts = dict(councils=0, failed=0, meetings=0, items=0, match=0, maybe=0)
    log = []

    with cf.ThreadPoolExecutor(args.workers) as ex:
        futures = [ex.submit(scan_council, c, fetcher, since, until, recent) for c in councils]
        for fut in cf.as_completed(futures):
            r = fut.result()
            c = r["council"]
            sid = council_slug(c["name"])
            conn.execute("""INSERT INTO sources (id, tier, body, adapter, mode) VALUES (?,?,?,?,?)
                            ON CONFLICT(id) DO UPDATE SET body=excluded.body""", (sid, 2, c["name"], c["adapter"], "titles"))
            if r["error"]:
                counts["failed"] += 1
                conn.execute("UPDATE sources SET last_error=? WHERE id=?", (dbm.now() + " " + r["error"], sid))
                log.append(f"{c['name']}: {r['error']}")
                print(f"{c['name']:<28} FAILED {r['error'][:90]}", flush=True)
                continue
            counts["councils"] += 1
            conn.execute("UPDATE sources SET last_ok=? WHERE id=?", (dbm.now(), sid))
            for cid, title in r["committees"]:
                conn.execute("INSERT OR REPLACE INTO committees (source_id, id, title) VALUES (?,?,?)", (sid, cid, title))
            n_items = n_match = 0
            for cid, m in r["meetings"]:
                stamp = dbm.now()
                conn.execute("""INSERT INTO meetings (source_id, id, committee_id, date, status, url, first_seen, last_checked)
                                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(source_id, id) DO UPDATE SET
                                last_checked=excluded.last_checked, status=excluded.status""",
                             (sid, m.id, cid, m.date, m.status, m.url, stamp, stamp))
                counts["meetings"] += 1
                for it in m.items:
                    if not it.title:
                        continue
                    verdict, why = classify(rules, it.title + " " + it.decision, c["region"])
                    docs = json.dumps([{"title": d.title, "url": d.url, "restricted": d.restricted}
                                       for d in it.documents if d.url])
                    conn.execute("""INSERT INTO items (source_id, meeting_id, number, title, restricted, first_seen,
                                    decision, triage, triage_reason, docs_json) VALUES (?,?,?,?,?,?,?,?,?,?)
                                    ON CONFLICT(source_id, meeting_id, title) DO UPDATE SET decision=excluded.decision,
                                    docs_json=excluded.docs_json,
                                    triage=CASE WHEN items.triage IN ('yes','no_model') THEN items.triage ELSE excluded.triage END,
                                    triage_reason=CASE WHEN items.triage IN ('yes','no_model') THEN items.triage_reason
                                                  ELSE excluded.triage_reason END""",
                                 (sid, m.id, it.number, it.title, int(it.restricted), stamp, it.decision,
                                  verdict, why, docs))
                    n_items += 1
                    counts["items"] += 1
                    if verdict in ("match", "maybe"):
                        counts[verdict] += 1
                        n_match += verdict == "match"
            for e in r.get("meeting_errors", []):
                log.append(f"{c['name']}: {e}")
            conn.commit()
            print(f"{c['name']:<28} {len(r['committees']):>2} committees, {len(r['meetings']):>3} meetings, "
                  f"{n_items:>4} items, {n_match:>3} on theme", flush=True)

    conn.execute("""UPDATE runs SET finished=?, requests=?, new_meetings=?, errors=?, notes=? WHERE id=?""",
                 (dbm.now(), fetcher.requests_made, counts["meetings"], counts["failed"], "\n".join(log[-200:]), run_id))
    conn.commit()
    print(f"\nDone: {counts['councils']} councils scanned, {counts['failed']} failed, {counts['meetings']} meetings, "
          f"{counts['items']} items: {counts['match']} on theme, {counts['maybe']} maybe. "
          f"{fetcher.requests_made} requests.")
    return 0


def ensure_columns(conn) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(items)")}
    for col in ("triage", "triage_reason", "docs_json"):
        if col not in cols:
            conn.execute(f"ALTER TABLE items ADD COLUMN {col} TEXT")
    conn.commit()


if __name__ == "__main__":
    sys.exit(main())
