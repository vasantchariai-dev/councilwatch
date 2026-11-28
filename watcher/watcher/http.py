"""Polite HTTP fetching: per-host rate limit, robots.txt, on-disk cache with conditional requests.

Standard library only (works on Python 3.9+).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class Blocked(Exception):
    """The site refused us (403/429, bot check, or robots.txt). Mark the source 'needs manual'."""


class FetchError(Exception):
    """The request failed after retries (network error or 5xx)."""


@dataclass
class Response:
    url: str            # final URL after redirects
    status: int         # 200, or 304 when served from cache after revalidation
    body: bytes
    content_type: str
    from_cache: bool

    def text(self) -> str:
        m = re.search(r"charset=([\w-]+)", self.content_type or "", re.I)
        return self.body.decode(m.group(1) if m else "utf-8", errors="replace")


class Robots:
    """Minimal robots.txt matcher that supports the * and $ wildcards (urllib.robotparser doesn't)."""

    def __init__(self, text: str, agent_token: str):
        groups: List[Tuple[List[str], List[Tuple[bool, str]]]] = []
        agents: List[str] = []
        rules: List[Tuple[bool, str]] = []
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, val = [p.strip() for p in line.split(":", 1)]
            key = key.lower()
            if key == "user-agent":
                if not last_was_agent and (agents or rules):
                    groups.append((agents, rules))
                    agents, rules = [], []
                agents.append(val.lower())
                last_was_agent = True
            elif key in ("allow", "disallow"):
                rules.append((key == "allow", val))
                last_was_agent = False
            else:
                last_was_agent = False
        if agents or rules:
            groups.append((agents, rules))
        token = agent_token.lower()
        specific = [r for a, r in groups if any(x != "*" and x in token for x in a)]
        chosen = specific or [r for a, r in groups if "*" in a]
        self.rules = [rule for rs in chosen for rule in rs]

    @staticmethod
    def _pattern(path: str) -> re.Pattern:
        anchored = path.endswith("$")
        core = re.escape(path.rstrip("$")).replace(r"\*", ".*")
        return re.compile("^" + core + ("$" if anchored else ""))

    def allowed(self, path: str) -> bool:
        best: Optional[Tuple[int, bool]] = None
        for allow, rule in self.rules:
            if rule == "":
                continue  # "Disallow:" with no value allows everything
            if self._pattern(rule).match(path):
                if best is None or len(rule) > best[0] or (len(rule) == best[0] and allow):
                    best = (len(rule), allow)
        return True if best is None else best[1]


class Fetcher:
    def __init__(self, user_agent: str, cache_dir: Path, min_interval: float = 2.0, retries: int = 2,
                 timeout: float = 120.0):
        self.user_agent = user_agent
        self.agent_token = user_agent.split("/")[0]
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = min_interval
        self.retries = retries
        self.timeout = timeout
        self._last: Dict[str, float] = {}
        self._robots: Dict[str, Robots] = {}
        self.requests_made = 0

    # -- politeness -------------------------------------------------------
    def _wait(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            gap = time.monotonic() - last
            if gap < self.min_interval:
                time.sleep(self.min_interval - gap)
        self._last[host] = time.monotonic()

    def _raw(self, url: str, headers: Dict[str, str], timeout: Optional[float] = None):
        host = urllib.parse.urlsplit(url).netloc
        self._wait(host)
        self.requests_made += 1
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, **headers})
        return urllib.request.urlopen(req, timeout=timeout or self.timeout)

    def robots_for(self, url: str) -> Robots:
        parts = urllib.parse.urlsplit(url)
        key = f"{parts.scheme}://{parts.netloc}"
        if key not in self._robots:
            text = ""
            try:
                with self._raw(key + "/robots.txt", {}) as r:
                    text = r.read().decode("utf-8", errors="replace")
            except Exception:
                text = ""  # no robots.txt, or unreachable: no rules
            self._robots[key] = Robots(text, self.agent_token)
        return self._robots[key]

    # -- cache ------------------------------------------------------------
    def _cache_paths(self, url: str) -> Tuple[Path, Path]:
        h = hashlib.sha256(url.encode()).hexdigest()
        d = self.cache_dir / h[:2]
        return d / (h + ".body"), d / (h + ".json")

    # -- main entry point -------------------------------------------------
    def get(self, url: str, use_cache: bool = True, timeout: Optional[float] = None) -> Response:
        url = safe_url(url)
        parts = urllib.parse.urlsplit(url)
        path = parts.path + ("?" + parts.query if parts.query else "")
        if not self.robots_for(url).allowed(path or "/"):
            raise Blocked(f"robots.txt disallows {url}")

        body_p, meta_p = self._cache_paths(url)
        meta = json.loads(meta_p.read_text()) if (use_cache and meta_p.exists() and body_p.exists()) else None
        headers: Dict[str, str] = {}
        if meta:
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("last_modified"):
                headers["If-Modified-Since"] = meta["last_modified"]

        err: Optional[Exception] = None
        for attempt in range(self.retries + 1):
            try:
                with self._raw(url, headers, timeout) as r:
                    body = r.read()
                    ctype = r.headers.get("Content-Type", "")
                    final = r.geturl()
                    if _looks_like_bot_check(body, ctype):
                        raise Blocked(f"bot check or CAPTCHA page at {url}")
                    body_p.parent.mkdir(parents=True, exist_ok=True)
                    body_p.write_bytes(body)
                    meta_p.write_text(json.dumps({
                        "url": url, "final_url": final, "content_type": ctype,
                        "etag": r.headers.get("ETag"), "last_modified": r.headers.get("Last-Modified"),
                        "fetched": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }))
                    return Response(final, r.status, body, ctype, False)
            except urllib.error.HTTPError as e:
                if e.code == 304 and meta:
                    return Response(meta.get("final_url", url), 304, body_p.read_bytes(),
                                    meta.get("content_type", ""), True)
                if e.code in (401, 403, 429):
                    raise Blocked(f"HTTP {e.code} from {url}") from e
                if e.code == 404:
                    raise FetchError(f"HTTP 404 for {url}") from e
                err = e
            except Blocked:
                raise
            except Exception as e:  # timeouts, connection resets
                err = e
            time.sleep(2 * (attempt + 1))
        raise FetchError(f"{url}: {err}")


def safe_url(url: str) -> str:
    """Percent-encode spaces and other unsafe characters, leaving existing %XX escapes alone."""
    p = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(p.path, safe="/%:@!$&'()*+,;=-._~")
    query = urllib.parse.quote(p.query, safe="=&%:@!$'()*+,;/?-._~")
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, query, p.fragment))


def _looks_like_bot_check(body: bytes, ctype: str) -> bool:
    if "html" not in (ctype or "").lower() or len(body) > 60000:
        return False
    head = body[:20000].lower()
    return any(s in head for s in (b"captcha", b"cf-challenge", b"challenge-platform",
                                   b"verify you are human", b"azure front door"))
