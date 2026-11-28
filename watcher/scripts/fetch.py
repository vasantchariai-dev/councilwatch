"""Daily fetch job (phase 2): discover tier 1 meetings and papers, download new or changed PDFs,
and extract their text with page numbers. Plain code; no AI.

Usage (from the watcher folder):
    python3 scripts/fetch.py               # normal daily run
    python3 scripts/fetch.py --days 28     # how far back to look (default 28)
    python3 scripts/fetch.py wm sy         # only these regions

Writes watcher.db, data/text/<id>.json and reports/last_fetch.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import db as dbm  # noqa: E402
from watcher.extract import extract  # noqa: E402
from watcher.http import Blocked, FetchError  # noqa: E402
from watcher.sources import ROOT, adapter_for, load_tier1, make_fetcher  # noqa: E402

RECHECK_HOURS = 20        # don't reopen a meeting's details more often than this
REFETCH_DAYS = 7          # re-download a known paper (conditionally) at most this often
RECENT_DAYS = 60          # keep rechecking meetings this recent, to catch minutes being published
AHEAD_DAYS = 14           # also list meetings this far ahead (for "coming up")
MAX_OCR_BYTES = 30_000_000


def hours_since(stamp: str) -> float:
    if not stamp:
        return 1e9
    return (dt.datetime.now() - dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S")).total_seconds() / 3600


def text_path_for(url: str) -> Path:
    return ROOT / "data" / "text" / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="*")
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--recheck", action="store_true", help="reopen every meeting in the window, however recently checked")
    args = ap.parse_args()

    today = dt.date.today()
    since, until = today - dt.timedelta(days=args.days), today + dt.timedelta(days=AHEAD_DAYS)
    conn = dbm.connect(ROOT / "watcher.db")
    fetcher = make_fetcher()
    run_id = conn.execute("INSERT INTO runs (job, started) VALUES ('fetch', ?)", (dbm.now(),)).lastrowid
    conn.commit()
    counts = dict(new_meetings=0, new_docs=0, changed_docs=0, downloads=0, errors=0)
    log = []

    def note(msg: str) -> None:
        log.append(msg)
        print(msg, flush=True)

    for body in load_tier1():
        sid, mode = body["region"], body.get("mode", "full")
        if args.regions and sid not in args.regions:
            continue
        conn.execute("""INSERT INTO sources (id, tier, body, adapter, mode) VALUES (?,?,?,?,?)
                        ON CONFLICT(id) DO UPDATE SET body=excluded.body, adapter=excluded.adapter, mode=excluded.mode""",
                     (sid, 1, body["body"], body["adapter"], mode))
        if mode == "skip":
            note(f"{body['body']}: skipped for now")
            continue
        ad = adapter_for(body, fetcher)
        source_ok = False
        for cid, c in body["committees"].items():
            title = c["title"] if isinstance(c, dict) else c
            conn.execute("INSERT OR REPLACE INTO committees (source_id, id, title) VALUES (?,?,?)", (sid, cid, title))
            try:
                meetings = ad.list_meetings(cid, since, until)
                source_ok = True
            except Blocked as e:
                counts["errors"] += 1
                note(f"{body['body']} / {title}: BLOCKED listing meetings: {e}")
                continue
            except Exception as e:
                counts["errors"] += 1
                note(f"{body['body']} / {title}: FAILED listing meetings: {type(e).__name__}: {e}")
                continue

            for m in meetings:
                row = conn.execute("SELECT * FROM meetings WHERE source_id=? AND id=?", (sid, m.id)).fetchone()
                is_new = row is None
                recent = m.date >= (today - dt.timedelta(days=RECENT_DAYS)).isoformat()
                due = is_new or args.recheck or (recent and hours_since(row["last_checked"]) >= RECHECK_HOURS)
                if not due:
                    continue
                if "cancel" in m.status.lower():
                    docs_m = m
                else:
                    try:
                        docs_m = ad.get_meeting(m)
                    except Exception as e:
                        counts["errors"] += 1
                        note(f"{body['body']} / {title} {m.date}: could not load meeting: {e}")
                        continue
                if is_new:
                    counts["new_meetings"] += 1
                stamp = dbm.now()
                conn.execute("""INSERT INTO meetings (source_id, id, committee_id, date, status, url, first_seen, last_checked)
                                VALUES (?,?,?,?,?,?,?,?)
                                ON CONFLICT(source_id, id) DO UPDATE SET status=excluded.status, date=excluded.date,
                                last_checked=excluded.last_checked""",
                             (sid, m.id, cid, m.date, m.status, m.url, stamp, stamp))
                for it in docs_m.items:
                    conn.execute("""INSERT INTO items (source_id, meeting_id, number, title, restricted, first_seen, decision)
                                    VALUES (?,?,?,?,?,?,?)
                                    ON CONFLICT(source_id, meeting_id, title) DO UPDATE SET
                                    decision=CASE WHEN excluded.decision != '' THEN excluded.decision ELSE items.decision END""",
                                 (sid, m.id, it.number, it.title, int(it.restricted), stamp, it.decision))
                item_of = {d.url: it.title for it in docs_m.items for d in it.documents}
                for d in docs_m.all_documents():
                    if not d.url:
                        continue
                    handle_document(conn, fetcher, sid, m.id, item_of.get(d.url), d, mode, counts, note)
                conn.commit()
        conn.execute("UPDATE sources SET last_ok=? WHERE id=?" if source_ok else
                     "UPDATE sources SET last_error=? WHERE id=?", (dbm.now(), sid))
        conn.commit()

    conn.execute("""UPDATE runs SET finished=?, requests=?, new_meetings=?, new_docs=?, changed_docs=?, errors=?, notes=?
                    WHERE id=?""", (dbm.now(), fetcher.requests_made, counts["new_meetings"], counts["new_docs"],
                                    counts["changed_docs"], counts["errors"], "\n".join(log[-200:]), run_id))
    conn.commit()
    write_report(conn, run_id, counts, fetcher.requests_made, log)
    print(f"\nDone: {counts['new_meetings']} new meetings, {counts['new_docs']} new papers, "
          f"{counts['changed_docs']} changed, {counts['downloads']} downloads, {counts['errors']} errors, "
          f"{fetcher.requests_made} requests.")
    return 0


def handle_document(conn, fetcher, sid, meeting_id, item_title, d, mode, counts, note) -> None:
    row = conn.execute("SELECT * FROM documents WHERE url=?", (d.url,)).fetchone()
    stamp = dbm.now()
    if row is None:
        status = "blocked" if mode == "titles_only" else ("restricted" if d.restricted else "listed")
        conn.execute("""INSERT INTO documents (url, source_id, meeting_id, item_title, title, kind, restricted, status, first_seen)
                        VALUES (?,?,?,?,?,?,?,?,?)""",
                     (d.url, sid, meeting_id, item_title, d.title, d.kind, int(d.restricted), status, stamp))
        counts["new_docs"] += 1
        row = conn.execute("SELECT * FROM documents WHERE url=?", (d.url,)).fetchone()
    if row["status"] in ("blocked", "restricted", "skipped"):
        return
    text_failed = row["text_status"] == "failed"
    if row["status"] == "fetched" and not text_failed and hours_since(row["fetched"]) < REFETCH_DAYS * 24:
        return
    try:
        resp = fetcher.get(d.url)
        counts["downloads"] += 0 if resp.from_cache else 1
    except Blocked as e:
        conn.execute("UPDATE documents SET status='blocked', error=? WHERE url=?", (str(e), d.url))
        return
    except FetchError as e:
        conn.execute("UPDATE documents SET status='failed', error=? WHERE url=?", (str(e), d.url))
        counts["errors"] += 1
        return
    sha = hashlib.sha256(resp.body).hexdigest()
    if sha == row["sha256"] and row["text_status"] and not text_failed:
        conn.execute("UPDATE documents SET fetched=? WHERE url=?", (stamp, d.url))
        return
    if row["sha256"] and sha != row["sha256"]:
        counts["changed_docs"] += 1
        note(f"changed: {d.title} ({d.url})")
    path = text_path_for(d.url)
    try:
        text_status, pages = extract(resp.body, path, allow_ocr=len(resp.body) <= MAX_OCR_BYTES)
    except Exception as e:
        text_status, pages = "failed", None
        note(f"text extraction failed: {d.title}: {e}")
    if text_status in ("ocr", "no_text"):
        note(f"{text_status}: {d.title} ({d.url})")
    conn.execute("""UPDATE documents SET status='fetched', sha256=?, pages=?, text_status=?, text_path=?, fetched=?,
                    changed=?, error=NULL WHERE url=?""",
                 (sha, pages, text_status, str(path.relative_to(ROOT)) if text_status in ("text", "ocr") else None,
                  stamp, stamp, d.url))


def write_report(conn, run_id, counts, requests, log) -> None:
    lines = ["# Last fetch", "", f"Run {run_id}, finished {dbm.now()}.", "",
             f"- New meetings: {counts['new_meetings']}", f"- New papers listed: {counts['new_docs']}",
             f"- Papers changed since last time: {counts['changed_docs']}",
             f"- Downloads: {counts['downloads']}", f"- Errors: {counts['errors']}", f"- HTTP requests: {requests}", "",
             "## Papers by body", "", "| Body | Meetings | Papers | Text read | Scanned (OCR) | No text | Blocked | Restricted | Failed |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s in conn.execute("SELECT id, body FROM sources ORDER BY id"):
        m = conn.execute("SELECT COUNT(*) FROM meetings WHERE source_id=?", (s["id"],)).fetchone()[0]
        q = lambda cond: conn.execute(f"SELECT COUNT(*) FROM documents WHERE source_id=? AND {cond}", (s["id"],)).fetchone()[0]
        conds = ["1=1", "text_status='text'", "text_status='ocr'", "text_status='no_text'", "status='blocked'",
                 "status='restricted'", "(status='failed' OR text_status='failed')"]
        lines.append("| " + " | ".join([s["body"], str(m)] + [str(q(c)) for c in conds]) + " |")
    if log:
        lines += ["", "## Notes", ""] + [f"- {x}" for x in log[-100:]]
    (ROOT / "reports" / "last_fetch.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
