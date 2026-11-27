# Coverage report

Phase 1, run 27 November 2026. All requests honoured `robots.txt`, spaced requests 2 seconds apart per host, and used the User-Agent `CPC-council-watcher/0.1`. The contact email is still to be added.

## Summary

- **Tier 1:** 9 of 10 bodies return their last three meetings with document links. Cardiff Capital Region needs manual access.
  - The PDFs download for 6 of those 9: SYMCA, WMCA, EMCCA, Tees Valley, Glasgow and Belfast.
  - **West Yorkshire, York and North Yorkshire, and the North East list their papers but refuse every PDF (HTTP 403).**
- **Tier 2:** 48 of 73 councils are covered by the built adapters (66%). The target is 80%.
  - 7 need an adapter for a council's own system.
  - 8 are restricted by `robots.txt`, including every CMIS site except Dudley.
  - 8 are blocked (403 or a bot check).
  - 2 are not yet identified.
- **80% target:** it **can't be met while following `robots.txt` and respecting blocks.** Even with adapters for every council's own system, the most possible is 55 of 73 (75%). See the decisions below.

## Tier 1 bodies

| Region | Body | System | Last 3 meetings + links | PDFs download | Notes |
|---|---|---|---|---|---|
| sy | SYMCA | ModernGov | yes (Mayor's Economic Advisory Council has had no meetings in 12 months) | yes (item PDFs) | Brief's IDs 199 and 200 have expired. Enhanced Partnership Board 225 added (bus). |
| wm | WMCA | ModernGov | yes | yes (item PDFs) | Brief's IDs 156, 252, 264 and 134 are archived or expired. No bot check met; Playwright not needed so far. |
| em | EMCCA | ModernGov | yes | yes (item PDFs) | All six IDs from the brief are active. |
| wy | WYCA | ModernGov (hosted) | yes | **no, 403** | Brief's thematic committees are archived. Now watching 133, 270, 150, 247, 263, 271. |
| yny | YNYCA | ModernGov (hosted) | yes | **no, 403** | Cabinet 138, Business Board 142, Transport Advisory Board 168. There's no "Infrastructure and Placemaking" committee. |
| tv | TVCA | WordPress pages | yes | yes | Cabinet, Business Board, Freeport Board, Transport, Scrutiny, Audit, STDC. No "Investment Panel" page. |
| ne | North East MSA | ModernGov (hosted) | yes | **no, 403** | Cabinet 137, Scrutiny 143, Audit 152. Delegated decisions page still to add. |
| gcr | GCR Cabinet | Northgate | yes | yes | bodyid 1827 confirmed. |
| bel | Belfast City Council | ModernGov | yes | yes | 165, 163, plus Council 164. |
| ccr | South East Wales CJC | WordPress | **no** | **no** | HTTP 403 on the whole site. **Needs manual.** |

Full detail with links: [tier1_check.md](tier1_check.md). Committee config: [../config/tier1.json](../config/tier1.json).

## Tier 2 councils

| Region | Council | System | Host | Status | Notes |
|---|---|---|---|---|---|
| bel | Antrim and Newtownabbey | bespoke | antrimandnewtownabbey.gov.uk/council/committees-meetings/ | needs adapter |  |
| bel | Ards and North Down | bespoke | www.ardsandnorthdown.gov.uk/council/Committee-and-Council-Meetings | needs adapter |  |
| bel | Belfast | moderngov | minutes.belfastcity.gov.uk | covered | 48 committees via web service |
| bel | Lisburn and Castlereagh | bespoke | www.lisburncastlereagh.gov.uk/council-and-performance/meetings-and-minutes | needs adapter |  |
| bel | Mid and East Antrim | ? | www.midandeastantrim.gov.uk | blocked | bot check on home page |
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
| em | Amber Valley | ? | www.ambervalley.gov.uk | blocked | bot check on home page |
| em | Ashfield | moderngov | democracy.ashfield.gov.uk | covered | 85 committees via web service |
| em | Bassetlaw | moderngov | bassetlaw.moderngov.co.uk | covered | 19 committees via web service |
| em | Bolsover | moderngov | committees.bolsover.gov.uk | covered (HTML pages) | web service returns 403; public pages linked from bolsover.gov.uk |
| em | Broxtowe | moderngov | democracy.broxtowe.gov.uk | covered | 31 committees via web service |
| em | Chesterfield | moderngov | chesterfield.moderngov.co.uk | covered | 92 committees via web service |
| em | Derby | moderngov | democracy.derby.gov.uk | robots.txt restricts | robots.txt disallows the ModernGov pages we tried; check what it allows |
| em | Derbyshire County Council | moderngov | democracy.derbyshire.gov.uk | covered | 80 committees via web service |
| em | Derbyshire Dales | moderngov | democracy.derbyshiredales.gov.uk | covered | 46 committees via web service |
| em | Erewash | moderngov | moderngov.erewash.gov.uk | covered | 39 committees via web service |
| em | Gedling | moderngov | democracy.gedling.gov.uk | covered | 44 committees via web service |
| em | High Peak | moderngov | democracy.highpeak.gov.uk | covered | 46 committees via web service |
| em | Mansfield | moderngov | mansfield.moderngov.co.uk | covered | 48 committees via web service |
| em | Newark and Sherwood | moderngov | democracy.newark-sherwooddc.gov.uk | covered | 27 committees via web service |
| em | North East Derbyshire | ? | democracy.ne-derbyshire.gov.uk | blocked | HTTP 403 |
| em | Nottingham | moderngov | committee.nottinghamcity.gov.uk | covered | 205 committees via web service |
| em | Nottinghamshire County Council | bespoke (DMS) | www.nottinghamshire.gov.uk/dms | needs adapter |  |
| em | Rushcliffe | moderngov | democracy.rushcliffe.gov.uk | covered | 46 committees via web service |
| em | South Derbyshire | cmis | south-derbys.cmis.uk.com/south-derbys | robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting) |
| gcr | East Dunbartonshire | moderngov | eastdunbarton.moderngov.co.uk | covered | 18 committees via web service |
| gcr | East Renfrewshire | ? | www.eastrenfrewshire.gov.uk | blocked | HTTP 403 |
| gcr | Glasgow City | northgate | onlineservices.glasgow.gov.uk/councillorsandcommittees | covered |  |
| gcr | Inverclyde | ? | www.inverclyde.gov.uk | robots.txt restricts | robots.txt disallows the home page for us |
| gcr | North Lanarkshire | cmis | northlanarkshire.cmis.uk.com | robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting) |
| gcr | Renfrewshire | cmis | renfrewshire.cmis.uk.com | robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting) |
| gcr | South Lanarkshire | ? |  | not identified |  |
| gcr | West Dunbartonshire | cmis | wdccmis.west-dunbarton.gov.uk/cmis5 | robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting) |
| ne | County Durham | moderngov | durham.moderngov.co.uk | covered | 443 committees via web service |
| ne | Gateshead | moderngov | democracy.gateshead.gov.uk | covered | 94 committees via web service |
| ne | Newcastle upon Tyne | moderngov | democracy.newcastle.gov.uk | covered | 235 committees via web service |
| ne | North Tyneside | moderngov | democracy.northtyneside.gov.uk | covered | 32 committees via web service |
| ne | Northumberland | moderngov | northumberland.moderngov.co.uk | covered | 66 committees via web service |
| ne | South Tyneside | ? | www.southtyneside.gov.uk | blocked | HTTP 403 |
| ne | Sunderland | ? | www.sunderland.gov.uk | blocked | HTTP 403 |
| sy | Barnsley | moderngov | barnsleymbc.moderngov.co.uk | covered | 89 committees via web service |
| sy | Doncaster | moderngov | doncaster.moderngov.co.uk | covered | 44 committees via web service |
| sy | Rotherham | moderngov | moderngov.rotherham.gov.uk | covered | 299 committees via web service |
| sy | Sheffield | moderngov | democracy.sheffield.gov.uk | covered | 97 committees via web service |
| tv | Darlington | moderngov | democracy.darlington.gov.uk | covered | 48 committees via web service |
| tv | Hartlepool | bespoke | www.hartlepool.gov.uk/meetings?committee=<n> | needs adapter | committee filter pages |
| tv | Middlesbrough | moderngov | moderngov.middlesbrough.gov.uk | covered | 211 committees via web service |
| tv | Redcar and Cleveland | moderngov | rcbc.moderngov.co.uk | covered | Cabinet 138, Borough Council 161 |
| tv | Stockton-on-Tees | ? | www.stockton.gov.uk | blocked | HTTP 403 |
| wm | Birmingham | cmis | birmingham.cmis.uk.com/birmingham | robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting) |
| wm | Coventry | moderngov | edemocracy.coventry.gov.uk | covered | 213 committees via web service |
| wm | Dudley | cmis | cmis.dudley.gov.uk/cmis5 | needs adapter | linked from dudley.gov.uk |
| wm | Sandwell | moderngov | sandwell.moderngov.co.uk | covered | 379 committees via web service |
| wm | Solihull | moderngov | democracy.solihull.gov.uk | covered (HTML pages) | web service returned no committees; use public pages |
| wm | Walsall | cmis | cmispublic.walsall.gov.uk/cmis | robots.txt restricts | robots.txt: Disallow: / for all user agents (standard CMIS setting) |
| wm | Wolverhampton | moderngov | wolverhampton.moderngov.co.uk | covered | 198 committees via web service |
| wy | Bradford | moderngov | bradford.moderngov.co.uk | covered | 54 committees via web service |
| wy | Calderdale | moderngov | calderdale.moderngov.co.uk | covered | 78 committees via web service |
| wy | Kirklees | moderngov | democracy.kirklees.gov.uk | covered | 224 committees via web service |
| wy | Leeds | moderngov? | democracy.leeds.gov.uk | blocked | HTTP 403 |
| wy | Wakefield | moderngov | mg.wakefield.gov.uk | covered | 160 committees via web service |
| yny | North Yorkshire | moderngov | edemocracy.northyorks.gov.uk | covered | 432 committees via web service |
| yny | York | moderngov | democracy.york.gov.uk | covered | 243 committees via web service |

Source of truth: [../config/tier2_sources.tsv](../config/tier2_sources.tsv).

## Decisions needed

1. **West Yorkshire, York and North Yorkshire, North East PDFs (tier 1):** the options are to ask each authority's democratic services team to allow the watcher, or to agree that a real browser (Playwright) is acceptable here, as the brief allows for WMCA. Without one of these, three of the ten priority regions get meeting and item titles only.
2. **Cardiff Capital Region:** the same choice. The whole site returns 403.
3. **Councils restricted by `robots.txt`** (CMIS sites, Derby, Inverclyde): the brief says follow `robots.txt`, so these stay uncovered unless the councils give permission.
4. **West Yorkshire `robots.txt`:** it blocks named AI crawlers and sets `ai-train=no`, but says nothing on `ai-input`. Is it acceptable to pass its text to Claude?
5. **Contact email for the User-Agent:** read from the `WATCHER_CONTACT_EMAIL` environment variable, which you set yourself. It isn't stored in the repo.
