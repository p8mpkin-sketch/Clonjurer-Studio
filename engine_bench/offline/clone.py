"""One fresh Clonjurer job. No existing DB, AI service or browser pool."""

import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config
from core.browser_pool import SyncBrowserPool
from core.cloner_engine import ClonerEngine
from core.logger import LogBus
from models import Database


def main(url, output, mode):
    if urlsplit(url).hostname != "127.0.0.1" or "CLONER_DATA_DIR" not in os.environ:
        raise ValueError("Run via capture.py on isolated loopback fixtures")
    config.AI_API_KEY = ""
    config.INTERACTION_CHECK = False
    config.ensure_dirs()
    cfg = {
        "mode": "single",
        "viewport": "laptop",
        "similarity": mode == "verified",
        "ai_vision_repair": False,
        "mock_api": True,
        "proxy_fallback": False,
        "mobile_edition": False,
        "offline_demo": False,
    }
    db = Database(config.DB_PATH)
    pool = SyncBrowserPool.instance(1)
    try:
        db.create_batch("offline", [(url, urlsplit(url).netloc)], cfg, workspace_id=1)
        tid = db.claim_next_task()["id"]
        ClonerEngine(tid, db, LogBus(), pool).run()
        task = db.get_task(tid)
        if task["status"] != "completed":
            raise RuntimeError(task.get("error_message") or task["stage"])
        shutil.move(task["zip_path"], output)
    finally:
        pool.shutdown_all()
        db.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
