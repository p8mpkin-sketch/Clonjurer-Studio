"""Play a local action in each generated ZIP and record visible responses, not semantic verdicts."""

import asyncio
from hashlib import sha256
import json
from zipfile import ZipFile

from playwright.async_api import async_playwright

from tools.studio4_campaign import RUN, WEB, atomic
from tools.check_studio4_fresh import source

CACHE = RUN / "actions"
STATE = """() => {
    const visible=e=>e.getClientRects().length && e.checkVisibility({opacityProperty:true,visibilityProperty:true});
    const controls=[...document.querySelectorAll('button,input,select,summary,details,[role=button],[role=tab],[aria-selected],[aria-expanded]')].filter(visible).slice(0,120);
    return {text: document.body.innerText.slice(0,15000), hash: location.hash,
        states: controls.map(e=>[e.checked,e.value,e.open,e.disabled,e.getAttribute('aria-selected'),e.getAttribute('aria-expanded'),e.getAttribute('aria-pressed'),e.className.toString()])};
}"""
BUTTONS = """[data-studio=primary]:visible,button:visible,[role=button]:visible,[role=tab]:visible,
summary:visible,a[href^="#"]:visible,input[type=checkbox]:visible,input[type=radio]:visible"""
CANDIDATES = """es=>es.map((e,i)=>{
    const label=(e.getAttribute('aria-label')||e.innerText||e.title||e.name||e.tagName).trim().slice(0,60);
    let score=Number(e.dataset.studio==='primary')*3+Number(/开始|进入|创建|详情|选择|立即|体验|查看|加入|下一步|添加/.test(label))*2+Number(e.tagName==='BUTTON');
    if(e.disabled||e.ariaDisabled==='true'||e.ariaSelected==='true'||e.ariaPressed==='true'||e.checked||
       !e.checkVisibility({visibilityProperty:true,opacityProperty:true})||/导出|下载|删除|支付|打印|分享|复制|清空|重置|提交/.test(label)) score=-1;
    return {label,i,score};
}).filter(x=>x.score>=0).sort((a,b)=>b.score-a.score).slice(0,5)"""


async def replay(browser, html, width):
    result = dict(width=width, tried=[], errors=[])
    ctx = await browser.new_context(
        viewport={"width": width, "height": 844}, service_workers="block", accept_downloads=False
    )
    try:
        page = await ctx.new_page()
        page.set_default_timeout(2400)
        page.on("pageerror", lambda e: result["errors"].append(str(e)[:100]))

        async def intercept(route):
            if route.request.url == "https://test.invalid/" and route.request.is_navigation_request():
                await route.fulfill(body=html, content_type="text/html; charset=utf-8")
            else:
                await route.abort()

        await ctx.route("**/*", intercept)
        await page.goto("https://test.invalid/", wait_until="domcontentloaded", timeout=5500)
        await page.wait_for_timeout(740)
        # A calculator's reset button is a no-op at its initial value. Change a
        # real operand and require visible output, not the edited input value.
        field = page.locator('input[type=range]:visible,input[type=number]:visible,input[inputmode=decimal]:visible')
        if await field.count():
            field = field.first
            label = await field.evaluate(
                "e=>e.getAttribute('aria-label') || e.labels?.[0]?.innerText || e.id || '数值输入'"
            )
            try:
                before = await page.locator("body").inner_text()
                await page.wait_for_timeout(240)
                stable = await page.locator("body").inner_text()
                if await field.get_attribute("type") == "range":
                    await field.press("Home" if float(await field.input_value()) else "End")
                else:
                    await field.fill("17" if await field.input_value() != "17" else "19")
                    await field.press("Tab")
                await page.wait_for_timeout(500)
                after = await page.locator("body").inner_text()
                if before == stable and stable != after:
                    result["tried"].append(dict(label=label, changed=["text"]))
                    result["response"] = "调整 " + label
                    if await page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"):
                        result["errors"].append("调整后横向溢出")
                    return result
            except Exception as exc:
                result["tried"].append(dict(label=label, skipped=str(exc).splitlines()[0][:100]))
        buttons = page.locator(BUTTONS)
        for item in await buttons.evaluate_all(CANDIDATES):
            button = buttons.nth(item["i"])
            try:
                await button.click(trial=True, timeout=600)
                before = await page.evaluate(STATE)
                await page.wait_for_timeout(200)
                stable = await page.evaluate(STATE)
                label = await button.evaluate(
                    "e=>(e.getAttribute('aria-label')||e.innerText||e.title||e.name||e.tagName).trim().slice(0,60)"
                )
                await button.click(timeout=850)
                await page.wait_for_timeout(480)
                after = await page.evaluate(STATE)
                changed = [k for k in stable if stable[k] == before[k] and stable[k] != after[k]]
                result["tried"].append(dict(label=label, changed=changed))
                if await page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"):
                    result["errors"].append("点击后横向溢出")
                if changed:
                    result["response"] = label
                    break
            except Exception as exc:
                result["tried"].append(dict(label=item["label"], skipped=str(exc).splitlines()[0][:100]))
    except Exception as exc:
        result["errors"].append(str(exc).splitlines()[0][:120])
    finally:
        await ctx.close()
    return result


async def main(attempt=None):
    CACHE.mkdir(exist_ok=True)
    rows = json.loads((RUN / "inventory.json").read_text())["rows"]
    lock = asyncio.Semaphore(3)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome", headless=True)

        async def visit(row):
            s = row["selected"] if attempt is None else next(
                (a for a in row["attempts"] if a["attempt"] == attempt), None
            )
            if not s or not s.get("sha256"):
                return
            path = CACHE / (s["sha256"] + ".json")
            if path.exists():
                previous = json.loads(path.read_text())
                if len(previous) == 2 and all(t.get("response") and not t["errors"] for t in previous):
                    return
                atomic(path.with_suffix(".previous.json"), previous)
            archive = source(s) / "exports" / (str(s["id"]) + ".zip")
            if sha256(archive.read_bytes()).hexdigest() != s["sha256"]:
                raise ValueError("导出件已变化，请重新生成清单")
            with ZipFile(archive) as z:
                html = z.read(next(n for n in z.namelist() if n.endswith("templates/index.html")))
            async with lock:
                results = [await replay(browser, html, w) for w in (390, 1280)]
                atomic(path, results)
                print(row["key"], [x.get("response") or x["errors"] for x in results], flush=True)

        try:
            await asyncio.gather(*(visit(r) for r in rows if r["kind"] in WEB and not r["baseline"]))
        finally:
            await browser.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt",type=int)
    asyncio.run(main(parser.parse_args().attempt))
