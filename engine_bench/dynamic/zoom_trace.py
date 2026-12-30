"""Verify the images painted at every zoom, not just Leaflet's button states."""

import csv
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from compare_live import ROOT, SITES, observe, serve, warc_responses
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(ROOT))
BASE = Path(sys.argv[1]).resolve()
os.environ["CLONER_DATA_DIR"] = str(BASE / "verify-state")
from core.clone.demo import isolated
from core.clone.support import compute_visual_similarity

ZOOM = """()=> {
 const imgs=[...document.querySelectorAll('img.leaflet-tile')].filter(i=>{
  const r=i.getBoundingClientRect();
  return r.right>0 && r.bottom>0 && r.left<innerWidth && r.top<innerHeight &&
   getComputedStyle(i).visibility!=='hidden';
 });
 return {
  levels:[...new Set(imgs.map(x=>x.src.split('/').at(-3)))].sort().join(','),
  visible:imgs.length, loaded:imgs.filter(x=>x.complete&&x.naturalWidth&&x.naturalHeight).length
 };
}"""


def trace(tool):
    job = BASE / tool / "5"
    out = BASE / "zoom" / tool
    out.mkdir(exist_ok=True, parents=True)

    def capture(page, url, n):
        page.goto(url, wait_until="domcontentloaded", timeout=18000)
        page.wait_for_timeout(2400)
        page.locator(".leaflet-popup-close-button").click(timeout=5000)
        rows = []
        for index, (action, level) in enumerate(
            [
                ("", 13),
                ("in", 14),
                ("in", 15),
                ("out", 14),
                ("out", 13),
                ("out", 12),
                ("in", 13),
            ]
        ):
            if action:
                page.locator(".leaflet-control-zoom-" + action).click(timeout=4000)
            page.wait_for_timeout(1200)
            state = page.evaluate(ZOOM)
            page.screenshot(path=out / f"{index}.png", animations="disabled")
            rows.append(
                dict(
                    tool=tool,
                    step=index,
                    action=action or "initial",
                    expected=level,
                    **state,
                )
            )
        return rows

    with sync_playwright() as pw, pw.chromium.launch() as b:
        if tool == "download":
            from delivered_http import local_check, project

            with project(BASE / "new" / "5") as (url, _):
                return local_check(b, url, out, 5, inspect_page=capture)
        if tool == "new":
            with isolated(b, job / "site.zip", {"width": 1440, "height": 900}) as (
                ctx,
                url,
            ):
                return capture(ctx.new_page(), url, 5)
        if tool == "before":
            with serve(BASE / "new" / "5") as url:
                return observe(b, job, 5, url, False, inspect_page=capture)
        if tool == "browsertrix":
            return observe(
                b,
                job,
                5,
                (job / "fixture-url.txt").read_text().strip(),
                False,
                warc_responses(job),
                inspect_page=capture,
            )
        return observe(b, job, 5, SITES[5]["url"], True, inspect_page=capture)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        modes = (
            ["source", "download", "browsertrix"]
            if "--download" in sys.argv[2:]
            else ["source", "new", "browsertrix", "before"]
        )
        samples = list(pool.map(trace, modes))
    rows = []
    for steps in samples:
        for i, r in enumerate(steps):
            ref = samples[0][i]
            r["passed"] = (
                str(r["expected"]) == r["levels"]
                and r["visible"] == r["loaded"] == ref["loaded"] > 0
            )
            files = [
                BASE / "zoom" / tool / f"{i}.png" for tool in ("source", r["tool"])
            ]
            r["score"] = compute_visual_similarity(*files)["score"]
            rows.append(r)
    with (BASE / "zoom.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(sum(r["passed"] for r in rows), len(rows))
