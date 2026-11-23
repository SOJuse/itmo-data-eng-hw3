# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright", "pypdf"]
# ///
"""HTML -> PDF через headless Chromium: usage: uv run report/build.py report/DZ2_Larkin.html"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

src = Path(sys.argv[1]).resolve()
dst = src.with_suffix(".pdf")
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(src.as_uri(), wait_until="networkidle")
    page.pdf(path=str(dst), format="A4", print_background=True,
             margin={"top": "14mm", "bottom": "14mm", "left": "14mm", "right": "14mm"})
    browser.close()
print(f"{dst} {len(PdfReader(dst).pages)} pages")
