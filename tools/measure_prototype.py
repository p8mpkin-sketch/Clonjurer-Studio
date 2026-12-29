"""Measure the included Pulse example on a local port or an SSH forward."""

import argparse
import json
from statistics import median

from playwright.sync_api import sync_playwright


def measure(browser, url):
    context = browser.new_context(
        viewport={"width": 1440, "height": 900}, service_workers="block"
    )
    page = context.new_page()
    page.add_init_script("""window.paintTime=0;
        new PerformanceObserver(l=>window.paintTime=l.getEntries().at(-1).startTime)
          .observe({type:'largest-contentful-paint',buffered:true});""")
    results = {}
    for state in ("cold", "reload"):
        rsp = page.goto(url) if state == "cold" else page.reload()
        assert rsp.ok and "Feel" in page.locator("h1").inner_text()
        page.wait_for_function("window.paintTime>0", timeout=5000)
        page.wait_for_timeout(300)
        metrics = page.evaluate("""() => {
            const n=performance.getEntriesByType('navigation')[0];
            const p=performance.getEntriesByType('resource').find(e=>e.name.endsWith('/pulse.webp'));
            if (!p || p.responseStatus !== 200 || (n.type==="navigate" && !p.decodedBodySize)) throw Error("Missing example image");
            return {ttfb:n.responseStart, dom:n.domContentLoadedEventEnd,
               load:n.loadEventEnd, fcp:performance.getEntriesByName('first-contentful-paint')[0].startTime,
               lcp:window.paintTime, transferred:n.transferSize+p.transferSize};
        }""")
        results[state] = {k: round(v, 1) for k, v in metrics.items()}
    page.locator('nav a[href="#specs"]').click()
    page.wait_for_url("**/#specs")
    page.wait_for_function(
        "document.querySelector('#specs').getBoundingClientRect().top < innerHeight"
    )
    context.close()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18999)
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        data = [
            measure(b, f"http://127.0.0.1:{args.port}/") for _ in range(args.rounds)
        ]
        print(
            json.dumps(
                dict(
                    chromium=b.version,
                    samples=data,
                    medians={
                        s: {k: median(r[s][k] for r in data) for k in data[0][s]}
                        for s in data[0]
                    },
                ),
                indent=2,
            )
        )
        b.close()
