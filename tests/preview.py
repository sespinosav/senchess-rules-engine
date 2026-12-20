"""Hold the reply so preview and recovery can be inspected separately."""

from playwright.sync_api import sync_playwright, expect
import os

cases = [
    (
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "e1c1",
        {"c1": "white king", "d1": "white rook", "a1": "empty", "e1": "empty"},
    ),
    (
        "4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1",
        "d4e3",
        {"e3": "black pawn", "e4": "empty", "d4": "empty"},
    ),
    ("7k/P7/8/8/8/8/8/7K w - - 0 1", "a7a8n", {"a8": "white knight", "a7": "empty"}),
]
with sync_playwright() as pl:
    browser = pl.chromium.launch()
    p = browser.new_page(viewport={"width": 320, "height": 640})
    p.goto(os.environ["ENGINE_URL"])
    expect(p.locator("#legal")).to_have_text("20")
    for fen, m, expected in cases:
        p.click("#position")
        p.fill("#input", fen)
        p.click("#load .primary")
        expect(p.locator("#fen")).not_to_be_visible()
        blocked = []
        p.route("**/v1/play", lambda route: blocked.append(route))
        p.click(f"[data-s={m[:2]}]")
        p.click(f"[data-s={m[2:4]}]")
        if len(m) == 5:
            p.click('#options button:text("knight")')
        expect(p.locator("#board")).to_have_attribute("aria-busy", "true")
        for sq, label in expected.items():
            assert (
                p.locator(f"[data-s={sq}]").get_attribute("aria-label")
                == sq + " " + label
            )
        p.click("#flip")
        p.click("[data-s=c1]")
        assert len(blocked) == 1
        expect(p.locator("#moves em")).to_have_count(0)
        blocked[0].abort()
        expect(p.locator("#failure")).to_be_visible()
        assert "empty" not in p.locator(f"[data-s={m[:2]}]").get_attribute("aria-label")
        p.unroute("**/v1/play")
        p.click("#retry")
        expect(p.locator("#moves em")).to_have_count(1)
        for sq, label in expected.items():
            assert (
                p.locator(f"[data-s={sq}]").get_attribute("aria-label")
                == sq + " " + label
            )
        print(m, "preview, rollback and retry passed")
    browser.close()
