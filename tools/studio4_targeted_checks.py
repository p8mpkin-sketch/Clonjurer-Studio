"""Supplementary business flows for exported revision drafts.

These checks operate only on local ZIP content. They never modify the original
model verdict or replace a failed release gate.
"""

import argparse
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect
from tools.check_studio4_fresh import source
from tools.studio4_campaign import RUN, atomic


def publish(page, snap):
    title = "灯塔周末自然观察课"
    page.fill("#titleInput", title)
    page.fill(
        "#bodyInput",
        "本周六上午九点，我们在社区花园观察鸟类和植物，欢迎居民带上笔记本和饮用水，在花园南门集合。",
    )
    page.locator("input[name=category]").first.check(force=True)
    page.fill("#tagInput", "自然观察")
    page.click("#addTagBtn")
    expect(page.locator("#prevTitleText")).to_have_text(title)
    snap("实时预览")
    page.click("#publishBtn")
    expect(page.locator("#postList")).to_contain_text(title)
    snap("发布到本地列表")
    page.get_by_role("button", name=re.compile("撤回")).first.click()
    expect(page.locator("#titleInput")).to_have_value(title)
    expect(page.locator("#postList button").filter(has_text="撤回")).to_have_count(0)
    snap("撤回后保留草稿")


def offline_welcome(page, snap):
    # This local prototype has a built-in fictional demo. No user data,
    # external origin or real account is involved in this transition.
    page.click("#fillBtn")
    page.click("#submitBtn")
    expect(page.locator("#logoutBtn")).to_be_visible()
    expect(page.locator("#loginForm")).not_to_be_visible()
    snap("用内置虚构样例进入欢迎页")
    page.click("#logoutBtn")
    expect(page.locator("#loginForm")).to_be_visible()
    expect(page.locator("#logoutBtn")).not_to_be_visible()
    snap("退出并恢复演示首屏")


def checkout(page, snap):
    choice = page.locator("[data-kind=ship][aria-checked=false]").first
    choice.click()
    page.click("#btnConfirm")
    expect(page.locator("#btnBack")).to_be_visible()
    page.locator("#btnBack").scroll_into_view_if_needed()
    snap("结算后显示修改与重开")
    page.click("#btnBack")
    expect(page.locator("#btnConfirm")).to_be_enabled()
    page.click("#btnConfirm")
    page.click("#btnRestart")
    expect(page.locator("#btnConfirm")).to_be_enabled()
    expect(page.locator("[data-kind=ship][data-id=standard]")).to_have_attribute(
        "aria-checked", "true"
    )
    snap("再次结算并重新开始")


def calendar(page, snap):
    for i, (name, start, end) in enumerate(
        [("看展", "09:00", "10:00"), ("听讲座", "09:30", "10:30")]
    ):
        if not page.is_visible("#inTitle"):
            page.click("#formToggle")
        page.fill("#inTitle", name)
        page.fill("#inStart", start)
        page.fill("#inEnd", end)
        page.click("#submitBtn")
        expect(page.locator("#evList")).to_contain_text(name)
        if not i:
            snap("添加一条日程")
    expect(page.locator("#daySub")).to_contain_text("冲突")
    snap("重叠日程提示冲突")
    page.get_by_role("button", name="删除安排 听讲座").click()
    expect(page.locator("#daySub")).not_to_contain_text("冲突")
    expect(page.locator("#evList")).to_contain_text("看展")
    snap("删除冲突项后保留原日程")


def recipe(page, snap):
    def quantities():
        return [
            float(re.search(r"[0-9.]+", x)[0])
            for x in page.locator(".result-val").all_inner_texts()
        ]

    page.fill("#servingsInput", "1")
    page.wait_for_timeout(600)
    base = quantities()
    units = page.locator(".result-unit").all_inner_texts()
    assert base and any(base) and all(units), "无原始数量或单位"
    snap("读取一份配方")
    page.fill("#servingsInput", "2")
    page.wait_for_timeout(700)
    double = quantities()
    assert len(double) == len(base) and all(
        abs(y - x * 2) < 0.11 for x, y in zip(base, double)
    ), (base, double)
    assert units == page.locator(".result-unit").all_inner_texts(), "单位改变"
    snap("两份配方按比例增加且单位不变")


FLOWS = {
    "prototype-04": offline_welcome,
    "prototype-10": publish,
    "prototype-06": checkout,
    "live-10": calendar,
    "live-01": recipe,
}


def test(browser, key, attempt, width):
    record = json.loads((RUN / f"{key}-{attempt}.json").read_text())
    archive = source(record) / "exports" / (str(record["id"]) + ".zip")
    digest = sha256(archive.read_bytes()).hexdigest()
    folder = RUN / "targeted" / digest
    folder.mkdir(parents=True, exist_ok=True)
    result = dict(key=key, sha256=digest, width=width, steps=[], errors=[])
    with ZipFile(archive) as z:
        html = z.read(
            next(n for n in z.namelist() if n.endswith("templates/index.html"))
        )
    with browser.new_context(
        viewport=dict(width=width, height=844),
        service_workers="block",
        accept_downloads=False,
    ) as ctx:
        ctx.route(
            "**/*",
            lambda r: (
                r.fulfill(body=html, content_type="text/html;charset=utf-8")
                if r.request.url == "https://test.invalid/"
                and r.request.is_navigation_request()
                else r.abort()
            ),
        )
        if hasattr(ctx, "route_web_socket"):
            ctx.route_web_socket("**/*", lambda ws: ws.close())
        page = ctx.new_page()
        page.set_default_timeout(4500)
        page.on("pageerror", lambda error: result["errors"].append(str(error)[:160]))

        def snap(label):
            page.wait_for_timeout(300)
            img = f"{width}-{len(result['steps'])}.png"
            page.screenshot(path=str(folder / img), full_page=True, timeout=4000)
            result["steps"].append(dict(label=label, image=img))

        try:
            page.goto("https://test.invalid/", wait_until="domcontentloaded")
            page.wait_for_timeout(600)
            FLOWS[key](page, snap)
        except Exception as exc:
            result["errors"].append(str(exc)[:200])
            snap("中断时画面")
    atomic(folder / f"{width}.json", result)
    print(
        key,
        width,
        result["errors"] or [x["label"] for x in result["steps"]],
        flush=True,
    )
    return not result["errors"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--attempt", type=int, default=10)
    cli.add_argument("keys", nargs="*")
    opt = cli.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        success = [
            test(browser, k, opt.attempt, w)
            for k in (opt.keys or FLOWS)
            for w in (390, 1280)
        ]
        browser.close()
    raise SystemExit(0 if all(success) else 1)
