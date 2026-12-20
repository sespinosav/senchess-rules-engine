"""Verify keyboard recovery, local validation and the board replacement notice."""

import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pl:
    browser = pl.chromium.launch()
    for w, h in [(390, 844), (740, 820), (1366, 700)]:
        p = browser.new_page(viewport=dict(width=w, height=h))
        p.goto(os.environ["ENGINE_URL"])
        expect(p.locator("#board")).to_have_attribute(
            "data-validator", "wasm", timeout=15000
        )
        expect(p.locator("#legal")).to_have_text("20")
        p.click("[data-s=e2]")
        p.click("[data-s=e4]")
        expect(p.locator("#moves em")).to_have_count(1)
        p.click("#new")
        p.click('[data-clock="180"]')
        p.check("#different")
        expect(p.locator("#switchNote")).to_be_in_viewport()
        expect(p.locator("#confirm")).to_be_in_viewport()
        p.keyboard.press("Escape")
        p.click("#inspect")
        p.wait_for_selector(".snippet .copy")
        p.route("**/v1/play", lambda r: r.abort(), times=1)
        run = p.locator("#run")
        run.focus()
        run.press("Enter")
        expect(p.locator("#replyTitle")).to_contain_text("Try again")
        expect(run).to_be_focused()
        run.press("Enter")
        expect(p.locator("#replyTitle")).to_contain_text("HTTP 200")
        expect(run).to_be_focused()
        print(w, "WASM, warning, network failure and keyboard retry passed")
        p.close()
