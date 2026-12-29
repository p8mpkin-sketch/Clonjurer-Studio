"""Run a nominated set of Studio revisions in an isolated local data directory.

The source archives, original prompt and revision parent are checked before any
paid work. A new attempt number is required to regenerate an existing result.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import shutil
from zipfile import ZipFile

from tools.studio4_campaign import ROOT, RUN, WEB, cases, atomic
from tools.check_studio4_fresh import source


def prepare(row, parent_dir):
    s = row["selected"]
    archive = source(s) / "exports" / f"{int(s['id'])}.zip"
    original = archive.parent.parent / "workspaces" / str(s["id"])
    if (
        archive.resolve() != Path(s["zip"]).resolve()
        or not archive.resolve().is_relative_to(ROOT)
        or sha256(archive.read_bytes()).hexdigest() != s["sha256"]
    ):
        raise ValueError("原稿导出件已更改")
    with ZipFile(archive) as z:
        page = z.read(next(n for n in z.namelist() if n.endswith("templates/index.html")))
    if page != (original / "index.html").read_bytes():
        raise ValueError("原稿 HTML 与导出不一致")
    parent_dir.mkdir(parents=True, exist_ok=True)
    for f in (
        "index.html",
        "similarity_detail.json",
        "gen_probe.json",
        "generate_report.json",
        "gen_f0.png",
        "gen_mobile.png",
    ):
        if (original / f).is_file():
            shutil.copyfile(original / f, parent_dir / f)


def run_workers(scheduled, workers, work, cleanup):
    """Let free browser threads take the next job, independent of model latency."""
    queue = SimpleQueue()
    for pair in scheduled:
        queue.put(pair)

    def consume():
        try:
            while True:
                try:
                    pair = queue.get_nowait()
                except Empty:
                    return
                work(pair)
        finally:
            cleanup()

    with ThreadPoolExecutor(workers) as pool:
        results = [pool.submit(consume) for _ in range(min(workers, len(scheduled)))]
        for future in results:
            future.result()


def main(opt):
    rows = json.loads((RUN / "inventory.json").read_text())["rows"]
    all_cases = {c["key"]: c for c in cases()}
    selected = []
    for i, row in enumerate(rows):
        if row["kind"] not in WEB:
            continue
        if opt.keys and row["key"] not in opt.keys:
            continue
        if not opt.keys and (row["baseline"] or not row["selected"]["issues"]):
            continue
        c = all_cases[row["key"]]
        s = row["selected"]
        if s.get("status") != "completed" or not all(
            c[k] == s[k] for k in ("prompt", "scene", "key", "kind")
        ):
            raise ValueError(f"{row['key']} 原稿不一致")
        selected.append((i, row))
    selected.sort(key=lambda pair: (-len(pair[1]["selected"]["issues"]), pair[1]["selected"]["score"]))
    print(f"{len(selected)} 个候选，{opt.workers} 个工作线程", flush=True)
    if not opt.submit:
        return

    os.environ["CLONER_STUDIO_AUDIT"] = "1"
    import app, config
    from core import llm_usage
    from core.uir import llm
    from core.scheduler import Scheduler
    from core.studio4 import catalog
    from models import Database

    if app.scheduler._threads or config.DATA_DIR != ROOT:
        raise RuntimeError("隔离进程检查失败")
    port = 8949
    directory = RUN / f"run-{port}"
    directory.mkdir(exist_ok=True)
    db = Database(directory / "cloner.db")
    config.DATA_DIR = directory
    config.WORKSPACE_ROOT = directory / "workspaces"
    config.EXPORTS_DIR = directory / "exports"
    for folder in (config.WORKSPACE_ROOT, config.EXPORTS_DIR):
        folder.mkdir(exist_ok=True)
    llm_usage.SINK = db.add_llm_call
    llm_usage.load_saved(app.db.get_setting("llm_pricing", ""))
    sched = Scheduler(db, app.bus, app.pool)
    scheduled = []
    for i, row in selected:
        c = all_cases[row["key"]]
        manifest = RUN / f"{c['key']}-{opt.attempt}.json"
        if manifest.exists():
            existing = json.loads(manifest.read_text())
            if existing.get("port") != port or existing.get("prompt") != c["prompt"]:
                raise ValueError("本轮编号已被其他运行库使用")
            if db.get_task(existing["id"])["status"] == "pending":
                scheduled.append((c["key"], existing["id"]))
            continue
        plan = catalog.plan(
            dict(types=[c["kind"]], scenes={c["kind"]: c["scene"]}, description=c["prompt"]),
            app.db,
            workspace_id=1,
        )
        job = plan["jobs"][0]
        if job["missing"]:
            raise RuntimeError(job["missing"])
        # Preserve the exact source even after the active inventory changes.
        parent = 1000000 + opt.attempt * 1000 + i
        prepare(row, config.WORKSPACE_ROOT / str(parent))
        job["revision_of"] = parent
        items, cfg = catalog.batch_spec(plan, app.db)
        for spec in cfg["studio_specs"].values():
            spec["max_rounds"] = opt.rounds
        bid = db.create_batch("单项精修复验", items, cfg, workspace_id=1)
        task = db.list_tasks(batch_id=bid, workspace_id=1)[0]
        record = dict(
            **c,
            id=task["id"],
            parent_sha256=row["selected"]["sha256"],
            port=port,
            attempt=opt.attempt,
            renderer="local",
        )
        atomic(manifest, record)
        scheduled.append((c["key"], task["id"]))

    def work(pair):
        key, tid = pair
        if llm.studio_cooling_down():
            print(key, "余额保护，未执行", flush=True)
            return
        sched._run_task(0, db.get_task(tid))
        task = db.get_task(tid)
        print(
            key,
            tid,
            task["status"],
            task["similarity_score"],
            str(task.get("error_msg") or "")[:65],
            flush=True,
        )

    try:
        run_workers(scheduled, opt.workers, work, app.pool.close_current_thread)
    finally:
        db.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--submit", action="store_true")
    cli.add_argument("--attempt", type=int, required=True)
    cli.add_argument("--workers", type=int, default=3, choices=range(1, 7))
    cli.add_argument("--rounds", type=int, default=1, choices=range(1, 4))
    cli.add_argument("keys", nargs="*")
    main(cli.parse_args())
