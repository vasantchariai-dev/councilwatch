"""Daily read job (phase 3): triage, read with Claude, then check every finding against the source.

What gets read (plain-code triage first; Claude only sees what passes):
  - tier 1 minutes and decision documents: always, in full;
  - tier 1 reports: the first two pages are scanned with the theme rules; read in full only if they match a
    theme, a tracked scheme, or £5m or more. Very large packs are split into 25-page sections and only the
    sections that match are read;
  - then a quick title check: the cheap model looks at each report's title (50 at a time) and only those it
    says may matter are read in full. Skipped: papers mentioning CPC or a tracked scheme or watch term (always
    read), and combined packs whose titles say nothing (their sections are checked by the theme rules);
  - tier 1 bodies whose PDFs are refused: the decision wording from the web service, per meeting;
  - tier 2: agenda items whose titles matched the rules, or that the cheap model said yes to.

Order under the daily cap: anything mentioning CPC, then priority regions, then regions we're watching,
then local councils; newest meetings first. Whatever doesn't fit is carried over to the next run.

Usage (from the watcher folder):
    .venv/bin/python scripts/read.py                 # normal run (see "read" in config/settings.json)
    .venv/bin/python scripts/read.py --cap 20        # smaller run
    .venv/bin/python scripts/read.py --dry-run       # show what would be read, don't call Claude
    .venv/bin/python scripts/read.py --triage-only   # run the quick title check only, and list its choices

Limits come from config/settings.json "read": "cap" reads a day (with an optional temporary "boost",
{"cap": 120, "until": "YYYY-MM-DD"}, for clearing a backlog), and at most "per_run" reads in any one run.
It runs twice a night (01:00 and 06:15), plus Saturday and Sunday at 14:00 while a backlog boost is on, more than 5 hours apart, so each run has its own usage window.
"model" is the model for full reads (e.g. "sonnet"); the title checks always use haiku.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import db as dbm  # noqa: E402
from watcher.checker import verify_all  # noqa: E402
from watcher.extract import extract  # noqa: E402
from watcher.http import Blocked, FetchError  # noqa: E402
from watcher.reader import REPORT_TRIAGE_INSTRUCTIONS, Reader, ReaderUnavailable, UsageLimit  # noqa: E402
from watcher.sources import ROOT, load_tier1, make_fetcher  # noqa: E402
from watcher.themes import PROJECT, Rules  # noqa: E402

CHUNK = 25
BIG = 40
TITLE_BATCH = 50
MAX_TITLE_BATCHES = 10
NOT_WATCHED = re.compile(r"planning committee|planning applications?|licensing|standards|appointments", re.I)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS doc_triage (
    doc_key TEXT PRIMARY KEY, verdict TEXT, label TEXT, run_id INTEGER, created TEXT
);
CREATE TABLE IF NOT EXISTS reads (
    key TEXT PRIMARY KEY, source_id TEXT, doc_url TEXT, model TEXT, started TEXT, seconds REAL,
    ok INTEGER, findings INTEGER, kept INTEGER, error TEXT, run_id INTEGER
);
CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY, run_id INTEGER, read_key TEXT, source_id TEXT, region TEXT, body TEXT, tier TEXT,
    meeting_id TEXT, meeting_date TEXT, item TEXT, kind TEXT, themes TEXT, summary TEXT, decision TEXT,
    money TEXT, schemes TEXT, new_scheme TEXT, why_it_matters TEXT, quote TEXT, doc_url TEXT, page INTEGER,
    exempt_parts INTEGER, confidence TEXT, status TEXT, check_note TEXT, created TEXT
);
"""


def region_tiers() -> dict:
    return {r["id"]: r.get("tier", "priority") for r in json.loads((PROJECT / "data" / "regions.json").read_text())["regions"]}


def schemes_by_region(rules=None) -> dict:
    """Tracked schemes per region, for Claude to link findings to: data/schemes.json, plus the
    watch terms that have a map scheme id (config/watch_terms.yaml)."""
    out = {}
    for s in json.loads((PROJECT / "data" / "schemes.json").read_text())["schemes"]:
        out.setdefault(s["region"], []).append({"id": s["id"], "name": s["name"]})
    for key, t in (rules.watch_info.items() if rules else []):
        if t.get("scheme_id"):
            out.setdefault(t["region"], []).append({"id": t["scheme_id"], "name": t["name"]})
    return out


def tier2_regions() -> dict:
    out = {}
    for line in (ROOT / "config" / "tier2_sources.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            parts = line.split("\t")
            out["t2:" + re.sub(r"[^a-z0-9]+", "-", parts[1].lower()).strip("-")] = parts[0]   # as scan_tier2
    return out


def chunks(pages, size=CHUNK):
    for i in range(0, len(pages), size):
        yield [(n, t) for n, t in enumerate(pages[i:i + size], i + 1)]


def build_units(conn, rules, tiers, t2reg):
    """Everything that could be read, with a priority. Units already read (same content) are skipped."""
    done = {r[0] for r in conn.execute("SELECT key FROM reads WHERE ok=1")}
    # The same content can turn up at two addresses (a different spelling of the web address, or one paper
    # filed under two items): read it once. Tier 1 keys end "#<content hash>#p<first page>".
    same = {k.rsplit("#", 2)[1] + "#" + k.rsplit("#", 2)[2] for k in done if k.count("#") >= 2}
    bodies = {b["region"]: b for b in load_tier1()}
    units = []

    def add(unit):
        if unit["key"] in done:
            return
        if unit["key"].count("#") >= 2 and not unit["key"].startswith(("t2doc:", "decisions:")):
            content = unit["key"].rsplit("#", 2)[1] + "#" + unit["key"].rsplit("#", 2)[2]
            if content in same:
                return
            same.add(content)
        units.append(unit)

    # Tier 1 documents with text
    q = """SELECT d.*, m.date AS meeting_date, s.body AS body FROM documents d
           JOIN meetings m ON m.source_id=d.source_id AND m.id=d.meeting_id
           JOIN sources s ON s.id=d.source_id
           WHERE d.text_status IN ('text','ocr') AND s.tier=1"""
    for d in conn.execute(q):
        region = d["source_id"]
        stored = json.loads((ROOT / d["text_path"]).read_text())
        layout = stored["pages"]
        pages = stored.get("flow") or layout       # Claude reads the reading-order text
        base = dict(source_id=d["source_id"], region=region, body=d["body"], tier=tiers.get(region, "priority"),
                    meeting_id=d["meeting_id"], meeting_date=d["meeting_date"], item=d["item_title"],
                    title=d["title"], doc_url=d["url"])
        always = d["kind"] in ("minutes", "decisions")
        doc_key = f"{d['url']}#{d['sha256'][:12]}"
        head_scan = rules.scan("\n".join(pages[:2]) + "\n" + (d["title"] or "") + "\n" + (d["item_title"] or ""), region)
        # Read without the title check: CPC, tracked schemes and watch terms; and packs whose title says nothing.
        bypass = bool(head_scan.themes.get("watch_for_us") or head_scan.schemes or head_scan.watch
                      or (not d["item_title"] and PACK.search(d["title"] or ""))
                      or MINUTES.search(f"{d['item_title'] or ''} {d['title'] or ''}"))   # minutes: always read
        if NOT_WATCHED.search(f"{d['title']} {d['item_title'] or ''}"):
            continue          # WATCHER.md: don't watch planning, licensing, standards or appointments
        if not always:
            head = "\n".join(pages[:2]) + "\n" + (d["title"] or "") + "\n" + (d["item_title"] or "")
            ok, why = rules.worth_full_read(rules.scan(head, region))
            if not ok and len(pages) <= BIG:
                continue
        for part in chunks(pages):
            text = "\n".join(t for _, t in part)
            scan = rules.scan(text, region)
            if not always and len(pages) > BIG and not rules.worth_full_read(scan)[0]:
                continue
            key = f"{d['url']}#{d['sha256'][:12]}#p{part[0][0]}"
            alt = {n: layout[n - 1] for n, _ in part if n - 1 < len(layout)}
            add(dict(base, key=key, pages=part, alt=alt, cpc=bool(scan.themes.get("watch_for_us")),
                     rank=(1 if always else 2), doc_key=doc_key,
                     bypass=bypass or bool(scan.themes.get("watch_for_us") or scan.schemes or scan.watch)))

    # Tier 1 bodies whose PDFs are refused: decision wording per meeting
    for sid, b in bodies.items():
        if b.get("mode") != "titles_only":
            continue
        for m in conn.execute("SELECT * FROM meetings WHERE source_id=?", (sid,)):
            items = conn.execute("SELECT title, decision FROM items WHERE source_id=? AND meeting_id=? AND decision!=''",
                                 (sid, m["id"])).fetchall()
            if not items:
                continue
            text = "\n\n".join(f"Item: {i['title']}\nDecision: {i['decision']}" for i in items)
            key = f"decisions:{sid}:{m['id']}:{hashlib.sha1(text.encode()).hexdigest()[:12]}"
            add(dict(key=key, source_id=sid, region=sid, body=b["body"], tier=tiers.get(sid, "priority"),
                     meeting_id=m["id"], meeting_date=m["date"], item=None, title="Decisions (from the meeting record)",
                     doc_url=m["url"], pages=[(1, text)], cpc=bool(rules.scan(text).themes.get("watch_for_us")), rank=3))

    # Tier 2 flagged items: documents are fetched on demand in run()
    q = """SELECT i.*, m.date AS meeting_date, m.url AS meeting_url, s.body AS body FROM items i
           JOIN meetings m ON m.source_id=i.source_id AND m.id=i.meeting_id
           JOIN sources s ON s.id=i.source_id
           WHERE i.source_id LIKE 't2:%' AND i.triage IN ('match','yes') AND i.restricted=0"""
    for it in conn.execute(q):
        docs = [d for d in json.loads(it["docs_json"] or "[]") if not d.get("restricted")]
        # Local councils: the main report is enough; skip appendices unless there is nothing else.
        main = [d for d in docs if not re.search(r"\bappendi|\bannex|\bschedule\b", d.get("title") or "", re.I)]
        for doc in (main or docs)[:1]:
            key = f"t2doc:{doc['url']}"
            add(dict(key=key, source_id=it["source_id"], region=t2reg.get(it["source_id"], ""), body=it["body"],
                     tier="local", meeting_id=it["meeting_id"], meeting_date=it["meeting_date"], item=it["title"],
                     title=doc["title"], doc_url=doc["url"], pages=None, cpc="CPC" in it["title"]
                     or "Catapult" in it["title"], rank=5))

    order = {"priority": 0, "watching": 1, "local": 2}
    units.sort(key=lambda u: (not u["cpc"], order.get(u["tier"], 2), u["rank"], _neg_date(u["meeting_date"])))
    return units


def _neg_date(d):
    try:
        return -dt.date.fromisoformat(d).toordinal()
    except Exception:
        return 0


def load_tier2_pages(conn, fetcher, unit):
    """Download a tier 2 paper once, extract its text, record it in documents. Returns pages or None."""
    row = conn.execute("SELECT * FROM documents WHERE url=?", (unit["doc_url"],)).fetchone()
    if row is None or row["text_status"] not in ("text", "ocr"):
        try:
            resp = fetcher.get(unit["doc_url"])
        except (Blocked, FetchError) as e:
            conn.execute("""INSERT OR REPLACE INTO documents (url, source_id, meeting_id, item_title, title, kind,
                            restricted, status, first_seen, error) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                         (unit["doc_url"], unit["source_id"], unit["meeting_id"], unit["item"], unit["title"], "report",
                          0, "blocked" if isinstance(e, Blocked) else "failed", dbm.now(), str(e)))
            return None
        path = ROOT / "data" / "text" / (hashlib.sha256(unit["doc_url"].encode()).hexdigest()[:24] + ".json")
        status, n = extract(resp.body, path, allow_ocr=False)
        conn.execute("""INSERT OR REPLACE INTO documents (url, source_id, meeting_id, item_title, title, kind, restricted,
                        status, sha256, pages, text_status, text_path, first_seen, fetched) VALUES
                        (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (unit["doc_url"], unit["source_id"], unit["meeting_id"], unit["item"], unit["title"], "report", 0,
                      "fetched", hashlib.sha256(resp.body).hexdigest(), n, status,
                      str(path.relative_to(ROOT)) if status in ("text", "ocr") else None, dbm.now(), dbm.now()))
        if status not in ("text", "ocr"):
            return None
        row = conn.execute("SELECT * FROM documents WHERE url=?", (unit["doc_url"],)).fetchone()
    stored = json.loads((ROOT / row["text_path"]).read_text())
    layout = stored["pages"]
    pages = stored.get("flow") or layout
    unit["alt"] = {n: t for n, t in enumerate(layout[:CHUNK * 2], 1)}
    return [(n, t) for n, t in enumerate(pages[:CHUNK * 2], 1)]     # local papers: first 50 pages at most


MINUTES = re.compile(r"^\s*(item\s*[\w.()]*\s*[-–:]?\s*)?minutes of\b", re.I)
PACK = re.compile(r"\b(agenda|pack|papers|frontsheet|public reports?)\b", re.I)
MAX_REPORT_BATCHES = 20


def daily_cap(override=None) -> int:
    if override is not None:
        return override
    cfg = json.loads((ROOT / "config" / "settings.json").read_text()).get("read", {})
    boost = cfg.get("boost") or {}
    if boost.get("until") and dt.date.today().isoformat() <= boost["until"]:
        return int(boost.get("cap", cfg.get("cap", 60)))
    return int(cfg.get("cap", 60))


def read_settings() -> dict:
    return json.loads((ROOT / "config" / "settings.json").read_text()).get("read", {})


def triage_reports(conn, reader, units, run_id, log):
    """Quick title check for tier 1 reports. Returns (units to keep, papers checked, papers kept).
    A paper's verdict is kept, so it's only checked once (a changed paper is checked again)."""
    verdicts = {r[0]: r[1] for r in conn.execute("SELECT doc_key, verdict FROM doc_triage")}
    pending, labels = [], {}
    for u in units:
        if u.get("rank") == 2 and not u.get("bypass") and u["doc_key"] not in verdicts and u["doc_key"] not in labels:
            labels[u["doc_key"]] = f"{u['body']}: {u['item'] or 'no item title'}: {u['title'] or ''}"[:220]
            pending.append(u["doc_key"])
    checked = kept = 0
    failed = False
    for i in range(0, min(len(pending), TITLE_BATCH * MAX_REPORT_BATCHES), TITLE_BATCH):
        batch = pending[i:i + TITLE_BATCH]
        try:
            yes, secs = reader.triage_titles([labels[k] for k in batch], instructions=REPORT_TRIAGE_INSTRUCTIONS)
        except UsageLimit:
            raise
        except Exception as e:                         # noqa: BLE001 - fall back to reading as before
            log.append(f"report title check failed: {e}")
            failed = True
            break
        yes = set(yes)
        for n, k in enumerate(batch, 1):
            verdict = "yes" if n in yes else "no"
            verdicts[k] = verdict
            conn.execute("INSERT OR REPLACE INTO doc_triage VALUES (?,?,?,?,?)", (k, verdict, labels[k], run_id, dbm.now()))
        conn.execute("INSERT OR REPLACE INTO reads (key, model, started, seconds, ok, findings, run_id) VALUES (?,?,?,?,?,?,?)",
                     (f"triage:reports:{run_id}:{i}", "haiku", dbm.now(), secs, 1, len(yes), run_id))
        conn.commit()
        checked += len(batch)
        kept += len(yes)

    def keep(u):
        if u.get("rank") != 2 or u.get("bypass"):
            return True
        v = verdicts.get(u["doc_key"])
        return v == "yes" or (v is None and failed)   # not checked yet: wait for the next run, unless the check broke
    return [u for u in units if keep(u)], checked, kept


def triage_maybes(conn, reader, run_id, log):
    rows = conn.execute("""SELECT source_id, meeting_id, title FROM items WHERE source_id LIKE 't2:%'
                           AND triage='maybe' ORDER BY first_seen DESC""").fetchall()
    batches = [rows[i:i + TITLE_BATCH] for i in range(0, len(rows), TITLE_BATCH)][:MAX_TITLE_BATCHES]
    yes_total = 0
    for batch in batches:
        try:
            yes, secs = reader.triage_titles([r["title"] for r in batch])
        except UsageLimit:
            raise
        except Exception as e:
            log.append(f"title triage failed: {e}")
            break
        yes_set = set(yes)
        for i, r in enumerate(batch, 1):
            conn.execute("UPDATE items SET triage=?, triage_reason=? WHERE source_id=? AND meeting_id=? AND title=?",
                         ("yes" if i in yes_set else "no_model", "cheap model", r["source_id"], r["meeting_id"], r["title"]))
        yes_total += len(yes_set)
        conn.execute("INSERT OR REPLACE INTO reads (key, model, started, seconds, ok, findings, run_id) VALUES (?,?,?,?,?,?,?)",
                     (f"triage:{run_id}:{batch[0]['title'][:40]}:{len(batch)}", "haiku", dbm.now(), secs, 1, len(yes_set), run_id))
        conn.commit()
    return len(batches), yes_total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=int, default=None, help="maximum reads today (default: config/settings.json)")
    ap.add_argument("--per-run", type=int, default=None, help="maximum reads this run (default: config/settings.json)")
    ap.add_argument("--model", default=None, help="model for full reads (default: config/settings.json, e.g. sonnet)")
    ap.add_argument("--triage-only", action="store_true", help="run the quick title check only and list its choices")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backlog-only", action="store_true",
                    help="read only while a backlog boost is on (the weekend run); otherwise do nothing")
    ap.add_argument("--no-title-triage", action="store_true", help="skip the cheap-model title triage this run")
    args = ap.parse_args()

    if args.backlog_only:
        boost = read_settings().get("boost") or {}
        if not (boost.get("until") and dt.date.today().isoformat() <= boost["until"]):
            print("No backlog boost on, so the weekend run has nothing extra to do.")
            return 0

    conn = dbm.connect(ROOT / "watcher.db")
    conn.executescript(SCHEMA_SQL)
    for col in ("triage", "triage_reason", "docs_json"):
        if col not in {r[1] for r in conn.execute("PRAGMA table_info(items)")}:
            conn.execute(f"ALTER TABLE items ADD COLUMN {col} TEXT")
    rules, tiers, t2reg = Rules(), region_tiers(), tier2_regions()
    schemes = schemes_by_region(rules)
    run_id = conn.execute("INSERT INTO runs (job, started) VALUES ('read', ?)", (dbm.now(),)).lastrowid
    conn.commit()
    log = []

    today = dt.date.today().isoformat()
    used = conn.execute("SELECT COUNT(*) FROM reads WHERE started LIKE ? AND key NOT LIKE 'triage:%' AND ok=1",
                        (today + "%",)).fetchone()[0]
    cfg = read_settings()
    # Each run stops well short of the plan's 5-hour allowance: at most per_run reads, within the daily cap.
    per_run = args.per_run if args.per_run is not None else int(cfg.get("per_run", 50))
    budget = max(0, min(per_run, daily_cap(args.cap) - used))
    model = args.model or cfg.get("model") or None
    # WATCHER.md section 10: if the last run hit the plan's usage limit, cut back in this order:
    # 1. local council (tier 2) reads; 2. tier 1 reports to their first two pages; never tier 1 minutes.
    last = conn.execute("SELECT notes FROM runs WHERE job='read' AND finished IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    backing_off = bool(last and last["notes"] and "USAGE LIMIT" in last["notes"])
    if backing_off:
        log.append("Backing off after the last run hit the usage limit: no local council reads this run.")

    if args.dry_run:
        units = build_units(conn, rules, tiers, t2reg)
        print(f"{len(units)} units waiting; {budget} reads left today.\n")
        for u in units[:budget]:
            print(f"  {'CPC ' if u['cpc'] else ''}{u['tier']:<8} {u['meeting_date']} {u['body'][:24]:<24} "
                  f"{(u['title'] or '')[:55]}")
        return 0

    try:
        reader = Reader(model=model, threshold=rules.money_threshold)
    except ReaderUnavailable as e:
        print(f"Not reading: {e}")
        return 1

    try:
        n_batches, n_yes = (0, 0) if (args.no_title_triage or backing_off) else triage_maybes(conn, reader, run_id, log)
    except UsageLimit as e:
        n_batches, n_yes = 0, 0
        log.append(f"USAGE LIMIT reached during title triage; nothing read this run. ({e})")
        conn.execute("UPDATE runs SET finished=?, notes=? WHERE id=?", (dbm.now(), "\n".join(log), run_id))
        conn.commit()
        print(log[-1])
        return 0
    units = build_units(conn, rules, tiers, t2reg)
    try:
        units, n_checked, n_kept = triage_reports(conn, reader, units, run_id, log)
    except UsageLimit as e:
        log.append(f"USAGE LIMIT reached during the report title check; nothing read this run. ({e})")
        conn.execute("UPDATE runs SET finished=?, notes=? WHERE id=?", (dbm.now(), "\n".join(log), run_id))
        conn.commit()
        print(log[-1])
        return 0
    if args.triage_only:
        rows = conn.execute("SELECT verdict, label FROM doc_triage WHERE run_id=? ORDER BY verdict DESC, label",
                            (run_id,)).fetchall()
        for r in rows:
            print(f"  {r['verdict']:<4} {r['label']}")
        print(f"\nTitle check: {n_checked} papers checked, {n_kept} worth reading. {len(units)} units would be read "
              f"(at {budget} a day).")
        conn.execute("UPDATE runs SET finished=?, notes=? WHERE id=?",
                     (dbm.now(), f"Title check only: {n_checked} checked, {n_kept} worth reading.", run_id))
        conn.commit()
        return 0
    if backing_off:
        units = [u for u in units if u["tier"] != "local"]
    fetcher = make_fetcher()
    hit_limit = False
    reads = kept_total = dropped_total = 0
    started = dt.datetime.now()
    for u in units:
        if reads >= budget:
            break
        if u["pages"] is None:
            u["pages"] = load_tier2_pages(conn, fetcher, u)
            conn.commit()
            if not u["pages"]:
                conn.execute("INSERT OR REPLACE INTO reads (key, source_id, doc_url, started, ok, error, run_id) "
                             "VALUES (?,?,?,?,?,?,?)", (u["key"], u["source_id"], u["doc_url"], dbm.now(), 1,
                                                       "no text", run_id))
                continue
        meta = dict(title=u["title"], body=u["body"], meeting_date=u["meeting_date"], item=u["item"])
        try:
            findings, secs = reader.read_document(meta, u["pages"], schemes.get(u["region"], []))
        except UsageLimit as e:
            hit_limit = True
            log.append(f"USAGE LIMIT reached after {reads} reads; the rest carry over. ({e})")
            break
        except Exception as e:
            log.append(f"read failed: {u['title']}: {e}")
            conn.execute("INSERT OR REPLACE INTO reads (key, source_id, doc_url, started, ok, error, run_id) "
                         "VALUES (?,?,?,?,?,?,?)", (u["key"], u["source_id"], u["doc_url"], dbm.now(), 0, str(e)[:300], run_id))
            conn.commit()
            reads += 1
            continue
        reads += 1
        kept, dropped = verify_all(findings, dict(u["pages"]), u.get("alt"))
        for f, status, note in [(f, "verified", "ok") for f in kept] + [(f, "dropped", why) for f, why in dropped]:
            fid = hashlib.sha1(f"{u['doc_url']}|{f.get('quote')}|{f.get('item')}".encode()).hexdigest()[:12]
            conn.execute("""INSERT OR REPLACE INTO findings (id, run_id, read_key, source_id, region, body, tier, meeting_id,
                            meeting_date, item, kind, themes, summary, decision, money, schemes, new_scheme,
                            why_it_matters, quote, doc_url, page, exempt_parts, confidence, status, check_note, created)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         (fid, run_id, u["key"], u["source_id"], u["region"], u["body"], u["tier"], u["meeting_id"],
                          u["meeting_date"], f.get("item") or u["item"], f.get("kind"), json.dumps(f.get("themes") or []),
                          f.get("summary"), f.get("decision"), f.get("money"), json.dumps(f.get("schemes") or []),
                          f.get("new_scheme"), f.get("why_it_matters"), f.get("quote"), u["doc_url"], f.get("page"),
                          int(bool(f.get("exempt_parts"))), f.get("confidence"), status, note, dbm.now()))
            if status == "dropped":
                log.append(f"dropped: {u['title'][:50]}: {note}")
        kept_total += len(kept)
        dropped_total += len(dropped)
        conn.execute("""INSERT OR REPLACE INTO reads (key, source_id, doc_url, model, started, seconds, ok, findings, kept, run_id)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     (u["key"], u["source_id"], u["doc_url"], model or "default", dbm.now(), secs, 1, len(findings), len(kept), run_id))
        conn.commit()
        print(f"read {reads:>3}/{budget}: {u['body'][:22]:<22} {(u['title'] or '')[:45]:<45} "
              f"{len(kept)} kept, {len(dropped)} dropped ({secs:.0f}s)", flush=True)

    left = max(0, len(units) - reads)
    minutes = (dt.datetime.now() - started).total_seconds() / 60
    if hit_limit:
        print(log[-1])
    summary = (("USAGE LIMIT: stopped early. " if hit_limit else "") + f"Read {reads} documents in {minutes:.0f} min: {kept_total} findings verified, {dropped_total} dropped. "
               f"Title triage: {n_batches} batches, {n_yes} said yes. Report title check: {n_checked} checked, "
               f"{n_kept} worth reading. {left} waiting for the next run.")
    conn.execute("UPDATE runs SET finished=?, notes=? WHERE id=?", (dbm.now(), summary + "\n" + "\n".join(log[-200:]), run_id))
    conn.commit()
    print("\n" + summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
