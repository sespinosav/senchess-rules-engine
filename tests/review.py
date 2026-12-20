"""Exercise the free board from the reported Qh8# through permanent finalization."""

import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import re

out = Path(os.environ.get("EVIDENCE", "target/board-checks"))
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as pl:
    browser = pl.chromium.launch()
    for w, h in [(1366, 700), (1876, 951), (390, 844), (320, 640), (1366, 620)]:
        p = browser.new_page(
            viewport=dict(width=w, height=h),
            reduced_motion="reduce" if w == 320 else "no-preference",
        )
        p.set_default_timeout(8000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.add_init_script(
            """window.notes=0;const original=AudioContext.prototype.createOscillator; AudioContext.prototype.createOscillator=function(){window.notes++;return original.call(this)}"""
        )
        p.goto(os.environ["ENGINE_URL"])

        def capture(name):
            p.screenshot(path=str(out / f"{w}-{h}-{name}.png"))
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")

        def visible(sel):
            assert p.eval_on_selector_all(
                sel,
                "els=>els.filter(e=>e.offsetHeight).every(el=>{let b=el.getBoundingClientRect(); return b.top>=0&&b.bottom<=innerHeight+1})",
            ), (w, h, sel)

        def square(s):
            return p.locator("#board [data-s=" + s + "]")

        def mate():
            square("h7").click()
            square("h8").click()
            expect(p.locator("#turn")).to_have_text("Checkmate")
            expect(p.locator("#hint")).to_contain_text("Black wins")
            expect(p.locator("#moves")).to_contain_text("Qh8#")

        expect(p.locator("#legal")).to_have_text("20")
        visible("main button")
        square("e2").click()
        square("e5").click()
        expect(square("e5")).to_have_class(re.compile("illegal"))
        assert p.evaluate("notes") > 0
        expect(square("e2")).to_have_attribute("aria-pressed", "true")
        expect(p.locator("#hint")).to_contain_text("Illegal move")
        capture("illegal")
        expect(square("e5")).not_to_have_class(re.compile("illegal"))
        p.click("#new")
        p.select_option("#mode", "pvp")
        p.click("#colors label:has([value=black])")
        p.click('[data-clock="180"]')
        p.check("#different")
        visible("#confirm")
        expect(p.locator("#switchNote")).to_be_visible()
        capture("setup")
        assert p.eval_on_selector("#reset", "e=>e.scrollHeight<=e.clientHeight+1")
        p.select_option("#mode", "free_play")
        p.click("#customize")
        p.fill("#input", "2K5/7q/2k5/8/8/8/8/8 b - - 7 4")
        p.click("#load .primary")
        p.click("#confirm")
        expect(p.locator("#turn")).to_have_text("Black to move")
        expect(p.locator("#board button").first).to_have_attribute("data-s", "h1")
        mate()
        p.click("#flip")
        square("c8").click()
        p.keyboard.press("Escape")
        expect(p.locator("#turn")).to_have_text("Checkmate")
        visible("main button")
        capture("mate")
        p.reload()
        expect(p.locator("#turn")).to_have_text("Checkmate")
        p.click("#undo")
        expect(p.locator("#turn")).to_have_text("Black to move")
        mate()
        p.click("#finalize")
        p.keyboard.press("Escape")
        expect(p.locator("#undo")).to_be_enabled()
        p.click("#finalize")
        p.click("#lockNow")
        expect(p.locator("#hint")).to_contain_text("Finalized")
        expect(p.locator("#undo")).to_be_disabled()
        p.click("#inspect")
        expect(p).to_have_url(os.environ["ENGINE_URL"] + "/doc")
        capture("docs")
        p.click("#run")
        expect(p.locator("#replyTitle")).to_have_text("Live response · HTTP 200")
        expect(p.locator("#reply")).to_contain_text("Qh8#")
        p.click("#back")
        expect(p.locator("#hint")).to_contain_text("Finalized")
        assert not errors, errors
        print(
            w,
            h,
            "illegal feedback, setup, mate, reload, undo, lock, docs and return passed",
            flush=True,
        )
        p.close()
