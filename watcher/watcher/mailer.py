"""Sending email. Plain code: the model never sends anything.

The sending account's address and app password live in the macOS Keychain, never in the repo:

    security add-generic-password -s council-watcher-smtp -a <sending address> -w

(`-w` last makes macOS ask for the password, so it isn't typed into the shell history.)
Recipients are in config/recipients.yaml, which stays on this Mac and isn't committed.
"""
from __future__ import annotations

import re
import smtplib
import ssl
import subprocess
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

ROOT = Path(__file__).resolve().parent.parent
RECIPIENTS = ROOT / "config" / "recipients.yaml"
SECURITY = "/usr/bin/security"


class MailNotSetUp(Exception):
    pass


def credentials(service: str) -> Tuple[str, str]:
    """(address, app password) from the login Keychain."""
    info = subprocess.run([SECURITY, "find-generic-password", "-s", service], capture_output=True, text=True)
    if info.returncode != 0:
        raise MailNotSetUp(f"No Keychain entry called '{service}'. See SETUP steps for the sending account.")
    m = re.search(r'"acct"<blob>="([^"]+)"', info.stdout)
    if not m:
        raise MailNotSetUp(f"The Keychain entry '{service}' has no account (sending address) set.")
    pw = subprocess.run([SECURITY, "find-generic-password", "-s", service, "-w"], capture_output=True, text=True)
    if pw.returncode != 0 or not pw.stdout.strip():
        raise MailNotSetUp(f"Couldn't read the password from the Keychain entry '{service}'.")
    return m.group(1), pw.stdout.strip().replace(" ", "")   # Google shows app passwords in groups of four


def recipients(list_name: str) -> List[str]:
    if not RECIPIENTS.exists():
        raise MailNotSetUp("config/recipients.yaml doesn't exist yet: copy recipients.example.yaml and add addresses.")
    data: Dict[str, List[str]] = yaml.safe_load(RECIPIENTS.read_text()) or {}
    found = [a.strip() for a in (data.get(list_name) or []) if isinstance(a, str) and "@" in a]
    if not found:
        raise MailNotSetUp(f"No addresses under '{list_name}:' in config/recipients.yaml.")
    return found


def people() -> List[dict]:
    """Colleagues who get their own copy of the digest, from the 'people:' list in config/recipients.yaml:

        people:
          - name: Jo Bloggs
            email: jo.bloggs@example.org
            regions: [wm, em]          # region ids from data/regions.json
            active: false              # true once they should start getting it

    Only active entries with an address and at least one region are returned."""
    if not RECIPIENTS.exists():
        return []
    data = yaml.safe_load(RECIPIENTS.read_text()) or {}
    out = []
    for p in data.get("people") or []:
        if not isinstance(p, dict):
            continue
        email = str(p.get("email") or "").strip()
        regions = [str(r) for r in (p.get("regions") or [])]
        if "@" in email and regions:
            out.append({"name": str(p.get("name") or email.split("@")[0]).strip(), "email": email,
                        "regions": regions, "active": bool(p.get("active"))})
    return out


def send(settings: dict, subject: str, text: str, html: str, to: List[str],
         images: List[Tuple[str, bytes]] = None) -> List[str]:
    """Send one message per recipient (so nobody sees the others' addresses). Returns who it went to."""
    smtp = settings.get("smtp", {})
    sender, password = credentials(smtp.get("keychain_service", "council-watcher-smtp"))
    host, port = smtp.get("host", "smtp.gmail.com"), int(smtp.get("port", 465))
    # Replies go to a real person rather than the sending account, if 'reply_to:' is set in config/recipients.yaml.
    data = yaml.safe_load(RECIPIENTS.read_text()) if RECIPIENTS.exists() else {}
    reply_to = str((data or {}).get("reply_to") or "").strip()
    sent = []
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=60) as s:
        s.login(sender, password)
        for addr in to:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = formataddr((smtp.get("from_name", "Regional intelligence"), sender))
            msg["To"] = addr
            if "@" in reply_to:
                msg["Reply-To"] = reply_to
            msg["Date"] = formatdate(localtime=True)
            msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1])
            msg.set_content(text)
            msg.add_alternative(html, subtype="html")
            for cid, data in images or []:          # pictures the HTML shows with src="cid:<name>"
                msg.get_payload()[-1].add_related(data, maintype="image", subtype="png", cid=f"<{cid}>",
                                                  filename=f"{cid}.png", disposition="inline")
            s.send_message(msg)
            sent.append(addr)
            time.sleep(1)
    return sent
