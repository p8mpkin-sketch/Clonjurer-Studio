"""Serial cold-process exports in a reproducible, interleaved order."""

import argparse
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from cases import CASES, HERE, build, serve

TOOLS = ["monolith", "scraper", "puppeteer", "singlefile", "clonjurer", "verified"]


def job(tool, url, work):
    if tool in ("clonjurer", "verified"):
        target = work / "site.zip"
        return [sys.executable, HERE / "clone.py", url, target, tool], target
    target = work / "site"
    if tool in ("scraper", "puppeteer"):
        return ["node", HERE / "scraper.mjs", tool, url, target], target
    target.mkdir()
    page = target / "index.html"
    if tool == "monolith":
        return [os.getenv("MONOLITH", "monolith"), "-o", page, url], target
    return [
        HERE / "node_modules/.bin/single-file",
        "--browser-executable-path=" + os.environ["CHROME"],
        "--browser-width=1440",
        "--browser-height=900",
        "--block-scripts=false",
        url,
        page,
    ], target


def capture(tool, url, work):
    work.mkdir(parents=True)
    cmd, target = job(tool, url, work)
    env = {
        k: os.environ[k]
        for k in (
            "HOME",
            "PATH",
            "TMPDIR",
            "LANG",
            "CHROME",
            "PLAYWRIGHT_BROWSERS_PATH",
        )
        if k in os.environ
    }
    env.update(
        CLONER_DATA_DIR=str(work / "state"),
        CLONER_AI_ENV_FILE="",
        CLONER_SECRET_FILE=str(work / "state/key"),
    )
    with (work / "log").open("wb") as log:
        start = time.perf_counter()
        try:
            result = subprocess.run(
                cmd, check=False, cwd=work, stdout=log, stderr=log, timeout=90, env=env
            )
            status = "ok" if result.returncode == 0 else "error"
        except subprocess.TimeoutExpired:
            status = "timeout"
        seconds = round(time.perf_counter() - start, 4)
    if (
        status == "ok"
        and not (target if target.suffix else target / "index.html").is_file()
    ):
        status = "missing"
    return {"seconds": seconds, "status": status, "target": target.name}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    parser.add_argument("--tools", nargs="+", choices=TOOLS, default=TOOLS)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    rng = random.Random(73)
    for name in args.cases:
        build(out / "sources" / name, name)
    with (out / "runs.jsonl").open("x") as log:
        for rep in range(1, args.rounds + 1):
            for name in rng.sample(args.cases, len(args.cases)):
                with serve(out / "sources" / name) as url:
                    for tool in rng.sample(args.tools, len(args.tools)):
                        rec = {"rep": rep, "case": name, "tool": tool}
                        rec.update(capture(tool, url, out / str(rep) / name / tool))
                        print(json.dumps(rec), file=log, flush=True)
                        print(
                            rep, name, tool, rec["status"], rec["seconds"], flush=True
                        )


if __name__ == "__main__":
    main()
