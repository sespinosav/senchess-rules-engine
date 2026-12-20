"""Verify actual event ordering, audio graph, reduced motion and board rollback."""

import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pl:
    b = pl.chromium.launch()
    for w, h in [(1366, 700), (390, 844), (320, 640)]:
        p = b.new_page(
            viewport=dict(width=w, height=h),
            reduced_motion="reduce" if w == 320 else "no-preference",
        )
        errors = []
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.add_init_script(
            """window.sounds=0;
    const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...args){window.sounds++;return start.apply(this,args)}"""
        )
        p.goto(os.environ["ENGINE_URL"])
        expect(p.locator("#legal")).to_have_text("20")
        p.click("#clockSetup")
        p.click('[data-clock="180"]')
        p.click("#confirm")
        expect(p.locator("#clocks")).to_be_visible()
        expect(p.locator("#blackTime")).to_have_text("03:00")
        p.click("#position")
        p.fill("#input", "r1bq3k/pp4pp/8/3pN3/3P4/8/PP3PPP/R2Q2K1 w - - 0 1")
        p.click("#load .primary")
        expect(p.locator("#fen")).not_to_be_visible()
        held = []
        p.route(
            "**/v1/play",
            lambda r: (
                held.append(r)
                if r.request.post_data_json["type"] == "move.submit"
                else r.continue_()
            ),
        )
        p.click("[data-s=e5]")
        p.click("[data-s=f7]")
        expect(p.locator(".departing svg")).to_have_css("opacity", "0.27")
        expect(p.locator(".arriving svg")).to_have_css("opacity", "0.66")
        if w == 320:
            assert (
                p.locator("#board").evaluate(
                    "el=>el.getAnimations({subtree:true}).length"
                )
                == 0
            )
        assert p.evaluate("window.sounds") == 0
        assert len(held) == 1
        held[0].continue_()
        expect(p.locator("[data-s=h8].danger")).to_be_visible()
        expect(p.locator(".departing")).to_have_count(0)
        assert p.evaluate("window.sounds") > 0
        p.click("#sound")
        n = p.evaluate("window.sounds")
        p.unroute("**/v1/play")
        p.click("#undo")
        expect(p.locator(".danger")).to_have_count(0)
        p.click("[data-s=e5]")
        p.click("[data-s=f7]")
        expect(p.locator("[data-s=h8].danger")).to_be_visible()
        assert p.evaluate("window.sounds") == n
        p.click("#position")
        p.fill("#input", "7k/8/8/8/8/r7/4P3/R3K3 w - - 99 56")
        p.click("#load .primary")
        p.click("#claim")
        p.locator("#claimOptions button").first.click()
        expect(p.locator("#turn")).to_have_text("Draw")
        expect(p.locator("#moves em")).to_have_count(0)
        assert not errors, errors
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        print(
            w,
            "clock, sound toggle, pending states, check, claim and zero extra moves passed",
            flush=True,
        )
        p.close()
    b.close()
