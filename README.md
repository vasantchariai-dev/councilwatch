# councilwatch

Regional intelligence for Connected Places Catapult's Local Growth team. Everything in this repo is drawn from public information.

The repo has two parts:

- **Regional intelligence map:** a static map of the ten priority regions and their schemes.
  - The brief is [CLAUDE.md](CLAUDE.md).
  - The data is in [data/](data/): `regions.json` and `schemes.json`, which are the source of truth.
- **Council papers watcher:** reads council and combined authority papers and produces a weekly digest. It also proposes map updates in `updates/`.
  - The brief is [WATCHER.md](WATCHER.md).
  - The code is in [watcher/](watcher/).

## Status

- **Map:** not started.
- **Watcher:** phases 1 to 5 are built: sources, change detection, reading and checking, the weekly digest and alerts, and the daily schedule with map update branches. Phase 6 (language trends) starts once four weeks of papers have built up. Setup steps: [watcher/SETUP.md](watcher/SETUP.md). Coverage: [watcher/reports/coverage.md](watcher/reports/coverage.md).

## Watcher quick start

The watcher needs Python 3.9 or later, and uses only the standard library for now.

```bash
cd watcher
export WATCHER_CONTACT_EMAIL="you@example.org"   # added to the User-Agent
python3 scripts/check_tier1.py                    # last three meetings per tier 1 committee
```
