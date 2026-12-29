"""Render a local, portable-with-workspace evidence index. No server or CDN."""

from html import escape
import json
from pathlib import Path
import os
from urllib.parse import quote

from tools.studio4_campaign import RUN, TYPES, WEB


def esc(v):
    return escape(str(v or "—"))


def link(path):
    return quote(os.path.relpath(path, RUN))


def card(row):
    s = row["selected"] or {}
    done = s.get("status") == "completed"
    professional = row["kind"] in ("video", "model") and s.get("renderer") != "fal"
    group = (
        "pass"
        if done and not s.get("issues")
        else "blocked"
        if professional
        else "review"
        if done
        else "waiting"
    )
    original = row["kind"] in WEB and row["baseline"]
    img = ""
    jumps = ""
    if done and s.get("zip"):
        bundle = Path(s["zip"])
        src = bundle.parent.parent / "workspaces" / str(s["id"]) / "cloned_preview.png"
        img = f'<a href="{link(src)}" target="_blank"><img loading="lazy" src="{link(src)}" alt="{esc(row["scene"])}"></a>'
        jumps = f'<a href="{link(bundle)}">查看 ZIP</a>'
        if (src.parent / "gen_mobile.png").is_file():
            jumps += f'<a target="_blank" href="{link(src.parent / "gen_mobile.png")}">手机截图</a>'
        if s.get("port", 8899) == 8899:
            jumps += f'<a target="_blank" href="http://127.0.0.1:8899/#task/{int(s["id"])}">任务 #{int(s["id"])}</a>'
    source = s.get("content_review", {}).get("review", {}).get("evidence") or s.get("evidence") or ""
    if s.get("browser"):
        source += " · " + " / ".join(f"{t['width']}px {len(t['passed'])} 项通过" for t in s["browser"])
    if s.get("actions"):
        source += " · 操作抽测 " + " / ".join(
            f"{t['width']}px " + ("「" + t["response"] + "」有变化" if t.get("response") else "未确认")
            for t in s["actions"]
        )
    if s.get("followup"):
        source += " · 专项复测（不改原分） " + " / ".join(
            f"{t['width']}px " + ("，".join(t['errors']) or t.get("observed", "未确认"))
            for t in s["followup"]
        )
    for n, step in enumerate(s.get("flow_replay", {}).get("steps", []), start=1):
        shot = RUN / "flow-evidence" / s["sha256"] / f"flow{n-1}.png"
        if shot.is_file():
            jumps += f'<a target="_blank" href="{link(shot)}">{esc(step["label"])}</a>'
    subtitle = {"pass": "自动检查通过", "blocked": "待 fal 实测", "review": "需复核", "waiting": "未完成"}[
        group
    ]
    summary = " · ".join([str(s.get("model") or row["kind"]), str(s.get("elapsed") or "—") + " 秒"])
    if s.get("score") is not None:
        summary += f" · {s['score']} 分"
    history = []
    for a in row["attempts"]:
        state = {
            "completed": "已生成",
            "failed": "生成中断",
            "running": "生成中",
            "pending": "排队中",
            "blocked": "缺少配置",
        }.get(a.get("status"), "待核对")
        details = "，".join(a.get("issues") or [])
        if len(details) > 180:
            details = details[:180] + "…"
        jumps_for_attempt = ""
        if a.get("zip") and a.get("id"):
            bundle = Path(a["zip"])
            preview = bundle.parent.parent / "workspaces" / str(a["id"]) / "cloned_preview.png"
            if preview.is_file():
                jumps_for_attempt += f' · <a target="_blank" href="{link(preview)}">看图</a>'
            jumps_for_attempt += f' · <a href="{link(bundle)}">ZIP #{int(a["id"])}</a>'
        for sample in a.get("targeted", []):
            verdict = "未通过" if sample["errors"] else "通过"
            jumps_for_attempt += f'<div>专项回放 {int(sample["width"])}px · {verdict}'
            for step in sample["steps"]:
                image = RUN / "targeted" / a["sha256"] / Path(step["image"]).name
                if image.is_file():
                    jumps_for_attempt += f' · <a href="{link(image)}" target="_blank">{esc(step["label"])}</a>'
            jumps_for_attempt += '</div>'
        history.append(
            f"<li>第 {a['attempt']} 轮 · {state} · {esc(a.get('score'))} {esc(details) if details else ''}{jumps_for_attempt}</li>"
        )
    return f"""<article data-group="{group}" data-original="{int(original)}" data-type="{row["kind"]}">
    <div class="pic">{img}</div><div class="info"><small>{esc(TYPES[row["kind"]][0])} · {esc(row["key"])}</small>
    <h2>{esc(row["scene"])}<em>{subtitle}</em></h2><p>{esc(summary)}</p>
    <p class="reason">{esc("，".join(s.get("issues", []))) if s.get("issues") else esc(s.get("evidence"))}</p>
    <nav>{jumps}</nav>
    <details><summary>要求、依据与历次结果</summary><p>{esc(row.get("prompt") or s.get("prompt"))}</p><p>{esc(source)}</p>
    <ul>{"".join(history)}</ul></details></div></article>"""


def render(rows):
    total = sum(
        r["key"] != "sound-extra" and bool(r.get("selected")) and not r["selected"]["issues"] for r in rows
    )
    options = "".join(f'<option value="{k}">{esc(v[0])}</option>' for k, v in TYPES.items())
    page = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Clonjurer Studio · V4 验收</title><style>
*{box-sizing:border-box}body{margin:0;color:#17352d;background:#f4faf6;font:15px/1.56 system-ui,sans-serif}
main{max-width:1320px;margin:auto;padding:42px 4%}header{border-top:3px solid #23694f;padding:18px 0 26px}
small,summary{font-size:13px;color:#386452}h1,h2,p,ul{margin:6px 0}
h1{font-weight:600;font-size:clamp(27px,4vw,50px);letter-spacing:-.045em}h2{font-size:21px;line-height:1.55}
strong{font-size:24px;color:#0e704c}p,li{font-size:14px;color:#456258;overflow-wrap:anywhere}
form,nav{display:flex;gap:12px;align-items:center;flex-wrap:wrap}form{padding:0 0 18px}
select,input{background:white;border:1px solid #bcdacf;color:#153a2b;border-radius:10px;padding:10px;font:inherit;max-width:100%}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:16px;align-items:start}
article{border:1px solid #d9e9df;border-radius:14px;overflow:hidden;background:white}
.pic{background:#edf4ef;height:214px;border-bottom:1px solid #e4eee8}
img{display:block;width:100%;height:100%;object-fit:contain;object-position:center}
.info{padding:16px 20px}em{float:right;font:500 13px/2 system-ui;color:#8a4512}
[data-group=pass] em{color:#087149}.reason{min-height:40px}
a{color:#00634c;text-underline-offset:4px}nav{margin:10px 0 16px;font-size:14px}
details{border-top:1px solid #edf4ef;padding:10px 0 0}summary{cursor:pointer}
</style><main><header><small>CLONJURER STUDIO　/　V4　·　本地验收</small>
<h1>逐项查看生成结果</h1><strong>COUNT / 174 项通过自动检查</strong>
<p>六个原始网页案例独立回放。网页达标线为 85 分。视频和 3D 的本地对照保留供检查，专业模型须有 fal 回执。Sound 配乐单列。</p>
<p><a href="REPORT.md">验收说明</a>　<a href="inventory.json">原始记录与用量</a>RETEST</p></header>
<form onsubmit="return false"><select aria-label="筛选状态" id="state"><option value="">全部记录</option><option value="fixed">六个原始网页</option>
<option value="pass">自动检查通过</option><option value="review">需复核</option><option value="blocked">待 fal 实测</option><option value="waiting">未完成</option></select>
<select aria-label="筛选类型" id="kind"><option value="">所有类型</option>OPTIONS</select><input id="query" type="search" placeholder="搜索场景或任务编号" aria-label="搜索"><output></output></form>
<section>ROWS</section></main>
<script>
const form=document.querySelector('form');
function filter(){
 const k=form.querySelector('#kind').value,s=form.querySelector('#state').value,q=form.querySelector('#query').value.trim().toLowerCase();
 let n=0;
 for(const a of document.querySelectorAll('article')){
  const ok=(!k||a.dataset.type===k)&&(!s||(s==='fixed'?a.dataset.original==='1':a.dataset.group===s))&&a.textContent.toLowerCase().includes(q);
  a.hidden=!ok;if(ok)n++;
 }
 document.querySelector('output').textContent=n+' 条记录';
}
form.oninput=filter;filter();
</script></html>"""
    (RUN / "index.html").write_text(
        page.replace("COUNT", str(total))
        .replace("RETEST", '　<a href="RETEST.md">本轮复测结论</a>　<a href="retest.csv">逐项对比 CSV</a>' if (RUN / "RETEST.md").exists() else "")
        .replace("OPTIONS", options)
        .replace("ROWS", "".join(card(row) for row in rows))
    )


if __name__ == "__main__":
    render(json.loads((RUN / "inventory.json").read_text())["rows"])
