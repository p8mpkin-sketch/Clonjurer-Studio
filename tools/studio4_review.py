"""Optional paid second opinion for the six published web fixtures. Never overwrites task scores."""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

from core import llm_usage
from core.browser_pool import SyncBrowserPool
from core.uir import codegen, llm, probe
from tools.check_studio4_cases import DEFAULT, check_web, ROOT


def assess(kind,repair=False,art_direct=False,prepared=False):
    tid=DEFAULT[kind]
    pool=SyncBrowserPool.instance(2)
    out=ROOT/'generated_images/studio4-check'/kind
    out.mkdir(exist_ok=True,parents=True)
    source=ROOT/'workspaces'/str(tid)
    cases=json.loads((ROOT/'static/studio4/examples.json').read_text())
    brief=json.loads((source/'brief.json').read_text())
    html=(source/'index.html').read_text()
    repair_usage={}
    try:
        if prepared:
            out=out/'polish'
            source=out
            html=(out/'index.html').read_text()
        elif repair:
            prior=json.loads((out/'review.json').read_text())
            problems=[prior['review']['design_comment']]+[i['problem']+' '+i['fix'] for i in prior['review']['issues']]
            problems.append("请保留现有文案、正确的逻辑、可访问性、DOM id 与 class。按实际设计问题精修，桌面及手机交互都要能直接操作。优先局部 CSS 和 SVG 补丁，不增加多余装饰和功能。")
            problems.append("这次只修正样式。请仅在样式表末尾追加精确覆盖规则，保留全部脚本和 HTML 结构。对比修复前后视觉层次。")
            if art_direct:
                problems = {
                    'prototype': ["同时适配桌面端和移动端，.app 取消 --w 对桌面的宽度限制，桌面上正文约 920px，课程、时段卡各自使用两列等宽网格，放大两种不同陶艺造型的插画、提升文字对比度，确认与凭证步骤有独立层次。手机仍然全宽并充分利用中间空间。选中课程或时段后保留高亮状态直至点击下一步。去掉两处160ms定时跳步并让选课后的 nextBtn 可用。不要替换已有 DOM、ID 或类名，请给出精确小范围补丁。"],
                    'game': ["精修桌面和手机适配。落日色海湾、细腻海浪压纹和原创线描卡背，翻开时确保动物足够清楚，桌面八张卡片及主要操作须在 900px 高的首屏内，手机两列四行，卡背图案一致。保留原有逻辑、ID 和类名。只追加 CSS 补丁。"]
                }[kind]
            shot=out/'f0.png'
            out=out/'responsive' if art_direct else out/('layout' if (out/'refined').exists() else 'refined')
            out.mkdir(exist_ok=True)
            html,meta=codegen.repair_page(llm.resolve_ai_cfg(),cases[kind][1],brief,html,problems,time.monotonic()+120,shot=shot)
            repair_usage=meta['usage']
            (out/'repair_usage.json').write_text(json.dumps(repair_usage))
            (out/'index.html').write_text(html)
            source=out
        rep=probe.inspect_page(pool,source/'index.html',out,dict(width=1440,height=900),out/'full.png')
        steps=[]
        def evidence(page,label):
            key=f'proof{len(steps)}'
            path=out/(key+'.png')
            page.screenshot(path=str(path))
            rep['shots'][key]=str(path)
            steps.append(dict(key=key,label=label))
        with pool.context(viewport=dict(width=390,height=844)) as ctx:
            page=ctx.new_page()
            if repair or prepared:
                page.route('**/*',lambda r: r.fulfill(body=html,content_type='text/html; charset=utf-8')
                           if r.request.url=='https://studio.invalid/' else r.abort())
                page.goto('https://studio.invalid/')
            else:
                page.goto(f'http://127.0.0.1:8900/preview/{tid}/')
            page.wait_for_timeout(800)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),'手机超宽'
            verified=check_web(page,kind,evidence)
        rep['steps']=(steps+rep.get('steps',[]))[:4]
        cfg=llm.resolve_ai_cfg(role="judge") or llm.resolve_ai_cfg()
        usage={}
        verdict=codegen.review(cfg,cases[kind][1],brief,rep,(source/'index.html').read_text(),
                               time.monotonic()+95,usage)
        score=codegen.score(brief,verdict,rep)
        record=dict(id=tid,repair_tokens=llm_usage.tokens_of(repair_usage),assertions=verified,review=verdict,score=score,model=cfg["model"],
                    reported_tokens=llm_usage.tokens_of(usage))
        (out/'review.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
        print(kind,verdict['mode'],score['score'],score['coverage'],score['design'],flush=True)
    finally:
        pool._teardown_thread_browser()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--review',action='store_true',required=True)
    cli.add_argument('--prepared',action='store_true')
    cli.add_argument('--art-direct',action='store_true')
    cli.add_argument('--repair',action='store_true')
    cli.add_argument('kinds',nargs='*',default=['site','app','game','live','chart','prototype'])
    args=cli.parse_args()
    with ThreadPoolExecutor(2) as ex:
        futures=[ex.submit(assess,k,args.repair,args.art_direct,args.prepared) for k in args.kinds]
        for f in futures:
            f.result()
