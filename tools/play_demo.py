"""播放已授权的本地离线演示。用法  python tools/play_demo.py 任务.zip"""

import argparse
import sys
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.clone.demo import isolated
from core.clone.demo_http import local_browser


@contextmanager
def player(browser, path, loopback):
    size = {"width": 1440, "height": 900}
    if loopback:
        with (
            browser.new_context(
                viewport=size, service_workers="block", accept_downloads=False
            ) as ctx,
            local_browser(ctx, path) as url,
        ):
            yield ctx, url
    else:
        with isolated(browser, path) as session:
            yield session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument(
        "--loopback",
        action="store_true",
        help="通过只读 ZIP 服务在独立的本机端口播放，浏览器仅允许访问该端口",
    )
    args = parser.parse_args()
    with (
        sync_playwright() as pw,
        pw.chromium.launch(
            headless=False,
            args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
        ) as browser,
        player(browser, args.zip, args.loopback) as (ctx, url),
    ):
        print("离线演示 · 地址来自归档，所有请求均限制在本地")
        page = ctx.new_page()
        page.on("popup", lambda p: p.close())
        page.goto(url, wait_until="domcontentloaded")
        if not page.is_closed():
            page.wait_for_event("close", timeout=0)


if __name__ == "__main__":
    main()
