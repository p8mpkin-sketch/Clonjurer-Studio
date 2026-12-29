"""Explicitly paid, loopback-only V4 acceptance runs. No implicit resubmission."""
import argparse
import json
import time
from pathlib import Path

import requests


def run(keys, port, submit):
    cases = json.loads((Path(__file__).resolve().parents[1] / "static/studio4/examples.json").read_text())
    base = f"http://127.0.0.1:{port}/api/"
    for kind in keys:
        scene, text = cases[kind]
        data = dict(types=[kind], scenes={kind: scene}, description=text)
        res = requests.post(base + "v4/studio/plan", json=data, timeout=15, allow_redirects=False)
        res.raise_for_status()
        plan = res.json()
        job = plan["jobs"][0]
        print(kind, job["format"], job["missing"], flush=True)
        if job["missing"] or not submit:
            continue
        res = requests.post(base + "v4/studio/create", json=dict(data, fingerprint=plan["fingerprint"], submission_id=plan["submission_id"]),
                            timeout=20, allow_redirects=False)
        res.raise_for_status()
        tid = res.json()["tasks"][0]["id"]
        last = ""
        for _ in range(260):
            task = requests.get(f"{base}tasks/{tid}?summary=1", timeout=15).json()["task"]
            stage = task["stage"], task["status"]
            if last != stage:
                print(kind, tid, *stage, task["usage"]["total"], flush=True)
                last = stage
            if stage[1] not in ("running", "pending"):
                break
            time.sleep(2)
        else:
            raise TimeoutError(tid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kinds", nargs="+")
    parser.add_argument("--submit", action="store_true", help="提交真实生成，可能产生模型费用")
    parser.add_argument("--port", type=int, default=8899)
    args = parser.parse_args()
    run(args.kinds, args.port, args.submit)
