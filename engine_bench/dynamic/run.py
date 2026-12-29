"""Paired JS-on benchmark. Only public pages in sites.json; no user profiles, publishing or app DB."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
SITES = {s["id"]: s for s in json.loads((HERE / "sites.json").read_text())}


def save(path, data):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def one(args, n, variant):
    case = SITES[n]
    work = args.out / variant / str(n)
    result = work / "result.json"
    work.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(getattr(args, variant).resolve()))
    import config

    config.WORKSPACE_ROOT = work / "ws"
    config.DB_PATH = work / "tasks.db"
    config.CACHE_ROOT = work / "cas"
    config.EXPORTS_DIR = work / "zip"
    config.INTERACTION_CHECK = (
        False  # identical, targeted actions on actual delivery are run separately
    )
    config.AI_REPAIR_TRIGGER_SCORE = 98.0
    config.AI_REPAIR_TARGET_SCORE = 98.0
    config.AI_REPAIR_MAX_ROUNDS = 1
    config.AI_PATCH_MAX_TOKENS = 4096
    config.DOWNLOAD_WORKERS = 6
    config.ensure_dirs()
    from core import llm_usage
    from core.uir.llm import resolve_ai_cfg
    from core.browser_pool import SyncBrowserPool
    from core.cloner_engine import ClonerEngine
    from models import Database

    provider = resolve_ai_cfg({})
    if (
        not provider
        or provider["model"] != "deepseek-flash"
        or urlsplit(provider["base_url"]).hostname != "api.deepseek.com"
    ):
        raise RuntimeError("Expected project DeepSeek Flash provider unavailable")
    cfg = dict(
        mode="single",
        viewport="laptop",
        similarity=True,
        ai_vision_repair=True,
        mock_api=True,
        proxy_fallback=False,
        mobile_edition=False,
        offline_demo=args.offline_demo,
    )
    state = {
        **case,
        "variant": variant,
        "model": provider["model"],
        "config": cfg,
        "started": datetime.now(timezone.utc).isoformat(),
        "status": "starting",
        "usage": [],
    }
    save(result, state)
    paid = llm_usage.record

    def meter(ai_cfg, usage, *a, **kw):
        fields = (
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "prompt_cache_hit_tokens",
            "prompt_cache_miss_tokens",
            "cost",
        )
        state["usage"].append(
            {
                k: v
                for k, v in (usage or {}).items()
                if k in fields and isinstance(v, (int, float))
            }
        )
        save(result, state)
        return paid(ai_cfg, usage, *a, **kw)

    llm_usage.record = meter

    class Bus:
        def publish(self, tid, stage, msg, *a, **kw):
            if stage == "AI-VISION":
                if "门限" in msg:
                    state["ai"] = "threshold"
                if "豁免" in msg:
                    state["ai"] = "strategy"
                if "大模型调用失败" in msg or "闭环异常" in msg:
                    state["ai"] = "error"
                if "纯文字" in msg:
                    state["text_only"] = True
                if "提交原站" in msg:
                    state["ai"] = "requested"
            if (
                stage in ("RENDER", "AI-VISION", "BUILD", "SCORE", "CAS")
                and state.get("stage") != stage
            ):
                state["stage"] = stage
                save(result, state)

    class Trial(ClonerEngine):
        def _ai_config(self):
            # Use the project's provider in memory, only for vision repair.
            return llm_usage.tag(dict(provider))

    # Prevent unrelated AI form mock embellishment while retaining local mock recording.
    from core import ai_mock_generator

    original = ai_mock_generator.generate_smart_mocks
    ai_mock_generator.generate_smart_mocks = lambda sources, entries, ai, log: original(
        sources, entries, None, log
    )
    db = Database(config.DB_PATH)
    pool = SyncBrowserPool.instance(1)
    db.create_batch(
        "JS " + str(n),
        [(case["url"], urlsplit(case["url"]).netloc)],
        cfg,
        workspace_id=1,
    )
    tid = db.claim_next_task()["id"]
    engine = Trial(tid, db, Bus(), pool)
    state.update(status="running", task=tid)
    start = time.monotonic()
    try:
        with llm_usage.scope(task_id=tid, kind="clone"):
            engine.run()
        state["seconds"] = round(time.monotonic() - start, 3)
        t = db.get_task(tid)
        stats = json.loads(t.get("stats_json") or "{}")
        state.update(
            status=t["status"],
            score=t.get("similarity_score"),
            pattern=engine._pattern_info.get("pattern"),
            entry=engine._main_page_file().relative_to(engine.ws).as_posix(),
            zip_ok=False,
            blocked=bool(stats.get("baseline_blocked")),
            visible_score=stats.get("static_score", stats.get("interactive_score")),
        )
        for key in (
            "interactive_score",
            "fidelity_score",
            "static_score",
            "dominant_track",
            "assets_total",
            "total_bytes",
            "stage_times",
            "phase_times",
            "static_ready",
            "runtime_trial",
        ):
            if key in stats:
                state[key] = stats[key]
        if t.get("zip_path"):
            with zipfile.ZipFile(t["zip_path"]) as z:
                state["zip_ok"] = z.testzip() is None and any(
                    Path(f).name == "index.html" for f in z.namelist()
                )
        report = engine.ws / "ai_repair_report.json"
        if report.exists():
            ai = json.loads(report.read_text())
            state["repair"] = {
                k: ai[k]
                for k in ("baseline_measured", "final_score", "improved", "text_only")
                if k in ai
            }
            if ai.get("error") or any(r.get("error") for r in ai.get("rounds", [])):
                state["ai"] = "error"
            elif state["usage"]:
                state["ai"] = "retained" if ai.get("improved") else "no_gain"
        save(result, state)
    except Exception as exc:
        state.update(
            status="error",
            error=type(exc).__name__,
            seconds=round(time.monotonic() - start, 3),
        )
        save(result, state)
        raise
    finally:
        pool.shutdown_all()
        db.close()


def run_child(args, n, variant):
    wd = args.out / variant / str(n)
    wd.mkdir(parents=True, exist_ok=True)
    result = wd / "result.json"
    if result.exists():
        return
    start = time.monotonic()
    print("start", n, variant, flush=True)
    with (wd / "run.log").open("w") as log:
        try:
            p = subprocess.run(
                [sys.executable, __file__, *sys.argv[1:], "--child", str(n), variant],
                stdout=log,
                stderr=log,
                timeout=360,
            )
            status = "error" if p.returncode else None
        except subprocess.TimeoutExpired:
            status = "timeout"
    d = (
        json.loads(result.read_text())
        if result.exists()
        else dict(SITES[n], variant=variant)
    )
    if status and d.get("status") != "completed":
        d.update(status=status, seconds=round(time.monotonic() - start, 2))
        save(result, d)
    print(
        "done",
        n,
        variant,
        d.get("status"),
        d.get("seconds"),
        d.get("score"),
        d.get("visible_score"),
        d.get("ai"),
        sum(x.get("total_tokens", 0) for x in d.get("usage", [])),
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    for label in ("base", "v2", "tuned"):
        p.add_argument("--" + label, type=Path, default=HERE.parents[1])
    p.add_argument(
        "--ids", type=int, nargs="+", default=list(SITES), choices=list(SITES)
    )
    p.add_argument(
        "--versions", choices=["base", "v2", "tuned"], nargs="+", default=["base", "v2"]
    )
    p.add_argument("--jobs", type=int, default=2, choices=[1, 2, 3])
    p.add_argument("--child", nargs=2, help=argparse.SUPPRESS)
    p.add_argument("--use-project-ai", action="store_true", required=True)
    p.add_argument("--offline-demo", action="store_true")
    args = p.parse_args()
    args.out = args.out.resolve()
    if args.child:
        one(args, int(args.child[0]), args.child[1])
    else:
        if (
            "base" in args.versions
            and "v2" in args.versions
            and args.base.resolve() == args.v2.resolve()
        ):
            p.error("Need two different checkouts")

        def pair(item):
            index, n = item
            for v in args.versions if index % 2 == 0 else reversed(args.versions):
                run_child(args, n, v)

        with ThreadPoolExecutor(args.jobs) as ex:
            list(ex.map(pair, enumerate(args.ids)))
