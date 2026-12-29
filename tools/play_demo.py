"""播放已授权的本地离线演示。用法  python tools/play_demo.py 任务.zip"""

import argparse
import sys
from contextlib import nullcontext
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.clone.demo import replay
from core.clone.demo_http import local_browser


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
        pw.chromium.launch(headless=False) as browser,
        browser.new_context(
            viewport={"width": 1440, "height": 900},
            service_workers="block",
            accept_downloads=False,
        ) as ctx,
        (
            local_browser(ctx, args.zip)
            if args.loopback
            else nullcontext(replay(ctx, args.zip))
        ) as url,
    ):
        page = ctx.new_page()
        page.on("popup", lambda p: p.close())
        page.goto(url, wait_until="domcontentloaded")
        if not page.is_closed():
            page.wait_for_event("close", timeout=0)


if __name__ == "__main__":
    main()
