"""Independent above-the-fold visual check, comparing all readers against one reference."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from check_zip import SITES, save, serve
from PIL import Image
from playwright.sync_api import sync_playwright

from core.clone.support import compute_visual_similarity


def check(root, n):
    job = root / "tuned" / str(n)
    detail = json.loads((job / "result.json").read_text())
    tid = str(detail["task"])
    path = job / "zip" / (tid + ".zip")
    ref = job / "ws" / tid / "original_preview.png"
    scores = {}
    with (
        TemporaryDirectory() as tmp,
        sync_playwright() as pw,
        pw.chromium.launch() as browser,
    ):
        top = Path(tmp) / "reference.png"
        with Image.open(ref) as image:
            assert image.width == 1440 and image.height >= 900
            image.crop((0, 0, 1440, 900)).save(top)
        for mode in ("zip", "demo", "local"):
            with (
                browser.new_context(
                    viewport={"width": 1440, "height": 900},
                    locale="en-US",
                    accept_downloads=False,
                    service_workers="block",
                ) as ctx,
                serve(ctx, path, mode, detail["entry"]) as url,
            ):
                page = ctx.new_page()
                start = time.monotonic()
                response = page.goto(url, wait_until="domcontentloaded", timeout=26000)
                assert response and response.ok
                dom = round(1000 * (time.monotonic() - start))
                page.wait_for_timeout(2400)
                shot = job / (mode + "-fold.png")
                page.screenshot(path=shot, timeout=14000)
                result = compute_visual_similarity(top, shot)
                scores[mode] = {k: result[k] for k in ("score", "structure", "edge")}
                scores[mode]["dom_ms"] = dom
        save(job / "above-fold.json", scores)
        print(n, *[v["score"] for v in scores.values()], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument(
        "--ids", type=int, nargs="+", choices=list(SITES), default=list(SITES)
    )
    args = p.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda n: check(args.out, n), args.ids))
