"""Theme rules, scheme names and money figures: plain keyword scanning, no AI."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT.parent
WINDOW = 60   # characters either side of a match in which an exclude phrase cancels it


def _pattern(term: str) -> re.Pattern:
    strict = term.isupper() and len(term.replace("&", "")) <= 5      # AI, CPC, MDC, R&D
    core = re.escape(term).replace(r"\ ", r"\s+").replace(r"\-", r"[-\s]?")
    return re.compile(rf"(?<![\w&]){core}(?![\w&])", 0 if strict else re.IGNORECASE)


@dataclass
class Theme:
    name: str
    weight: float
    include: List[Tuple[str, re.Pattern]]
    exclude: List[re.Pattern]


@dataclass
class ScanResult:
    themes: Dict[str, Dict[str, int]] = field(default_factory=dict)   # theme -> {term: count}
    schemes: Dict[str, int] = field(default_factory=dict)             # scheme id -> count
    max_money_m: float = 0.0
    score: float = 0.0

    def theme_names(self) -> List[str]:
        return [t for t, terms in self.themes.items() if terms]


class Rules:
    def __init__(self, path: Path = ROOT / "config" / "themes.yaml",
                 schemes_path: Path = PROJECT / "data" / "schemes.json"):
        cfg = yaml.safe_load(path.read_text())
        self.money_threshold = float(cfg.get("money_threshold_gbp_m", 5))
        self.themes = [Theme(name, float(t.get("weight", 1.0)),
                             [(term, _pattern(str(term))) for term in t.get("include") or []],
                             [_pattern(str(x)) for x in t.get("exclude") or []])
                       for name, t in cfg["themes"].items()]
        self.schemes: Dict[str, List[Tuple[str, re.Pattern, str]]] = {}   # region -> [(id, pattern, name)]
        for s in json.loads(schemes_path.read_text())["schemes"]:
            for n in [s["name"]] + list(s.get("aliases") or []):
                if len(n) >= 3:
                    self.schemes.setdefault(s["region"], []).append((s["id"], _pattern(n), n))

    def scan(self, text: str, region: Optional[str] = None) -> ScanResult:
        res = ScanResult()
        for th in self.themes:
            hits: Dict[str, int] = {}
            for term, pat in th.include:
                abbrev = term.isupper() and len(term) <= 5
                for m in pat.finditer(text):
                    lo = max(0, m.start() - WINDOW)
                    window = text[lo: m.end() + WINDOW]
                    cancelled = False
                    for x in th.exclude:
                        for e in x.finditer(window):
                            overlaps = e.start() + lo < m.end() and e.end() + lo > m.start()
                            # an exclude phrase cancels the match it's part of ("police station");
                            # abbreviations can also be cancelled by a nearby expansion
                            if overlaps or abbrev:
                                cancelled = True
                                break
                        if cancelled:
                            break
                    if cancelled:
                        continue
                    hits[term] = hits.get(term, 0) + 1
            res.themes[th.name] = hits
            res.score += th.weight * min(sum(hits.values()), 10)
        for sid, pat, _name in self.schemes.get(region, []) if region else []:
            n = len(pat.findall(text))
            if n:
                res.schemes[sid] = res.schemes.get(sid, 0) + n
        res.max_money_m = max(money_figures(text), default=0.0)
        return res

    def worth_full_read(self, res: ScanResult) -> Tuple[bool, str]:
        reasons = []
        if res.theme_names():
            reasons.append("themes: " + ", ".join(res.theme_names()))
        if res.schemes:
            reasons.append("schemes: " + ", ".join(sorted(res.schemes)))
        if res.max_money_m >= self.money_threshold:
            reasons.append(f"£{res.max_money_m:g}m")
        return bool(reasons), "; ".join(reasons)


_MONEY = re.compile(r"£\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(bn|billion|m|million|k|thousand)?\b", re.IGNORECASE)


def money_figures(text: str) -> List[float]:
    """All £ figures in the text, in £ millions."""
    out = []
    for num, unit in _MONEY.findall(text):
        v = float(num.replace(",", ""))
        u = (unit or "").lower()
        if u in ("bn", "billion"):
            v *= 1000
        elif u in ("m", "million"):
            pass
        elif u in ("k", "thousand"):
            v /= 1000
        else:
            v /= 1_000_000          # a plain figure like £12,500,000
        out.append(round(v, 3))
    return out
