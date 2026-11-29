# Setting up the watcher

Steps you can follow without coding. Type each command into Terminal, then press Return. Phase 5 will
add the rest (the daily schedule and the Mac's power settings).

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
