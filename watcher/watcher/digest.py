"""The weekly digest: gather verified findings from the database and render them as HTML and plain text.

Plain code only. Nothing here calls Claude, and nothing goes in the digest unless the checking pass
verified it (findings.status = 'verified').

Sections follow WATCHER.md section 7.1:
  1. subject line, 2. the five that matter, 3. by region (priority first, then regions we're watching),
  4. tracked schemes that moved, 5. new schemes spotted, 6. language this week, 7. coming up, 8. coverage.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import re
import sqlite3
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .themes import Rules, money_figures

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT.parent

# Words that suggest a scheme is in trouble. Used for the "at risk" label and the count in the subject line.
AT_RISK = re.compile(r"\bat risk\b|\bred[- ]rated\b|\brated red\b|\bred rating\b|\bpaused\b|\bslipp(?:ed|age)\b|"
                     r"\bcancel(?:led|lation)\b|\bwithdrawn\b|\bfunding gap\b|\bshortfall\b|\boverspend\b|"
                     r"\bcost overrun\b|\bunaffordable\b|\bde-?scoped?\b|\bstalled\b", re.I)
ROUTINE = re.compile(r"\s*(item\s*\d+\w?\s*[-.:]?\s*)?(minutes|apologies|declarations?|chair'?s? announcements)\b", re.I)
KIND_POINTS = {"decision": 20, "report": 8, "discussion": 5, "announcement": 5}
TIER_POINTS = {"priority": 10, "watching": 5}
DAY = dt.timedelta(days=1)


@dataclass
class Finding:
    row: dict
    score: float = 0.0
    cpc: bool = False
    at_risk: bool = False
    money_m: float = 0.0
    schemes: List[str] = field(default_factory=list)      # ids from data/schemes.json
    watch: List[str] = field(default_factory=list)        # watch terms (config/watch_terms.yaml) it's about
    themes: List[str] = field(default_factory=list)

    def __getattr__(self, name):          # f.summary, f.body, ... read straight from the row
        try:
            return self.row[name]
        except KeyError:
            raise AttributeError(name)

    @property
    def link(self) -> str:
        url = self.row["doc_url"] or ""
        if self.row["page"] and "decisions:" not in (self.row["read_key"] or "") and url:
            return f"{url}#page={self.row['page']}"
        return url

    @property
    def link_label(self) -> str:
        if "decisions:" in (self.row["read_key"] or ""):
            return "Meeting page"
        return f"Paper, page {self.row['page']}" if self.row["page"] else "Paper"

    @property
    def headline(self) -> str:
        """One line of what happened: the decision if there was one, else the first sentence of the summary."""
        text = (self.row["decision"] or "").strip() or (self.row["summary"] or "").strip()
        m = re.match(r"(.+?[.!?])(\s|$)", text)
        return (m.group(1) if m else text).strip()


@dataclass
class Digest:
    week_start: dt.date
    week_end: dt.date
    built: dt.datetime
    subject: str = ""
    top: List[Finding] = field(default_factory=list)
    regions: List[dict] = field(default_factory=list)          # [{id,name,tier,decisions,reports,to_watch,more}]
    schemes: List[dict] = field(default_factory=list)          # [{id,name,stage,findings}]
    new_schemes: List[Finding] = field(default_factory=list)
    coming_up: List[dict] = field(default_factory=list)
    coverage: List[str] = field(default_factory=list)
    finding_ids: List[str] = field(default_factory=list)       # everything shown, logged when sent
    counts: Dict[str, int] = field(default_factory=dict)
    region_counts: Dict[str, int] = field(default_factory=dict)  # findings per region, for the map picture
    map_url: str = ""
    audience: Optional[dict] = None       # a tailored copy: {"name", "regions": [ids], "note"}; None for the full digest


_STOP = {"the", "and", "of", "for", "to", "a", "an", "in", "on", "update", "report", "item", "part", "fund",
         "appendix", "app", "programme", "approval", "approvals", "paper"}


def _words(f: "Finding") -> set:
    return {w for w in re.findall(r"[a-z]{3,}", (f.item or "").lower()) if w not in _STOP}


def pick_top(found: List["Finding"], n: int) -> List["Finding"]:
    """The highest-scoring findings, but at most one about any scheme or watch term, and none whose item title
    is mostly the same words as one already picked (the same fund often turns up in several papers)."""
    top, used = [], set()
    for f in found:
        keys = set(f.schemes + f.watch)
        w = _words(f)
        if keys & used or any(w and len(w & _words(t)) / len(w | _words(t)) >= 0.4 for t in top):
            continue
        top.append(f)
        used |= keys
        if len(top) == n:
            break
    for f in found:                       # a quiet week: fill up with the next best
        if len(top) == n:
            break
        if f not in top:
            top.append(f)
    return top


def week_ending(today: dt.date) -> dt.date:
    """The last Sunday on or before today."""
    return today - dt.timedelta(days=(today.weekday() + 1) % 7)


def _date(s: Optional[str]) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def nice_date(d, year: bool = False) -> str:
    d = _date(d) if isinstance(d, str) else d
    if not d:
        return "date not known"
    return f"{d.day} {d.strftime('%B')}" + (f" {d.year}" if year else "")


def _norm_item(s: str) -> str:
    s = re.sub(r"^(item\s*)?\d+[a-z]?\s*[-.:)]?\s*", "", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


class Builder:
    def __init__(self, conn: sqlite3.Connection, settings: dict):
        self.c = conn
        self.cfg = settings.get("digest", {})
        self.rules = Rules()
        regions = json.loads((PROJECT / "data" / "regions.json").read_text())["regions"]
        self.regions = OrderedDict((r["id"], r) for r in sorted(
            regions, key=lambda r: (r.get("tier") != "priority", regions.index(r))))
        self.scheme_info = {s["id"]: s for s in json.loads((PROJECT / "data" / "schemes.json").read_text())["schemes"]}
        # Watch terms: keyed by map scheme id where there is one, else "term:<name>".
        self.watch_info = {k: t for k, t in self.rules.watch_info.items() if k not in self.scheme_info}
        self.tier1 = {b["region"]: b for b in json.loads((ROOT / "config" / "tier1.json").read_text())["bodies"]}

    # -- choosing and scoring ----------------------------------------------------------------------
    def _enrich(self, row: sqlite3.Row) -> Finding:
        f = Finding(dict(row))
        claimed = " ".join(str(row[k] or "") for k in ("summary", "decision", "money"))
        f.money_m = max(money_figures(claimed), default=0.0)
        # Only the paper's own words count: the model's summary and "why it matters" always mention CPC.
        text = " ".join(str(row[k] or "") for k in ("quote", "item"))
        f.cpc = bool(self.rules.scan(text).themes.get("watch_for_us"))
        f.at_risk = bool(AT_RISK.search(" ".join(str(row[k] or "") for k in ("summary", "decision", "quote"))))
        linked = json.loads(row["schemes"] or "[]")
        f.schemes = [s for s in linked if s in self.scheme_info]
        # Watch terms: those Claude linked it to, plus any named in the finding itself.
        f.watch = [s for s in linked if s in self.watch_info]
        named = " ".join(str(row[k] or "") for k in ("item", "summary", "decision", "quote"))
        f.watch += [k for k in self.rules.scan(named, row["region"]).watch if k not in f.watch and k in self.watch_info]
        f.themes = json.loads(row["themes"] or "[]")
        f.score = ((100 if f.cpc else 0) + KIND_POINTS.get(row["kind"], 0) + TIER_POINTS.get(row["tier"], 0)
                   + min(30.0, 10 * math.log10(1 + f.money_m)) + (10 if f.schemes or f.watch else 0)
                   + 3 * len(f.themes) + (3 if row["confidence"] == "high" else 0) + (8 if f.at_risk else 0)
                   + (4 if row["new_scheme"] else 0))
        return f

    def candidates(self, week_end: dt.date, include_sent: bool) -> List[Finding]:
        """Verified findings not yet sent in a digest, for meetings up to two weeks after the week ends."""
        horizon = (week_end + dt.timedelta(days=14)).isoformat()
        sql = "SELECT * FROM findings WHERE status='verified' AND (meeting_date IS NULL OR meeting_date <= ?)"
        if not include_sent:
            sql += " AND id NOT IN (SELECT finding_id FROM digest_log)"
        rows = self.c.execute(sql, (horizon,)).fetchall()
        found = sorted((self._enrich(r) for r in rows), key=lambda f: -f.score)
        # The same agenda item often yields findings from both its report and the minutes: keep the best two.
        per_item: Counter = Counter()
        seen_quotes = set()
        kept = []
        for f in found:
            q = re.sub(r"\W+", " ", (f.quote or "").lower()).strip()
            key = (f.source_id, f.meeting_id, _norm_item(f.item) or q)
            if q in seen_quotes or per_item[key] >= 2:
                continue
            seen_quotes.add(q)
            per_item[key] += 1
            kept.append(f)
        return kept

    # -- the sections ------------------------------------------------------------------------------
    def build(self, week_end: dt.date, include_sent: bool = False, audience: Optional[dict] = None) -> Digest:
        """audience: build a tailored copy for one person, with only the findings and meetings in their regions."""
        if audience and audience.get("note"):
            audience = dict(audience, note=audience["note"].replace("{regions}", region_list(audience["regions"]))
                            .replace("{name}", audience.get("name", "").split(" ")[0]))
        d = Digest(week_end - dt.timedelta(days=6), week_end, dt.datetime.now(), audience=audience)
        found = self.candidates(week_end, include_sent)
        if audience:
            found = [f for f in found if f.region in audience["regions"]]
        d.finding_ids = [f.id for f in found]
        cap = int(self.cfg.get("max_per_region", 6))

        d.top = pick_top(found, 5)
        top_ids = {f.id for f in d.top}
        for rid, reg in self.regions.items():
            mine = [f for f in found if f.region == rid and f.id not in top_ids]
            if not mine:
                continue
            past = [f for f in mine if (_date(f.meeting_date) or week_end) <= week_end]
            ahead = [f for f in mine if (_date(f.meeting_date) or week_end) > week_end]
            decisions = [f for f in past if f.kind == "decision"]
            reports = [f for f in past if f.kind != "decision"]
            shown = sorted(mine, key=lambda f: -f.score)[:cap]
            ids = {f.id for f in shown}
            d.regions.append(dict(
                id=rid, name=reg["name"], tier=reg.get("tier", "priority"),
                decisions=[f for f in decisions if f.id in ids],
                reports=[f for f in reports if f.id in ids],
                to_watch=sorted([f for f in ahead if f.id in ids], key=lambda f: f.meeting_date or ""),
                more=len(mine) - len(shown)))

        by_scheme: Dict[str, List[Finding]] = {}
        for f in found:
            if ROUTINE.match(f.item or "") or not (f.kind == "decision" or f.money_m):
                continue                      # "moved" means a decision or new money, not a passing mention
            for s in f.schemes + f.watch:
                by_scheme.setdefault(s, []).append(f)
        order = list(self.regions)

        def region_of(sid):
            return (self.scheme_info.get(sid) or self.watch_info.get(sid) or {}).get("region")

        for sid, fs in sorted(by_scheme.items(), key=lambda kv: (order.index(region_of(kv[0]))
                                                                  if region_of(kv[0]) in order else 99,
                                                                  kv[0] in self.watch_info)):
            fs.sort(key=lambda f: (f.kind != "decision", not f.money_m, -f.score))
            if sid in self.scheme_info:
                info = self.scheme_info[sid]
                d.schemes.append(dict(id=sid, name=info["name"], stage=info.get("stage", ""), region=info["region"],
                                      watch=False, findings=fs[:2]))
            else:
                t = self.watch_info[sid]
                d.schemes.append(dict(id=t.get("scheme_id") or "", name=t["name"], stage="", region=t["region"],
                                      watch=True, kind=t.get("kind", "term"), findings=fs[:2]))

        names = set()
        for f in found:
            n = (f.new_scheme or "").strip()
            if n and n.lower() not in names and n.lower() not in ("null", "none"):
                names.add(n.lower())
                d.new_schemes.append(f)

        d.region_counts = dict(Counter(f.region for f in found if f.region))
        d.map_url = self.cfg.get("map_url", "")
        d.coming_up = self.coming_up(week_end)
        if audience:
            d.coming_up = [m for m in d.coming_up if m["region_id"] in audience["regions"]]
            bodies = [self.tier1[r]["body"] for r in audience["regions"] if r in self.tier1]
            d.coverage = [f"This copy covers {region_list(audience['regions'])}: committee papers from "
                          f"{', '.join(bodies)}, and from the local councils in the area whose papers we can read."]
        else:
            d.coverage = self.coverage(d, found)
        n_dec = sum(1 for f in found if f.kind == "decision" and (_date(f.meeting_date) or week_end) <= week_end)
        n_risk = sum(1 for f in found if f.at_risk)
        d.counts = dict(findings=len(found), decisions=n_dec, at_risk=n_risk, cpc=sum(f.cpc for f in found))
        d.subject = (f"Regional intelligence{': ' + region_list(audience['regions']) + ',' if audience else ':'} "
                     f"week to {nice_date(week_end)} – {n_dec} decision{'s' * (n_dec != 1)}, {n_risk} at risk")
        return d

    def coming_up(self, week_end: dt.date) -> List[dict]:
        start, end = week_end + DAY, week_end + dt.timedelta(days=14)
        rows = self.c.execute(
            """SELECT m.*, s.body, c.title AS committee FROM meetings m JOIN sources s ON s.id=m.source_id
               LEFT JOIN committees c ON c.source_id=m.source_id AND c.id=m.committee_id
               WHERE s.tier=1 AND m.date BETWEEN ? AND ? ORDER BY m.date, s.id""",
            (start.isoformat(), end.isoformat())).fetchall()
        out = []
        for m in rows:
            committee = m["committee"] or (self.tier1.get(m["source_id"], {}).get("committees") or {}).get(
                m["committee_id"]) or m["committee_id"].replace("-", " ").capitalize()
            if isinstance(committee, dict):
                committee = committee.get("title") or m["committee_id"]
            items = [r["title"] for r in self.c.execute(
                "SELECT title FROM items WHERE source_id=? AND meeting_id=? ORDER BY rowid", (m["source_id"], m["id"]))]
            hits = [t for t in items if self.rules.worth_full_read(self.rules.scan(t, m["source_id"]))[0]]
            if not items and not self.c.execute("SELECT 1 FROM documents WHERE source_id=? AND meeting_id=?",
                                                (m["source_id"], m["id"])).fetchone():
                note = "agenda not published yet"
            else:
                note = ""
            reg = self.regions.get(m["source_id"], {})
            hits = [t for t in hits if not ROUTINE.match(t)]
            body, cl = m["body"], committee.lower()
            label = (committee if body.lower() in cl else body if cl in body.lower() else f"{body}: {committee}")
            out.append(dict(region_id=m["source_id"], date=m["date"], body=body, committee=committee, label=label, url=m["url"], region=reg.get("name", ""),
                            tier=reg.get("tier", ""), items=hits[:3], more_items=max(0, len(hits) - 3), note=note))
        out.sort(key=lambda x: (x["date"], x["tier"] != "priority"))
        return out

    def coverage(self, d: Digest, found: List[Finding]) -> List[str]:
        ws, we = d.week_start.isoformat(), (d.week_end + DAY).isoformat()
        q = lambda sql, *a: self.c.execute(sql, a).fetchone()[0]
        t1_total = len(self.tier1)
        t1_ok = q("SELECT COUNT(*) FROM sources WHERE tier=1 AND last_ok >= ? AND last_ok < ?", ws, we)
        t1_off = [f"{b['body']} ({b.get('status_note') or b.get('documents_note') or 'not watched'})".split(" (HTTP")[0]
                  for b in self.tier1.values() if b.get("mode") == "skip"]
        titles_only = [b["body"] for b in self.tier1.values() if b.get("mode") == "titles_only"]
        t2_ok = q("SELECT COUNT(*) FROM sources WHERE tier=2 AND last_ok >= ? AND last_ok < ?", ws, we)
        statuses = Counter()
        tsv = ROOT / "config" / "tier2_sources.tsv"
        for line in tsv.read_text().splitlines():
            if line.startswith("#") or not line.strip():
                continue
            cols = line.split("\t")
            statuses[(cols[5] if len(cols) > 5 else "").split(":")[0].split(" (")[0]] += 1
        t2_total = sum(statuses.values())
        new_docs = q("SELECT COUNT(*) FROM documents WHERE first_seen >= ? AND first_seen < ?", ws, we)
        blocked = q("SELECT COUNT(*) FROM documents WHERE status='blocked' AND first_seen >= ? AND first_seen < ?", ws, we)
        failed = q("SELECT COUNT(*) FROM documents WHERE status='failed' AND first_seen >= ? AND first_seen < ?", ws, we)
        reads = self.c.execute("SELECT COUNT(*), COALESCE(SUM(seconds),0) FROM reads WHERE ok=1 AND started >= ? "
                               "AND started < ?", (ws, we)).fetchone()
        read_fail = q("SELECT COUNT(*) FROM reads WHERE ok=0 AND started >= ? AND started < ?", ws, we)
        dropped = q("SELECT COUNT(*) FROM findings WHERE status='dropped' AND created >= ? AND created < ?", ws, we)
        last_read = self.c.execute("SELECT notes FROM runs WHERE job='read' AND notes IS NOT NULL ORDER BY id DESC "
                                   "LIMIT 1").fetchone()
        waiting = re.search(r"(\d+) waiting", last_read["notes"]) if last_read else None
        limit_hit = q("SELECT COUNT(*) FROM runs WHERE job='read' AND notes LIKE '%USAGE LIMIT%' AND started >= ? "
                      "AND started < ?", ws, we)
        last_fetch = q("SELECT MAX(COALESCE(finished, started)) FROM runs WHERE job='fetch'")
        out = [f"Strategic bodies (tier 1): {t1_ok} of {t1_total} checked this week."
               + (f" Not watched: {'; '.join(t1_off)}." if t1_off else "")
               + (f" Agenda titles and decision wording only, because their papers can't be downloaded: "
                  f"{', '.join(titles_only)}." if titles_only else ""),
               f"Local councils (tier 2): we can cover {statuses.get('covered', 0)} of {t2_total} councils, and "
               f"{t2_ok} council sites were checked this week. Not covered yet: "
               + ", ".join(f"{v} {COVER_WORDS.get(k, k)}" for k, v in statuses.items() if k != "covered") + ".",
               f"Papers: {new_docs} new this week. {blocked} couldn't be downloaded because the site refuses "
               f"them (the agenda-only bodies above)" + (f"; {failed} failed to download" if failed else "") + ".",
               f"Read by Claude: {reads[0]} documents, {round(reads[1] / 60)} minutes in all"
               + (f"; {read_fail} reads failed" if read_fail else "")
               + (f"; the plan's usage limit was reached {limit_hit} time{'s' * (limit_hit != 1)}" if limit_hit else "")
               + ".",
               f"Checking pass: {d.counts.get('findings', len(found))} findings in this digest; {dropped} dropped "
               f"because the quote or a figure couldn't be found in the paper.",
               (f"Carried over: {waiting.group(1)} documents waiting to be read." if waiting else
                "Carried over: none."),
               f"Data last fetched: {_fmt_time(last_fetch)}."]
        wl = ROOT / "state" / "watch_terms_log.json"
        if wl.exists():
            week = [e for e in json.loads(wl.read_text()) if ws <= e.get("date", "") < we]
            added = [n for e in week for n in e.get("added", [])]
            removed = [n for e in week for n in e.get("removed", [])]
            failed = sum(1 for e in week if e.get("error"))
            if added or removed or failed:
                out.append(("Watch list from the map: "
                           + (f"{len(added)} scheme{'s' * (len(added) != 1)} added ({', '.join(added)}). " if added else "")
                           + (f"{len(removed)} removed ({', '.join(removed)}). " if removed else "")
                           + (f"Couldn't be read on {failed} morning{'s' * (failed != 1)}." if failed else "")).strip())
        mu = ROOT / "state" / "map_updates.json"
        if mu.exists():
            m = json.loads(mu.read_text())
            if m.get("date") == dt.date.today().isoformat():
                out.append("Proposed map updates: none this week." if not m.get("branch") else
                           f"Proposed map updates: {m['patches']} scheme updates and {m['new']} possible new schemes "
                           f"on branch {m['branch']}. " + ("It's on GitHub for review." if m.get("pushed") else
                                                            "Publish it from GitHub Desktop to review it."))
        return out


COVER_WORDS = {"needs adapter": "need a new reader built", "skipped": "skipped (blocked, or robots.txt asks us not to)",
               "not identified": "with no committee system found"}


def _fmt_time(s: Optional[str]) -> str:
    if not s:
        return "never"
    t = dt.datetime.fromisoformat(s)
    return f"{nice_date(t.date(), year=True)} at {t.strftime('%H:%M')}"


# -- rendering --------------------------------------------------------------------------------------
E = lambda s: html.escape(str(s or ""), quote=True)
FONT = "font-family:Arial,Helvetica,sans-serif;"
COLOUR = "color:#0b0c0c;"
LINK = "color:#1d70b8;text-decoration:underline;"
MUTED = "color:#505a5f;"
RED = "color:#d4351c;"


def title_of(f: Finding) -> str:
    t = (f.item or "Item not named").strip()
    letters = [c for c in t if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8 and len(letters) > 6:
        small = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or", "the", "to", "with"}
        words = t.lower().split()
        t = " ".join(w if (i and w in small) else w[:1].upper() + w[1:] for i, w in enumerate(words))
        t = re.sub(r"\b(wmca|symca|emcca|gmca|wyca|tvca|lcrca|ynyca|cpc|uk|mdc|mdz|crsts|tcr)\b",
                   lambda m: m.group(1).upper(), t)
    return t


def scheme_line(s: dict) -> str:
    if s["watch"]:
        what = f"a {s.get('kind', 'term')} on our watch list, not yet in our data"
        return f"{what} · {s['id']}" if s["id"] else what
    return f"On the map as: {s['stage'].replace('_', ' ')} · {s['id']}"


def short_money(m: str, n: int = 3) -> str:
    parts = [x.strip() for x in re.split(r";\s*", m or "") if x.strip()]
    return "; ".join(parts[:n]) + (" and more" if len(parts) > n else "")


def _where(f: Finding) -> str:
    return f"{f.body}, {nice_date(f.meeting_date)}"


def _tags(f: Finding) -> List[str]:
    tags = []
    if f.cpc:
        tags.append("Mentions CPC")
    if f.at_risk:
        tags.append("At risk")
    if f.exempt_parts:
        tags.append("Part exempt")
    return tags


def map_alt(d: Digest) -> str:  # noqa: D401
    parts = [f"{REGION_NAMES.get(r, r)} {n}" for r, n in sorted(d.region_counts.items(), key=lambda kv: -kv[1])]
    return ("Map of the 13 regions, priority regions in green and regions we're watching in orange. Findings this "
            "week: " + (", ".join(parts) if parts else "none") + ".")


def render_html(d: Digest, map_src: str = None) -> str:
    p = lambda inner, style="": f'<p style="margin:0 0 10px 0;{style}">{inner}</p>'
    a = lambda url, text: f'<a href="{E(url)}" style="{LINK}">{E(text)}</a>' if url else E(text)
    a_img = lambda url, img: f'<a href="{E(url)}">{img}</a>' if url else img
    on_map = lambda key, val: (f' <a href="{E(d.map_url)}#{key}={E(val)}" style="{LINK}font-size:14px;font-weight:normal;">'
                               f'on the map</a>') if d.map_url and val else ""
    h2 = lambda t: (f'<h2 style="{FONT}{COLOUR}font-size:20px;line-height:1.3;margin:28px 0 12px 0;padding-top:12px;'
                    f'border-top:2px solid #b1b4b6;">{E(t)}</h2>')
    h3 = lambda t: f'<h3 style="{FONT}{COLOUR}font-size:18px;line-height:1.3;margin:20px 0 8px 0;">{E(t)}</h3>'
    h4 = lambda t: f'<h4 style="{FONT}{COLOUR}font-size:16px;margin:14px 0 6px 0;">{E(t)}</h4>'

    def tag_html(f):
        tags = _tags(f)
        return (" " + " ".join(f'<strong style="{RED if t == "At risk" else ""}">[{E(t)}]</strong>' for t in tags)
                if tags else "")

    def item(f: Finding, short: bool = False) -> str:
        title = title_of(f)
        out = [p(f"<strong>{E(title)}</strong>{tag_html(f)}<br>"
                 f'<span style="{MUTED}font-size:14px;">{E(_where(f))}</span>', "margin-bottom:4px;")]
        out.append(p(E(f.headline if short else f.summary), "margin-bottom:4px;"))
        if not short and f.decision and f.decision.strip() not in (f.summary or ""):
            out.append(p(f"<strong>Decision:</strong> {E(f.decision)}", "margin-bottom:4px;"))
        if f.money:
            out.append(p(f"<strong>Money:</strong> {E(f.money)}", "margin-bottom:4px;"))
        out.append(p(a(f.link, f.link_label), "margin-bottom:16px;font-size:14px;"))
        return "".join(out)

    aud = d.audience
    body = [f'<h1 style="{FONT}{COLOUR}font-size:24px;line-height:1.25;margin:0 0 6px 0;">Regional intelligence'
            + (f": {E(region_list(aud['regions']))}" if aud else "") + '</h1>',
            p(f"Week to {E(nice_date(d.week_end, year=True))}. {d.counts.get('findings', 0)} checked findings from "
              f"council and combined authority papers.", f"{MUTED}"),
            p("Every item links to the paper it came from. Each finding was checked against the paper's text "
              "before it was included.", f"{MUTED}font-size:14px;")]
    if aud and aud.get("note"):
        body.append(p(E(aud["note"]), "font-size:15px;padding:10px 12px;background:#f3f2f1;border-left:4px solid #505a5f;"))
    live = (f"{d.map_url}#region={aud['regions'][0]}" if aud and d.map_url else d.map_url)
    if map_src:
        alt = (f"Map of {region_list(aud['regions'])}." if aud else map_alt(d))
        img = (f'<img src="{E(map_src)}" width="600" alt="{E(alt)}" '
               f'style="display:block;width:100%;max-width:600px;height:auto;border:1px solid #b1b4b6;">')
        body.append(p(a_img(live, img), "margin:16px 0 4px 0;"))
    if live:
        body.append(p(f"{a(live, 'Open the live map')} (it asks for the team password"
                      + (": ask Vasant if you don't have it" if aud else "") + ").", f"{MUTED}font-size:14px;"))

    body.append(h2("The five that matter"))
    if not d.top:
        body.append(p("Nothing new this week."))
    for i, f in enumerate(d.top, 1):
        region = d_region_name(d, f)
        body.append(p(f"<strong>{i}. {E(title_of(f))}</strong>{tag_html(f)}<br>"
                      f'<span style="{MUTED}font-size:14px;">{E(region)} · {E(_where(f))}</span>', "margin-bottom:4px;"))
        body.append(p(E(f.headline), "margin-bottom:4px;"))
        body.append(p(f"<em>Why it matters:</em> {E(f.why_it_matters)}", "margin-bottom:4px;"))
        body.append(p(a(f.link, f.link_label), "margin-bottom:16px;font-size:14px;"))

    body.append(h2("By region"))
    watching_started = False
    if not d.regions:
        body.append(p("No new findings by region this week."))
    for r in d.regions:
        if r["tier"] != "priority" and not watching_started and not aud:
            watching_started = True
            body.append(h2("Regions we're watching"))
        body.append(h3(r["name"]).replace("</h3>", on_map("region", r["id"]) + "</h3>"))
        for label, key in (("Decisions", "decisions"), ("New reports", "reports"), ("Meetings to watch", "to_watch")):
            if r[key]:
                body.append(h4(label))
                body.extend(item(f) for f in r[key])
        if r["more"]:
            body.append(p(f"Plus {r['more']} lower-ranked finding{'s' * (r['more'] != 1)}, not shown.",
                          f"{MUTED}font-size:14px;"))

    body.append(h2("Tracked schemes that moved"))
    if not d.schemes:
        body.append(p("None of the schemes on the map came up this week."))
    for s in d.schemes:
        body.append(p(f"<strong>{E(s['name'])}</strong>" + (" <strong>[Watch term]</strong>" if s["watch"] else "")
                      + on_map("scheme", s["id"])
                      + f"<br><span style=\"{MUTED}font-size:14px;\">{E(scheme_line(s))}</span>", "margin-bottom:4px;"))
        for f in s["findings"]:
            money = f" {E(short_money(f.money))}." if f.money else ""
            body.append(p(f"{E(f.headline)}{money} {a(f.link, f.link_label)}", "margin-bottom:4px;font-size:15px;"))
        body.append(p("", "margin-bottom:12px;"))

    body.append(h2("New schemes spotted"))
    body.append(p("Named in the papers but not yet on the map." if aud else
                  "Possible additions to the map. Check before adding.", f"{MUTED}font-size:14px;"))
    if not d.new_schemes:
        body.append(p("None this week."))
    for f in d.new_schemes:
        body.append(p(f"<strong>{E(f.new_scheme)}</strong> ({E(d_region_name(d, f))}): {E(f.headline)} "
                      f"{a(f.link, f.link_label)}", "margin-bottom:10px;"))

    if not aud:
        body.append(h2("Language this week"))
        body.append(p("This section starts once four weeks of papers have built up, so the watcher can compare "
                      "this week with the last four.", f"{MUTED}"))

    body.append(h2("Coming up"))
    body.append(p("Strategic body meetings in the next 14 days.", f"{MUTED}font-size:14px;"))
    if not d.coming_up:
        body.append(p("No meetings found."))
    for m in d.coming_up:
        extra = ""
        if m["items"]:
            extra = "<br><span style=\"font-size:14px;\">Items of interest: " + "; ".join(E(t) for t in m["items"]) \
                    + (f"; and {m['more_items']} more" if m["more_items"] else "") + "</span>"
        elif m["note"]:
            extra = f"<br><span style=\"{MUTED}font-size:14px;\">{E(m['note'].capitalize())}.</span>"
        body.append(p(f"<strong>{E(nice_date(m['date']))}</strong>: {a(m['url'], m['label'])}"
                      f" <span style=\"{MUTED}\">({E(m['region'])})</span>{extra}", "margin-bottom:10px;"))

    body.append(h2("About this copy" if aud else "Coverage"))
    body.append("".join(p(E(line), "font-size:14px;") for line in d.coverage))
    body.append(p("Sent by the council papers watcher. It reads public committee papers only. "
                  "Findings are summaries: check the paper before quoting them.", f"{MUTED}font-size:13px;margin-top:24px;"))

    return ("<!doctype html><html lang=\"en-GB\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{E(d.subject)}</title></head>"
            f'<body style="margin:0;padding:0;background:#ffffff;">'
            f'<div style="max-width:640px;margin:0 auto;padding:16px;{FONT}{COLOUR}font-size:16px;line-height:1.45;">'
            + "".join(body) + "</div></body></html>")


REGION_NAMES = {r["id"]: r["name"] for r in json.loads((PROJECT / "data" / "regions.json").read_text())["regions"]}


def region_list(ids: List[str]) -> str:
    names = [REGION_NAMES.get(i, i) for i in ids]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def d_region_name(d: Digest, f: Finding) -> str:
    return REGION_NAMES.get(f.region, f.region or "Local council")


def render_text(d: Digest) -> str:
    """Plain text (and Markdown) version: the same content, links written out in full."""
    L: List[str] = []
    h = lambda t, ch="=": L.extend(["", t, ch * len(t), ""])

    def tags(f):
        t = _tags(f)
        return f" [{'] ['.join(t)}]" if t else ""

    def item(f: Finding):
        L.append(f"* {title_of(f)}{tags(f)}")
        L.append(f"  {_where(f)}")
        L.append(f"  {f.summary}")
        if f.decision and f.decision.strip() not in (f.summary or ""):
            L.append(f"  Decision: {f.decision}")
        if f.money:
            L.append(f"  Money: {f.money}")
        L.append(f"  {f.link_label}: {f.link}")
        L.append("")

    aud = d.audience
    L += [f"Regional intelligence{': ' + region_list(aud['regions']) if aud else ''}: week to "
          f"{nice_date(d.week_end, year=True)}", "",
          f"{d.counts.get('findings', 0)} checked findings from council and combined authority papers. Every item "
          "links to the paper it came from."]
    if aud and aud.get("note"):
        L += ["", aud["note"]]
    if d.map_url:
        L += ["", f"Live map: {d.map_url}" + (f"#region={aud['regions'][0]}" if aud else "")]
    h("The five that matter")
    if not d.top:
        L.append("Nothing new this week.")
    for i, f in enumerate(d.top, 1):
        L += [f"{i}. {title_of(f)}{tags(f)}", f"   {d_region_name(d, f)} · {_where(f)}",
              f"   {f.headline}", f"   Why it matters: {f.why_it_matters}", f"   {f.link_label}: {f.link}", ""]
    h("By region")
    watching_started = False
    for r in d.regions:
        if r["tier"] != "priority" and not watching_started and not aud:
            watching_started = True
            h("Regions we're watching")
        h(r["name"], "-")
        for label, key in (("Decisions", "decisions"), ("New reports", "reports"), ("Meetings to watch", "to_watch")):
            if r[key]:
                L += [f"{label}:", ""]
                for f in r[key]:
                    item(f)
        if r["more"]:
            L += [f"Plus {r['more']} lower-ranked finding{'s' * (r['more'] != 1)}, not shown.", ""]
    h("Tracked schemes that moved")
    if not d.schemes:
        L.append("None of the schemes on the map came up this week.")
    for s in d.schemes:
        line = scheme_line(s)
        L.append(f"* {s['name']}{' [Watch term]' if s['watch'] else ''} ({line[0].lower() + line[1:]})")
        for f in s["findings"]:
            L.append(f"  - {f.headline}{' ' + short_money(f.money) + '.' if f.money else ''} {f.link}")
        L.append("")
    h("New schemes spotted")
    L += ["Possible additions to the map. Check before adding.", ""]
    for f in d.new_schemes:
        L += [f"* {f.new_scheme} ({d_region_name(d, f)}): {f.headline} {f.link}"]
    if not d.new_schemes:
        L.append("None this week.")
    if not aud:
        h("Language this week")
        L.append("This section starts once four weeks of papers have built up.")
    h("Coming up")
    L += ["Strategic body meetings in the next 14 days.", ""]
    for m in d.coming_up:
        L.append(f"* {nice_date(m['date'])}: {m['label']} ({m['region']}) {m['url']}")
        if m["items"]:
            L.append("  Items of interest: " + "; ".join(m["items"])
                     + (f"; and {m['more_items']} more" if m["more_items"] else ""))
        elif m["note"]:
            L.append(f"  {m['note'].capitalize()}.")
    if not d.coming_up:
        L.append("No meetings found.")
    h("About this copy" if aud else "Coverage")
    L += [f"* {line}" for line in d.coverage]
    L += ["", "Sent by the council papers watcher. It reads public committee papers only. Findings are summaries: "
              "check the paper before quoting them.", ""]
    return "\n".join(L).lstrip("\n")
