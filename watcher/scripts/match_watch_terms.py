"""Dry run of the watch terms (config/watch_terms.yaml) against papers already downloaded. Changes nothing.

For tier 1 papers it reports every match and whether it falls in the first two pages (the part the daily
read scans for reports). For local council agenda item titles it reports each match. It also counts how
many papers or items would newly be picked for reading because of the watch terms alone.

Usage: .venv/bin/python scripts/match_watch_terms.py [--from YYYY-MM-DD] [--to YYYY-MM-DD]
Writes reports/watch_terms_dryrun.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher.themes import Rules  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT.parent


def tier2_regions() -> dict:
    out = {}
    for line in (ROOT / "config" / "tier2_sources.tsv").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        cols = line.split("\t")
        slug = "t2:" + re.sub(r"[^a-z0-9]+", "-", cols[1].lower()).strip("-")   # same as scan_tier2.council_slug
        out[slug] = cols[0]
    return out


def main() -> int:
    today = dt.date.today()
    end = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default=(end - dt.timedelta(days=6)).isoformat())
    ap.add_argument("--to", dest="end", default=end.isoformat())
    ap.add_argument("--name", help="suffix for the report file")
    args = ap.parse_args()
    on, off = Rules(force_watch=True), Rules(watch_path=ROOT / "config" / "_none.yaml")
    conn = sqlite3.connect(ROOT / "watcher.db")
    conn.row_factory = sqlite3.Row

    hits = defaultdict(list)          # key -> [(where, detail)]
    newly = []                         # (what, reason)
    docs = conn.execute("""SELECT d.*, m.date AS meeting_date, s.body FROM documents d
                           JOIN meetings m ON m.source_id=d.source_id AND m.id=d.meeting_id
                           JOIN sources s ON s.id=d.source_id
                           WHERE s.tier=1 AND d.text_path IS NOT NULL AND d.text_status IN ('text','ocr')
                           AND m.date BETWEEN ? AND ?""", (args.start, args.end)).fetchall()
    n_docs = 0
    for d in docs:
        path = ROOT / d["text_path"]
        if not path.exists():
            continue
        n_docs += 1
        pages = json.loads(path.read_text()).get("flow") or json.loads(path.read_text())["pages"]
        region = d["source_id"]
        first = "\n".join(pages[:2])
        for i, text in enumerate(pages, 1):
            res = on.scan(text, region)
            for key, n in res.watch.items():
                hits[key].append((f"{d['body']} {d['meeting_date']}: {d['title'] or d['item_title']}",
                                  f"page {i}{' (first two pages)' if i <= 2 else ''}, {n}× \"{res.watch_names[key]}\"",
                                  d["url"] + f"#page={i}"))
        if (d["kind"] or "") not in ("minutes", "decisions"):
            with_w, why = on.worth_full_read(on.scan(first, region))
            without, _ = off.worth_full_read(off.scan(first, region))
            if with_w and not without:
                newly.append((f"{d['body']} {d['meeting_date']}: {d['title'] or d['item_title']}", why))

    t2 = tier2_regions()
    items = conn.execute("""SELECT i.source_id, i.title, i.triage, m.date FROM items i
                            JOIN meetings m ON m.source_id=i.source_id AND m.id=i.meeting_id
                            WHERE m.date BETWEEN ? AND ?""",
                         (args.start, args.end)).fetchall()
    for it in items:
        tier1 = not it["source_id"].startswith("t2:")
        region = it["source_id"] if tier1 else t2.get(it["source_id"])
        res = on.scan(it["title"], region)
        for key, n in res.watch.items():
            who = it["source_id"].upper() if tier1 else it["source_id"][3:]
            hits[key].append((f"{who} {it['date']}: agenda item", f"\"{it['title'][:90]}\"", ""))
        if res.watch and not tier1 and it["triage"] not in ("match", "yes"):
            newly.append((f"{it['source_id'][3:]} {it['date']}: {it['title'][:80]}",
                          "watch terms: " + ", ".join(res.watch)))

    info = on.watch_info
    L = ["# Watch terms: dry run", "",
         f"Papers from meetings between {args.start} and {args.end}: {n_docs} tier 1 papers with text, "
         f"{len(items)} agenda item titles (strategic bodies and local councils). Nothing was read, sent or changed.", "",
         f"**{len(hits)} of {len(info)} watch terms matched.** "
         f"{len(newly)} papers or agenda items would newly be picked for reading because of them.", ""]
    for key in sorted(info, key=lambda k: (-len(hits.get(k, [])), k)):
        t = info[key]
        found = hits.get(key, [])
        L.append(f"## {t['name']} ({key}, {t.get('kind')}): {len(found)} match{'es' * (len(found) != 1)}")
        L.append("")
        for where, detail, url in found[:8]:
            L.append(f"- {where}: {detail}" + (f" [open]({url})" if url else ""))
        if len(found) > 8:
            L.append(f"- and {len(found) - 8} more")
        if not found:
            L.append("- no matches")
        L.append("")
    L += ["## Newly picked for reading", ""] + ([f"- {w}: {why}" for w, why in newly] or ["- none"]) + [""]
    out = ROOT / "reports" / ("watch_terms_dryrun.md" if not args.name else f"watch_terms_dryrun_{args.name}.md")
    out.write_text("\n".join(L))
    print(f"{n_docs} tier 1 papers, {len(items)} agenda items; {len(hits)} of {len(info)} terms matched; "
          f"{len(newly)} newly picked. Wrote reports/{out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
