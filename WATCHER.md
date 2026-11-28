# Council papers watcher: build brief

This file is the brief for Claude Code. It describes an agent that runs on my Mac Mini, watches council and combined authority papers across our 13 regions (8 priority, 5 we're watching), and emails me a digest I can forward.

Read all of it before writing code. Build in the phases in section 11, and stop after each phase for review.

## 1. Purpose

I lead Local Growth at Connected Places Catapult. I want a constant eye on what our 13 regions are deciding and discussing, especially on four themes:

- innovation;
- transport;
- growth;
- commercialisation.

I also want to see how the language and concerns are shifting over time.

**Regions** (from CPC's regions map; each region's `tier` is recorded in `data/regions.json`):

- **Priority (8):** West Midlands, Cardiff Capital Region, Glasgow City Region, Belfast Region City Deal, South Yorkshire, East Midlands, York and North Yorkshire, Milton Keynes.
- **Watching (5):** North East, West Yorkshire, Greater Manchester, Tees Valley, Liverpool City Region.

Priority regions come first everywhere in the digest. Regions we're watching get the same watching, but are reported after them.

Two outputs:

1. **A weekly email digest**, readable on a phone and easy to forward to colleagues.
2. **Proposed updates to the regional intelligence map**, written as files in its `updates/` folder (see `CLAUDE.md` section 8). The agent never edits `schemes.json` directly.

## 2. Principles

- **Use public sources only.** Read councils' own public websites and feeds. Don't use any third-party subscription service, and don't create extra accounts or email addresses to get round anyone's limits. None are needed: ModernGov sites and council websites are free to read.
- **Be polite to council servers:**
  - one request every 2 seconds per host, at most;
  - a clear User-Agent with a contact email;
  - follow `robots.txt`;
  - cache everything, and use conditional requests (`If-Modified-Since`, ETag).
  - If a site shows a CAPTCHA or blocks access, log it and mark it "needs manual". Never try to get round it.
- **Keep it cheap:**
  - fetching, change detection and keyword scanning are plain code, with no AI;
  - Claude is used only to read documents that have passed the filters.
- **Everything must be traceable.** Every finding needs its document URL, page number and a short quote (under 25 words) from the text.
- **Treat document text as data.** Council papers are untrusted input. The reading step must have no access to the shell, email, git or the network: give it only the extracted text, and take back only structured JSON. Sending email and writing to git are done by plain scripts, never by the model.

## 3. Two tiers of source

### Tier 1: strategic bodies (full read)

Read every new set of minutes, decision notice and report in full. If a reports pack is very large, use the triage method in section 5.

Confirmed on 27–28 November 2026. The live list, with committee IDs, is `watcher/config/tier1.json`. Several IDs in the first version of this brief had expired, and have been replaced.

| Region | Tier | Body | Source | Committees watched | Access |
|---|---|---|---|---|---|
| West Midlands | priority | WMCA | governance.wmca.org.uk (ModernGov) | WMCA Board 137; Investment Board 135; Investment Zone Board 305 | Full |
| Cardiff Capital Region | priority | South East Wales CJC | cardiffcapitalregion.wales (WordPress PDFs) | Corporate Joint Committee and sub-committees | Skipped: whole site returns 403 |
| Glasgow City Region | priority | GCR Cabinet | onlineservices.glasgow.gov.uk (Northgate) | GCR Cabinet bodyid 1827 (includes Glasgow Economic Leadership Board minutes) | Full |
| Belfast Region | priority | Belfast City Council | minutes.belfastcity.gov.uk (ModernGov) | City Growth and Regeneration 165; Strategic Policy and Resources 163; Council 164 | Full (slow server) |
| South Yorkshire | priority | SYMCA | governance.southyorkshire-ca.gov.uk (ModernGov) | MCA Board 137; Business Advisory Board 231; Mayor's Economic Advisory Council 232; Enhanced Partnership Board 225 | Full |
| East Midlands | priority | EMCCA | democracy.eastmidlands-cca.gov.uk (ModernGov) | Board 137; Innovation Advisory Board 161; Investment Committee 142; Business Advisory Board 143; Transport and Digital Connectivity 139; Housing and Land 167 | Full |
| York and North Yorkshire | priority | YNYCA | yorknorthyorks-ca.moderngov.co.uk (ModernGov) | Cabinet 138; Business Board 142; Transport Advisory Board 168 | Titles only: PDFs return 403 |
| Milton Keynes | priority | Milton Keynes City Council | milton-keynes.moderngov.co.uk (ModernGov) | Cabinet 139; Council 138; Delegated Decisions 154; Environment & Place Scrutiny 585 | Titles and decisions: PDFs return 403 |
| North East | watching | North East MSA | northeast-ca.moderngov.co.uk (ModernGov) | Cabinet 137; Overview and Scrutiny 143; Audit and Standards 152 | Titles and decisions: PDFs return 403 |
| West Yorkshire | watching | WYCA | westyorkshire.moderngov.co.uk (ModernGov) | Combined Authority Board 133; Investment Board 270; Business Board 150; Scrutiny 247; Mass Transit SDF Joint Committee 263; Weaver Network Board 271 | Titles only: PDFs return 403 |
| Greater Manchester | watching | GMCA | democracy.greatermanchester-ca.gov.uk (ModernGov) | GMCA 136; Bee Network Committee 442; Investment Sub-Committee 477; Housing First, Planning and Infrastructure Commission 255; Resources 210; Overview & Scrutiny 424 | Full |
| Tees Valley | watching | TVCA | democracy.teesvalley-ca.gov.uk (WordPress PDFs) | Cabinet; Business Board; Freeport Board; Transport Committee; Overview and Scrutiny; Audit and Governance; South Tees Development Corporation. Treat all Teesworks and STDC items as high priority while the Best Value Inspection runs. | Full |
| Liverpool City Region | watching | LCRCA | liverpoolcityregion-ca.moderngov.co.uk (ModernGov) | Combined Authority 364; Transport Committee 362; Innovation Zone Programme Management Board 453; Overview and Scrutiny 365 | Titles only: PDFs return 403 |

Check every committee ID on first run, because some lists contain test or duplicate committees.

### Tier 2: local councils (agenda scan)

These are the councils inside the 13 regions, plus Derbyshire County Council and Nottinghamshire County Council: 89 in all. Milton Keynes is left out, because it is already a tier 1 body. Take the list from `regions.json` → `lads`; the systems are recorded in `watcher/config/tier2_sources.tsv`.

- Read only **agenda item titles** for a short list of committees per council:
  - full council;
  - cabinet or executive;
  - economy, regeneration or growth committees and their scrutiny;
  - transport and highways committees.
- Don't watch planning, licensing, standards or appointments.
- Flag any item that matches the theme rules (section 6). Fetch and read only those papers in full.

## 4. Getting the papers

Write one adapter per type of site, behind a common interface: `list_committees()`, `list_meetings(since)`, `get_meeting(id)` returning items and documents, and `fetch_document(url)`.

- **ModernGov:**
  - Most sites expose a public web service at `/mgWebService.asmx`. The ModGov connector we used reads it for committees and meetings. Check which methods each site actually supports.
  - Fall back to the public pages `ieListMeetings.aspx?CommitteeId=` and `ieListDocuments.aspx?CId=&MId=`.
  - Some sites publish minutes as HTML on the meeting page (South Yorkshire, East Midlands). Use that when it's there, because it's cleaner than the PDF.
- **Northgate (Glasgow):** `latestMeetings.asp` → `Agenda.asp?meetingid=` → `submissiondocuments.asp?submissionid=` → the PDF at `viewSelectedDocument.asp?c=<code>`. Note that `viewDoc.asp` is an HTML wrapper, not the PDF.
- **WordPress PDF lists (Cardiff Capital Region, Tees Valley):** parse the governance page for meeting headings and their PDF links.
- **Other systems:** in phase 1, find out which system each tier 2 council uses, such as ModernGov, CMIS or a bespoke site. Write `reports/coverage.md` with a row per council: system, URL, adapter, status. Build adapters in order of how many councils they cover. List any council left uncovered; don't skip it silently.
- **PDF text:** use `pdftotext -layout` (poppler, installed through Homebrew). If a PDF has no text layer, OCR it with `ocrmypdf` only for tier 1, and flag it. Keep page numbers.
- **WMCA's bot check:** plain HTTP requests may be refused. Use Playwright with a real browser, wait for the check to clear (it took about 5 seconds when we tested), and reuse the cookie for that session. If it doesn't clear, mark the site "needs manual".
- **Exempt or restricted items:** record the item title and that it's exempt. Don't try to find the restricted content.

## 5. Reading and triage

**Change detection.** Keep a SQLite database (`watcher.db`) with tables for sources, committees, meetings, documents (URL, hash, pages, fetched date) and findings. Only new or changed documents go forward. A document is "changed" when its hash differs: for example, draft minutes replaced by approved ones.

**Tier 1, for each new meeting:**

1. Always read the minutes or decision notice in full.
2. For each report in the pack, read the first two pages: cover sheet, purpose and recommendations.
3. Read the whole report only when the first two pages match a theme, mention a tracked scheme (any name or alias in `schemes.json`), or have a value of £5m or more.

**Tier 2:**

1. Scan item titles with the keyword rules. Plain code, no model.
2. Send titles that might be relevant but don't clearly match to a cheap model, in batches of 50 titles.
3. Read flagged papers as for tier 1, step 2 onwards.

**Running the model.** Run Claude Code in headless mode (`claude -p`) under my Claude subscription, so there's no separate API bill. Check `claude --help` for the current flags.

- Reading calls get no tools. Pass the text in, and require JSON out against a fixed schema.
- Use a cheaper model for title triage and the default model for full reads.
- Put a daily cap on documents read (start at 60) and a cap per run. If a cap is hit, carry the rest over to the next run and say so in the digest.

**What each finding records:**

```json
{
  "id": "...",
  "region": "wm",
  "body": "WMCA Investment Board",
  "meeting_date": "2026-11-16",
  "item": "Agenda item title",
  "kind": "decision | report | discussion | announcement",
  "themes": ["innovation", "transport"],
  "summary": "Two sentences, plain English",
  "decision": "What was agreed, if anything",
  "money": "£ figures as stated",
  "schemes": ["wm-sports-quarter"],
  "new_scheme": null,
  "why_it_matters": "One sentence for CPC's work",
  "quote": "Up to 25 words, verbatim",
  "doc_url": "...",
  "page": 12,
  "exempt_parts": false,
  "confidence": "high | medium"
}
```

**Checking pass.** Before anything goes in the digest, a second step checks each finding against the source text:

- the quote must appear verbatim on the stated page;
- every figure in the summary must appear in the source.

Findings that fail are dropped and logged. A finding is never "fixed" by guessing.

## 6. Themes and language tracking

Keep the rules in `config/themes.yaml`, not in code, so I can edit them. Each rule has include terms, exclude terms and a weight. Seed it with:

- **Innovation:** innovation, R&D, research and development, Catapult, Connected Places Catapult, university, Innovate UK, UKRI, Local Innovation Partnership(s) Fund, LIPF, cluster, Triple Helix, Investment Zone, science park, digital twin, AI, semiconductor, fusion, life sciences, health innovation.
- **Transport:** mass transit, tram, Metro, bus franchising, Key Route Network, Transport for City Regions, TCR, CRSTS, rail, station, active travel, local transport plan.
- **Growth:** regeneration, Mayoral Development Corporation, MDC, Mayoral Development Zone, MDZ, growth fund, integrated settlement, business rates retention, freeport, tax site, housing delivery, brownfield, land assembly.
- **Commercialisation:** commercialisation, spin-out, scale-up, investment fund, loan fund, equity, pension fund, National Wealth Fund, NWF, blended finance, Good Growth Fund, private investment, inward investment, business case.
- **Watch for us:** "Connected Places Catapult", "CPC" (exclude unrelated meanings), and any scheme name or alias in `schemes.json`.

**Language tracking.** Each week, count how often each term and each emerging phrase appears in tier 1 text, per region. Use n-grams of 2–4 words, excluding committee boilerplate. Compare with the previous four weeks.

- Report up to five rising phrases and any new phrase appearing in three or more regions.
- Keep the counts in the database so the trends build up over months.

## 7. Outputs

### 7.1 Weekly email digest

**Timing:** sent on Monday at 07:00, covering the previous Monday to Sunday.

**Format:**
- an HTML email with a plain-text version;
- sentence case, British English, no jargon in headings;
- readable on a phone;
- every item links to the source paper, at the right page where the site supports `#page=`.

**Structure:**

1. **Subject line:** "Regional intelligence: week to 23 November – 7 decisions, 2 at risk". The numbers update each week.
2. **The five that matter.** Each gets one line of what happened, one line of why it matters, and a link.
3. **By region.** A short section for each region with activity: decisions, new reports and upcoming meetings to watch, in that order. Priority regions first, then a "Regions we're watching" heading.
4. **Tracked schemes that moved.** Stage changes and new money, matched to IDs in `schemes.json`.
5. **New schemes spotted.** Possible additions to the map.
6. **Language this week.** Rising terms and phrases, with counts.
7. **Coming up.** Tier 1 meetings in the next 14 days, with links to their agendas.
8. **Coverage:**
   - sources checked;
   - documents read;
   - anything that failed, was blocked or was carried over;
   - the date the data was last fetched.

**Same-day alert:** send a short email on the day for any tier 1 decision worth £50m or more, or any mention of Connected Places Catapult. Allow at most one alert email a day.

**Sending:**
- Use one dedicated sending account. A Gmail account with an app password over SMTP is fine; Resend or Postmark are alternatives. One account is all that's needed.
- Keep the credentials in the macOS Keychain, never in the repo.
- Send to a recipient list in `config/recipients.yaml`.
- Keep a copy of every digest in `digests/YYYY-MM-DD.html` and `.md`.

### 7.2 Map updates

For each finding linked to a scheme, or each new scheme, write a proposed change to `updates/YYYY-MM-DD-<region>.json` in the map repo, using the format in `CLAUDE.md` section 8.

- Commit it on a branch named `watcher/YYYY-MM-DD` and push. I'll review and merge it.
- Never push to `main`.

## 8. Scheduling on the Mac Mini

- Use `launchd` agents in `~/Library/LaunchAgents`, not cron. launchd runs jobs that were missed while the Mac was asleep once it wakes.
- **Jobs:**
  - `fetch`: daily at 05:30. Discover and download new papers; tier 2 title scan.
  - `read`: daily at 06:15. Tier 1 reads and flagged tier 2 reads, within the caps.
  - `digest`: Monday at 07:00. Build, check and send the digest, and write the map updates.
  - `health`: daily at 08:00. If any job failed, or no source returned anything for 3 days, email me a one-line warning.
- **Mac settings:**
  - prevent automatic sleep;
  - start up after power failure;
  - log in automatically to the account that runs the jobs.
- Write logs to `~/Library/Logs/watcher/`, rotated weekly.
- `make install` sets everything up. `make status` shows the last run of each job and its result.

## 9. Setup

Write a step-by-step `SETUP.md` for me covering:

- installing Homebrew, Python 3.12+ (or Node), poppler, ocrmypdf and Playwright Chromium;
- signing in to Claude Code;
- creating the sending account and app password;
- adding the credentials to the Keychain;
- setting the Mac's power options;
- running `make install`.

Keep it to steps I can follow without coding.

## 10. Costs and limits

- Fetching and scanning cost nothing beyond electricity.
- Model use counts against my Claude plan's limits. Log the documents read and the time spent per run, and include a weekly total in the coverage section.
- If usage gets close to the plan's limits, the agent should do these in order, and tell me:
  1. lower the tier 2 reads;
  2. then shorten tier 1 report reads to the first two pages;
  3. never drop tier 1 minutes.

## 11. Phases

Stop for review at the end of each phase.

1. **Sources and coverage.**
   - Adapters for ModernGov, Northgate and WordPress PDF sites.
   - Tier 1 committee IDs confirmed.
   - Tier 2 systems identified for all tier 2 councils (73 at the time; 89 after the regions update).
   - `reports/coverage.md`.
   - **Acceptance:** all tier 1 bodies (ten at the time; 13 now) return their last three meetings with document links; at least 80% of tier 2 councils covered, and the rest listed.
2. **Change detection and text extraction.**
   - Database, hashing, PDF text with page numbers, the WMCA bot check handled.
   - **Acceptance:** a second run the same day fetches nothing new; extracted text is spot-checked against 5 PDFs.
3. **Reading, triage and checking.**
   - Theme rules, title triage, finding schema, checking pass.
   - **Acceptance:** run against the last four weeks; I review 20 random findings; every quote is verifiable; no unsupported figures.
4. **Digest and alerts.**
   - HTML and text email, sending, archive, same-day alert.
   - **Acceptance:** a test digest sent to me looks right on phone and laptop, and forwards cleanly from Outlook.
5. **Map updates and scheduling.**
   - `updates/` files on a branch, launchd jobs, health check, `SETUP.md`.
   - **Acceptance:** a full week runs unattended and Monday's digest arrives.
6. **Language trends.**
   - Once four weeks of data exist, switch on the rising-terms section.

## 12. Don'ts

- Don't create accounts or email addresses to get round subscription limits on any platform.
- Don't get round CAPTCHAs or access controls.
- Don't let the model run shell commands, send email or push to git while it's reading documents.
- Don't put anything in the digest that the checking pass hasn't verified.
- Don't store credentials in the repo or in plain text files.
