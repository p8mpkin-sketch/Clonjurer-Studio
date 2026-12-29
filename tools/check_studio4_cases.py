"""Replay the Studio acceptance briefs in real Chromium, using existing New outputs only."""
import argparse
import io
import json
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

DEFAULT = dict(site=14,image=15,app=16,game=17,live=18,slides=32,audio=20,document=21,video=22,
               brand=23,chart=26,prototype=27,model=35,webgl=36,group=33)
ROOT = Path(__file__).resolve().parents[1]


def check_web(p, k, evidence=None):
    def shot(label):
        if evidence:
            evidence(p,label)
    el = p.locator
    def count(sel):
        return el(sel).count()
    def number(sel):
        return int(re.search(r'\d+',el(sel).inner_text())[0])
    def click(sel):
        el(sel).first.click()
        p.wait_for_timeout(450)
    if k == 'site':
        n=count('.dish-name')
        assert n>=6
        el('.cat-btn').nth(1).click()
        assert 0<count('.dish-name')<n
        name=el('.dish-name').first.inner_text()
        click('.dish-name')
        assert name in el('#sheetTitle').inner_text()
        assert el('#sheetIng').inner_text() and el('#sheetTaste').inner_text()
        shot('打开菜品与配料')
        click('#closeBtn')
        click('.cat-btn')
        assert count('.dish-name')==n
        return '分类、菜品详情、食材与口味、关闭、恢复全部'
    if k == 'app':
        el('#taskInput').fill('整理图书')
        click('#addBtn')
        assert number('#cTodo')==1
        shot('已添加待办')
        click('.box')
        assert number('#cDone')==1
        click('[data-filter=todo]')
        assert not el('.item:visible').count()
        shot('切换到待做')
        click('[data-filter=done]')
        assert '整理图书' in el('#list').inner_text()
        p.reload()
        assert number('#cDone')==1 and '整理图书' in el('#list').inner_text()
        shot('刷新后仍能看到完成记录')
        click('.del')
        assert number('#cAll')==0
        return '新增、完成、待做和已完成筛选、刷新持久化、删除'
    if k == 'game':
        click('#startBtn')
        keys=el('.card').evaluate_all('els=>[...new Set(els.map(e=>e.dataset.key))]')
        assert len(keys)==4 and count('.card')==8
        if evidence:
            first=el('.card').first
            first.focus()
            p.keyboard.press('Enter')
            p.wait_for_timeout(480)
            assert 'flipped' in first.get_attribute('class')
            shot('按 Enter 翻开第一张')
            el('.card[data-key="'+keys[1]+'"]').first.click()
            p.wait_for_timeout(1650)
            assert count('.card.flipped')==0 and number('#moves')==1
            shot('错配后翻回背面')
            p.keyboard.press('r')
            p.wait_for_timeout(860)
            assert number('#moves')==0
            keys=el('.card').evaluate_all('els=>[...new Set(els.map(e=>e.dataset.key))]')
        for i,key in enumerate(keys,1):
            cards=el('.card[data-key="'+key+'"]')
            cards.first.click()
            cards.last.click()
            p.wait_for_timeout(800)
            assert number('#pairs')==i
            if i==2:
                shot('完成两对后')
        shot('完整配对后的成绩')
        assert number('#finalMoves')==4
        click('#againBtn')
        assert number('#pairs')==0 and number('#moves')==0
        shot('重玩后重新发牌')
        return '开始、翻满四对、步数、成绩、重玩'
    if k=='live':
        assert number('#fahrenheit')==32
        el('#celsius').fill('25')
        p.wait_for_timeout(850)
        assert number('#fahrenheit')==77
        shot('输入 25 摄氏度')
        if evidence:
            el('#celsius').fill('200')
            p.wait_for_timeout(620)
            assert number('#fahrenheit')==392 and '边界' in el('#msg').inner_text()
            shot('200 摄氏度超过量程')
            el('#celsius').fill('abc')
            p.wait_for_timeout(550)
            assert el('#celsius').get_attribute('aria-invalid')=='true'
            shot('非法输入反馈')
        click('#btnBoil')
        shot('选择沸点')
        assert number('#fahrenheit')==212
        click('#btnFreeze')
        assert number('#fahrenheit')==32
        return '冰点、输入 25°C、沸点、恢复冰点'
    if k=='chart':
        assert number('#statTotal')==611
        assert '周五' in el('#statPeak').inner_text()
        def values():
            return el('#chart rect[aria-label]').evaluate_all("""els=>els.sort((a,b)=>a.getBoundingClientRect().x-b.getBoundingClientRect().x).map(e=>Number(e.getAttribute('aria-label').match(/[0-9]+/)[0]))""")
        data=[86,120,98,145,162]
        assert values()==data,values()
        click('#btnDesc')
        p.wait_for_timeout(550)
        assert values()==sorted(data,reverse=True),values()
        shot('销量排序切换后')
        click('#btnOriginal')
        p.wait_for_timeout(550)
        assert values()==data
        shot('切回原序')
        return '合计 611、最高日、五根柱按实际位置降序并还原'
    if k=='prototype':
        el('.card').last.click()
        p.wait_for_timeout(420)
        if el('#nextBtn:enabled').count() and not el('.slot-card').count():
            shot('课程选中态')
            click('#nextBtn')
        el('.slot-card').last.click()
        p.wait_for_timeout(420)
        if el('#nextBtn:enabled').count():
            shot('时段选中态')
            click('#nextBtn')
        shot('核对预约信息')
        click('#confirmBtn')
        receipt=el('body').inner_text()
        assert '手捏' in receipt and '周日' in receipt and '凭证' in receipt
        shot('查看预约凭证')
        click('#restartBtn')
        assert el('#nextBtn').is_visible()
        return '选手捏课、选周日、确认预约、核对凭证、重新开始'


def check_files(p,k,tid):
    files={}
    for a in p.locator('.s4-files a').all():
        res=p.request.get(a.get_attribute("href"))
        assert res.ok and 'attachment' in res.headers['content-disposition']
        files[a.get_attribute("download")]=res.body()
    doc=json.loads(files['source.json'])
    if k in ('slides','document','brand'):
        from pypdf import PdfReader
        from pptx import Presentation
        from docx import Document
        pdf=PdfReader(io.BytesIO(files['print.pdf']))
        assert all(page.extract_text().strip() for page in pdf.pages)
        if k=='slides':
            deck=Presentation(io.BytesIO(files['deck.pptx']))
            assert len(deck.slides)==len(pdf.pages)==6
            assert '5000' in json.dumps(doc)
        else:
            book=Document(io.BytesIO(files['book.docx']))
            assert len(book.paragraphs)>10
            if k=='brand':
                assert files['logo.png'].startswith(b'\x89PNG') and book.inline_shapes
        return f'{len(pdf.pages)} 页 PDF 及可编辑源文件'
    if k in ('audio','video'):
        p.wait_for_function("document.querySelector('.s4-screen :is(audio,video)')?.readyState>=1")
        media=p.locator('.s4-screen '+k)
        media.evaluate("e=>{e.muted=true;return e.play()}")
        p.wait_for_timeout(650)
        assert media.evaluate('e=>e.currentTime')>0.1
        duration=media.evaluate('e=>e.duration')
        if k=='video':
            assert abs(duration-12)<.12 and len(doc['frames'])==4
            assert media.evaluate('e=>e.videoWidth')>=1280
        else:
            assert '蓝线' in doc['speech'] and len(doc['speech'])<=70
        return f'{duration:.1f} 秒，浏览器解码播放'
    if k in ('model','webgl'):
        import trimesh
        model=trimesh.load(io.BytesIO(files['object.glb']),file_type='glb',force='scene')
        assert len(model.geometry)>1
        f=p.frame_locator('.s4-screen iframe')
        btn=f.locator('#motion')
        old=btn.inner_text()
        btn.click()
        assert btn.inner_text()!=old
        f.locator('#reset').click()
        return f'GLB 回读 {len(model.geometry)} 个部件，预览及运动切换'


def run(args):
    out=ROOT/'generated_images/studio4-check'
    out.mkdir(exist_ok=True,parents=True)
    result={}
    with sync_playwright() as driver:
        browser=driver.chromium.launch(channel="chrome", headless=True)
        for k,tid in args.ids.items():
            p=browser.new_page(base_url=f'http://127.0.0.1:{args.port}',viewport=dict(width=1360,height=860))
            p.set_default_timeout(6500)
            errors=[]
            p.on('pageerror',lambda exc:errors.append(str(exc)[:130]))
            try:
                if k in {'site','app','game','chart','live','prototype'}:
                    p.set_viewport_size(dict(width=390,height=844))
                    p.goto(f'http://127.0.0.1:{args.preview}/preview/{tid}/')
                    p.wait_for_timeout(800)
                    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),'手机超宽'
                    info=check_web(p,k)
                else:
                    p.goto(f'/#task/{tid}')
                    p.wait_for_selector('.art-info')
                    if k=='group':
                        row=p.locator('.s4-siblings')
                        row.locator('button[aria-pressed=false]').click()
                        p.wait_for_selector('.s4-sound')
                        narration=p.locator('.s4-files a[download="script.txt"]')
                        script=p.request.get(narration.get_attribute('href')).body().decode().strip()
                        assert len(script)<=80 and '沿岸观察所' in script
                        row.locator('button').first.click()
                        p.wait_for_selector(".s4-prompt")
                        assert p.locator('.s4-identity input').input_value()=='沿岸观察所'
                        info='同组切换与复用要求'
                    elif k=='image':
                        p.wait_for_function("Array.from(document.querySelectorAll('.art-view img')).some(n=>n.naturalWidth>=800)")
                        info='原图解码与创作记录'
                    else:
                        p.wait_for_selector('.s4-files a')
                        info=check_files(p,k,tid)
                assert info and not errors,errors
                result[k]=dict(id=tid,ok=True,detail=info)
            except Exception as exc:
                result[k]=dict(id=tid,ok=False,detail=(str(exc) or repr(exc))[:240],line=exc.__traceback__.tb_next.tb_lineno if exc.__traceback__.tb_next else exc.__traceback__.tb_lineno,errors=errors)
            print(k,result[k],flush=True)
            for attempt in range(3):
                try:
                    p.screenshot(path=out/(k+'.jpg'),quality=82)
                    break
                except Exception:
                    if attempt==2:
                        raise
                    p.wait_for_timeout(350)
            p.close()
        browser.close()
    (out/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    return all(item['ok'] for item in result.values())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8899)
    parser.add_argument('--preview',type=int,default=8900)
    parser.add_argument('--ids',type=json.loads,default=DEFAULT,help='JSON mapping scenario ids to task ids for this fixture set')
    raise SystemExit(0 if run(parser.parse_args()) else 1)
