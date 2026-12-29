"""Run the same frozen corpus through one checkout, with isolated state and no LLM."""

import argparse
import hashlib
import json
import sys
import tempfile
import threading
import time
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageChops, ImageStat


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Bus:
    def publish(self, *args, **kwargs):
        pass


def pixel_match(ws):
    # Whole RGB image at original resolution. Penalize pixels missing on either side.
    with (
        Image.open(ws / "original_preview.png") as a,
        Image.open(ws / "cloned_preview.png") as b,
    ):
        w, h = min(a.width, b.width), min(a.height, b.height)
        n = max(a.width, b.width) * max(a.height, b.height)
        value = 0
        for y in range(0, h, 256):
            box = (0, y, w, min(y + 256, h))
            diff = ImageChops.difference(
                a.crop(box).convert("RGB"), b.crop(box).convert("RGB")
            )
            value += sum(ImageStat.Stat(diff).sum)
        return round(100 * (w * h - value / 765) / n, 4)


def run(root, server, manifest, output):
    import config

    config.DB_PATH = root / "run.db"
    config.WORKSPACE_ROOT = root / "ws"
    config.EXPORTS_DIR = root / "exports"
    config.CACHE_ROOT = root / "cache"
    config.AI_API_KEY = ""
    config.INTERACTION_CHECK = False
    config.ensure_dirs()
    from core import llm_usage
    from core.browser_pool import SyncBrowserPool
    from core.cloner_engine import ClonerEngine
    from models import Database

    usage = []
    llm_usage.SINK = usage.append
    db = Database(config.DB_PATH)
    pool = SyncBrowserPool.instance(1)
    cfg = dict(
        mode="single",
        viewport="laptop",
        similarity=True,
        ai_vision_repair=False,
        mock_api=False,
        proxy_fallback=False,
        mobile_edition=False,
    )
    result = {"config": cfg, "interaction_check": False, "runs": []}
    try:
        for item in manifest:
            url = (
                f"http://127.0.0.1:{server.server_port}/{item['directory']}/index.html"
            )
            bid = db.create_batch(
                item["directory"], [(url, "127.0.0.1")], cfg, workspace_id=1
            )
            tid = db.list_tasks(batch_id=bid, workspace_id=1)[0]["id"]
            engine = ClonerEngine(tid, db, Bus(), pool)
            usage.clear()
            start = time.perf_counter()
            with llm_usage.scope(task_id=tid, kind="clone"):
                engine.run()
            elapsed = time.perf_counter() - start
            task = db.get_task(tid)
            stats = json.loads(task.get("stats_json") or "{}")
            ok = False
            if task.get("zip_path"):
                with zipfile.ZipFile(task["zip_path"]) as archive:
                    ok = archive.testzip() is None and any(
                        Path(n).name == "index.html" for n in archive.namelist()
                    )
            row = {
                **item,
                "seconds": round(elapsed, 3),
                "status": task["status"],
                "zip_ok": ok,
                "score": task["similarity_score"],
                "blocked": bool(stats.get("baseline_blocked")),
                "assets": stats.get("assets_total"),
                "times": stats.get("stage_times"),
                "phases": stats.get("phase_times"),
                "pixel_match": pixel_match(engine.ws) if ok else None,
                "calls": len(usage),
                "tokens": sum(
                    (u.get("tokens_in") or 0) + (u.get("tokens_out") or 0)
                    for u in usage
                ),
            }
            if stats.get("static_ready"):
                row["static_ready"] = stats["static_ready"]
            result["runs"].append(row)
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2))
            print(
                tid,
                item["directory"],
                row["seconds"],
                row["score"],
                row["pixel_match"],
                ok,
                (task.get("error_msg") or "")[:120],
                flush=True,
            )
    finally:
        pool.shutdown_all()
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--checkout", type=Path, default=Path(__file__).resolve().parents[2]
    )
    args = parser.parse_args()
    sys.path.insert(0, str(args.checkout.resolve()))
    manifest = json.loads((args.folder / "manifest.json").read_text())
    for entry in manifest:
        src = args.folder / entry["directory"]
        actual = hashlib.sha256(
            b"".join(p.read_bytes() for p in sorted(src.iterdir()) if p.is_file())
        ).hexdigest()
        if actual != entry["sha256"]:
            raise ValueError(entry["directory"])
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(Handler, directory=args.folder)
        ) as server,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(tmp), server, manifest, args.output)
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
