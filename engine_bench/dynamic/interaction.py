"""Targeted assertions against a live reference or the actual offline preview.
No logins or external writes. Reuse the exact same actions on both checkouts.
"""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
import sys
import time
import hashlib

from playwright.sync_api import sync_playwright
from run import HERE, SITES, save

# Each ordered step names a UI control and a specific observable postcondition.
# Compare against the state immediately before the action. Never count a click alone.
ACTIONS = {
    1: [
        ("矩形工具", 'button[aria-label="Rectangle"]', "attr"),
        (
            "素材库",
            'button[aria-label="Library"]',
            "count:.sidebar,.library-menu,[data-testid=library-menu]",
        ),
    ],
    2: [
        ("编译结果 JS", 'button:has-text("js")', "attr"),
        ("编译结果 CSS", 'button:has-text("css")', "attr"),
    ],
    3: [
        ("明暗主题", 'button[title*="theme"],button[aria-label*="theme"]', "theme"),
        ("全局选项", 'summary:text-is("Global")', "details"),
    ],
    4: [
        ("设置代码", 'button:has-text("setup")', "attr"),
        ("动作代码", 'button:has-text("actions")', "attr"),
    ],
    5: [
        ("关闭气泡", ".leaflet-popup-close-button", "count:.leaflet-popup"),
        ("地图放大", ".leaflet-control-zoom-in", "map"),
    ],
    7: [
        (
            "打开灯箱",
            "a[data-pswp-width],.pswp-gallery a,.demo-gallery a",
            "count:.pswp--open",
        ),
        ("下一张", ".pswp__button--arrow--next", "photo"),
    ],
    8: [
        (
            "展开第 2 项",
            'button:text-is("Accordion Item #2")',
            "count:#collapseTwo.show",
        ),
        (
            "展开第 3 项",
            'button:text-is("Accordion Item #3")',
            "count:#collapseThree.show",
        ),
    ],
    9: [
        ("切换第一个开关", 'input[aria-label="Switch demo"]', "checked"),
        ("切换第二个开关", 'input[aria-label="Switch demo"]', "checked", 1),
    ],
    10: [
        ("打开日期面板", 'input[placeholder="Select date"]', "count:.ant-picker-panel"),
        ("下个月", ".ant-picker-header-next-btn", "text:.ant-picker-header-view"),
    ],
    11: [
        ("案例筛选", 'input[placeholder*="site name"]', "list", 0, "react"),
        ("清除搜索", 'input[placeholder*="site name"]', "list", 0, ""),
    ],
    12: [
        ("图标筛选", 'input[placeholder^="Search"]', "icons", 0, "camera"),
        ("重置筛选", 'input[placeholder^="Search"]', "icons", 0, ""),
    ],
    14: [
        (
            "下周",
            'button[aria-label="Next Week"],button[title="Next Week"]',
            "calendar",
        ),
        (
            "月视图",
            'button[aria-label="Month view"],button[title="Month view"]',
            "calendar",
        ),
    ],
    16: [
        (
            "切换暗色",
            'button[aria-label*="Dark Mode"],button[title*="Dark Mode"]',
            "theme",
        ),
        (
            "搜索对话框",
            'button:has-text("Search")',
            "count:[role=dialog],.DocSearch-Modal",
        ),
    ],
    17: [
        ("资源菜单", 'button:has-text("Resources")', "attr"),
        (
            "搜索栏",
            "button.VPNavBarSearchButton",
            "count:.DocSearch-Modal,.VPLocalSearchBox,[role=dialog]",
        ),
    ],
    19: [
        ("配置面板", 'button[role=tab]:has-text("Config")', "editor"),
        ("代码面板", 'button[role=tab]:has-text("Code")', "editor"),
    ],
    20: [
        (
            "添加本地事项",
            "input.new-todo",
            "count:.todo-list li",
            0,
            "Review sample",
            "Enter",
        ),
        ("标记完成", ".todo-list .toggle", "count:.todo-list li.completed"),
    ],
    21: [
        ("显示第二个页签", 'button:text-is("Password")', "text:[role=tabpanel]"),
        ("返回首个页签", 'button:text-is("Account")', "text:[role=tabpanel]"),
    ],
    25: [
        ("筛选进行中", 'button:text-matches("^ACTIVE$", "i")', "table"),
        ("恢复全部", 'button:text-matches("^ALL$", "i")', "table"),
    ],
    29: [
        ("输入公式", "#MathInput", "formula", 0, "x^2 + y^2"),
        ("替换公式", "#MathInput", "formula", 0, "E=mc^2"),
    ],
    30: [
        ("下一页", "button.navigate-right", "slide"),
        ("上一页", "button.navigate-left", "slide"),
    ],
}

SIGNAL = r"""(e,k)=>{
 const all=s=>Array.from(document.querySelectorAll(s)).filter(x=>x.getClientRects().length&&getComputedStyle(x).visibility!=='hidden');
 const contents=s=>all(s).map(x=>x.innerText).join(' ').slice(0,3000);
 const attrs=n=>['aria-current','aria-selected','aria-pressed','aria-expanded','data-state','data-active'].map(a=>n.getAttribute(a)).join('|')+'|'+String(n.className).split(/\s+/).filter(v=>/active|selected|checked|pressed|current|is-open/i.test(v)).join(' ');
 if(k.startsWith('count:'))return all(k.slice(6)).length;
 if(k.startsWith('text:'))return contents(k.slice(5));
 switch(k) {
 case 'attr':return attrs(e)+'|'+attrs(e.parentElement);
 case 'checked':return e.checked;
 case 'details':return e.parentElement.open;
 case 'theme':return [document.documentElement,document.body].map(n=>[n.className,n.dataset.theme,n.getAttribute('data-color-mode'),getComputedStyle(n).backgroundColor]).flat().join('|');
 case 'map':return all('.leaflet-tile-pane img').map(n=>n.src.split('/').slice(-3,-2)[0]).join('|')+' '+all('.leaflet-zoom-animated').map(n=>n.style.transform).slice(0,2);
 case 'photo':return contents('.pswp__counter');
 case 'list':return contents('main li,article') || contents('main');
 case 'icons':return all('svg').length;
 case 'editor':return contents('[role=tabpanel],.view-lines,.cm-content') || document.body.innerText.length;
 case 'calendar':return all('[class*="fc-"]')[0]?.innerText.slice(0,850);
 case 'table':return contents('table,[role=table],[role=grid]')||contents('main');
 case 'formula':return contents('#MathOutput,#MathPreview,#MathBuffer')+all('mjx-container').map(x=>x.innerHTML).join('').slice(-2000);
 case 'slide':return all('.slides section.present').map(n=>n.innerText).join('|');
 default:throw Error(k)
 }
}"""


def run(page, url, n, on_ready=None):
    result = []
    page.set_default_timeout(3200)
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=26000)
        if resp is None or not resp.ok:
            raise ValueError("HTTP error")
        page.wait_for_timeout(2400)
        if on_ready is not None:
            on_ready(page)
    except Exception as ex:
        return dict(status=type(ex).__name__, steps=[])
    for name, target, key, *opts in ACTIONS[n]:
        rec = dict(name=name, ok=False)
        result.append(rec)
        el = page.locator(target).nth(opts[0] if opts else 0)
        try:
            if n == 19 and not result[:-1]:
                page.keyboard.press("Escape")
                page.wait_for_timeout(260)
            el.evaluate('e=>e.scrollIntoView({block:"center",behavior:"instant"})')
            page.wait_for_timeout(300)

            def signal():
                if key.startswith("count:") or key in (
                    "theme",
                    "photo",
                    "calendar",
                    "icons",
                    "slide",
                    "list",
                    "table",
                    "formula",
                ):
                    return page.locator("body").evaluate(SIGNAL, key)
                return el.evaluate(SIGNAL, key)

            before = signal()
            if len(opts) > 1:
                el.fill(opts[1])
                if len(opts) > 2:
                    el.press(opts[2])
            elif n == 17 and name == "资源菜单":
                el.hover()
            else:
                el.click(timeout=3600)
            page.wait_for_timeout(850)
            after = signal()
            if before == after:
                page.wait_for_timeout(700)
                after = signal()
            rec["ok"] = before != after
            if not rec["ok"]:
                rec["reason"] = "unchanged"
            if key.startswith("count:") or key in ("checked", "details"):
                rec["state"] = [before, after]
            else:
                rec["state"] = [
                    hashlib.sha256(str(x).encode()).hexdigest()[:10]
                    for x in (before, after)
                ]
        except Exception as ex:
            rec["reason"] = type(ex).__name__
            rec["action"] = str(ex).split(":")[0][:40]
    return dict(status="ok", steps=result)


def check(browser, args, n, version):
    server = None
    work = args.out / version / str(n)
    work.mkdir(parents=True, exist_ok=True)
    target = work / "actions.json"
    if args.missing_only and target.exists():
        return
    if version == "source":
        url = SITES[n]["url"]
    else:
        from core.clone.support import _LocalPreviewServer

        result_file = work / "result.json"
        until = time.monotonic() + args.wait
        while True:
            if result_file.exists():
                detail = json.loads(result_file.read_text())
                if detail.get("zip_ok"):
                    break
                if detail.get("status") in ("error", "timeout", "failed", "completed"):
                    raise RuntimeError(f"Failed clone at {work}")
            if time.monotonic() >= until:
                raise RuntimeError(f"Missing finished clone at {work}")
            time.sleep(1)
        server = _LocalPreviewServer(work / "ws" / str(detail["task"]))
        server.start()
        path = detail["entry"].removesuffix("index.html")
        fragment = urlsplit(SITES[n]["url"]).fragment
        url = (
            f"http://127.0.0.1:{server.port}/"
            + path
            + ("#" + fragment if fragment else "")
        )

    def guard(route):
        req = route.request
        parsed = urlsplit(req.url)
        if version == "source":
            if req.method not in ("GET", "HEAD", "OPTIONS"):
                return route.abort()
            if (
                req.is_navigation_request()
                and req.frame == page.main_frame
                and parsed.netloc != urlsplit(url).netloc
            ):
                return route.abort()
        elif (parsed.scheme, parsed.netloc) != ("http", f"127.0.0.1:{server.port}"):
            return route.abort()
        route.continue_()

    try:
        with browser.new_context(
            viewport=dict(width=1440, height=900),
            locale="en-US",
            accept_downloads=False,
            service_workers="block",
        ) as ctx:
            page = ctx.new_page()
            ctx.route("**/*", guard)
            ctx.route_web_socket("**/*", lambda ws: ws.close())
            start = time.monotonic()
            problems = []
            if version != "source":
                page.on(
                    "pageerror",
                    lambda exc: problems.append(str(exc).split("\n")[0][:90]),
                )
            result = run(page, url, n)
            if problems:
                result["errors"] = problems[:3]
            result.update(seconds=round(time.monotonic() - start, 2), id=n)
            save(target, result)
            print(
                version,
                n,
                result["status"],
                [(s["name"], s.get("reason", "pass")) for s in result["steps"]],
                flush=True,
            )
    finally:
        if server:
            server.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--wait",
        type=int,
        default=0,
        help="Seconds to wait for a concurrent clone per site",
    )
    parser.add_argument("--missing-only", action="store_true")
    parser.add_argument(
        "--ids", nargs="+", type=int, choices=list(SITES), default=list(SITES)
    )
    parser.add_argument(
        "--versions",
        nargs="+",
        choices=["source", "v2", "base", "tuned"],
        required=True,
    )
    args = parser.parse_args()
    sys.path.insert(0, str(HERE.parents[1]))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for n in args.ids:
            for version in args.versions:
                check(browser, args, n, version)
        browser.close()
