"""Phase 1 acceptance check: every tier 1 body returns its last three meetings with document links.

Usage (from the watcher folder):  python3 scripts/check_tier1.py
Writes reports/tier1_check.md and prints a one-line summary per committee.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher.http import Blocked, FetchError  # noqa: E402
from watcher.sources import ROOT, adapter_for, load_tier1, make_fetcher  # noqa: E402

TODAY = dt.date.today()
SINCE = TODAY - dt.timedelta(days=365)


def main() -> int:
    fetcher = make_fetcher()
    lines = [f"# Tier 1 check: last three meetings with documents", "",
             f"Run {TODAY.isoformat()}. Meetings held on or before today, looking back 12 months.", ""]
    summary = []
    only = set(sys.argv[1:])   # optional region IDs, e.g. wy yny ne
    for body in load_tier1():
        if only and body["region"] not in only:
            continue
        lines += [f"## {body['body']} ({body['region']})", ""]
        if body.get("mode") == "skip":
            lines += [f"**Skipped for now.** {body.get('status_note', '')}", ""]
            summary.append((body["body"], "-", "skipped"))
            print(f"{body['body']:<28} skipped for now", flush=True)
            continue
        if body.get("mode") == "titles_only":
            lines += [f"**Titles only:** PDFs are refused, so only meeting dates and item titles are used.", ""]
        ad = adapter_for(body, fetcher)
        for cid, c in body["committees"].items():
            title = c["title"] if isinstance(c, dict) else c
            try:
                past = [m for m in ad.list_meetings(cid, SINCE, TODAY) if "cancel" not in m.status.lower()]
                last3 = past[-3:]
                rows = []
                meeting_errors = []
                for m in reversed(last3):
                    try:
                        ad.get_meeting(m)
                    except FetchError as e:   # one bad meeting shouldn't fail the committee
                        meeting_errors.append(f"- [{m.date}]({m.url}): could not load ({e})")
                        continue
                    docs = [d for d in m.all_documents() if d.url]
                    restricted = sum(1 for i in m.items if i.restricted)
                    rows.append((m, docs, restricted))
                with_docs = sum(1 for _, d, _ in rows if d)
                status = f"{len(rows)} meetings, {with_docs} with documents"
                if meeting_errors:
                    status += f", {len(meeting_errors)} failed to load"
                lines.append(f"### {title} ({cid}): {status}")
                lines += meeting_errors
                for m, docs, restricted in rows:
                    extra = f", {restricted} restricted items" if restricted else ""
                    if "page unavailable" in m.status:
                        extra += " (meeting page refused; item documents from web service)"
                    lines.append(f"- [{m.date}]({m.url}): {len(m.items)} items, {len(docs)} documents{extra}")
                    for d in docs[:3]:
                        lines.append(f"  - [{d.kind}] [{d.title or 'untitled'}]({d.url})")
                lines.append("")
            except Blocked as e:
                status = f"BLOCKED: {e}"
                lines += [f"### {title} ({cid}): needs manual", f"- {e}", ""]
            except (FetchError, Exception) as e:  # report every failure, never skip silently
                status = f"FAILED: {type(e).__name__}: {e}"
                lines += [f"### {title} ({cid}): failed", f"- {type(e).__name__}: {e}", ""]
            summary.append((body["body"], title, status))
            print(f"{body['body']:<28} {title[:45]:<45} {status}", flush=True)

    lines += ["", f"HTTP requests made: {fetcher.requests_made}", ""]
    out = ROOT / "reports" / ("tier1_check_partial.md" if only else "tier1_check.md")
    out.write_text("\n".join(lines))
    print(f"\nWrote {out}  ({fetcher.requests_made} requests)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
