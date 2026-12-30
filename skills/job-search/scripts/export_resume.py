#!/usr/bin/env python3
"""Render a candidate-owned Markdown file to an A4, selectable-text PDF."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from md2html import build_document

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]


def private(path):
    p = Path(path).expanduser().resolve()
    if p.is_relative_to(REPO):
        raise ValueError("candidate files must be outside the skill repository")
    return p


def validate_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        if not shutil.which("pdfinfo") or not shutil.which("pdftotext"):
            raise RuntimeError("install pypdf or provide pdfinfo and pdftotext")
        info = subprocess.check_output(["pdfinfo", str(path)], text=True)
        pages = int(re.search(r"^Pages:\s+(\d+)", info, re.M)[1])
        text = subprocess.check_output(["pdftotext", str(path), "-"], text=True)
    else:
        reader = PdfReader(path)
        pages = len(reader.pages)
        text = "\n".join(p.extract_text() or "" for p in reader.pages)
    if pages not in (1, 2):
        raise ValueError(f"PDF has {pages} pages; expected 1–2")
    if not text.strip():
        raise ValueError("PDF contains no extractable text")
    return pages


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--lang", default="en")
    p.add_argument("--chrome", default=os.environ.get("CHROME_BIN"))
    a = p.parse_args()
    source, output = private(a.source), private(a.output)
    if not source.is_file() or source.suffix.lower() != ".md" or output.suffix.lower() != ".pdf":
        p.error("source must be an existing .md and output must be .pdf")
    if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", a.lang):
        p.error("invalid language tag")
    chrome = a.chrome or next((x for x in [
        shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ] if x and os.access(x, os.X_OK)), None)
    if not chrome:
        p.error("Chrome/Chromium not found; use --chrome")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="job-resume-", dir=output.parent) as tmp:
        tmp = Path(tmp)
        html, pdf = tmp / "resume.html", tmp / "resume.pdf"
        html.write_text(build_document(source, SKILL / "assets/resume.css", a.lang), encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--disable-background-networking",
                        f"--user-data-dir={tmp / 'profile'}", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", html.as_uri()],
                       check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pages = validate_pdf(pdf)
        os.chmod(pdf, 0o600)
        os.replace(pdf, output)
    print(f"Verified {pages} pages, extractable text: {output}")


if __name__ == "__main__":
    main()
