"""Скриншоты консоли RustFS по папкам бакета hh-lake

usage: python scripts/screenshots.py raw/ results/mapreduce/ results/duckdb/ curated/
"""
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:9001/rustfs/console"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 700})
    page.goto(BASE + "/auth/login/", wait_until="networkidle")
    page.get_by_placeholder("Please enter account").fill("rustfsadmin")
    page.get_by_placeholder("Please enter key").fill("rustfsadmin")
    page.get_by_role("button", name="Login").click()
    page.wait_for_timeout(3000)
    for folder in sys.argv[1:]:
        # консоль не открывает префикс по URL, в папки проходим кликами
        page.goto(BASE + "/browser/?bucket=hh-lake", wait_until="networkidle")
        page.wait_for_timeout(2500)
        for part in folder.strip("/").split("/"):
            page.get_by_text(part + "/", exact=True).click()
            page.wait_for_timeout(2500)
        path = f"report/img/s3_{folder.strip('/').replace('/', '_')}.png"
        page.screenshot(path=path)
        print(path)
    browser.close()
