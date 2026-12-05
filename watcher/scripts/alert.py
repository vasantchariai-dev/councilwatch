"""Same-day alert: a short email for any tier 1 decision worth £50m or more, or any mention of
Connected Places Catapult. At most one alert email a day; anything left over goes in the next day's.

Run after the daily read. Usage (from the watcher folder):
  .venv/bin/python scripts/alert.py           show what would be sent; nothing is sent
  .venv/bin/python scripts/alert.py --test    send to the 'test' list (doesn't count as today's alert)
  .venv/bin/python scripts/alert.py --send    send to the 'alerts' list
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import mailer                                         # noqa: E402
from watcher import mapimage                                       # noqa: E402
from watcher.db import connect, now                                 # noqa: E402
from watcher.digest import (E, FONT, LINK, MUTED, Builder, d_region_name, title_of,  # noqa: E402
                            nice_date)
from watcher.sources import ROOT, load_settings                    # noqa: E402

SCHEMA = """CREATE TABLE IF NOT EXISTS alert_log (finding_id TEXT PRIMARY KEY, alert_date TEXT, sent TEXT)"""
LOOKBACK_DAYS = 3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--last", action="store_true", help="with --test: resend the most recent alert's findings")
    args = ap.parse_args()
    settings = load_settings()
    threshold = float(settings.get("digest", {}).get("alert_money_gbp_m", 50))
    conn = connect(ROOT / "watcher.db")
    conn.execute(SCHEMA)
    today = dt.date.today()
    b = Builder(conn, settings)

    since = (today - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    if args.last and args.test:
        rows = conn.execute("""SELECT * FROM findings WHERE id IN (SELECT finding_id FROM alert_log
                               WHERE alert_date=(SELECT MAX(alert_date) FROM alert_log))""").fetchall()
    else:
            rows = conn.execute("""SELECT * FROM findings WHERE status='verified' AND tier IN ('priority','watching')
                               AND created >= ? AND id NOT IN (SELECT finding_id FROM alert_log)""", (since,)).fetchall()
    hits = []
    for r in rows:
        f = b._enrich(r)
        if f.cpc or (f.kind == "decision" and f.money_m >= threshold):
            hits.append(f)
    hits.sort(key=lambda f: -f.score)
    if not hits:
        print("Nothing to alert on.")
        return 0

    already = conn.execute("SELECT 1 FROM alert_log WHERE alert_date=?", (today.isoformat(),)).fetchone()
    if args.send and already:
        print(f"{len(hits)} to alert on, but today's alert has already gone: they'll go tomorrow.")
        return 0

    n_cpc = sum(f.cpc for f in hits)
    parts = ([f"{n_cpc} mention{'s' * (n_cpc != 1)} of CPC"] if n_cpc else []) + \
            ([f"{len(hits) - n_cpc} decision{'s' * (len(hits) - n_cpc != 1)} of £{threshold:g}m or more"]
             if len(hits) > n_cpc else [])
    subject = ("[Test] " if args.test else "") + f"Regional intelligence alert: {' and '.join(parts)}"
    text_lines, html_parts = [subject.replace("[Test] ", ""), ""], []
    for f in hits:
        why = "Mentions CPC" if f.cpc else f"Decision worth £{f.money_m:g}m"
        text_lines += [f"* {title_of(f)} ({why})", f"  {d_region_name(None, f)} · {f.body}, "
                       f"{nice_date(f.meeting_date)}", f"  {f.summary}", f"  \"{f.quote}\"",
                       f"  {f.link_label}: {f.link}", ""]
        html_parts.append(
            f'<p style="margin:0 0 4px 0;"><strong>{E(title_of(f))}</strong> ({E(why)})<br>'
            f'<span style="{MUTED}font-size:14px;">{E(d_region_name(None, f))} · {E(f.body)}, '
            f'{E(nice_date(f.meeting_date))}</span></p><p style="margin:0 0 4px 0;">{E(f.summary)}</p>'
            f'<p style="margin:0 0 4px 0;{MUTED}">“{E(f.quote)}”</p>'
            f'<p style="margin:0 0 16px 0;font-size:14px;"><a href="{E(f.link)}" style="{LINK}">{E(f.link_label)}</a></p>')
    text_lines.append("The full picture follows in Monday's digest.")
    # A small map of where today's alerts are, as in the weekly digest. If it can't be drawn, the alert goes without it.
    counts = dict(Counter(f.region for f in hits if f.region))
    tiers = {r["id"]: r.get("tier", "priority")
             for r in json.loads((ROOT.parent / "data" / "regions.json").read_text())["regions"]}
    try:
        png = mapimage.render(counts, tiers, what="Items in this alert")
    except Exception as e:                       # noqa: BLE001
        print(f"  map picture not drawn: {e}")
        png = None
    map_url = settings.get("digest", {}).get("map_url", "")
    map_html = ""
    if png:
        img = (f'<img src="cid:regionmap" width="600" alt="Map of the 13 regions showing where the items in this '
               f'alert are." style="display:block;width:100%;max-width:600px;height:auto;border:1px solid #b1b4b6;">')
        map_html = (f'<p style="margin:0 0 16px 0;">' + (f'<a href="{E(map_url)}">{img}</a>' if map_url else img) + '</p>')
    text = "\n".join(text_lines)
    html = (f'<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1"></head><body style="margin:0;padding:0;background:#fff;">'
            f'<div style="max-width:640px;margin:0 auto;padding:16px;{FONT}color:#0b0c0c;font-size:16px;line-height:1.45;">'
            f'<h1 style="font-size:20px;margin:0 0 12px 0;">{E(subject.replace("[Test] ", ""))}</h1>'
            + map_html + "".join(html_parts) +
            f'<p style="{MUTED}font-size:13px;">The full picture follows in Monday\'s digest.</p></div></body></html>')

    (ROOT / "reports" / "alert_preview.html").write_text(html.replace("cid:regionmap", "alert_preview_map.png"))
    if png:
        (ROOT / "reports" / "alert_preview_map.png").write_bytes(png)
    print(f"{subject}\n  {len(hits)} finding{'s' * (len(hits) != 1)}; preview in reports/alert_preview.html")
    if not (args.test or args.send):
        return 0
    try:
        sent = mailer.send(settings, subject, text, html, mailer.recipients("test" if args.test else "alerts"),
                           images=[("regionmap", png)] if png else None)
    except mailer.MailNotSetUp as e:
        print(f"Not sent: {e}")
        return 2
    print(f"  sent to {len(sent)}")
    if args.send:
        stamp = now()
        conn.executemany("INSERT OR IGNORE INTO alert_log VALUES (?,?,?)",
                         [(f.id, today.isoformat(), stamp) for f in hits])
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
