"""Run a cold, single-page export of the public samples. No existing application data."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from run import SITES, save

ROOT = Path(__file__).resolve().parents[2]


def engine(root, n, work, demo):
    sys.path.insert(0, str(root))
    import config

    config.AI_API_KEY = ""
    config.INTERACTION_CHECK = False
    config.ensure_dirs()
    from core.browser_pool import SyncBrowserPool
    from core.cloner_engine import ClonerEngine
    from core.logger import LogBus
    from models import Database

    url = SITES[n]["url"]
    cfg = {
        "mode": "single",
        "viewport": "laptop",
        "similarity": True,
        "offline_demo": demo,
        "archive_first": os.getenv("CLONER_BENCH_ARCHIVE") == "1",
        "ai_vision_repair": False,
        "proxy_fallback": False,
        "mock_api": True,
        "mobile_edition": False,
        "interaction_sim": False,
    }
    pool = SyncBrowserPool.instance(1)
    db = Database(config.DB_PATH)
    try:
        db.create_batch("dynamic", [(url, urlsplit(url).netloc)], cfg, workspace_id=1)
        tid = db.claim_next_task()["id"]
        ClonerEngine(tid, db, LogBus(), pool).run()
        t = db.get_task(tid)
        if t["status"] != "completed":
            raise RuntimeError("Incomplete export: " + t["stage"])
        stats = json.loads(t["stats_json"])
        shutil.move(t["zip_path"], work / "site.zip")
        save(
            work / "phases.json",
            {
                k: stats[k]
                for k in (
                    "stage_times",
                    "phase_times",
                    "interactive_score",
                    "static_score",
                    "preview_track",
                    "dominant_track",
                    "assets_total",
                    "archive_first",
                    "archive_probe",
                )
                if k in stats
            },
        )
    finally:
        pool.shutdown_all()
        db.close()


def command(args, n, work):
    url = SITES[n]["url"]
    dest = work / "site"
    packages = args.out / "tools"
    if args.tool == "maxweb":
        return [
            sys.executable,
            packages / "maxweb/cli.py",
            url,
            "--max-pages",
            "1",
            "--depth",
            "0",
            "--render",
            "--quiet",
            "--out",
            dest,
        ]
    if args.tool == "embedding":
        return [
            "node",
            packages / "embedding/bin/web-embedding.mjs",
            "clone",
            "--url",
            url,
            "--output-dir",
            work / "export",
            "--wait-seconds",
            "2",
            "--timeout-seconds",
            "35",
        ]
    if args.tool == "httrack":
        return [
            packages / "httrack/3.52.0/bin/httrack",
            url,
            "-O",
            work / "ht",
            "-r1",
            "-n",
            "-s2",
            "-q",
            "-I0",
            "-N1",
            "-c4",
            "-T20",
            "-R1",
            "-M60000000",
        ]
    if args.tool in ("scraper", "puppeteer"):
        return ["node", args.tools / "scraper.mjs", args.tool, url, dest]
    if args.tool == "monolith":
        dest.mkdir()
        return [os.getenv("MONOLITH", "monolith"), "-o", dest / "index.html", url]
    if args.tool == "singlefile":
        dest.mkdir()
        return [
            args.tools / "node_modules/.bin/single-file",
            "--browser-executable-path=" + os.environ["CHROME"],
            "--browser-width=1440",
            "--browser-height=900",
            "--block-scripts=false",
            url,
            dest / "index.html",
        ]
    return [
        sys.executable,
        Path(__file__).resolve(),
        args.out,
        args.tool,
        "--root",
        args.root,
        "--one",
        str(n),
    ] + (["--snapshot"] if args.snapshot else [])


def capture(args, n):
    work = args.out / args.tool / str(n)
    if (work / "result.json").exists():
        return
    work.mkdir(parents=True, exist_ok=True)
    env = {
        k: os.environ[k]
        for k in (
            "HOME",
            "PATH",
            "LANG",
            "TMPDIR",
            "CHROME",
            "PLAYWRIGHT_BROWSERS_PATH",
        )
        if k in os.environ
    }
    env.update(
        CLONER_DATA_DIR=str(work / "state"),
        CLONER_AI_ENV_FILE="",
        CLONER_SECRET_FILE=str(work / "state/key"),
        PYTHONDONTWRITEBYTECODE="1",
    )
    if args.tool == "new" and os.getenv("CLONER_BENCH_ARCHIVE") == "1":
        env["CLONER_BENCH_ARCHIVE"] = "1"
        if n == 5:
            env["CLONER_XYZ_DIR"] = os.environ["CLONER_XYZ_DIR"]
    if args.tool in ("maxweb", "embedding", "httrack"):
        packages = args.out / "tools"
        (work / "home").mkdir(exist_ok=True)
        env.update(
            HOME=str(work / "home"),
            TMPDIR=str(work),
            PLAYWRIGHT_BROWSERS_PATH=str(Path(os.environ["CHROME"]).parents[2]),
        )
        if args.tool == "embedding":
            env.update(
                WEB_EMBEDDING_NO_TELEMETRY="1",
                WEB_EMBEDDING_PYTHON=sys.executable,
                WEB_EMBEDDING_CHROME_PATH=os.environ["CHROME"],
            )
        elif args.tool == "maxweb":
            env["PYTHONPATH"] = str(packages / "max-deps")
        else:
            env["DYLD_LIBRARY_PATH"] = (
                str(packages / "httrack/3.52.0/lib")
                + ":/opt/homebrew/opt/openssl@4/lib"
            )
    cmd = command(args, n, work)
    with (work / "log").open("wb") as log:
        start = time.monotonic()
        proc = subprocess.Popen(
            cmd, env=env, cwd=work, stdout=log, stderr=log, start_new_session=True
        )
        try:
            status = "ok" if proc.wait(timeout=105) == 0 else "error"
        except subprocess.TimeoutExpired:
            status = "timeout"
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        seconds = round(time.monotonic() - start, 3)
    if args.tool == "embedding" and (work / "export/snapshot/index.html").exists():
        shutil.copytree(work / "export/snapshot", work / "site")
    if args.tool == "httrack" and (work / "ht/web").exists():
        shutil.copytree(work / "ht/web", work / "site")
    if (
        args.tool == "httrack"
        and not (work / "site/index.html").exists()
        and (work / "site").exists()
    ):
        pages = list((work / "site").glob("*.html"))
        if len(pages) == 1:
            shutil.copyfile(pages[0], work / "site/index.html")
    if status == "ok" and not any(
        (work / path).is_file() for path in ("site/index.html", "site.zip")
    ):
        status = "missing"
    save(
        work / "result.json",
        {"id": n, "tool": args.tool, "status": status, "seconds": seconds},
    )
    print(args.tool, n, status, seconds, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument(
        "tool",
        choices=[
            "before",
            "new",
            "monolith",
            "singlefile",
            "scraper",
            "puppeteer",
            "maxweb",
            "embedding",
            "httrack",
        ],
    )
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--tools", type=Path, default=ROOT / "engine_bench/offline")
    p.add_argument("--snapshot", action="store_true")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--one", type=int, choices=list(SITES))
    p.add_argument(
        "--ids", nargs="+", type=int, choices=list(SITES), default=list(SITES)
    )
    args = p.parse_args()
    args.out = args.out.resolve()
    args.tools = args.tools.resolve()
    args.root = args.root.resolve()
    if args.one:
        os.environ["CLONER_DATA_DIR"] = str(
            args.out / args.tool / str(args.one) / "state"
        )
        engine(
            args.root, args.one, args.out / args.tool / str(args.one), not args.snapshot
        )
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda n: capture(args, n), args.ids))
