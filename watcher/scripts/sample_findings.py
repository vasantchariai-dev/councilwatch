"""Phase 3 acceptance: pick 20 verified findings at random for a person to review.

Writes reports/findings_review.md. Each finding links to the paper at the quoted page, so the quote and
figures can be checked against the source in one click.

Usage (from the watcher folder):  .venv/bin/python scripts/sample_findings.py [n]
"""
from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGIONS = {r["id"]: r for r in json.loads((ROOT.parent / "data" / "regions.json").read_text())["regions"]}


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    c = sqlite3.connect(ROOT / "watcher.db")
    c.row_factory = sqlite3.Row
    verified = c.execute("SELECT * FROM findings WHERE status='verified'").fetchall()
    dropped = c.execute("SELECT check_note FROM findings WHERE status='dropped'").fetchall()
    random.seed()
    sample = random.sample(verified, min(n, len(verified)))
    sample.sort(key=lambda f: (REGIONS.get(f["region"], {}).get("tier", "local") != "priority", f["region"] or "zz",
                               f["meeting_date"] or ""))

    reasons = Counter(d["check_note"].split(" (")[0].split(":")[0] for d in dropped)
    lines = ["# Findings to review", "",
             f"{len(sample)} findings picked at random from {len(verified)} that passed the checking pass. "
             f"{len(dropped)} others were dropped by the check and never reach the digest.", "",
             "For each one, open the link: it goes to the paper at the quoted page. Check that:",
             "1. the quote is on that page, word for word;",
             "2. the summary and any £ figures are right;",
             "3. it's worth knowing about.", "",
             "Mark each one **OK**, **Wrong** (say what), or **Not useful**.", ""]
    if reasons:
        lines += ["**Why findings were dropped:** " + "; ".join(f"{k} ({v})" for k, v in reasons.most_common()), ""]
    for i, f in enumerate(sample, 1):
        reg = REGIONS.get(f["region"], {})
        where = reg.get("name", f["region"] or "local council")
        tier = reg.get("tier", "")
        link = f"{f['doc_url']}#page={f['page']}" if f["page"] and "decisions:" not in (f["read_key"] or "") else f["doc_url"]
        themes = ", ".join(json.loads(f["themes"] or "[]"))
        lines += [f"## {i}. {where}{f' ({tier})' if tier else ''}: {f['body']}, {f['meeting_date']}", "",
                  f"**Item:** {f['item'] or 'not stated'}  ",
                  f"**Kind:** {f['kind']} · **Themes:** {themes or 'none'} · **Confidence:** {f['confidence']}", "",
                  f"{f['summary']}", ""]
        if f["decision"]:
            lines += [f"**Decision:** {f['decision']}", ""]
        if f["money"]:
            lines += [f"**Money:** {f['money']}", ""]
        schemes = json.loads(f["schemes"] or "[]")
        if schemes or f["new_scheme"]:
            lines += [f"**Schemes:** {', '.join(schemes) or '-'}" + (f" · **Possible new scheme:** {f['new_scheme']}"
                                                                     if f["new_scheme"] else ""), ""]
        lines += [f"**Why it matters:** {f['why_it_matters']}", "",
                  f"> \"{f['quote']}\"", "",
                  f"[Open the paper at page {f['page']}]({link})", "",
                  "Review: ☐ OK ☐ Wrong ☐ Not useful. Notes: ", ""]
    (ROOT / "reports" / "findings_review.md").write_text("\n".join(lines))
    print(f"Wrote reports/findings_review.md: {len(sample)} of {len(verified)} verified findings; {len(dropped)} dropped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
