# Setting up the watcher

Steps you can follow without coding. Type each command into Terminal, then press Return.

## 0. Tools (already done on this Mac)

These were installed while the watcher was built. On a new Mac, do them first:

1. Apple's developer tools: `xcode-select --install`
2. Homebrew, from brew.sh (follow the two "Next steps" lines it prints at the end).
3. The PDF tools and Python: `brew install poppler ocrmypdf python`
4. Claude Code, from claude.ai/download, then type `claude` once and sign in.
5. The watcher's own Python folder:

   ```bash
   cd ~/"Documents/Claude agent/Council intelligence/watcher" && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```

The brief also mentions Playwright Chromium (a browser for difficult sites). The watcher hasn't needed it:
every site it reads works with plain downloads, and sites that block those are skipped, not got round.

## 1. The sending account (for the digest and alerts)

The watcher sends email from one Gmail account using an *app password*. An app password is a separate
16-letter password that only lets a program send mail. You can cancel it at any time without changing
the account's main password.

1. **Create the account.** Go to accounts.google.com and create a new Gmail account just for the watcher,
   for example a name like "cpc regional watcher". (You could use an existing Gmail account instead, but a
   separate one keeps the watcher's email apart from yours.)
2. **Turn on 2-Step Verification** for that account: myaccount.google.com → Security → 2-Step Verification.
   Google only offers app passwords once this is on.
3. **Make the app password:** go to myaccount.google.com/apppasswords, type the name "Council watcher" and
   click Create. Google shows 16 letters in four groups. Keep that window open for the next step.
4. **Put it in your Mac's Keychain.** In Terminal, type this, replacing `SENDING-ADDRESS` with the new
   Gmail address:

   ```bash
   security add-generic-password -s council-watcher-smtp -a SENDING-ADDRESS -w
   ```

   macOS asks for the password twice: paste the 16 letters each time. Nothing appears as you paste;
   that's normal. The password now lives in the Keychain, not in any file.

To change it later, delete the old entry first, then repeat step 4:

```bash
security delete-generic-password -s council-watcher-smtp
```

## 2. Who gets the emails

1. Make your own copy of the recipients list:

   ```bash
   cd ~/"Documents/Claude agent/Council intelligence/watcher" && cp config/recipients.example.yaml config/recipients.yaml && open -e config/recipients.yaml
   ```

2. TextEdit opens it. Replace each `you@example.org` with real addresses, one per line, each starting
   with `  - ` (two spaces, a dash and a space). Save and close.

This file stays on your Mac. It isn't put on GitHub.

## 3. Send yourself a test

```bash
cd ~/"Documents/Claude agent/Council intelligence/watcher" && .venv/bin/python scripts/digest.py --test
```

It sends this week's digest to the `test:` addresses only, with "[Test]" in the subject line. A copy is
kept in the `digests` folder. To try the same-day alert:

```bash
cd ~/"Documents/Claude agent/Council intelligence/watcher" && .venv/bin/python scripts/alert.py --test
```

## 4. Keep the Mac awake

The jobs run early in the morning, so the Mac mustn't be asleep. (At the moment it sleeps after one
minute of inactivity.) In Terminal:

```bash
sudo pmset -a sleep 0 autorestart 1
```

It asks for your Mac password (nothing shows as you type). This means:
- **sleep 0:** the Mac itself never sleeps. The screen still switches off as normal.
- **autorestart 1:** after a power cut, the Mac switches itself back on.

**About logging in after a power cut.** The brief asks for the Mac to log in by itself. On this Mac that
isn't possible while **FileVault** (the disk encryption) is on, and I'd keep FileVault on: it protects
everything on the disk, including the Keychain. So after a power cut, the Mac switches on but waits at
the login screen, and the watcher doesn't run until you log in. Missed jobs then run straight away.

## 5. Switch on the schedule

```bash
cd ~/"Documents/Claude agent/Council intelligence/watcher" && make install
```

This sets up six jobs:

| Job | When | What it does |
|---|---|---|
| read-night | every day, 01:00 | Claude reads what's waiting from the day before (50 at most) |
| fetch | every day, 05:30 | downloads new papers, scans local council agendas |
| read | every day, 06:15 | Claude reads what matters (50 at most); sends a same-day alert if needed |
| read-weekend | Saturdays and Sundays, 14:00 | extra reading (50 at most), only while a backlog "boost" is on in `config/settings.json` |
| digest | Mondays, 07:00 | proposes map updates, then sends the weekly digest |
| health | every day, 08:00 | emails you a one-line warning if anything has gone wrong; silent otherwise |

**Why reading is split in two.** Your Claude plan allows a set amount of use in each 5-hour window, and the
watcher shares it with you. The two reading runs are more than 5 hours apart, so each has its own window,
and each stops after 50 papers, well short of the limit, so you aren't locked out in the morning. Reading
uses Sonnet; the quick title checks use Haiku. All of this is under `"read"` in `config/settings.json`:
`model`, `per_run` (each run), `cap` (each day) and a temporary `boost` for clearing a backlog.

Then run the health check once by hand, **while you're at the Mac**:

```bash
launchctl kickstart gui/$(id -u)/uk.org.cpc.council-watcher.health
```

If macOS asks whether "python" may access files in your Documents folder, click **Allow**. That
question only comes once, and the early-morning jobs can't answer it themselves.

## 6. Check on it

```bash
cd ~/"Documents/Claude agent/Council intelligence/watcher" && make status
```

It shows when each job last ran, how long it took and whether it worked. Logs are in your Library
folder: in Finder, Go → Go to Folder… → `~/Library/Logs/watcher`.

## 7. Map updates (Mondays)

Each Monday the watcher writes proposed map changes to a new branch called `watcher/<date>`. The digest's
Coverage section says when there's one waiting. Git on this Mac can't sign in to GitHub (GitHub Desktop
keeps its sign-in to itself), so publishing it is your click:

1. Open GitHub Desktop and choose the `watcher/<date>` branch from the **Current branch** menu.
2. Click **Publish branch**.
3. Switch back to **main** before doing anything else.

The changes are only proposals in the `updates/` folder. Nothing goes into `schemes.json` until you
merge it.

## 8. Pausing or stopping

```bash
cd ~/"Documents/Claude agent/Council intelligence/watcher" && make uninstall
```

This removes the schedule. Nothing else is deleted, and `make install` puts it back.

## 9. Adding names to watch for

The watcher looks for every scheme name and alias in `data/schemes.json`. To add more names without
changing any code, edit `config/watch_terms.yaml` (open it with `open -e config/watch_terms.yaml`).
The notes at the top of the file explain each line. Changes take effect from the next morning's run.

- The schemes the map tracks that our data doesn't have are copied in **automatically every morning**
  (at the start of the 5:30 job), so anything you add to the map is watched from the next day. The weekly
  digest's Coverage section lists what was added. It never changes `data/`. To do it straight away:

  ```bash
  cd ~/"Documents/Claude agent/Council intelligence/watcher" && make refresh-watch-terms
  ```

- To see what the names would have matched in papers already downloaded, without reading or sending
  anything:

  ```bash
  cd ~/"Documents/Claude agent/Council intelligence/watcher" && .venv/bin/python scripts/match_watch_terms.py
  ```

  The result is in `reports/watch_terms_dryrun.md`.
