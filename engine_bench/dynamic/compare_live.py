"""Read-only verification of the fixed corpus. No browser profiles or AI providers."""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from interaction import SITES, run, save
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@contextmanager
def serve(job):
    if (job / "site.zip").exists():
        from werkzeug.serving import WSGIRequestHandler, make_server

        from core.prototype import app_for

        class Silent(WSGIRequestHandler):
            def log_request(self, *a, **kw):
                pass

        server = make_server(
            "127.0.0.1",
            0,
            app_for(job / "site.zip"),
            threaded=True,
            request_handler=Silent,
        )
    else:
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(Quiet, directory=str(job / "site"))
        )
    with server:
        t = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        t.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            t.join()


def warc_responses(job):
    """Replay captured HTTP responses only. No browser profile, cookies or online fallback."""
    from warcio.archiveiterator import ArchiveIterator

    allowed = {
        "content-type",
        "location",
        "access-control-allow-origin",
        "cross-origin-resource-policy",
        "content-language",
    }
    responses = {}
    total = 0
    for path in sorted((job / "data/collections/sample/archive").glob("*.warc.gz")):
        with path.open("rb") as stream:
            for record in ArchiveIterator(stream):
                if record.rec_type != "response" or not record.http_headers:
                    continue
                key = record.rec_headers.get_header("WARC-Target-URI")
                status = int(record.http_headers.get_statuscode())
                if not 200 <= status <= 599 or status == 304:
                    continue
                headers = {
                    k.lower(): v
                    for k, v in record.http_headers.headers
                    if k.lower() in allowed
                }
                body = record.content_stream().read(32 * 1024**2 + 1)
                if len(body) > 32 * 1024**2:
                    continue
                total += len(body)
                if total > 256 * 1024**2:
                    raise ValueError("WARC memory budget exceeded")
                responses.setdefault(
                    key, {"status": status, "headers": headers, "body": body}
                )
    return responses


def observe(browser, job, n, url, live, records=None, *, inspect_page=None):
    with browser.new_context(
        viewport={"width": 1440, "height": 900},
        locale="en-US",
        accept_downloads=False,
        service_workers="block",
    ) as ctx:

        def guard(route):
            req = route.request
            if req.method not in ("GET", "HEAD", "OPTIONS"):
                return route.abort()
            if live and urlsplit(req.url).hostname == "tile.openstreetmap.org":
                from core.clone.xyz import LocalTiles

                return LocalTiles().route(route)
            if records is not None:
                hit = records.get(req.url.split("#", 1)[0])
                return route.fulfill(**hit) if hit else route.abort()
            if not live and not req.url.startswith(url):
                return route.abort()
            if (
                live
                and req.is_navigation_request()
                and req.frame == page.main_frame
                and urlsplit(req.url).netloc != urlsplit(url).netloc
            ):
                return route.abort()
            return route.continue_()

        page = ctx.new_page()
        ctx.route("**/*", guard)
        ctx.route_web_socket("**/*", lambda ws: ws.close())

        def ready(p):
            p.screenshot(path=job / "fold.png", animations="disabled", timeout=16000)

        target = url
        if not live:
            frag = urlsplit(SITES[n]["url"]).fragment
            if frag:
                target += "#" + frag
        if inspect_page:
            return inspect_page(page, target, n)
        return run(page, target, n, ready)


def check(args, n):
    job = args.out / args.mode / str(n)
    job.mkdir(parents=True, exist_ok=True)
    live = args.mode == "source"
    if (job / "checks.json").exists() and not args.recheck:
        return
    archive = args.mode == "browsertrix"
    if (
        not live
        and (job / "result.json").exists()
        and json.loads((job / "result.json").read_text())["status"] != "ok"
    ):
        return
    if (
        not live
        and not archive
        and not (job / "site.zip").exists()
        and not (job / "site/index.html").exists()
    ):
        return
    try:
        with sync_playwright() as pw, pw.chromium.launch() as b:
            if archive:
                origin = job / "fixture-url.txt"
                r = observe(
                    b,
                    job,
                    n,
                    origin.read_text().strip()
                    if origin.is_file()
                    else SITES[n]["url"].split("#", 1)[0],
                    False,
                    warc_responses(job),
                )
            elif args.archive_player and args.mode == "new":
                from core.clone.demo import isolated

                with isolated(b, job / "site.zip", {"width": 1440, "height": 900}) as (
                    ctx,
                    url,
                ):
                    r = run(
                        ctx.new_page(),
                        url,
                        n,
                        lambda p: p.screenshot(
                            path=job / "fold.png", animations="disabled", timeout=16000
                        ),
                    )
            elif live:
                r = observe(b, job, n, SITES[n]["url"], True)
            else:
                with serve(job) as url:
                    r = observe(b, job, n, url, False)
    except Exception as ex:  # noqa: BLE001 - preserve one failed replay in the matrix
        r = {"status": type(ex).__name__, "steps": []}
    save(job / "checks.json", r)
    print(
        args.mode,
        n,
        r["status"],
        [i.get("reason", "pass") for i in r["steps"]],
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument(
        "mode",
        choices=[
            "before",
            "new",
            "source",
            "monolith",
            "singlefile",
            "scraper",
            "puppeteer",
            "maxweb",
            "embedding",
            "httrack",
            "browsertrix",
            "archivebox",
        ],
    )
    p.add_argument(
        "--ids", nargs="+", type=int, choices=list(SITES), default=list(SITES)
    )
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--archive-player", action="store_true")
    p.add_argument("--recheck", action="store_true")
    p.add_argument("--root", type=Path, default=ROOT)
    args = p.parse_args()
    args.out = args.out.resolve()
    sys.path.insert(0, str(args.root.resolve()))
    os.environ["CLONER_DATA_DIR"] = str(args.out / "verify-state")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(partial(check, args), args.ids))
