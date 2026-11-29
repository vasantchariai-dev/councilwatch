"""Refresh the map's entries in config/watch_terms.yaml from the map's exports/watch-list.json.

Takes every scheme the map tracks whose id isn't in data/schemes.json, with its name and aliases, and
writes it as a watch term (marked from_map: true). Entries you added by hand, and the ignore_aliases
list, are kept as they are. It never touches data/.

Runs every morning as part of the fetch job (--scheduled), and by hand with:  make refresh-watch-terms
What it added or removed is kept in state/watch_terms_log.json and reported in the weekly digest.
Options (after ARGS=, e.g. make refresh-watch-terms ARGS="--ref some-branch"):
  --ref BRANCH   read the list from another branch of the map repository (default: main)
  --file PATH    read a downloaded copy instead
  --dry-run      show what would change; write nothing
  --scheduled    for the morning job: if the map can't be reached, say so and carry on
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT.parent
TERMS = ROOT / "config" / "watch_terms.yaml"
URL = "https://raw.githubusercontent.com/vasantchariai-dev/uk-intel-map-v2/{ref}/exports/watch-list.json"
KIND = {"fund": "fund", "programme": "programme", "capital_project": "site"}   # anything else: scheme
ID_OK = re.compile(r"^[a-z]+-[a-z0-9-]{1,80}$")

HEADER = """\
# Extra names for the watcher to look for, alongside the schemes and aliases in data/schemes.json.
# Matched in tier 1 reports (their first pages) and in local council agenda item titles, within the
# entry's region only.
#
# Each entry:
#   name:       the name to look for
#   region:     region id from data/regions.json (wm, sy, gm, ...)
#   scheme_id:  the map's id for it, if it has one (used in proposed map updates); leave out if none
#   kind:       scheme, site, fund, programme or term
#   aliases:    other names for the same thing (optional)
#   from_map:   true for entries copied from the map's watch list. `make refresh-watch-terms` replaces
#               these; leave it out on entries you add yourself and they'll be kept.
#
# enabled: false switches all of these off without deleting anything.
# ignore_aliases: names that match too much (for example a common place name). They are skipped here
# and in data/schemes.json aliases. Kept when the list is refreshed.
"""


def load_terms() -> dict:
    if TERMS.exists():
        return yaml.safe_load(TERMS.read_text()) or {}
    return {}


def save_terms(doc: dict) -> None:
    body = yaml.safe_dump({"enabled": doc.get("enabled", True),
                           "ignore_aliases": doc.get("ignore_aliases") or [],
                           "terms": doc.get("terms") or []},
                          sort_keys=False, allow_unicode=True, width=110)
    TERMS.write_text(HEADER + "\n" + body)


def fetch(ref: str) -> dict:
    url = URL.format(ref=ref)
    req = urllib.request.Request(url, headers={"User-Agent": "CPC-council-watcher/0.1 (watch list refresh)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            sys.exit(f"Not found: {url}\nThe map's watch list isn't on '{ref}' yet. If it's waiting in a pull "
                     f"request, try: make refresh-watch-terms ARGS=\"--ref <its branch>\"")
        raise


def from_map(data: dict) -> list:
    regions = {r["id"] for r in json.loads((PROJECT / "data" / "regions.json").read_text())["regions"]}
    ours = {s["id"] for s in json.loads((PROJECT / "data" / "schemes.json").read_text())["schemes"]}
    out = []
    for reg in data.get("regions") or []:                 # the file is data from another repo: check it
        rid = str(reg.get("id", ""))
        if rid not in regions:
            print(f"  skipped region '{rid[:20]}': not in data/regions.json")
            continue
        for s in reg.get("schemes") or []:
            sid, name = str(s.get("id", "")), str(s.get("name", "")).strip()
            if sid in ours:
                continue
            if not ID_OK.match(sid) or not sid.startswith(rid + "-") or not 2 < len(name) < 200:
                print(f"  skipped '{sid[:40]}': id or name doesn't look right")
                continue
            aliases = [str(a).strip() for a in (s.get("aliases") or []) if isinstance(a, str) and 2 < len(a.strip()) < 120]
            entry = {"name": name, "region": rid, "scheme_id": sid, "kind": KIND.get(s.get("type"), "scheme")}
            if aliases:
                entry["aliases"] = aliases
            entry["from_map"] = True
            out.append(entry)
    return out


def log_change(added: list, removed: list, error: str = "") -> None:
    """Keep a record of changes (and failures) for the weekly digest. The last 200 entries are kept."""
    path = ROOT / "state" / "watch_terms_log.json"
    path.parent.mkdir(exist_ok=True)
    try:
        log = json.loads(path.read_text())
    except (OSError, ValueError):
        log = []
    log.append({"date": dt.date.today().isoformat(), "added": added, "removed": removed, "error": error})
    path.write_text(json.dumps(log[-200:], indent=2, ensure_ascii=False))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="main")
    ap.add_argument("--file")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--scheduled", action="store_true")
    args = ap.parse_args()
    try:
        data = json.loads(Path(args.file).read_text()) if args.file else fetch(args.ref)
    except (SystemExit, OSError, ValueError) as e:
        if not args.scheduled:
            raise
        print(f"Couldn't read the map's watch list, so the watch terms are unchanged: {e}")
        log_change([], [], error=str(e)[:200])
        return 0
    doc = load_terms()
    mine = [t for t in doc.get("terms") or [] if not t.get("from_map")]
    old = {t.get("scheme_id") for t in doc.get("terms") or [] if t.get("from_map")}
    new_map = from_map(data)
    new_ids = {t["scheme_id"] for t in new_map}
    print(f"{len(new_map)} schemes on the map that data/schemes.json doesn't have"
          f" ({len(new_ids - old)} added, {len(old - new_ids - {None})} removed since last time); "
          f"{len(mine)} entries of your own kept.")
    for sid in sorted(new_ids - old):
        print(f"  + {sid}")
    for sid in sorted(old - new_ids - {None}):
        print(f"  - {sid}")
    if args.dry_run:
        return 0
    if new_ids == old and not args.file:
        print("No change.")
        return 0
    doc["terms"] = new_map + mine
    doc.setdefault("enabled", True)
    save_terms(doc)
    names = {t["scheme_id"]: t["name"] for t in new_map}
    log_change([f"{names[i]} ({i})" for i in sorted(new_ids - old)], sorted(old - new_ids - {None}))
    print(f"Wrote {TERMS.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
