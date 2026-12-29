"""Check behavior in an isolated browser using the actual HTML inside every export."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from tools.studio4_campaign import WEB, RUN, ROOT, cases, atomic


def source(c):
    return ROOT if c.get("port", 8899) == 8899 else RUN / f"run-{c['port']}"


def value(text):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text.replace("−", "-"))]


def verify(page, kind, record):
    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        record.append(label)

    def el(tag):
        match = page.locator('[data-studio="' + tag + '"]:visible')
        if tag == "input" and not match.count():
            only = page.locator('input:is([type=text],[type=number],:not([type])):visible:not(:disabled)')
            if only.count() == 1:
                return only
        return match

    def shown(tag):
        return el(tag).evaluate_all(
            "els=>els.some(e=>e.checkVisibility({opacityProperty:true,visibilityProperty:true}))"
        )

    def read(tag):
        if not el(tag).count():
            return ""
        return (
            el(tag).evaluate_all("els=>els.map(e=>e.value||e.innerText||e.textContent).join(' ')")
            if tag == "result"
            else el(tag).first.evaluate("e=>e.value||e.innerText||e.textContent")
        )

    def click(tag, i=0, wait=430):
        el(tag).nth(i).click()
        page.wait_for_timeout(wait)

    body = page.locator("body")
    if kind == "site":
        n = el("dish").count()
        check(n >= 6 and len(value(body.inner_text())) >= 6, "至少六道菜与价格")
        click("category", 1)
        check(0 < el("dish").count() < n, "分类过滤")
        name = read("dish")
        click("dish")
        detail = read("detail")
        check(
            detail and any(t in detail for t in re.findall(r"[\u4e00-\u9fff]{2,}", name)), "详情对应所选菜品"
        )
        check(
            bool(re.search("食材|配料|原料|主料", detail) and re.search("口味|风味|味型|口感", detail)),
            "详情有食材和口味",
        )
        click("close")
        check(not shown("detail"), "详情关闭")
        click("category")
        check(el("dish").count() == n, "恢复全部菜品")
    elif kind == "app":
        text = "整理展览资料"
        el("input").first.fill(text)
        click("add")
        row = el("item").filter(has_text=text)
        check(row.count() == 1, "添加真实任务")
        row.locator('[data-studio="toggle"]').first.click()
        page.wait_for_timeout(380)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(400)
        click("todo")
        check(not row.count(), "待做不含完成项")
        click("done")
        check(row.count() == 1, "刷新后在完成列表")
        click("all")
        check(row.count() == 1, "全部列表保留任务")
        row.locator('[data-studio="delete"]').first.click()
        page.wait_for_timeout(500)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(350)
        check(text not in body.inner_text(), "删除并持久化")
    elif kind == "live":
        check(32 in value(read("result")), "默认冰点")
        state = []
        for c, f in [(25, 77), (100, 212), (0, 32)]:
            el("input").first.fill(str(c))
            page.wait_for_timeout(750)
            check(f in value(read("result")), f"{c}°C 换算")
            gauge = el("gauge")
            if not gauge.count():
                gauge = page.locator(
                    "rect#liquid:visible,rect#liquidRect:visible,#mercury:visible,#mercuryColumn:visible,#fill:visible"
                )
            state.append(
                gauge.first.evaluate(
                    """e=>[e.outerHTML,e.getBoundingClientRect().toJSON(),...['transform','height','clip-path','y','background-size'].map(k=>getComputedStyle(e)[k])]"""
                )
            )
        check(len(set(map(str, state))) == 3, "液柱三种状态")
        for label, f in [("沸点", 212), ("冰点", 32)]:
            target = el("preset").filter(has_text=label)
            if not target.count():
                target = page.get_by_role("button", name=re.compile(label))
            target.first.click()
            page.wait_for_timeout(630)
            check(f in value(read("result")), label + "快捷键")
    elif kind == "chart":

        def bars():
            nodes = el("bar")
            if nodes.count() != 5:
                nodes = page.locator("svg [data-value]:visible")
            return nodes.evaluate_all(
                """els=>els.sort((a,b)=>a.getBoundingClientRect().left-b.getBoundingClientRect().left||a.getBoundingClientRect().top-b.getBoundingClientRect().top).map(e=>Number(e.dataset.value))"""
            )

        expected = [86, 120, 98, 145, 162]
        check(611 in value(body.inner_text()) and "五" in body.inner_text(), "合计和最高日")
        check(bars() == expected, "原始柱序")
        click("sort", wait=1070)
        check(bars() == sorted(expected, reverse=True), "画面从高到低")
        click("original" if el("original").count() else "sort", wait=1070)
        check(bars() == expected, "恢复原序")
    elif kind == "prototype":
        for name, choices in [("course", ["拉坯", "手捏"]), ("slot", ["周六", "周日"])]:
            check(el(name).count() >= 2, "提供两种" + ("课程" if name == "course" else "时段"))
            el(name).filter(has_text=choices[1]).first.click()
            page.wait_for_timeout(380)
            if el("next").count() and not (name == "course" and el("slot").count()):
                click("next")
        click("confirm", wait=900)
        receipt = read("receipt")
        check("手捏" in receipt and "周日" in receipt and "下午" in receipt, "凭证课程和时段正确")
        click("reset")
        check(el("course").count() >= 2 and not shown("receipt"), "重新选择")
    elif kind == "game":
        click("start", wait=850)
        cards = el("card")
        groups = {}
        for i, pair in enumerate(cards.evaluate_all("els=>els.map(e=>e.dataset.pair)")):
            groups.setdefault(pair, []).append(i)
        check(len(groups) == 4 and all(len(x) == 2 for x in groups.values()), "八张四对")
        for group in list(groups.values())[:2]:
            cards.nth(group[0]).click()
            page.wait_for_timeout(420)
        page.wait_for_timeout(1080)
        check(1 in value(read("moves")) and not page.locator(".matched").count(), "错配复位和计步")
        for a, b in groups.values():
            cards.nth(a).press("Enter")
            page.wait_for_timeout(430)
            cards.nth(b).click()
            page.wait_for_timeout(750)
        page.wait_for_timeout(550)
        check(
            shown("finish") and 5 in value(read("moves") + " " + read("finish")), "点击和键盘通关，成绩正确"
        )
        click("replay")
        check(not shown("finish") and 0 in value(read("moves")), "重开清零")


def run(browser, c, baseline):
    tid = str(c["id"])
    archive = source(c) / "exports" / f"{tid}.zip"
    with ZipFile(archive) as z:
        html = z.read(next(n for n in z.namelist() if n.endswith("templates/index.html")))
    report = []
    for w, h in [(390, 844), (1280, 800), (320, 700)] if baseline else [(390, 844), (1280, 800)]:
        test = {"width": w, "passed": [], "errors": []}
        report.append(test)
        with browser.new_context(viewport={"width": w, "height": h}, service_workers="block") as ctx:
            page = ctx.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: test["errors"].append(str(e)[:100]))
            page.on("dialog", lambda d: d.accept() if d.type == "confirm" else d.dismiss())
            ctx.route(
                "**/*",
                lambda r: (
                    r.fulfill(body=html, content_type="text/html; charset=utf-8")
                    if r.request.url == "https://test.invalid/" and r.request.is_navigation_request()
                    else r.abort()
                ),
            )
            try:
                page.goto("https://test.invalid/", wait_until="domcontentloaded", timeout=5000)
                page.wait_for_timeout(850)
                if page.evaluate("document.documentElement.scrollWidth>innerWidth+2"):
                    test["errors"].append("横向溢出")
                if baseline:
                    verify(page, c["kind"], test["passed"])
                else:
                    test["passed"].append("页面加载")
            except Exception as e:
                test["errors"].append(str(e)[:210])
            if test["errors"]:
                try:
                    page.screenshot(path=str(RUN / f"{c['key']}-{c['attempt']}-{w}.png"))
                except Exception:
                    pass
    return report


def check(retry=False, since=1, only=None, workers=1, retained=None):
    if workers > 1:
        keys = [c["key"] for c in cases() if c["kind"] in WEB and (not only or c["key"] in only)]
        with ThreadPoolExecutor(workers) as pool:
            futures = [pool.submit(check, retry, since, keys[i::workers], 1, retained)
                       for i in range(min(len(keys), workers))]
            for future in futures:
                future.result()
        return
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for c in cases():
            if c["kind"] not in WEB or (only and c["key"] not in only):
                continue
            for f in sorted(RUN.glob(c["key"] + "-*.json"), reverse=True):
                data = json.loads(f.read_text())
                if not data.get("id") or data.get("attempt",0)<since:
                    continue
                if retained is not None and retained.get(c["key"]) != data["attempt"]:
                    continue
                archive = source(data) / "exports" / f"{data['id']}.zip"
                dest = RUN / "browser" / f.name
                if not archive.is_file():
                    continue
                if dest.exists() and dest.stat().st_mtime > archive.stat().st_mtime:
                    old = json.loads(dest.read_text())
                    partial = c["baseline"] and any(t["width"] == 320 and t["passed"] == ["页面加载"] for t in old)
                    timed_out = any("Timeout" in err for t in old for err in t["errors"])
                    if not partial and not (retry and timed_out):
                        continue
                    atomic(dest.with_suffix(".previous.json"), old)
                report = run(browser, data, c["baseline"])
                dest.parent.mkdir(exist_ok=True)
                atomic(dest, report)
                print(
                    f.stem,
                    [s["errors"][0][:50] if s["errors"] else len(s["passed"]) for s in report],
                    flush=True,
                )
        browser.close()


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--retry-timeout",action="store_true")
    cli.add_argument("--since",type=int,default=1)
    cli.add_argument("--only", nargs="+")
    cli.add_argument("--workers", type=int, choices=(1, 2, 3), default=1)
    cli.add_argument("--retained", action="store_true", help="只检查上次选中的稿件")
    args = cli.parse_args()
    retained = None
    if args.retained:
        rows = json.loads((RUN / "inventory.json").read_text())["rows"]
        retained = {r["key"]: r["selected"]["attempt"] for r in rows if r.get("selected")}
    check(args.retry_timeout, args.since, args.only, args.workers, retained)
