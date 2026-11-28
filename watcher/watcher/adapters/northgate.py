"""Northgate (Glasgow) adapter.

Chain: allBodyMeetings.asp -> Agenda.asp?meetingid= -> submissiondocuments.asp?submissionid=
-> viewDoc.asp?c=<code> (an HTML wrapper) -> viewSelectedDocument.asp?c=<code> (the PDF).
"""
from __future__ import annotations

import datetime as dt
import html
import re
from typing import List
from urllib.parse import quote_plus

from ..http import Fetcher, Response
from ..models import Committee, Document, Item, Meeting, guess_kind


def _clean(s: str) -> str:
    return re.sub(r"<[^>]+>|\s+", " ", html.unescape(s)).strip()


class Northgate:
    kind = "northgate"

    def __init__(self, fetcher: Fetcher, base_url: str, titles: dict = None):
        self.f = fetcher
        self.base = base_url.rstrip("/") + "/"
        self.titles = titles or {}   # bodyid -> title (the pages need bodytitle to render)

    def list_committees(self) -> List[Committee]:
        # The list is paged; page 0 and page 1 can both show the first page, so only stop when a page
        # past the first two adds nothing new.
        out, seen, page = [], set(), 0
        while page < 25:
            text = self.f.get(f"{self.base}allCommittees.asp?sort=1&page={page}").text()
            found = re.findall(r'bodyid=(\d+)&amp;bodytitle=([^"]+)"', text)
            new = [(i, t) for i, t in found if i not in seen]
            if not new and page >= 2:
                break
            for i, t in new:
                seen.add(i)
                out.append(Committee(i, _clean(t.replace("+", " ").replace("%2C", ",").replace("%2F", "/"))))
            page += 1
        return out

    def list_meetings(self, committee_id: str, since: dt.date, until: dt.date) -> List[Meeting]:
        title = quote_plus(self.titles.get(committee_id, ""))
        out = []
        for year in range(since.year, until.year + 1):
            text = self.f.get(f"{self.base}allBodyMeetings.asp?bodyid={committee_id}"
                              f"&bodytitle={title}&MeetingYear={year}").text()
            for mid, d in re.findall(r'Agenda\.asp\?meetingid=(\d+)"[^>]*>\s*(\d\d/\d\d/\d{4})', text):
                day = dt.datetime.strptime(d, "%d/%m/%Y").date()
                if since <= day <= until:
                    out.append(Meeting(mid, committee_id, day.isoformat(), "",
                                       f"{self.base}Agenda.asp?meetingid={mid}"))
        return sorted({m.id: m for m in out}.values(), key=lambda m: m.date)

    def get_meeting(self, meeting: Meeting) -> Meeting:
        text = self.f.get(meeting.url).text()
        meeting.items = []
        # Each table row holds an item number/title and a "View Papers" link to its submission.
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S | re.I):
            sub = re.search(r"submissiondocuments\.asp\?submissionid=(\d+)", row)
            cells = [_clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]
            cells = [c for c in cells if c and c.lower() != "view papers"]
            if not sub and not cells:
                continue
            if not sub:
                continue
            title = max(cells, key=len) if cells else ""
            number = cells[0] if cells and cells[0] != title else ""
            item = Item(number, title, restricted="exempt" in row.lower() or "restricted" in row.lower())
            item.documents = self._submission_docs(sub.group(1), title)
            meeting.items.append(item)
        return meeting

    def _submission_docs(self, submission_id: str, fallback_title: str) -> List[Document]:
        text = self.f.get(f"{self.base}submissiondocuments.asp?submissionid={submission_id}").text()
        docs = []
        for code, label in re.findall(r'viewDoc\.asp\?c=([A-Za-z0-9]+)"[^>]*>(.*?)</a>', text, re.S):
            title = _clean(label) or fallback_title
            docs.append(Document(title, f"{self.base}viewSelectedDocument.asp?c={code}", guess_kind(title)))
        return docs

    def fetch_document(self, url: str) -> Response:
        return self.f.get(url)
