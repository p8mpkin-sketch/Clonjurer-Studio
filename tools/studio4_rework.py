"""Run a bounded, separately metered Studio revision on actual prior generations in New."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import shutil

from tools.studio4_campaign import RUN, ROOT, atomic, cases, WEB


def main(number, from_attempt, workers, keys):
    import os

    os.environ["CLONER_STUDIO_AUDIT"] = "1"
    import app, config

    assert not app.scheduler._threads
    from models import Database
    from core import llm_usage
    from core.scheduler import Scheduler
    from core.studio4 import catalog

    assert config.DATA_DIR == ROOT
    run = RUN / "run-8939"
    run.mkdir(exist_ok=True)
    db = Database(run / "cloner.db")
    llm_usage.SINK = db.add_llm_call
    config.DATA_DIR = run
    config.WORKSPACE_ROOT = run / "workspaces"
    config.EXPORTS_DIR = run / "exports"
    for d in (config.WORKSPACE_ROOT, config.EXPORTS_DIR):
        d.mkdir(exist_ok=True)
    scheduled = []
    for c in cases():
        if keys:
            if c["key"] not in keys and not (c["kind"] in keys and c["baseline"]):
                continue
        elif not (c["kind"] in WEB and c["baseline"]):
            continue
        src = json.loads((RUN / f"{c['key']}-{from_attempt}.json").read_text())
        assert src.get("port", 8899) == 8899 and src["prompt"] == c["prompt"]
        dest = RUN / f"{c['key']}-{number}.json"
        if dest.exists():
            continue
        data = dict(
            types=[c["kind"]],
            scenes={c["kind"]: c["scene"]},
            description=c["prompt"],
            revision_of=src["id"],
            web_quality="refine",
        )
        if c["kind"] not in WEB:
            data.pop("revision_of")
            data.pop("web_quality")
        plan = catalog.plan(data, app.db, workspace_id=1)
        if plan["jobs"][0]["missing"]:
            raise RuntimeError(plan["jobs"][0]["missing"])
        if c["kind"] in WEB:
            parent = str(src["id"])
            new = config.WORKSPACE_ROOT / parent
            new.mkdir(exist_ok=True)
            for f in (
                "index.html",
                "similarity_detail.json",
                "gen_probe.json",
                "gen_f0.png",
                "gen_mobile.png",
            ):
                shutil.copyfile(ROOT / "workspaces" / parent / f, new / f)
        items, cfg = catalog.batch_spec(plan, app.db)
        bid = db.create_batch("独立精修验证", items, cfg, workspace_id=1)
        task = db.list_tasks(batch_id=bid, workspace_id=1)[0]
        assert task["id"] < 100
        atomic(dest, dict(**c, id=task["id"], parent=src["id"], port=8939, attempt=number, renderer="local"))
        scheduled.append(task["id"])
    sched = Scheduler(db, app.bus, app.pool)

    def work(tid):
        try:
            sched._run_task(0, db.get_task(tid))
            task = db.get_task(tid)
            print(
                tid, task["status"], task["similarity_score"], str(task["error_msg"] or "")[:100], flush=True
            )
        finally:
            app.pool._teardown_thread_browser()

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(work, scheduled))
    db.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--attempt", type=int, required=True)
    cli.add_argument("--source", type=int, default=4)
    cli.add_argument("--workers", type=int, default=3)
    cli.add_argument("kinds", nargs="*")
    opt = cli.parse_args()
    main(opt.attempt, opt.source, opt.workers, opt.kinds)
