"""Package only the approved sample deliveries for this specific review run."""
from html import escape
import json
import shutil
import sqlite3
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
QA=ROOT/'generated_images/studio4-check'
DIST=ROOT/'dist'
OUT=DIST/'studio4-examples'
SAMPLES=json.loads((ROOT/'static/studio4/examples.json').read_text())
TASKS=json.loads((QA/'checks.json').read_text())
METRICS=json.loads((QA/'metrics.json').read_text())
VERSIONS={'site':'polish','game':'responsive','chart':'polish','prototype':'polish','live':'','app':'polish'}


def build():
    assert len(TASKS)==15 and all(v['ok'] for v in TASKS.values())
    OUT.mkdir(exist_ok=True,parents=True)
    files={}
    cards=[]
    table=[]
    reassess=[]
    for kind,(scene,brief) in SAMPLES.items():
        tid=TASKS[kind]['id']
        stats=METRICS[str(tid)]
        assert stats['scene']==scene and stats['type']==kind
        src=ROOT/'workspaces'/str(tid)
        with sqlite3.connect((ROOT/'cloner.db').as_uri()+'?mode=ro',uri=True) as conn:
            raw,url=conn.execute('SELECT config_json,target_url FROM batch_jobs b JOIN clone_tasks t ON b.id=t.batch_id WHERE t.id=?',(tid,)).fetchone()
        assert json.loads(raw)['studio_specs'][url]['studio']['description']==brief
        if kind in VERSIONS:
            change=VERSIONS[kind]
            content=QA/kind/change if change else src
            old=json.loads((QA/kind/'review.json').read_text())
            new=json.loads((QA/kind/change/'review.json').read_text())
            assert new['score']['score']>=old['score']['score']
            reassess.append(f"| {scene} | {stats['score']} | {old['score']['score']} | {new['score']['score']} | {new['score']['coverage']:.1%} |")
            docs={'index.html':content/'index.html'}
        elif kind=='image':
            docs={'poster.png':src/'cloned_preview.png'}
        else:
            docs={p.name:p for p in (src/'delivery').iterdir() if p.name in (
                'index.html','print.pdf','book.docx','deck.pptx','motion.mp4','script.txt',
                'narration.wav','logo.png','object.glb','storyboard.json','source.json')}
        primary={'image':'poster.png','video':'motion.mp4','audio':'narration.wav'}.get(kind,'index.html')
        assert primary in docs
        for name,path in docs.items():
            assert path.is_file() and not path.is_symlink()
            files[kind+'/'+name]=path
        if kind in VERSIONS:
            cover=kind+'/thumb.png'
            files[cover]=QA/kind/VERSIONS[kind]/'f0.png'
        else:
            cover=kind+'/thumb.webp'
            files[cover]=ROOT/'static/studio4'/(kind+'.webp')
        links=''.join(f'<a href="{kind}/{name}" download>{name}</a>' for name in sorted(docs) if name!=primary)
        cards.append(f'<article><a href="{kind}/{primary}"><img alt="{scene}" src="{cover}"><h2>{scene} <span>{stats["label"]} ↗</span></h2></a><details><summary>原始要求</summary><p>{escape(brief)}</p></details><nav>{links}</nav></article>')
        price='有未定价调用' if stats['unpriced'] else f"¥{stats['cost']:.5f}"
        table.append(f"| {stats['label']} | {scene} #{tid} | {TASKS[kind]['detail']} | {stats['elapsed']:.1f} | {stats['tokens']:,} | {price} |")
    files['portrait/motion.mp4']=ROOT/'workspaces/37/delivery/motion.mp4'
    files['campaign/book.docx']=ROOT/'workspaces/33/delivery/book.docx'
    files['campaign/narration.wav']=ROOT/'workspaces/34/delivery/narration.wav'
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Studio V4 作品册</title>
<style>*{box-sizing:border-box}body{margin:auto;max-width:1320px;padding:5vw;background:#f5fbf7;color:#12372d;font:15px/1.6 system-ui}b{letter-spacing:.15em}h1{letter-spacing:-.04em;font-size:clamp(32px,5vw,64px);margin:.15em 0 .6em}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr));gap:36px 22px}article{min-width:0}img{border-radius:18px;width:100%;height:auto;aspect-ratio:1.6;object-fit:contain;background:#e2efe7}h2{margin:.35em 0;font-size:20px}span{float:right;font-weight:450;font-size:14px;color:#437364}a{color:inherit;text-decoration:none}a:hover{color:#058357;text-decoration:underline}summary{cursor:pointer}nav{display:flex;flex-wrap:wrap;gap:8px;font-size:13px;margin-top:12px;color:#09644b}footer{margin-top:40px;border-top:1px solid #bedbcf;padding-top:24px}</style>
<body><b>CLONJURER STUDIO　/　V4</b><h1>十四种创作，一本作品册</h1><main>""" + ''.join(cards) + """</main><footer>更多实测作品<nav><a href="portrait/motion.mp4">周日朗读会 · 竖屏短片</a><a href="campaign/book.docx">沿岸观察所 · 志愿者手册</a><a href="campaign/narration.wav">沿岸观察所 · 旁白</a></nav></footer></body></html>"""
    (OUT/'index.html').write_text(html)
    with zipfile.ZipFile(DIST/'studio4-examples.zip','w',zipfile.ZIP_DEFLATED) as z:
        z.write(OUT/'index.html','index.html')
        for rel,path in files.items():
            dest=OUT/rel
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(path,dest)
            z.write(dest,rel)
    with zipfile.ZipFile(DIST/'studio4-examples.zip') as z:
        assert z.testzip() is None
    report="""# Studio V4 真实样例验收

运行范围为本机 New。14 类的具体功能和组合创作共 15 项通过。174 个场景逐项检查了场景指令、类型映射和计划接口，未逐场景付费出片。

| 类型 | 样例与任务 | 实测范围 | 生成秒数 | 返回 Token | 估算费用 |
| --- | --- | --- | ---: | ---: | ---: |
""" + '\n'.join(table) + """

表中用量是对应任务的模型流水，含该次生成内部的修复，不含其他复测任务和独立复核。调用成本按本机配置估算，无法代表服务商结算。任务 #14 至 #37 的流水合计 """+f"{sum(v['tokens'] for v in METRICS.values()):,}"+""" Token。逐任务记录见同目录 metrics.json。图像和品牌任务含未定价的生图调用。额外的视觉复核及修改单独保存在各案例子目录，不能与原始任务费用混计。

## 网页独立复核

评分沿用 req-fit-v2，目标 85。复核补充了真实手机操作的截图，没有改动数据库中的原始成绩。下表最后两列取作品册收录的版本，未把功能测试通过换算为视觉分。

| 样例 | 原任务 | 补充证据后 | 作品册复核 | 清单覆盖率 |
| --- | ---: | ---: | ---: | ---: |
""" + '\n'.join(reassess) + """

网页类仍有六例未达 85 分。初版的交互截图遗漏了中间状态，复核后的分数上升包括补充证据的影响，不能直接归因于生成模型优化。原任务页和数据库保留初始结果与评分。

作品册收录了单独修订的案例。菜单、待办、图表和预约原型分别手工微调了插画衔接、完成态对比度、柱形高光和桌面排版。游戏选用 AI 调整的响应式版本，温度尺保留原版。所有修订仅进入作品册，不能视为引擎一次生成的成绩。

补测覆盖键盘翻牌、错配翻回、按 R 重开、超量程仍显示换算值、非法输入和复位。各版本下的 review.json 分别记录复核结果。额外独立复核与 AI 修改成功返回的用量合计 298,337 Token，不含未返回用量的失败尝试和未能计量的请求。不能把该数字或任务流水等同于最终账单。

## 其他验收

- 69 项专项自动化测试通过，覆盖路由、API 契约、工作区权限、提交去重、交互探测与生成回归。
- 11 种界面宽度为 320 至 1440 像素，额外复查 5 个手机端媒体和文档任务页。
- 计划预览未调用模型，174 个场景的 API 响应逐一核对，详见 catalog-check.json。模型实际生成的样本范围见上表。

## 问题和复测

- 早期 3D 和 WebGL 因额外几何库依赖失败，改用顶点色并复测 GLB、预览和动画。机器人补查被完全包裹的零件。
- 6 页演示首次实际为 7 页，已增加封面计数约束和重试。复测 PPTX 和 PDF 均为 6 页。
- 组合创作以「沿岸观察所」为题。首次旁白超过 80 字，复测 #33、#34 手册与旁白同组，旁白含标点 45 字。已验证切换和复用。
- 竖屏短片 #37 的视频流为 H.264，720×1280，6 秒，三幕。重复同一提交编号返回同一任务。
- 断网 Linux amd64 镜像通过启动、健康、目录、计划、中文旁白、文档、演示、三维模型、WebGL 和 MP4 渲染。没有在用户的生产服务器上执行安装。
"""
    (QA/'验收报告.md').write_text(report)
    print(len(files),len(cards))


if __name__=='__main__':
    build()
