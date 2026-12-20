"""Run against a configured release. Only synthetic practice requests."""

import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pl:
    browser = pl.chromium.launch()
    for width, height in [(1366, 850), (390, 844), (320, 640)]:
        p = browser.new_page(viewport=dict(width=width, height=height))
        errors = []
        p.on("pageerror", lambda error: errors.append(str(error)))
        p.goto(os.environ["ENGINE_URL"])
        expect(p.locator("#legal")).to_have_text("20")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")

        def square(s):
            return p.locator(f'[data-s="{s}"]')

        def play(a, b):
            square(a).click()
            expect(square(b)).to_have_class(__import__("re").compile("target"))
            square(b).click()

        def load(fen):
            p.click("#position")
            p.fill("#input", fen)
            p.click("#load .primary")

        p.keyboard.press("Tab")
        p.keyboard.press("Tab")
        expect(square("e2")).to_be_focused()
        for key in ["Enter", "ArrowUp", "ArrowUp", "Enter"]:
            p.keyboard.press(key)
        expect(p.locator("#turn")).to_have_text("Black to move")
        expect(square("e4")).to_be_focused()
        expect(p.locator("#moves em")).to_have_count(1)
        p.context.set_offline(True)
        play("e7", "e5")
        expect(p.locator("#failure")).to_be_visible()
        p.context.set_offline(False)
        p.click("#retry")
        expect(p.locator("#moves em")).to_have_count(2)
        p.click("#undo")
        expect(p.locator("#moves em")).to_have_count(1)
        p.click("#flip")
        assert p.locator(".square").first.get_attribute("data-s") == "h1"
        load("bad")
        expect(p.locator("#problem")).to_contain_text("Invalid FEN")
        p.click("#fen .cancel")
        load("7k/P7/8/8/8/8/8/7K w - - 0 1")
        expect(p.locator("#turn")).to_have_text("White to move")
        play("a7", "a8")
        p.get_by_role("button", name="knight", exact=True).click()
        expect(p.locator("#turn")).to_have_text("Draw")
        p.click("#new")
        p.click("#confirm")
        expect(p.locator("#legal")).to_have_text("20")
        for i, (a, b) in enumerate(
            [("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")]
        ):
            play(a, b)
            expect(p.locator("#moves em")).to_have_count(i + 1)
        expect(p.locator("#turn")).to_have_text("Checkmate")
        assert not errors, errors
        print(width, "passed", flush=True)
        p.close()
    browser.close()
