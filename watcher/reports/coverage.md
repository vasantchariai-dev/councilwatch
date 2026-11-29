# Coverage report

Phase 1, run 27 November 2026; regions updated 28 November 2026. All requests honoured `robots.txt`, spaced requests 2 seconds apart per host, and used the User-Agent `CPC-council-watcher/0.1`. The contact email comes from the `WATCHER_CONTACT_EMAIL` setting.

## Summary

Updated 28 November 2026 to follow CPC's regions map: **8 priority regions** and **5 regions we're watching**. Milton Keynes, Greater Manchester and Liverpool City Region were added that day.

- **Tier 1 (13 bodies):** all 13 are read in full from 29 November 2026. Cardiff Capital Region's site and the five hosted ModernGov sites that refused papers (York and North Yorkshire, Milton Keynes, North East, West Yorkshire, Liverpool City Region) were re-tested that day and now work.
  - **Read in full (7):** SYMCA, WMCA, EMCCA, Glasgow, Belfast, Tees Valley and Greater Manchester.
  - **Titles and decisions only, because every PDF is refused (5):** York and North Yorkshire, Milton Keynes, North East, West Yorkshire and Liverpool City Region. Where the site publishes decision wording (Milton Keynes, North East), the watcher still captures the decisions.
- **Tier 2:** 59 of 89 councils covered (66%).
  - 7 need an adapter for a council's own system.
  - 11 are skipped because `robots.txt` restricts them.
  - 9 are skipped because they block the watcher.
  - 3 are not yet identified.
- **80% target:** this can't be met while following `robots.txt` and respecting blocks. The most possible is 66 of 89 (74%). Draft access requests are in `outreach/`, on hold.

## Tier 1 bodies

Priority regions first, then the regions we're watching.

| Region | Tier | Body | System | Last 3 meetings + links | PDFs download | Notes |
|---|---|---|---|---|---|---|
| wm | priority | WMCA | ModernGov | yes | yes (item PDFs) | Brief's IDs 156, 252, 264 and 134 are archived or expired. No bot check met; Playwright not needed so far. |
| ccr | priority | South East Wales CJC | WordPress | yes | yes | Open again 2026-11-29. Corporate Joint Committee, Regional Transport and Strategic Development sub-committees. |
| gcr | priority | GCR Cabinet | Northgate | yes | yes | bodyid 1827 confirmed. |
| bel | priority | Belfast City Council | ModernGov | yes | yes | 165, 163, plus Council 164. The server is slow (up to 2 minutes per meeting). |
| sy | priority | SYMCA | ModernGov | yes (Mayor's Economic Advisory Council has had no meetings in 12 months) | yes (item PDFs) | Brief's IDs 199 and 200 have expired. Enhanced Partnership Board 225 added (bus). |
| em | priority | EMCCA | ModernGov | yes | yes (item PDFs) | All six IDs from the brief are active. |
| yny | priority | YNYCA | ModernGov (hosted) | yes | yes (from 2026-11-29) | Cabinet 138, Business Board 142, Transport Advisory Board 168. |
| mk | priority | Milton Keynes City Council | ModernGov (hosted) | yes | yes (from 2026-11-29) | Cabinet 139, Council 138, Delegated Decisions 154, Environment & Place Scrutiny 585. Decision wording available. |
| ne | watching | North East MSA | ModernGov (hosted) | yes | yes (from 2026-11-29) | Cabinet 137, Scrutiny 143, Audit 152. Decision wording available. |
| wy | watching | WYCA | ModernGov (hosted) | yes | yes (from 2026-11-29) | Brief's thematic committees are archived. Now watching 133, 270, 150, 247, 263, 271. |
| gm | watching | GMCA | ModernGov | yes | yes | GMCA 136, Bee Network 442, Investment Sub-Committee 477, Housing, Planning and Infrastructure Commission 255, Resources 210, Scrutiny 424. |
| tv | watching | TVCA | WordPress pages | yes | yes | Cabinet, Business Board, Freeport Board, Transport, Scrutiny, Audit, STDC. No "Investment Panel" page. |
| lcr | watching | LCRCA | ModernGov (hosted) | yes | yes (from 2026-11-29) | Combined Authority 364, Transport 362, Innovation Zone Board 453, Scrutiny 365. Most cabinet boards listed haven't met in a year. |

Full detail with links: [tier1_check.md](tier1_check.md). Committee config: [../config/tier1.json](../config/tier1.json).

## Tier 2 councils

| Region | Council | System | Host | Status | Notes |
|---|---|---|---|---|---|
| bel | Antrim and Newtownabbey | bespoke | antrimandnewtownabbey.gov.uk/council/committees-meetings/ | needs adapter |  |
| bel | Ards and North Down | bespoke | www.ardsandnorthdown.gov.uk/council/Committee-and-Council-Meetings | needs adapter |  |
| bel | Belfast | moderngov | minutes.belfastcity.gov.uk | covered | 48 committees via web service |
| bel | Lisburn and Castlereagh | bespoke | www.lisburncastlereagh.gov.uk/council-and-performance/meetings-and-minutes | needs adapter |  |
| bel | Mid and East Antrim | ? | www.midandeastantrim.gov.uk | skipped: blocked | bot check on home page; skipped for now (access request drafted, not sent) |
| bel | Newry, Mourne and Down | bespoke | www.newrymournedown.org/council-committee-agenda-and-minutes | needs adapter | one page per committee |
| ccr | Blaenau Gwent | moderngov | democracy.blaenau-gwent.gov.uk | covered | 53 committees via web service |
| ccr | Bridgend | moderngov | bridgend.moderngov.co.uk | covered | 92 committees via web service |
| ccr | Caerphilly | moderngov | democracy.caerphilly.gov.uk | covered | 200 committees via web service |
| ccr | Cardiff | moderngov | cardiff.moderngov.co.uk | covered | 76 committees via web service |
| ccr | Merthyr Tydfil | moderngov | democracy.merthyr.gov.uk | covered | 28 committees via web service |
| ccr | Monmouthshire | moderngov | democracy.monmouthshire.gov.uk | covered | 45 committees via web service |
| ccr | Newport | moderngov | democracy.newport.gov.uk | covered | 151 committees via web service |
| ccr | Rhondda Cynon Taf | moderngov | rctcbc.moderngov.co.uk | covered | 76 committees via web service |
| ccr | Torfaen | moderngov | torfaen.moderngov.co.uk | covered | 114 committees via web service |
| ccr | Vale of Glamorgan | ? |  | not identified |  |
| em | Amber Valley | ? | www.ambervalley.gov.uk | skipped: blocked | bot check on home page; skipped for now (access request drafted, not sent) |
| em | Ashfield | moderngov | democracy.ashfield.gov.uk | covered | 85 committees via web service |
| em | Bassetlaw | moderngov | bassetlaw.moderngov.co.uk | covered | 19 committees via web service |
| em | Bolsover | moderngov | committees.bolsover.gov.uk | covered (HTML pages) | web service returns 403; public pages linked from bolsover.gov.uk |
| em | Broxtowe | moderngov | democracy.broxtowe.gov.uk | covered | 31 committees via web service |
| em | Chesterfield | moderngov | chesterfield.moderngov.co.uk | covered | 92 committees via web service |
| em | Derby | moderngov | democracy.derby.gov.uk | skipped: robots.txt restricts | robots.txt disallows the ModernGov pages we tried; check what it allows; skipped for now (access request drafted, not sent) |
| em | Derbyshire County Council | moderngov | democracy.derbyshire.gov.uk | covered | 80 committees via web service |
| em | Derbyshire Dales | moderngov | democracy.derbyshiredales.gov.uk | covered | 46 committees via web service |
| em | Erewash | moderngov | moderngov.erewash.gov.uk | covered | 39 committees via web service |
| em | Gedling | moderngov | democracy.gedling.gov.uk | covered | 44 committees via web service |
| em | High Peak | moderngov | democracy.highpeak.gov.uk | covered | 46 committees via web service |
| em | Mansfield | moderngov | mansfield.moderngov.co.uk | covered | 48 committees via web service |
| em | Newark and Sherwood | moderngov | democracy.newark-sherwooddc.gov.uk | covered | 27 committees via web service |
| em | North East Derbyshire | ? | democracy.ne-derbyshire.gov.uk | skipped: blocked | HTTP 403; skipped for now (access request drafted, not sent) |
| em | Nottingham | moderngov | committee.nottinghamcity.gov.uk | covered | 205 committees via web service |
| em | Nottinghamshire County Council | bespoke (DMS) | www.nottinghamshire.gov.uk/dms | needs adapter |  |
| em | Rushcliffe | moderngov | democracy.rushcliffe.gov.uk | covered | 46 committees via web service |
| em | South Derbyshire | cmis | south-derbys.cmis.uk.com/south-derbys | skipped: robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting); skipped for now (access request drafted, not sent) |
| gcr | East Dunbartonshire | moderngov | eastdunbarton.moderngov.co.uk | covered | 18 committees via web service |
| gcr | East Renfrewshire | ? | www.eastrenfrewshire.gov.uk | skipped: blocked | HTTP 403; skipped for now (access request drafted, not sent) |
| gcr | Glasgow City | northgate | onlineservices.glasgow.gov.uk/councillorsandcommittees | covered |  |
| gcr | Inverclyde | ? | www.inverclyde.gov.uk | skipped: robots.txt restricts | robots.txt disallows the home page for us; skipped for now (access request drafted, not sent) |
| gcr | North Lanarkshire | cmis | northlanarkshire.cmis.uk.com | skipped: robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting); skipped for now (access request drafted, not sent) |
| gcr | Renfrewshire | cmis | renfrewshire.cmis.uk.com | skipped: robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting); skipped for now (access request drafted, not sent) |
| gcr | South Lanarkshire | ? |  | not identified |  |
| gcr | West Dunbartonshire | cmis | wdccmis.west-dunbarton.gov.uk/cmis5 | skipped: robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting); skipped for now (access request drafted, not sent) |
| gm | Bolton | moderngov | bolton.moderngov.co.uk | covered | 167 committees via web service |
| gm | Bury | moderngov | councildecisions.bury.gov.uk | covered | 56 committees via web service |
| gm | Manchester | moderngov | democracy.manchester.gov.uk | covered | 101 committees via web service |
| gm | Oldham | moderngov | committees.oldham.gov.uk | covered | 144 committees via web service |
| gm | Rochdale | moderngov | democracy.rochdale.gov.uk | covered | 235 committees via web service |
| gm | Salford | moderngov | salford.moderngov.co.uk | covered | 68 committees via web service |
| gm | Stockport | moderngov | democracy.stockport.gov.uk | skipped: robots.txt restricts | robots.txt: Disallow: /; skipped for now |
| gm | Tameside | moderngov | tameside.moderngov.co.uk | covered | 422 committees via web service |
| gm | Trafford | moderngov | democratic.trafford.gov.uk | covered | 30 committees via web service |
| gm | Wigan | moderngov | democracy.wigan.gov.uk | covered | 205 committees via web service |
| lcr | Halton | moderngov | moderngov.halton.gov.uk | skipped: robots.txt restricts | robots.txt: Disallow: /; skipped for now |
| lcr | Knowsley | ? |  | not identified | democracy.knowsley.gov.uk does not exist; knowsley.moderngov.co.uk gave no committees |
| lcr | Liverpool | moderngov | councillors.liverpool.gov.uk | skipped: robots.txt restricts | robots.txt: Disallow: /; skipped for now |
| lcr | Sefton | moderngov | modgov.sefton.gov.uk | skipped: blocked | HTTP 403 on web service; skipped for now |
| lcr | St. Helens | moderngov | sthelens.moderngov.co.uk | covered | 69 committees via web service |
| lcr | Wirral | moderngov | democracy.wirral.gov.uk | covered | 217 committees via web service |
| ne | County Durham | moderngov | durham.moderngov.co.uk | covered | 443 committees via web service |
| ne | Gateshead | moderngov | democracy.gateshead.gov.uk | covered | 94 committees via web service |
| ne | Newcastle upon Tyne | moderngov | democracy.newcastle.gov.uk | covered | 235 committees via web service |
| ne | North Tyneside | moderngov | democracy.northtyneside.gov.uk | covered | 32 committees via web service |
| ne | Northumberland | moderngov | northumberland.moderngov.co.uk | covered | 66 committees via web service |
| ne | South Tyneside | ? | www.southtyneside.gov.uk | skipped: blocked | HTTP 403; skipped for now (access request drafted, not sent) |
| ne | Sunderland | ? | www.sunderland.gov.uk | skipped: blocked | HTTP 403; skipped for now (access request drafted, not sent) |
| sy | Barnsley | moderngov | barnsleymbc.moderngov.co.uk | covered | 89 committees via web service |
| sy | Doncaster | moderngov | doncaster.moderngov.co.uk | covered | 44 committees via web service |
| sy | Rotherham | moderngov | moderngov.rotherham.gov.uk | covered | 299 committees via web service |
| sy | Sheffield | moderngov | democracy.sheffield.gov.uk | covered | 97 committees via web service |
| tv | Darlington | moderngov | democracy.darlington.gov.uk | covered | 48 committees via web service |
| tv | Hartlepool | bespoke | www.hartlepool.gov.uk/meetings?committee=<n> | needs adapter | committee filter pages |
| tv | Middlesbrough | moderngov | moderngov.middlesbrough.gov.uk | covered | 211 committees via web service |
| tv | Redcar and Cleveland | moderngov | rcbc.moderngov.co.uk | covered | Cabinet 138, Borough Council 161 |
| tv | Stockton-on-Tees | ? | www.stockton.gov.uk | skipped: blocked | HTTP 403; skipped for now (access request drafted, not sent) |
| wm | Birmingham | cmis | birmingham.cmis.uk.com/birmingham | skipped: robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting); skipped for now (access request drafted, not sent) |
| wm | Coventry | moderngov | edemocracy.coventry.gov.uk | covered | 213 committees via web service |
| wm | Dudley | cmis | cmis.dudley.gov.uk/cmis5 | needs adapter | linked from dudley.gov.uk |
| wm | Sandwell | moderngov | sandwell.moderngov.co.uk | covered | 379 committees via web service |
| wm | Solihull | moderngov | democracy.solihull.gov.uk | covered (HTML pages) | web service returned no committees; use public pages |
| wm | Walsall | cmis | cmispublic.walsall.gov.uk/cmis | skipped: robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting); skipped for now (access request drafted, not sent) |
| wm | Wolverhampton | moderngov | wolverhampton.moderngov.co.uk | covered | 198 committees via web service |
| wy | Bradford | moderngov | bradford.moderngov.co.uk | covered | 54 committees via web service |
| wy | Calderdale | moderngov | calderdale.moderngov.co.uk | covered | 78 committees via web service |
| wy | Kirklees | moderngov | democracy.kirklees.gov.uk | covered | 224 committees via web service |
| wy | Leeds | moderngov? | democracy.leeds.gov.uk | skipped: blocked | HTTP 403; skipped for now (access request drafted, not sent) |
| wy | Wakefield | moderngov | mg.wakefield.gov.uk | covered | 160 committees via web service |
| yny | North Yorkshire | moderngov | edemocracy.northyorks.gov.uk | covered | 432 committees via web service |
| yny | York | moderngov | democracy.york.gov.uk | covered | 243 committees via web service |

Source of truth: [../config/tier2_sources.tsv](../config/tier2_sources.tsv).

## On hold

Decided 27 November 2026: skip blocked places for now. Nothing has been sent.

1. **PDFs refused (tier 1):** York and North Yorkshire, Milton Keynes, North East, West Yorkshire and Liverpool City Region run on titles and decisions only. Asking each authority, or its host Civica, to allow the watcher would open up the full papers. **Milton Keynes and York and North Yorkshire are priority regions, so they're the most worth asking.**
2. **Cardiff Capital Region (priority):** the whole site returns 403. It's skipped until access is sorted.
3. **Councils blocked or restricted by `robots.txt` (tier 2):** skipped. Draft letters and a tracker are in `outreach/`.
4. **West Yorkshire's `robots.txt`** asks AI crawlers not to visit. The watcher currently only reads its titles, so this doesn't arise yet.
5. **Contact email:** read from the `WATCHER_CONTACT_EMAIL` setting, which you set yourself.
