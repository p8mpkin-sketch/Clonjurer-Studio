"""Browser checks on a local New instance. Preview only. Does not start a model task."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'generated_images/studio4-check'


def check():
    DEST.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        page=browser.new_page()
        page.set_default_timeout(8000)
        errors=[]
        page.on('pageerror',lambda e: errors.append(e.message))
        page.on('request',lambda r: errors.append('unexpected submit') if r.url.endswith('/studio/create') else None)
        el=page.locator
        page.goto('http://127.0.0.1:8899/#studio')
        el('.s4-gallery button').first.wait_for()
        assert el('.s4-gallery button').count()==14
        for w in (1440,1360,1281,1230,1150,1080,960,931,768,390,320):
            page.set_viewport_size({'width':w,'height':900 if w>800 else 844})
            page.wait_for_timeout(230)
            layout=page.evaluate("""()=>[...document.querySelectorAll('.v-frame,.v-bar,.s4-page,.s4-body,.s4-row,.s4-types')].map(e=>[e.className,e.scrollWidth-e.clientWidth]).filter(r=>r[1]>2)""")
            print(w,layout,flush=True)
            if layout: errors.append(str((w,layout)))
            if w in (1440,390):
                page.screenshot(path=DEST/f'studio-{w}.jpg',quality=91)
        el('.s4-find input').fill('星球轨道')
        el('.s4-scenes button').click()
        assert '公转' in el('.s4-prompt textarea').input_value()
        el('.s4-row .s4-go').click()
        el('.s4-dialog[open]').wait_for()
        assert '3D' in el('.s4-dialog').inner_text()
        assert page.evaluate("document.querySelector('.s4-dialog').getBoundingClientRect().right<=innerWidth")
        page.keyboard.press('Escape')
        el('.s4-hint button').click()
        el('.s4-prompt textarea').fill('制作品牌网站、海报和幻灯片')
        el('.s4-row .s4-go').click()
        el('.s4-dialog[open]').wait_for()
        assert el('.s4-dialog article').count()==3
        page.keyboard.press('Escape')
        el('.s4-hint button').click()
        el('.s4-picker').last.click()
        for name in ('文档','视频','音频'):
            el('.s4-types button').filter(has_text=name).click()
        el('.s4-prompt textarea').fill('海岛书店开业手册、海边导览旁白和六秒竖屏预告')
        el('.s4-identity input').fill('岛上书店')
        el('.s4-tones button').nth(2).click()
        el('.s4-row .s4-go').click()
        el('.s4-dialog[open]').wait_for()
        assert el('.s4-dialog article').count()==3
        assert el('.s4-swatches i').count()==4
        page.set_viewport_size(dict(width=1366,height=890))
        page.screenshot(path=DEST/'plan.jpg',quality=92)
        page.keyboard.press('Escape')
        for number in (32,20,37,35,33):
            page.set_viewport_size(dict(width=390,height=844))
            page.goto(f'http://127.0.0.1:8899/#task/{number}')
            el('.s4-files').wait_for()
            page.wait_for_timeout(380)
            failures=page.evaluate("""()=>[...document.querySelectorAll('.v-body,.art-view,.art-layout,.s4-result,.s4-files,.art-info')].filter(e=>e.scrollWidth-e.clientWidth>3).map(e=>e.className)""")
            if failures:errors.append((number,failures))
            page.screenshot(path=DEST/f'mobile-{number}.jpg',quality=83)
        browser.close()
        assert not errors,errors
        print('PASS · 11 widths, 14 types, scene search, routing, branding, preview, 5 mobile tasks')


if __name__=='__main__':
    check()
