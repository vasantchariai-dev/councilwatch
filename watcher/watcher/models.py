"""Common shapes returned by every adapter."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class Committee:
    id: str
    title: str
    active: bool = True
    category: str = ""


@dataclass
class Document:
    title: str
    url: str
    kind: str = "report"      # agenda | minutes | decisions | report | other
    restricted: bool = False


@dataclass
class Item:
    number: str
    title: str
    restricted: bool = False
    documents: List[Document] = field(default_factory=list)
    decision: str = ""            # decision wording, where the site publishes it per item


@dataclass
class Meeting:
    id: str
    committee_id: str
    date: str                 # ISO yyyy-mm-dd
    status: str = ""
    url: str = ""
    items: List[Item] = field(default_factory=list)
    documents: List[Document] = field(default_factory=list)   # meeting-level packs (agenda, minutes)

    def all_documents(self) -> List[Document]:
        return self.documents + [d for i in self.items for d in i.documents]


def guess_kind(title: str) -> str:
    t = title.lower()
    if "minute" in t:
        return "minutes"
    if "decision" in t:
        return "decisions"
    if "agenda" in t:
        return "agenda"
    return "report"
