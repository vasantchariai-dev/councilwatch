"""Load settings and tier 1 config, and build the right adapter for each body."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .adapters.moderngov import ModernGov
from .adapters.northgate import Northgate
from .adapters.wordpress import WordPressPdfList
from .http import Fetcher

ROOT = Path(__file__).resolve().parent.parent


def load_settings() -> dict:
    return json.loads((ROOT / "config" / "settings.json").read_text())


def make_fetcher(settings: dict = None) -> Fetcher:
    s = settings or load_settings()
    ua = s["user_agent"]
    # The contact address is set by the person running the watcher, not stored in the repo.
    contact = os.environ.get(s.get("contact_email_env", "WATCHER_CONTACT_EMAIL"), "").strip()
    if contact:
        ua = ua.rstrip(")") + f"; contact {contact})"
    return Fetcher(ua, ROOT / s["cache_dir"], float(s["min_seconds_between_requests_per_host"]))


def load_tier1() -> list:
    return json.loads((ROOT / "config" / "tier1.json").read_text())["bodies"]


def adapter_for(body: dict, fetcher: Fetcher):
    kind = body["adapter"]
    if kind == "moderngov":
        return ModernGov(fetcher, body["base"])
    if kind == "northgate":
        return Northgate(fetcher, body["base"], titles=body["committees"])
    if kind == "wordpress":
        return WordPressPdfList(fetcher, body["committees"])
    raise ValueError(f"unknown adapter {kind}")
