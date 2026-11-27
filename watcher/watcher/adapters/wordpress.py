"""WordPress PDF-list adapter (Tees Valley, Cardiff Capital Region).

Each committee is a page where meetings appear as date headings, with the PDFs for that meeting
listed underneath. 'Committees' are configured by URL, since there is no index to discover them from.
"""
from __future__ import annotations

import datetime as dt
import html
import re
from typing import Dict, List
from urllib.parse import urljoin

from ..http import Fetcher, Response
from ..models import Committee, Document, Meeting, guess_kind

_DATE = re.compile(r"(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|August|"
                   r"September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\w*\s+(\d{4})", re.I)


def _clean(s: str) -> str:
    return re.sub(r"<[^>]+>|\s+", " ", html.unescape(s)).strip()


def parse_date(s: str):
    m = _DATE.search(s)
    if not m:
        return None
    mon = m.group(2)[:3].title()
    try:
        return dt.datetime.strptime(f"{m.group(1)} {mon} {m.group(3)}", "%d %b %Y").date()
    except ValueError:
        return None


class WordPressPdfList:
    kind = "wordpress"

    def __init__(self, fetcher: Fetcher, committees: Dict[str, dict]):
        """committees: {id: {"title": ..., "url": ...}}"""
        self.f = fetcher
        self.committees = committees

    def list_committees(self) -> List[Committee]:
        return [Committee(cid, c["title"]) for cid, c in self.committees.items()]

    def _parse(self, committee_id: str) -> List[Meeting]:
        url = self.committees[committee_id]["url"]
        text = self.f.get(url).text()
        start = text.find("<main")
        text = text[start:] if start > 0 else text
        meetings: Dict[str, Meeting] = {}
        current = None
        token = re.compile(r"(<h[1-6][^>]*>.*?</h[1-6]>)|<a [^>]*href=\"([^\"]+\.pdf)\"[^>]*>(.*?)</a>", re.S | re.I)
        for m in token.finditer(text):
            if m.group(1):
                d = parse_date(_clean(m.group(1)))
                current = None
                if d:
                    mid = f"{committee_id}-{d.isoformat()}"
                    current = meetings.setdefault(mid, Meeting(mid, committee_id, d.isoformat(), "", url))
            elif current is not None:
                title = _clean(m.group(3))
                href = urljoin(url, html.unescape(m.group(2)))
                if all(doc.url != href for doc in current.documents):
                    current.documents.append(Document(title, href, guess_kind(title)))
        return sorted(meetings.values(), key=lambda x: x.date)

    def list_meetings(self, committee_id: str, since: dt.date, until: dt.date) -> List[Meeting]:
        return [m for m in self._parse(committee_id) if since.isoformat() <= m.date <= until.isoformat()]

    def get_meeting(self, meeting: Meeting) -> Meeting:
        return meeting   # documents are already attached by list_meetings

    def fetch_document(self, url: str) -> Response:
        return self.f.get(url)
