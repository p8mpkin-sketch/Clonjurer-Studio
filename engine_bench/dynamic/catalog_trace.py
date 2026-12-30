"""Independently verify catalog membership even when cards change order."""

import csv
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from compare_live import ROOT, SITES, observe, serve, warc_responses
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(ROOT))
from core.clone.demo import isolated


def catalog(page, url, n):
    page.goto(url, wait_until="domcontentloaded", timeout=26000)
    page.wait_for_timeout(2400)
    rows = []
    for step in (None, "react", ""):
        if step is not None:
            page.locator('input[placeholder*="site name"]').first.fill(
                step, timeout=6000
            )
            page.wait_for_timeout(1100)
        names = page.locator('main h4[class*="showcaseCardTitle"]').all_inner_texts()
        if not names:
            raise ValueError("No catalog found")
        rows.append(names)
    return rows


def compare(base, tool):
    job = base / tool / "11"
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        if tool.startswith("source"):
            return observe(
                browser, job, 11, SITES[11]["url"], True, inspect_page=catalog
            )
        if tool == "browsertrix":
            return observe(
                browser,
                job,
                11,
                SITES[11]["url"],
                False,
                warc_responses(job),
                inspect_page=catalog,
            )
        if tool == "before":
            with serve(base / "new" / "11") as url:
                return observe(browser, job, 11, url, False, inspect_page=catalog)
        with isolated(browser, job / "site.zip", {"width": 1440, "height": 900}) as (
            ctx,
            url,
        ):
            return catalog(ctx.new_page(), url, 11)


def digest(names):
    return sha256("\n".join(names).encode()).hexdigest()[:16]


if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve()
    if json.loads((base / "new/11/result.json").read_text())["status"] != "ok":
        raise SystemExit("Catalog export failed or timed out")
    os.environ["CLONER_DATA_DIR"] = str(base / "verify-state")
    tools = ["source", "source-repeat", "new", "browsertrix", "before"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        data = list(pool.map(lambda t: compare(base, t), tools))
    with (base / "catalog.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "tool",
                "step",
                "count",
                "ordered_digest",
                "sorted_digest",
                "same_multiset",
            ]
        )
        for t, steps in zip(tools, data):
            for i, names in enumerate(steps):
                writer.writerow(
                    [
                        t,
                        ["initial", "react", "clear"][i],
                        len(names),
                        digest(names),
                        digest(sorted(names)),
                        sorted(names) == sorted(data[0][i]),
                    ]
                )
