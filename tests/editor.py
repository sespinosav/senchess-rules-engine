"""Play a custom timed game using the graphical editor. Inspect the redacted wire JSON."""

import json, os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pl:
    b = pl.chromium.launch()
    for width, height in [(1366, 850), (390, 844), (320, 640)]:
        p = b.new_page(viewport=dict(width=width, height=height))
        p.goto(os.environ["ENGINE_URL"])
        expect(p.locator("#legal")).to_have_text("20")
        p.click("#new")
        p.click("#customize")
        p.fill("#input", "8/8/8/8/8/8/4k3/4K3 w - - 0 1")
        p.select_option("#startAs", "free")
        p.click("#load .primary")
        expect(p.locator("#problem")).to_contain_text("adjacent")
        p.click("#clear")
        expect(p.locator("#problem")).to_be_empty()
        squares = p.locator("#editor button")
        squares.first.focus()
        p.keyboard.press("ArrowRight")
        expect(squares.nth(1)).to_be_focused()
        p.keyboard.press("Tab")
        expect(p.locator("#erase")).to_be_focused()
        for piece, i in [("K", 60), ("k", 4), ("P", 52)]:
            p.click('[data-piece="' + piece + '"]')
            squares.nth(i).click()
        expect(p.locator("#input")).to_have_value("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
        p.select_option("#startAs", "settings")
        p.click("#load .primary")
        p.select_option("#clockType", "fischer")
        p.click("#confirm")
        expect(p.locator("#clocks")).to_be_visible()
        p.click("[data-s=e2]")
        p.click("[data-s=e4]")
        expect(p.locator("#turn")).to_have_text("Black to move")
        p.click("#inspect")
        expect(p.locator("#responseJSON")).to_contain_text('"san"')
        resp = json.loads(p.inner_text("#responseJSON"))
        assert resp["san"] == "e4" and resp["clock"]["running_for"] == "b"
        req = json.loads(p.inner_text("#requestJSON"))
        assert req["uci"] == "e2e4" and req.get("token") != p.evaluate(
            "JSON.parse(sessionStorage.senchess).token"
        )
        p.click("#back")
        p.reload()
        expect(p.locator("#turn")).to_have_text("Black to move")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.close()
        print(width, "editor, clock, inspector and recovery passed", flush=True)
    b.close()
