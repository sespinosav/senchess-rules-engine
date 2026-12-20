"""Two isolated browser sessions. Exercise White, Black and server-chosen colors."""

from playwright.sync_api import sync_playwright, expect
import os

with sync_playwright() as pl:
    browser = pl.chromium.launch()
    for color in ("white", "black", "random"):
        host = browser.new_page()
        friend = browser.new_page()
        host.set_default_timeout(12000)
        friend.set_default_timeout(12000)
        host.goto(os.environ["ENGINE_URL"])
        expect(host.locator("#legal")).to_have_text("20")
        host.click("#new")
        host.select_option("#mode", "pvp")
        host.click("#colors label:has([value=" + color + "])")
        host.click("#confirm")
        expect(host.locator("#share")).to_be_visible()
        black = host.inner_text("#turn") == "Waiting for White"
        if color != "random":
            assert black == (color == "black")
        invite = host.evaluate(
            """() => {const s=JSON.parse(sessionStorage.senchess);return location.origin+"/#join="+s.game_id+"."+s.invite;}"""
        )
        friend.goto(invite)
        w, b = (friend, host) if black else (host, friend)
        expect(w.locator("#legal")).to_have_text("20", timeout=12000)
        for p, first in [(w, "a8"), (b, "h1")]:
            expect(p.locator("#board button").first).to_have_attribute("data-s", first)
        w.click("[data-s=e2]")
        w.click("[data-s=e4]")
        expect(b.locator("#legal")).to_have_text("20", timeout=12000)
        b.click("[data-s=c7]")
        b.click("[data-s=c5]")
        expect(w.locator("#moves em")).to_have_count(2, timeout=12000)
        w.click("#offer")
        expect(b.locator("#accept")).to_be_visible(timeout=12000)
        b.click("#accept")
        expect(host.locator("#turn")).to_have_text("Draw", timeout=12000)
        expect(friend.locator("#finalize")).to_be_hidden()
        host.click("#finalize")
        host.click("#lockNow")
        expect(friend.locator("#hint")).to_contain_text("Finalized", timeout=12000)
        print(color, "assignment, turns, draw and lock passed", flush=True)
        host.close()
        friend.close()
