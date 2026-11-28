"""ModernGov adapter: uses the public mgWebService.asmx, falls back to the public HTML pages."""
from __future__ import annotations

import datetime as dt
import html
import re
import xml.etree.ElementTree as ET
from typing import List
from urllib.parse import urljoin, urlsplit, urlunsplit

from ..http import Blocked, Fetcher, FetchError, Response
from ..models import Committee, Document, Item, Meeting, guess_kind


def _uk(d: dt.date) -> str:
    return d.strftime("%d/%m/%Y")


def _iso(uk: str) -> str:
    return dt.datetime.strptime(uk.strip(), "%d/%m/%Y").date().isoformat()


def _true(e: ET.Element, tag: str) -> bool:
    return (e.findtext(tag) or "").strip().lower() == "true"


class ModernGov:
    kind = "moderngov"

    def __init__(self, fetcher: Fetcher, base_url: str):
        self.f = fetcher
        self.base = base_url.rstrip("/") + "/"

    def _ws(self, method: str, **params) -> ET.Element:
        q = "&".join(f"{k}={v}" for k, v in params.items())
        # Some sites (e.g. Belfast) take two minutes or more to build GetMeeting for large meetings.
        r = self.f.get(f"{self.base}mgWebService.asmx/{method}" + (f"?{q}" if q else ""), timeout=240)
        return ET.fromstring(r.body)

    # -- interface ----------------------------------------------------------
    def list_committees(self) -> List[Committee]:
        root = self._ws("GetCommittees")
        out = []
        for c in root.iter("committee"):
            title = html.unescape(c.findtext("committeetitle") or "").strip()
            active = not (_true(c, "committeedeleted") or _true(c, "committeeexpired"))
            if re.search(r"\btest\b|^zz", title, re.I):
                active = False
            out.append(Committee(c.findtext("committeeid").strip(), title, active,
                                 (c.findtext("committeecategory") or "").strip()))
        return out

    def list_meetings(self, committee_id: str, since: dt.date, until: dt.date) -> List[Meeting]:
        try:
            root = self._ws("GetMeetings", lCommitteeId=committee_id, sFromDate=_uk(since), sToDate=_uk(until))
        except (FetchError, ET.ParseError):
            return self._list_meetings_html(committee_id, since, until)
        out = []
        for m in root.iter("meeting"):
            mid = (m.findtext("meetingid") or "").strip()
            out.append(Meeting(mid, committee_id, _iso(m.findtext("meetingdate")),
                               (m.findtext("meetingstatus") or "").strip(),
                               f"{self.base}ieListDocuments.aspx?CId={committee_id}&MId={mid}"))
        return sorted(out, key=lambda x: x.date)

    def get_meeting(self, meeting: Meeting) -> Meeting:
        root = self._ws("GetMeeting", lMeetingId=meeting.id)
        meeting.items = []
        for it in root.iter("agendaitem"):
            docs = []
            for d in it.iter("linkeddoc"):
                title = html.unescape(d.findtext("title") or "").strip()
                docs.append(Document(title, self._own_host((d.findtext("url") or "").strip()), guess_kind(title),
                                     _true(d, "isrestricted")))
            decision = re.sub(r"<[^>]+>|\s+", " ", html.unescape(it.findtext("decisionnonemptyhtmlbody") or "")).strip()
            meeting.items.append(Item((it.findtext("fulldisplaynumberformat") or "").strip(),
                                      html.unescape(it.findtext("agendaitemtitle") or "").strip(),
                                      _true(it, "isrestricted"), docs, decision))
        # Meeting-level packs aren't in the web service; take them from the public page.
        meeting.documents = self._meeting_page_docs(meeting)
        return meeting

    def fetch_document(self, url: str) -> Response:
        return self.f.get(url)

    def _own_host(self, url: str) -> str:
        """The web service often returns links on the *.moderngov.co.uk mirror. When the site has its
        own domain (e.g. governance.southyorkshire-ca.gov.uk), use that, since it's the same server and
        the mirror may refuse us. Sites whose only home is *.moderngov.co.uk are left as they are."""
        p = urlsplit(url)
        own = urlsplit(self.base)
        if p.netloc.lower().endswith(".moderngov.co.uk") and not own.netloc.lower().endswith(".moderngov.co.uk"):
            return urlunsplit((own.scheme, own.netloc, own.path.rstrip("/") + p.path, p.query, p.fragment))
        if p.netloc.lower() == own.netloc.lower() and p.scheme == "http":
            return urlunsplit(("https",) + tuple(p)[1:])
        return url

    # -- HTML fallbacks -----------------------------------------------------
    def _meeting_page_docs(self, meeting: Meeting) -> List[Document]:
        # Optional extra: some hosted sites (*.moderngov.co.uk) refuse the HTML pages but serve the
        # web service. Item documents still come from the web service, so carry on without these.
        try:
            page = self.f.get(meeting.url).text()
        except (FetchError, Blocked) as e:
            meeting.status = (meeting.status + "; " if meeting.status else "") + f"meeting page unavailable ({e})"
            return []
        have = {d.url for i in meeting.items for d in i.documents}
        docs, seen = [], set(have)
        for href, label in re.findall(r'<a[^>]+href="([^"]*(?:mgConvert2PDF|Published/|\.pdf)[^"]*)"[^>]*>(.*?)</a>',
                                      page, re.S | re.I):
            url = urljoin(self.base, html.unescape(href))
            # /documents/s4713/... is the same paper as mgConvert2PDF.aspx?ID=4713, which is less often refused
            m = re.search(r"/documents/s(\d+)/", url)
            if m:
                url = f"{self.base}mgConvert2PDF.aspx?ID={m.group(1)}"
            # Meeting-level packs (/documents/gNNN/...) repeat the item papers; decisions come from the web service.
            if "/documents/g" in url and have:
                continue
            title = re.sub(r"<[^>]+>|\s+", " ", html.unescape(label)).strip()
            low = title.lower()
            if url in seen or not any(k in low for k in ("agenda", "minutes", "decision", "pack", "supplement")):
                continue
            seen.add(url)
            docs.append(Document(title, url, guess_kind(title)))
        return docs

    def _list_meetings_html(self, committee_id: str, since: dt.date, until: dt.date) -> List[Meeting]:
        page = self.f.get(f"{self.base}ieListMeetings.aspx?CommitteeId={committee_id}").text()
        out = []
        for mid, label in re.findall(r'ieListDocuments\.aspx\?CId=\d+&amp;MId=(\d+)[^>]*>([^<]+)', page):
            try:
                d = dt.datetime.strptime(html.unescape(label).replace("\xa0", " ")[:11].strip(), "%d %b %Y").date()
            except ValueError:
                continue
            if since <= d <= until:
                out.append(Meeting(mid, committee_id, d.isoformat(), "",
                                   f"{self.base}ieListDocuments.aspx?CId={committee_id}&MId={mid}"))
        return sorted(out, key=lambda x: x.date)
