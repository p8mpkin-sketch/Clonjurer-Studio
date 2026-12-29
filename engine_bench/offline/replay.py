"""Check exported artifacts against their source. Never run archived server code."""

import argparse
import csv
import io
import json
import os
import re
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image
from playwright.sync_api import Error, sync_playwright

from cases import DYNAMIC, HERE, serve
from delivery import delivery

sys.path.insert(0, str(HERE.parents[1]))
SIZES = {"wide": (1440, 900), "narrow": (390, 844)}
FIELDS = [
    "rep",
    "case",
    "tool",
    "status",
    "seconds",
    "bytes",
    "wide_pct",
    "narrow_pct",
    "wide_steps",
    "narrow_steps",
    "dom_s",
    "serialize_s",
    "thin_retries",
    "larger_retries",
    "static_selected",
    "interactive_score",
    "static_score",
    "history_wide_pct",
    "history_narrow_pct",
    "history_wide_steps",
    "history_narrow_steps",
]


def pixels(data):
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)


def compare(reference, replay):
    changed = np.any(np.abs(reference - replay) > 16, axis=2)
    return round(100 * float(changed.mean()), 6)


def check(page, name):
    if name not in DYNAMIC:
        return ""
    output = page.locator("output")
    bits = []
    for selector, expected in zip(("#first", "#second"), DYNAMIC[name][-1]):
        try:
            before = output.inner_text()
            page.locator(selector).click()
            page.wait_for_function(
                "text => document.querySelector('output').innerText === text",
                arg=expected,
            )
            passed = before != expected and output.is_visible()
        except Error:
            passed = False
        bits.append("1" if passed else "0")
    return "".join(bits)


def snapshot(browser, url, size, name):
    width, height = SIZES[size]
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=1,
        service_workers="block",
    )
    try:
        context.route_web_socket("**/*", lambda ws: ws.close())
        context.route(
            "**/*",
            lambda r: (
                r.continue_()
                if r.request.url.startswith(url) and r.request.method in ("GET", "HEAD")
                else r.abort()
            ),
        )
        page = context.new_page()
        page.set_default_timeout(650)
        response = page.goto(url, wait_until="load", timeout=10000)
        if not response or not response.ok:
            raise RuntimeError("Could not open " + name)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(350 if name in DYNAMIC else 100)
        frame = page.screenshot(animations="disabled", timeout=3000)
        return pixels(frame), check(page, name)
    finally:
        context.close()


def measure(browser, out, rec, references):
    name = rec["case"]
    if rec["status"] != "ok":
        return
    target = out / str(rec["rep"]) / name / rec["tool"] / rec["target"]
    if target.suffix == ".zip":
        with ZipFile(target) as archive:
            if archive.testzip():
                raise RuntimeError("Invalid ZIP")
        rec["bytes"] = target.stat().st_size
        db = target.parent / "state/cloner.db"
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
            stats = json.loads(
                conn.execute("SELECT stats_json FROM clone_tasks").fetchone()[0]
            )
            rec["dom_s"] = stats.get("stage_times", {}).get("DOM渲染")
            rec["serialize_s"] = stats.get("phase_times", {}).get("细分·序列化")
            rec["static_selected"] = int(stats.get("preview_track") == "static")
            for channel in ("interactive_score", "static_score"):
                rec[channel] = stats.get(channel)
        conn.close()
        log = (db.parent / "workspaces/1/engine.log").read_text(errors="replace")
        before = re.findall(r"序列化过薄[(]([0-9]+)B", log)
        after = re.findall(r"重试后序列化: ([0-9]+)B", log)
        rec["thin_retries"] = len(before)
        rec["larger_retries"] = sum(int(b) > int(a) for a, b in zip(before, after))
    else:
        rec["bytes"] = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    if name not in references:
        with serve(out / "sources" / name) as url:
            references[name] = {}
            for size in SIZES:
                frame, steps = snapshot(browser, url, size, name)
                if name in DYNAMIC and steps != "11":
                    raise RuntimeError(f"Invalid source controls on {name} at {size}")
                references[name][size] = frame

    def record(url, prefix):
        for size in SIZES:
            frame, steps = snapshot(browser, url, size, name)
            rec[prefix + size + "_pct"] = compare(references[name][size], frame)
            rec[prefix + size + "_steps"] = steps

    with delivery(target) as url:
        record(url, "")
    if target.suffix == ".zip":
        with serve(target) as url:
            record(url, "history_")


def measure_group(out, rows):
    references = {}
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        for row in rows:
            measure(browser, out, row, references)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    args = parser.parse_args()
    out = args.out.resolve()
    os.environ["CLONER_DATA_DIR"] = str(out / "replay-state")
    rows = [json.loads(line) for line in (out / "runs.jsonl").read_text().splitlines()]
    groups = {}
    for row in rows:
        groups.setdefault(row["case"], []).append(row)
    # Keep a single reference per source and size, independent of worker count.
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = [pool.submit(measure_group, out, group) for group in groups.values()]
        for result in tasks:
            print("Replayed", result.result()[0]["case"], flush=True)
    with (out / "results.csv").open("w", newline="") as result:
        writer = csv.DictWriter(
            result, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
