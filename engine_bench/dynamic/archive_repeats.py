"""Reopen the exact ZIP/WARC twice without fetching the sites again. Keep every result."""

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from compare_live import ROOT, SITES, check
from compare_report import read, record, summary, write_csv


def repeat(base, n, tool, index):
    root = base if index == 1 else base / f"play-{index}"
    if index > 1:
        original = base / tool / str(n)
        job = root / tool / str(n)
        job.mkdir(parents=True, exist_ok=True)
        for name in ["site.zip", "data", "result.json", "fixture-url.txt"]:
            src = original / name
            if src.exists() and not (job / name).exists():
                (job / name).symlink_to(src)
        args = SimpleNamespace(out=root, mode=tool, recheck=False, archive_player=True)
        check(args, n)
    return dict(repetition=index, **record(base, tool, n, root=root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    a = parser.parse_args()
    base = a.out.resolve()
    sys.path.insert(0, str(ROOT))
    os.environ["CLONER_DATA_DIR"] = str(base / "verify-state")
    tools = ["new", "browsertrix"]
    if not all(
        read(base / t / str(i) / "result.json").get("status") == "ok"
        for t in tools
        for i in SITES
    ):
        raise SystemExit(
            "At least one cold export failed. No repeat scores for this round."
        )
    rows = []
    for index in [2, 3, 1]:
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            futures = [
                pool.submit(repeat, base, n, tool, index)
                for n in SITES
                for tool in tools[:: 1 if index % 2 else -1]
            ]
            for job in futures:
                rows.append(job.result())
    rows.sort(key=lambda r: (r["repetition"], r["id"], r["tool"]))
    write_csv(base / "repeat-playback.csv", rows)
    for tool in tools:
        part = [r for r in rows if r["tool"] == tool]
        print(tool, summary(part))
        if not all(r["replay"] == "ok" and r["score"] != "" for r in part):
            raise RuntimeError("Incomplete playback")
