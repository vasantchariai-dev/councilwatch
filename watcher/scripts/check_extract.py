"""Phase 2 acceptance: spot-check extracted text against 5 real PDFs.

For each sample it checks that the page count matches pdfinfo, and that a stored page's text matches
that same page extracted again on its own (so page numbers line up). It also writes an excerpt with a
link to the PDF at that page, so a person can compare by eye.

Usage (from the watcher folder):  python3 scripts/check_extract.py [n]
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from watcher import db as dbm  # noqa: E402
from watcher.extract import _tool  # noqa: E402
from watcher.sources import ROOT, make_fetcher  # noqa: E402


def words(s: str) -> set:
    return set(re.findall(r"[a-z0-9£%]{3,}", s.lower()))


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    conn = dbm.connect(ROOT / "watcher.db")
    rows = conn.execute("""SELECT d.*, s.body FROM documents d JOIN sources s ON s.id=d.source_id
                           WHERE d.text_status IN ('text','ocr') AND d.pages >= 3""").fetchall()
    random.seed(20261128)
    by_body = {}
    for r in rows:
        by_body.setdefault(r["body"], []).append(r)
    bodies = random.sample(sorted(by_body), min(n, len(by_body)))
    sample = [random.choice(by_body[b]) for b in bodies]
    while len(sample) < n and len(sample) < len(rows):
        extra = random.choice(rows)
        if extra not in sample:
            sample.append(extra)

    fetcher = make_fetcher()
    pdftotext, pdfinfo = _tool("pdftotext"), _tool("pdfinfo")
    out = ["# Text extraction spot-check", "",
           "Five papers picked at random, one per body where possible. For each one:",
           "- page count compared with `pdfinfo`;",
           "- one page's stored text compared with that page extracted again on its own;",
           "- an excerpt to compare by eye with the linked page.", ""]
    passed = 0
    for r in sample:
        body = fetcher.get(r["url"]).body          # served from the local cache
        pages = json.loads((ROOT / r["text_path"]).read_text())["pages"]
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / "doc.pdf"
            pdf.write_bytes(body)
            info = subprocess.run([pdfinfo, str(pdf)], capture_output=True, text=True).stdout
            true_pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
            textful = [i for i, p in enumerate(pages, 1) if len(p.split()) > 40] or [1]
            page_no = random.choice(textful)
            single = subprocess.run([pdftotext, "-layout", "-f", str(page_no), "-l", str(page_no), str(pdf), "-"],
                                    capture_output=True).stdout.decode("utf-8", "replace")
        a, b = words(pages[page_no - 1]), words(single)
        overlap = len(a & b) / max(1, len(a | b))
        ok = (true_pages == len(pages)) and overlap >= 0.95
        passed += ok
        excerpt = "\n".join(l.rstrip() for l in pages[page_no - 1].splitlines() if l.strip())[:700]
        out += [f"## {'PASS' if ok else 'CHECK'}: {r['body']}: {r['title']}", "",
                f"- Paper: [{r['title']}]({r['url']}#page={page_no})",
                f"- Pages: {len(pages)} extracted, {true_pages} in the PDF",
                f"- Page {page_no}: {overlap:.0%} word match with the page read on its own",
                f"- Text: {r['text_status']}", "", f"Excerpt from page {page_no}:", "", "```", excerpt, "```", ""]
        print(f"{'PASS' if ok else 'CHECK'}  {r['body']:<28} pages {len(pages)}/{true_pages}  "
              f"p{page_no} match {overlap:.0%}  {r['title'][:50]}")
    out.insert(2, f"**Result: {passed} of {len(sample)} passed.**\n")
    (ROOT / "reports" / "extract_check.md").write_text("\n".join(out))
    print(f"\n{passed} of {len(sample)} passed. Wrote reports/extract_check.md")
    return 0 if passed == len(sample) else 1


if __name__ == "__main__":
    sys.exit(main())
