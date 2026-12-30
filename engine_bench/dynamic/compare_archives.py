"""Run archival tools on a single public page per isolated container, no published ports."""

import argparse
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run import SITES, save


def capture(args, n):
    archive = args.tool == "archivebox"
    job = args.out / args.tool / str(n)
    data = job / "data"
    if (job / "result.json").exists():
        return
    job.mkdir(parents=True, exist_ok=True)
    url = SITES[n]["url"]
    if archive:
        shutil.copytree(args.out / "archivebox/db", data)
        options = [
            "-e",
            "CHECK_FOR_UPDATES=False",
            "-e",
            "TELEMETRY=False",
            "-e",
            "SAVE_ARCHIVE_DOT_ORG=False",
            "-e",
            "SAVE_WGET=False",
            "-v",
            str(data) + ":/data",
            "archivebox/archivebox:stable",
            "add",
            "--depth",
            "0",
            "--extract",
            "singlefile",
            url,
        ]
    else:
        data.mkdir()
        options = [
            "-v",
            str(data) + ":/crawls",
            "webrecorder/browsertrix-crawler:latest",
            "crawl",
            "--url",
            url,
            "--scopeType",
            "page",
            "--pageLimit",
            "1",
            "--depth",
            "0",
            "--headless",
            "--workers",
            "1",
            "--behaviors",
            "autoscroll",
            "--behaviorTimeout",
            "8",
            "--pageLoadTimeout",
            "35",
            "--timeLimit",
            "75",
            "--collection",
            "sample",
            "--generateWACZ",
        ]
    token = f"studio-bench-{args.tool}-{os.getpid()}-{n}"
    command = [
        "docker",
        "run",
        "--name",
        token,
        "--rm",
        "--shm-size=1g",
        "--memory=2300m",
        *options,
    ]
    with (job / "log").open("wb") as log:
        start = time.monotonic()
        try:
            result = subprocess.run(
                command, stdout=log, stderr=log, timeout=105, check=False
            )
            status = "ok" if not result.returncode else "error"
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "stop", "-t", "2", token],
                check=False,
                stdout=log,
                stderr=log,
            )
            status = "timeout"
        seconds = round(time.monotonic() - start, 3)
    if archive:
        files = list(data.glob("archive/*/singlefile.html"))
        if files:
            (job / "site").mkdir()
            shutil.copyfile(files[0], job / "site/index.html")
    else:
        files = list(data.glob("collections/sample/*.wacz"))
    if status == "ok" and not files:
        status = "missing"
    save(
        job / "result.json",
        {"tool": args.tool, "id": n, "status": status, "seconds": seconds},
    )
    print(args.tool, n, status, seconds, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("tool", choices=["browsertrix", "archivebox"])
    parser.add_argument(
        "--ids", nargs="+", type=int, choices=list(SITES), default=list(SITES)
    )
    args = parser.parse_args()
    args.out = args.out.resolve()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda n: capture(args, n), args.ids))
