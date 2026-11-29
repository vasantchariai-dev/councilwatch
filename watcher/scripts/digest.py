"""Build the weekly digest, save a copy, and (when asked) send it.

Usage (from the watcher folder):
  .venv/bin/python scripts/digest.py              build and save only; nothing is sent
  .venv/bin/python scripts/digest.py --test       send to the 'test' list in config/recipients.yaml
  .venv/bin/python scripts/digest.py --send       send to the 'digest' list and mark the findings as sent

Options: --week-ending YYYY-MM-DD (default: the last Sunday); --all (include findings already sent).
Copies go to digests/YYYY-MM-DD.html and .md (the date the digest was built).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import mailer                                  # noqa: E402
from watcher import mapimage                                # noqa: E402
from watcher.db import connect, now                          # noqa: E402
from watcher.digest import Builder, render_html, render_text, week_ending  # noqa: E402
from watcher.sources import ROOT, load_settings             # noqa: E402

LOG_SCHEMA = """CREATE TABLE IF NOT EXISTS digest_log (finding_id TEXT, digest_date TEXT, sent TEXT,
                PRIMARY KEY (finding_id, digest_date))"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week-ending")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()

    settings = load_settings()
    conn = connect(ROOT / "watcher.db")
    conn.execute(LOG_SCHEMA)
    today = dt.date.today()
    end = dt.date.fromisoformat(args.week_ending) if args.week_ending else week_ending(today)

    d = Builder(conn, settings).build(end, include_sent=args.all)
    out = ROOT / "digests"
    out.mkdir(exist_ok=True)
    stem = today.isoformat() + ("-test" if args.test else "")
    tiers = {r["id"]: r.get("tier", "priority") for r in json.loads((ROOT.parent / "data" / "regions.json").read_text())["regions"]}
    try:
        png = mapimage.render(d.region_counts, tiers)
    except Exception as e:                       # noqa: BLE001 - the digest still goes without the picture
        print(f"  map picture not drawn: {e}")
        png = None
    if png:
        (out / f"{stem}-map.png").write_bytes(png)
    html = render_html(d, map_src="cid:regionmap" if png else None)
    text = render_text(d)
    (out / f"{stem}.html").write_text(render_html(d, map_src=f"{stem}-map.png" if png else None))
    (out / f"{stem}.md").write_text(text)
    print(f"{d.subject}\n  {d.counts}\n  saved digests/{stem}.html and .md")

    if not (args.test or args.send):
        return 0
    subject = ("[Test] " if args.test else "") + d.subject
    try:
        to = mailer.recipients("test" if args.test else "digest")
        sent = mailer.send(settings, subject, text, html, to, images=[("regionmap", png)] if png else None)
    except mailer.MailNotSetUp as e:
        print(f"Not sent: {e}")
        return 2
    print(f"  sent to {len(sent)} recipient{'s' * (len(sent) != 1)}")
    if args.send:
        stamp = now()
        conn.executemany("INSERT OR IGNORE INTO digest_log VALUES (?,?,?)",
                         [(fid, today.isoformat(), stamp) for fid in d.finding_ids])
        conn.execute("INSERT INTO runs (job, started, finished, notes) VALUES ('digest', ?, ?, ?)",
                     (stamp, now(), f"Sent '{d.subject}' to {len(sent)}"))
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
