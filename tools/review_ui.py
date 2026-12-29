"""对隔离工作台执行 126 个布局检查、63 次 axe 扫描与交互验收。"""

import argparse
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.check_studio import QuietHandler, config

pages = "home library versions dashboard schedule generate ai mockgen docker remote links users audit llmcost admin browserpool settings create tasks scheduler task/1".split()
check = """() => {
const all=sel=>[...document.querySelectorAll(sel)].filter(x=>x.offsetWidth&&x.offsetHeight)
const measure=e=>({s:e.tagName+'.'+String(e.className).slice(0,26),name:(e.ariaLabel||e.innerText||e.title||'').slice(0,14),w:e.offsetWidth,h:e.offsetHeight})
const btns=all("button,a[href],summary,input:not([type=checkbox]),textarea,select").filter(n=>!n.disabled)
const leaks=all('.vault,.vault-grid,.vault-detail,.v-body>*,.v-body .pg,.studio,.v-main,.v-bar,.v-body>div>div,.v-body .pg-head,.v-frame,.studio .compose,.v-body .mt-modal,.studio .section-head,.v-body .v-config,.matrix,.v-work,.v-stage,.studio .collection-tools,.studio .deck,body').filter(n=>n.scrollWidth>n.clientWidth+2).map(measure)
const text=all('body *').filter(n=> n.matches('input,textarea')||[...n.childNodes].some(k=>k.nodeType===3&&k.nodeValue.trim()))
const sml=text.filter(e=>parseFloat(getComputedStyle(e).fontSize)<12)
const cut=btns.filter(e=>e.scrollWidth>e.clientWidth+3&&!['INPUT','TEXTAREA','SELECT'].includes(e.tagName)&&getComputedStyle(e).textOverflow!=='ellipsis').map(measure)
return {title:document.title,h1:all('h1').length,main:all('main,[role=main]').length,actions:btns.length,
small:btns.filter(e=>Math.min(e.offsetWidth,e.offsetHeight)<32).map(measure),tiny:btns.filter(e=>Math.min(e.offsetWidth,e.offsetHeight)<24).map(measure),
micro:sml.map(measure),leaks,cut,active:document.querySelectorAll('.v-nav [aria-current=page]').length,
fields:all('input,textarea,select').filter(n=>!n.disabled&&!['range','checkbox','radio'].includes(n.type)&&parseFloat(getComputedStyle(n).fontSize)<16).map(measure),
missing:all('img').filter(n=>n.complete&&!n.naturalWidth).length,buttonRoles:all('[onclick],div[class*=cursor-pointer],div[role=button]').filter(n=>n.tabIndex<0).map(measure)}
}"""


def assess(page, url):
    result = {}

    def start(route=""):
        page.goto(url + "/" + route)
        page.wait_for_selector(".v-stage")
        page.wait_for_timeout(400)

    def btn(label):
        return page.get_by_role("button", name=label, exact=True).first

    def visible(s):
        return page.locator(s).first.is_visible()

    def check(name, ok):
        result[name] = bool(ok)

    start()
    page.keyboard.press("Tab")
    check(
        "skip",
        page.evaluate("document.activeElement.matches('a[href=\"#workspace-main\"]')"),
    )
    page.keyboard.press("/")
    check("slash", visible("textarea[aria-label=网站地址]:focus"))
    field = page.get_by_label("网站地址", exact=True)
    field.fill("bad url")
    field.press("Enter")
    page.wait_for_timeout(130)
    check(
        "invalid",
        field.input_value() == "bad url"
        and field.get_attribute("aria-invalid") == "true"
        and visible(".error"),
    )
    check(
        "errorLive",
        visible(".compose [role=alert]") and field.get_attribute("aria-describedby"),
    )
    field.fill(url + "\n" + url)
    check("dedup", "去重 1 个" in page.locator(".compose").inner_text())
    btn("文字生成").click()
    page.get_by_label("页面需求", exact=True).fill("项目演示")
    btn("网站克隆").click()
    check("draft", field.input_value().count(url) == 2)
    btn("高级设置").click()
    check("settings", visible("dialog[open]"))
    page.keyboard.press("Escape")
    check(
        "close",
        not visible("dialog[open]")
        and page.evaluate("document.activeElement.innerText.includes('高级设置')"),
    )
    btn("全部工具").focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(120)
    check("menuFocus", visible(".tool-map :focus"))
    page.keyboard.press("Escape")
    check(
        "menuClose", not visible(".tool-map") and visible("[aria-label=全部工具]:focus")
    )
    page.keyboard.press("Control+k")
    check("cmd", visible(".v-palette input:focus"))
    find = page.locator(".v-palette input")
    find.fill("模型消耗")
    check(
        "cmdAria",
        find.get_attribute("aria-activedescendant")
        and visible(".v-palette [aria-selected=true]"),
    )
    find.press("Enter")
    page.wait_for_timeout(440)
    check("cmdJump", visible(".v-stage[data-view=llmcost]"))
    page.go_back()
    page.wait_for_timeout(350)
    check("back", visible(".v-stage[data-view=home]"))
    page.keyboard.press("Control+k")
    find.fill("#1")
    check("quickId", visible(".v-palette [role=option]"))
    if result["quickId"]:
        find.press("Enter")
        page.wait_for_timeout(550)
        check("quickId", visible(".task-head") and page.url.endswith("#task/1"))
    start("#library")
    btn("列表视图").click()
    check("list", visible(".cards.rows"))
    page.reload()
    page.wait_for_selector(".card")
    check("savedList", visible(".cards.rows"))
    page.get_by_label("搜索任务", exact=True).fill("no_such_case_1181")
    page.wait_for_timeout(640)
    check("empty", visible(".tasks .empty"))
    page.get_by_label("搜索任务", exact=True).fill("")
    page.wait_for_timeout(380)
    start("#tasks")
    btn("紧凑表格视图").click()
    page.wait_for_selector(".matrix-row")
    page.get_by_label("全选本页").check()
    check("selected", visible(".matrix-pick .sel-bar"))
    page.get_by_label("搜索批量任务").fill("Ridge")
    page.wait_for_timeout(600)
    check("scoped", not visible(".matrix-pick .sel-bar") and visible(".matrix-row"))
    start("#task/1")
    check("inspector", visible(".task-head") and visible("iframe"))
    page.set_viewport_size(dict(width=320, height=650))
    btn("打开导航").click()
    check(
        "mobileMenu",
        visible(".tool-map")
        and page.locator(".tool-map").evaluate(
            "(e)=>e.getBoundingClientRect().bottom<=innerHeight+1"
        ),
    )
    page.keyboard.press("Escape")
    check("mobileHealth", btn("引擎就绪").is_visible() or btn("引擎状态").is_visible())
    return result


def grade(d, f):
    rows = list(d["pages"].values())
    scans = [r for r in rows if "axe" in r]

    def percent(group, test):
        return sum(bool(test(r)) for r in group) / len(group)

    def allviews(test):
        return percent(rows, test)

    def clean(*issues):
        return percent(scans, lambda r: not any(x[0] in issues for x in r["axe"]))

    def flows(keys):
        return [f[k] for k in keys.split()]

    def group(*items):
        return round(10 * sum(items) / len(items), 2)

    mobile = [v for k, v in d["pages"].items() if k.startswith(("320", "390"))]
    return {
        "页面定位": group(
            allviews(lambda r: r["h1"] == 1),
            allviews(lambda r: r["main"] == 1),
            clean("region"),
            allviews(lambda r: r["active"] == 1),
            allviews(lambda r: len(r["title"].split(" · ")) == 2),
        ),
        "键盘与焦点": group(
            *flows("skip slash menuFocus menuClose close"),
            allviews(lambda r: not r["buttonRoles"]),
        ),
        "导航与搜索": group(*flows("cmd cmdJump cmdAria quickId back mobileMenu")),
        "创作流程": group(*flows("invalid errorLive draft dedup settings")),
        "任务管理": group(*flows("list savedList selected scoped inspector empty")),
        "屏幕适配": group(
            allviews(lambda r: not r["leaks"]),
            allviews(lambda r: not r["cut"]),
            percent(mobile, lambda r: not r["fields"]),
            f["mobileHealth"],
        ),
        "触控体验": group(
            clean("target-size"),
            allviews(lambda r: not r["tiny"]),
            percent(mobile, lambda r: len(r["small"]) <= 0.2 * r["actions"]),
        ),
        "控件及可读性": group(
            clean("label", "label-title-only"),
            clean("button-name", "select-name"),
            clean("frame-title", "nested-interactive"),
            clean("color-contrast"),
            allviews(lambda r: not r["micro"]),
        ),
        "渲染稳定性": group(
            len(rows) == len(pages) * 6,
            len(scans) == len(pages) * 3,
            not d["errors"],
            allviews(lambda r: not r["missing"]),
            clean(
                "aria-valid-attr",
                "aria-allowed-attr",
                "aria-required-attr",
                "aria-required-parent",
                "aria-required-children",
            ),
        ),
    }


def run(url, out, axe):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport=dict(width=1440, height=900))
        page = ctx.new_page()
        page.set_default_timeout(7000)
        page.goto(url)
        page.get_by_role("button", name="克隆", exact=True).first.click()
        page.locator(".tasks .card").first.wait_for()
        page.get_by_role("button", name="查看进度", exact=True).first.click()
        page.locator(".verdict").wait_for(timeout=90000)
        page.wait_for_function("async () => (await (await fetch('/api/studio/history')).json()).total >= 1", timeout=90000)
        ctx.close()
        page = browser.new_page(viewport=dict(width=1440, height=900))
        result = assess(page, url)
        (out / "flow.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 920})
        page.set_default_timeout(5500)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:160]))
        page.on(
            "console",
            lambda m: (
                errors.append(m.text[:120]) if m.type in ["error", "warning"] else None
            ),
        )
        page.on(
            "response",
            lambda r: (
                errors.append(str(r.status) + " " + r.url[:75])
                if r.status >= 400
                else None
            ),
        )
        page.goto(url)
        page.wait_for_selector(".v-bar")
        page.evaluate(axe)
        res = {}
        for w, theme in [
            (1440, "light"),
            (390, "light"),
            (1440, "dark"),
            (320, "light"),
            (768, "light"),
            (1024, "light"),
        ]:
            page.set_viewport_size({"width": w, "height": 844 if w < 768 else 920})
            page.evaluate("t=>document.documentElement.dataset.theme=t", theme)
            for v in pages:
                page.evaluate("v=>location.hash=v", v)
                key = "admin" if v == "settings" else v.split("/")[0]
                page.wait_for_selector('.v-stage[data-view="' + key + '"]')
                if v == "versions":
                    page.locator(".vault-shot img").first.wait_for(timeout=60000)
                    page.wait_for_function("document.querySelector('.vault-shot img')?.naturalWidth > 0")
                page.wait_for_timeout(300)
                item = page.evaluate(check)
                if w == 1440 or w == 390:
                    item["axe"] = page.evaluate(
                        """async()=> (await axe.run(document,{iframes:false,runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']},resultTypes:['violations']})).violations.map(v=>[v.id,v.impact,v.nodes.map(n=>[n.target.join('>'),n.failureSummary.slice(0,182)])])"""
                    )
                    page.screenshot(
                        path=out / (v.replace("/", "-") + str(w) + theme + ".png")
                    )
                res[str(w) + theme + "/" + v] = item
                (out / "audit.json").write_text(
                    json.dumps({"pages": res, "errors": errors}, ensure_ascii=False)
                )
            print(w, theme, len(errors), flush=True)
        b.close()
    grades = grade({"pages": res, "errors": errors}, result)
    report = dict(
        scores=grades,
        automated=round(sum(grades.values()), 2),
        flows=result,
        violations={k: r["axe"] for k, r in res.items() if r.get("axe")},
        errors=errors,
    )
    (out / "review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False))
    if (
        errors
        or report["violations"]
        or not all(result.values())
        or report["automated"] < 89
    ):
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--axe", type=Path, required=True, help="axe-core 4.10.3 的 axe.min.js"
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    axe = args.axe.read_text()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        config.WORKSPACE_ROOT = root / "ws"
        config.EXPORTS_DIR = root / "exports"
        config.CACHE_ROOT = root / "cache"
        config.DB_PATH = root / "studio.db"
        config.HOST = "127.0.0.1"
        config.PREVIEW_PUBLIC_URL = config.AI_API_KEY = ""
        config.ensure_dirs()
        from core.uir import settings

        settings.GEN_INPUTS_DIR = root / "inputs"
        os.environ["CLONER_SESSION_COOKIE"] = "studio_test"
        import app

        servers = [
            make_server(
                config.HOST, 0, app.app, threaded=True, request_handler=QuietHandler
            )
            for _ in range(2)
        ]
        config.PORT, config.PREVIEW_PORT = [srv.server_port for srv in servers]
        app._PREVIEW["on"] = True
        for srv in servers:
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            run(f"http://127.0.0.1:{config.PORT}", args.out, axe)
        finally:
            for srv in servers:
                srv.shutdown()
                srv.server_close()
            app.scheduler.shutdown()
            app.db.close()


if __name__ == "__main__":
    main()
