"""Extra offline assertions. Do not overwrite or rescore the original action records."""

import argparse
import csv
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from compare_live import ROOT, SITES, observe, serve, warc_responses
from compare_report import TOOLS
from playwright.sync_api import Error, sync_playwright

TILES = """()=> {
const imgs=Array.from(document.querySelectorAll('img.leaflet-tile')).filter(i=>{
const b=i.getBoundingClientRect();
return b.right>0 && b.bottom>0 && b.left<innerWidth && b.top<innerHeight && getComputedStyle(i).visibility!=='hidden';
});
return [imgs.length,imgs.filter(i=>i.complete&&i.naturalWidth>0&&i.naturalHeight>0).length];
}"""


def inspect_page(page, target, n):
    page.set_default_timeout(3400)
    page.goto(target, wait_until="domcontentloaded", timeout=18000)
    page.wait_for_timeout(2400)
    if n == 5:
        before = page.evaluate(TILES)
        page.locator(".leaflet-popup-close-button").click()
        zoom = page.locator(".leaflet-control-zoom-in")
        transform = "()=>Array.from(document.querySelectorAll('.leaflet-zoom-animated')).map(x=>x.style.transform).join('|')"
        initial = page.evaluate(transform)
        zoom.click()
        page.wait_for_timeout(1500)
        after = page.evaluate(TILES)
        moved = initial != page.evaluate(transform)
        ok = moved and all(a > 0 and a == b for a, b in (before, after))
        return f"{before[1]}/{before[0]}", f"{after[1]}/{after[0]}", "", ok
    count = "()=>Array.from(document.querySelectorAll('svg')).filter(el=>el.getClientRects().length>0&&getComputedStyle(el).visibility!=='hidden').length"
    stats = [page.evaluate(count)]
    for term in ("camera", ""):
        page.locator('input[placeholder^="Search"]').first.fill(term)
        page.wait_for_timeout(1000)
        stats.append(page.evaluate(count))
    return (*stats, 0 < stats[1] < stats[0] and stats[2] == stats[0])


def check(base, pair):
    tool, n = pair
    job = (
        base
        / ("new" if tool == "before" and (base / "archive-mode").is_file() else tool)
        / str(n)
    )
    prefix = [tool, n]
    if json.loads((job / "result.json").read_text())["status"] != "ok":
        return [*prefix, "", "", "", "unavailable"]
    try:
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            test = partial(
                observe, browser, job, n, live=False, inspect_page=inspect_page
            )
            if tool == "browsertrix":
                fixture = job / "fixture-url.txt"
                result = test(
                    fixture.read_text().strip()
                    if fixture.exists()
                    else SITES[n]["url"],
                    records=warc_responses(job),
                )
            elif tool == "new" and (base / "archive-mode").is_file():
                from core.clone.demo import isolated

                with isolated(
                    browser, job / "site.zip", {"width": 1440, "height": 900}
                ) as (ctx, url):
                    result = inspect_page(ctx.new_page(), url, n)
            else:
                with serve(job) as url:
                    result = test(url)
            return [*prefix, *result]
    except (Error, OSError, ValueError) as err:
        return [*prefix, "", "", "", type(err).__name__]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    args = parser.parse_args()
    base = args.base.resolve()
    sys.path.insert(0, str(ROOT))
    os.environ["CLONER_DATA_DIR"] = str(base / "verify-state")
    samples = [(t, n) for t in TOOLS for n in (5, 12)]
    with (
        ThreadPoolExecutor(max_workers=3) as pool,
        (base / "detail.csv").open("w") as f,
    ):
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["tool", "id", "before", "after", "reset", "passed"])
        writer.writerows(pool.map(partial(check, base), samples))
