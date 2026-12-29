"""Replay the unchanged action plan on exported ZIPs, never on a working directory."""

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from interaction import ACTIONS, SITES, run, save
from playwright.sync_api import sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.clone.demo import FILE, replay
from core.prototype import app_for


class Quiet(WSGIRequestHandler):
    def log_request(self, *args, **kwargs):
        pass


@contextmanager
def serve(ctx, path, mode, entry):
    if mode == "local":
        from core.clone.demo_http import local_browser

        with local_browser(ctx, path) as url:
            yield url
        return
    if mode == "demo":
        yield replay(ctx, path)
        return
    with make_server(
        "127.0.0.1", 0, app_for(path), threaded=True, request_handler=Quiet
    ) as http:
        origin = "http://127.0.0.1:" + str(http.server_port)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            ctx.route_web_socket("**/*", lambda ws: ws.close())
            ctx.route(
                "**/*",
                lambda r: (
                    r.continue_()
                    if r.request.url.startswith(origin + "/")
                    and r.request.method in ("GET", "HEAD")
                    else r.abort()
                ),
            )
            yield origin + "/" + entry.removesuffix("index.html")
        finally:
            http.shutdown()
            thread.join()


def test(args, n):
    job = args.out / "tuned" / str(n)
    detail = json.loads((job / "result.json").read_text())
    assert detail.get("zip_ok")
    path = job / "zip" / (str(detail["task"]) + ".zip")
    with ZipFile(path) as z:
        assert z.testzip() is None
        attached = FILE in z.namelist()
    with sync_playwright() as pw, pw.chromium.launch() as b:
        for mode in args.modes:
            goal = job / (mode + "-actions.json")
            if mode in ("demo", "local") and not attached:
                save(goal, {"id": n, "status": "not_in_archive", "steps": []})
                print(n, mode, "not_in_archive", flush=True)
                continue
            with (
                b.new_context(
                    viewport={"width": 1440, "height": 900},
                    locale="en-US",
                    accept_downloads=False,
                    service_workers="block",
                ) as ctx,
                serve(ctx, path, mode, detail["entry"]) as url,
            ):
                page = ctx.new_page()
                errors = []
                failed = set()
                page.on(
                    "pageerror",
                    lambda e, errors=errors: errors.append(
                        (str(e).splitlines() or [type(e).__name__])[0][:100]
                    ),
                )

                def missing(req, failed=failed):
                    if req.resource_type in ("script", "stylesheet"):
                        failed.add(urlsplit(req.url).path[-66:])

                page.on("requestfailed", missing)
                start = time.monotonic()
                fragment = urlsplit(SITES[n]["url"]).fragment
                data = run(page, url + ("#" + fragment if fragment else ""), n)
                data.update(
                    id=n,
                    mode=mode,
                    seconds=round(time.monotonic() - start, 2),
                    errors=errors[:4],
                    missing=sorted(failed)[:10],
                )
                if n in (16, 17) and data["steps"] and data["steps"][-1]["ok"]:
                    dialog = page.get_by_role("dialog")
                    search = dialog.locator("input[type=search]")
                    if search.count() == 1:
                        needle = "react" if n == 16 else "vite"
                        search.fill(needle)
                        matches = (
                            dialog.get_by_role("button").filter(has_text=needle).count()
                        )
                        search.fill("unfindable-combination-12345")
                        empty = dialog.get_by_role("button").count() == 1
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(150)
                        data["search_verified"] = (
                            matches > 0 and empty and dialog.count() == 0
                        )
                save(goal, data)
                print(
                    n,
                    mode,
                    data["status"],
                    [x.get("reason", "ok") for x in data["steps"]],
                    len(errors),
                    len(failed),
                    data.get("search_verified", ""),
                    flush=True,
                )
                page.screenshot(path=job / (mode + "-after.png"), timeout=6000)


def evaluate(out, ids, modes):
    failures = []
    for mode in modes:
        count = 0
        for n in ids:
            file = out / "tuned" / str(n) / (mode + "-actions.json")
            evidence = json.loads(file.read_text())
            steps = evidence.get("steps", [])
            if evidence.get("status") != "ok" or [s.get("name") for s in steps] != [
                a[0] for a in ACTIONS[n]
            ]:
                failures.append([mode, n, "incomplete"])
                continue
            for item in steps:
                if item["ok"]:
                    count += 1
                else:
                    failures.append([mode, n, item["name"]])
            if n in (16, 17) and evidence.get("search_verified") is not True:
                failures.append([mode, n, "search"])
            if evidence.get("errors"):
                failures.append([mode, n, "pageerror"])
        print(mode, count, "/", sum(len(ACTIONS[n]) for n in ids))
    return failures


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--ids", nargs="+", type=int, choices=list(SITES), default=list(SITES)
    )
    p.add_argument(
        "--modes",
        nargs="+",
        choices=["zip", "demo", "local"],
        default=["zip", "demo", "local"],
    )
    p.add_argument(
        "--report-only",
        action="store_true",
        help="Check previously saved traces without launching browsers",
    )
    args = p.parse_args()
    if not args.report_only:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda n: test(args, n), args.ids))
    issues = evaluate(args.out, args.ids, args.modes)
    save(
        args.out / "zip-gate.json",
        {
            "ids": args.ids,
            "modes": args.modes,
            "failures": issues,
            "passed": not issues,
        },
    )
    if issues:
        raise SystemExit(
            f"ZIP release gate failed ({len(issues)} checks). See zip-gate.json"
        )
