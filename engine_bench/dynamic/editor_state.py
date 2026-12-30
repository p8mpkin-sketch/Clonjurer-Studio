"""Score the usable editor separately, following the same Escape action as the interaction suite."""

import argparse
import csv
import os
import sys
from functools import partial
from pathlib import Path

from compare_live import ROOT, SITES, observe, serve, warc_responses
from detail_checks import inspect_page
from playwright.sync_api import sync_playwright


def dismiss(path, page, url, _site):
    page.goto(url, wait_until="domcontentloaded", timeout=26000)
    page.wait_for_timeout(2400)
    page.keyboard.press("Escape")
    page.wait_for_timeout(1000)
    page.screenshot(path=path, animations="disabled", timeout=16000)


def audit(base):
    sys.path.insert(0, str(ROOT))
    os.environ["CLONER_DATA_DIR"] = str(base / "verify-state")
    from core.clone.support import compute_visual_similarity

    folder = base / "editor-state"
    folder.mkdir(exist_ok=True)
    with (
        sync_playwright() as pw,
        pw.chromium.launch() as browser,
        (folder / "result.csv").open("w") as f,
    ):
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["site", "tool", "post_escape_score"])
        for tool in ("source", "before", "new", "browsertrix"):
            job = base / tool / "19"
            path = folder / (tool + ".png")
            run = partial(
                observe,
                browser,
                job,
                19,
                live=tool == "source",
                inspect_page=partial(dismiss, path),
            )
            if tool == "source":
                run(SITES[19]["url"])
                continue
            if tool == "browsertrix":
                run(SITES[19]["url"], records=warc_responses(job))
            else:
                with serve(job) as url:
                    run(url)
            score = compute_visual_similarity(folder / "source.png", path)["score"]
            writer.writerow([19, tool, score])
            print(tool, score, flush=True)
        print(
            "source icons",
            observe(
                browser, folder, 12, SITES[12]["url"], True, inspect_page=inspect_page
            ),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    audit(parser.parse_args().base.resolve())
