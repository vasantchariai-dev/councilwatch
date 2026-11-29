# Access requests: who to ask and where it stands

**Update (29 November 2026):** re-tested everything. All the strategic bodies' blocks had lifted (they looked temporary), so their letters aren't needed. The local councils below marked `to send` still refuse, mostly through robots.txt.

**On hold (27 November 2026):** these places are skipped for now. Nothing has been sent. Send tier 1 first when you pick this up. Find each democratic services address on the council's own contact page. They aren't listed here, because I haven't checked them; please don't guess. When a council replies, update the status here. Once access is allowed, I'll switch the source on in `config/` and re-test it.

Status values: `to send`, `sent YYYY-MM-DD`, `allowed`, `declined`, `no reply`.

## Tier 1 (use [request_tier1.md](request_tier1.md))

| Region | Body | Problem | Raise with | Status |
|---|---|---|---|---|
| wy | West Yorkshire Combined Authority | Every PDF returns 403 on westyorkshire.moderngov.co.uk. robots.txt also blocks named AI crawlers and sets ai-train=no. The letter is open about AI summarising. | WYCA Democratic Services (may need to raise with Civica) | **not needed**: open again when re-tested on 2026-11-29 |
| yny | York and North Yorkshire Combined Authority | Every PDF returns 403 on yorknorthyorks-ca.moderngov.co.uk | YNYCA Democratic Services (may need to raise with Civica) | **not needed**: open again when re-tested on 2026-11-29 |
| ne | North East Mayoral Strategic Authority | Every PDF returns 403 on northeast-ca.moderngov.co.uk | North East MSA Democratic Services (may need to raise with Civica) | **not needed**: open again when re-tested on 2026-11-29 |
| ccr | South East Wales CJC (Cardiff Capital Region) | The whole of www.cardiffcapitalregion.wales returns 403 | CCR governance team | **not needed**: open again when re-tested on 2026-11-29 |

## Tier 2: blocked (use [request_tier2.md](request_tier2.md), "blocked" paragraph)

| Region | Council | Problem | Status |
|---|---|---|---|
| wy | Leeds | democracy.leeds.gov.uk returns 403 | to send |
| em | North East Derbyshire | democracy site and homepage return 403 | to send |
| em | Amber Valley | bot check on homepage | to send |
| tv | Stockton-on-Tees | homepage returns 403 | to send |
| ne | South Tyneside | homepage returns 403 | **not needed**: site open again on 2026-11-29; needs a reader built |
| ne | Sunderland | homepage returns 403 | **not needed**: site open again on 2026-11-29; needs a reader built |
| gcr | East Renfrewshire | homepage returns 403 | **not needed**: site open again on 2026-11-29; needs a reader built |
| bel | Mid and East Antrim | bot check on homepage | to send |

## Tier 2: robots.txt restricts (use [request_tier2.md](request_tier2.md), "robots.txt" paragraph)

| Region | Council | Problem | Status |
|---|---|---|---|
| wm | Birmingham | CMIS: Disallow: / | to send |
| wm | Walsall | CMIS: Disallow: / | to send |
| em | South Derbyshire | CMIS: Disallow: / | to send |
| em | Derby | ModernGov pages disallowed | to send |
| gcr | Renfrewshire | CMIS: Disallow: / | to send |
| gcr | North Lanarkshire | CMIS: Disallow: / | to send |
| gcr | West Dunbartonshire | CMIS: Disallow: / | to send |
| gcr | Inverclyde | homepage disallowed | to send |

## Impact if all were allowed

- **Tier 1:** all ten bodies would be fully readable.
- **Tier 2:** coverage would reach 71 of 73 (97%), once the remaining adapters are built. South Lanarkshire and Vale of Glamorgan still need identifying.

Leeds and Birmingham are the biggest gaps, so they're worth sending early.
