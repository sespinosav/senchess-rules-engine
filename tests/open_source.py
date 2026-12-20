"""Verify both source links and the guide section that shares the board's moves ID."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = os.environ["ENGINE_URL"].rstrip("/")
source = "https://github.com/sespinosav/senchess-rules-engine"


def header(page):
    link = page.locator("header a.source-link")
    expect(link).to_have_attribute("href", source)
    expect(link).to_have_attribute("rel", "noopener noreferrer")
    expect(link.locator("svg")).to_be_visible()
    assert page.evaluate("""() => {
        const header = document.querySelector('header').getBoundingClientRect();
        return document.documentElement.scrollWidth <= innerWidth &&
          [...document.querySelectorAll('header a, header strong')].every(node => {
            const r = node.getBoundingClientRect();
            return r.left >= 0 && r.right <= innerWidth && r.bottom <= header.bottom;
          });
    }""")


with sync_playwright() as driver:
    browser = driver.chromium.launch()
    for width, height in [(320, 640), (390, 844), (560, 740), (1255, 748), (1366, 700)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_default_timeout(8000)
        page.goto(root)
        page.evaluate("document.fonts.ready")
        header(page)
        expect(page.locator(".journal #moves")).to_be_visible()
        page.click("#inspect")
        page.wait_for_url(root + "/doc")
        page.evaluate("document.fonts.ready")
        header(page)
        anchor = page.locator('nav a[href="#moves"]')
        anchor.click()
        for attempt in ("navigation", "deep link"):
            if attempt == "deep link":
                page.reload()
            expect(page.locator("#moves h2")).to_be_in_viewport()
            expect(anchor).to_have_attribute("aria-current", "location")
            section = page.locator("section#moves")
            for field in ("move.submit", "is_checkmate", "game.undo", "game.finalize"):
                expect(section).to_contain_text(field)
            assert section.evaluate("""node => {
                const last = node.lastElementChild.getBoundingClientRect();
                const next = document.querySelector('#clock').getBoundingClientRect();
                return node.scrollHeight <= node.clientHeight + 1 &&
                    last.bottom <= next.top && node.clientHeight > 0;
            }"""), (width, attempt)
        if "EVIDENCE" in os.environ:
            page.screenshot(path=Path(os.environ["EVIDENCE"]) / f"guide-{width}.png")
        page.close()
        print(width, "source links, moves and results passed", flush=True)
    browser.close()
