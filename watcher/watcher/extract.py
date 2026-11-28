"""PDF text with page numbers, using poppler's pdftotext. OCR (ocrmypdf) only when asked, for tier 1."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

BREW_BIN = Path("/opt/homebrew/bin")


def _tool(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    candidate = BREW_BIN / name
    return str(candidate) if candidate.exists() else None


def pdf_pages(pdf: Path, layout: bool = True) -> List[str]:
    """Return the text of each page. pdftotext separates pages with a form feed.
    layout=True keeps columns side by side (good for tables of figures); layout=False follows each
    column down in reading order (good for multi-column text and for quotes)."""
    exe = _tool("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext not found: install poppler with Homebrew")
    out = subprocess.run([exe] + (["-layout"] if layout else []) + ["-enc", "UTF-8", str(pdf), "-"],
                         capture_output=True, timeout=300)
    if out.returncode != 0:
        raise RuntimeError(f"pdftotext failed: {out.stderr.decode(errors='replace')[:200]}")
    pages = out.stdout.decode("utf-8", errors="replace").split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]   # trailing form feed after the last page
    return pages


def has_text(pages: List[str]) -> bool:
    words = sum(len(p.split()) for p in pages)
    return bool(pages) and words / len(pages) >= 20


def ocr(pdf: Path) -> Path:
    exe = _tool("ocrmypdf")
    if not exe:
        raise RuntimeError("ocrmypdf not found: install it with Homebrew")
    target = Path(tempfile.mkdtemp()) / "ocr.pdf"
    # ocrmypdf calls tesseract and ghostscript by name, so make sure Homebrew's folder is on the PATH
    # (scheduled jobs don't read the shell's settings).
    env = dict(os.environ)
    env["PATH"] = f"{BREW_BIN}:{env.get('PATH', '/usr/bin:/bin')}"
    out = subprocess.run([exe, "--skip-text", "--quiet", str(pdf), str(target)],
                         capture_output=True, timeout=1800, env=env)
    if out.returncode not in (0, 6):   # 6 = already has text
        raise RuntimeError(f"ocrmypdf failed: {out.stderr.decode(errors='replace')[:200]}")
    return target if target.exists() else pdf


def extract(body: bytes, out_path: Path, allow_ocr: bool) -> Tuple[str, int]:
    """Write {"pages": [...]} JSON to out_path. Returns (text_status, page_count)."""
    if not body.startswith(b"%PDF"):
        return "not_pdf", 0
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "doc.pdf"
        pdf.write_bytes(body)
        source = pdf
        pages = pdf_pages(source)
        status = "text"
        if not has_text(pages):
            if allow_ocr:
                source = ocr(pdf)
                pages = pdf_pages(source)
                status = "ocr" if has_text(pages) else "no_text"
            else:
                status = "no_text"
        flow = pdf_pages(source, layout=False)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"pages": pages, "flow": flow}, ensure_ascii=False))
    return status, len(pages)
