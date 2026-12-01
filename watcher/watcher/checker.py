"""Checking pass: every finding is checked against the source text before it can go in the digest.

  - the quote must appear verbatim on the stated page (ignoring line breaks, spacing and curly quotes);
  - the quote must be 25 words or fewer. A quote of up to 40 words that is verbatim on the page is cut to
    its first 25 words (ending "…"), which are still the paper's exact words; a longer one is dropped;
  - every £ figure in the summary, decision and money fields must appear in the source text.

Findings that fail are dropped and logged with the reason. Nothing is ever "fixed" by guessing.
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .themes import money_figures

_TRANS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                        " ": " ", "•": " ", "": " "})


def norm(s: str) -> str:
    s = s.translate(_TRANS)
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)     # words split across lines with a hyphen
    return re.sub(r"\s+", " ", s).strip().lower()


def check(finding: dict, pages: Dict[int, str], alt: Dict[int, str] = None) -> Tuple[bool, str]:
    """pages: the text Claude read. alt: the same pages extracted another way (e.g. column layout)."""
    alt = alt or {}
    quote = (finding.get("quote") or "").strip().strip('"').strip("“”")
    if not quote:
        return False, "no quote"
    words = len(quote.split())
    if words > 40:
        return False, f"quote is {words} words (limit 25)"
    try:
        page = int(finding.get("page"))
    except (TypeError, ValueError):
        return False, "no page number"
    if page not in pages:
        return False, f"page {page} is not in the text that was read"
    q = norm(quote).rstrip(".…")
    if q not in norm(pages[page]) and q not in norm(alt.get(page, "")):
        elsewhere = [p for p, t in pages.items() if q in norm(t)]
        return False, (f"quote not on page {page} (found on page {elsewhere[0]})" if elsewhere
                       else "quote not found verbatim in the source")

    if words > 25:                                   # verbatim but too long: keep the paper's first 25 words
        finding["quote"] = " ".join(quote.split()[:25]).rstrip(",;:") + "…"

    source_figures = set(money_figures(" ".join(pages.values()) + " " + " ".join(alt.values())))
    claimed = " ".join(str(finding.get(k) or "") for k in ("summary", "decision", "money"))
    missing = [f for f in money_figures(claimed) if not any(abs(f - s) < 0.0015 for s in source_figures)]
    if missing:
        return False, "figure not in source: " + ", ".join(f"£{m:g}m" for m in missing)
    return True, "ok"


def verify_all(findings: List[dict], pages: Dict[int, str], alt: Dict[int, str] = None
               ) -> Tuple[List[dict], List[Tuple[dict, str]]]:
    kept, dropped = [], []
    for f in findings:
        ok, why = check(f, pages, alt)
        (kept if ok else dropped).append(f if ok else (f, why))
    return kept, dropped
