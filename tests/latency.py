"""Time the first animation frame with the move and subsequent confirmation."""

import os, statistics, json
from playwright.sync_api import sync_playwright

opening = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7".split()
with sync_playwright() as pl:
    browser = pl.chromium.launch()

    timings = []
    for _ in range(3):
        page = browser.new_page()
        page.goto(os.environ["ENGINE_URL"])
        page.wait_for_selector("[data-s=e2]")
        for m in opening:
            page.click(f"[data-s={m[:2]}]")
            timing = page.evaluate(
                """to=>new Promise(resolve=>{
              const node=()=>document.querySelector('[data-s='+to+']');
              if (!node().classList.contains('target')) throw Error('bad target')
              const t=performance.now();
              let frame;
              function sample(){
                const elapsed=performance.now()-t;
                if(node().querySelector('svg') && node().classList.contains('last')) {
                   frame??=elapsed;
                   if(document.getElementById('board').getAttribute('aria-busy')==='false'){
                     resolve([frame,elapsed,parseInt(document.getElementById('rtt').textContent)]);return;
                   }
                }
                if(elapsed>10000){resolve(null);return}
                requestAnimationFrame(sample)
              }
              node().click()
              requestAnimationFrame(sample)
            })""",
                m[2:],
            )
            assert timing is not None
            timings.append(timing)
        page.close()
    print(json.dumps(timings))
    for metric, data in zip(["first frame", "confirmed frame", "HTTP"], zip(*timings)):
        print(metric, statistics.median(data), sorted(data)[28])
    browser.close()
