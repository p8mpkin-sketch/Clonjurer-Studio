"""Build the offline, sortable HTTP delivery comparison from measured rows."""

import csv
import json
import sys
from html import escape
from pathlib import Path

COLUMNS = [
    ("category", "网站", ""),
    ("new_http", "New 首屏", ""),
    ("browsertrix", "Browsertrix", ""),
    ("gap", "分差", ""),
    ("new_paired", "采集时对照", ""),
    ("source_at_capture", "原站两次访问", ""),
    ("old_http", "旧 HTTP", ""),
    ("new_s", "New 秒", ""),
    ("browsertrix_s", "竞品秒", ""),
    ("new_exact", "New 状态", "/6"),
    ("browsertrix_exact", "竞品状态", "/6"),
]


def actions(site, observations):
    records = [r for r in observations if r["id"] == site["id"]]
    parts = ["<details><summary>操作明细</summary>"]
    for index in range(2):
        parts.append(f"<b>{escape(records[0][f'step_{index + 1}'])}</b>")
        for tool, label in (("new", "New"), ("browsertrix", "Browsertrix")):
            plays = [r for r in records if r["tool"] == tool]
            if len(plays) != 3:
                raise ValueError("Expected three replays per site and tool")
            count = sum(r["match"][index] == "+" for r in plays)
            responses = sum(r["actions"][index] == "+" for r in plays)
            parts.append(f"<div>{label}　响应 {responses}/3 · 一致 {count}/3</div>")
    return "".join(parts) + "</details>"


def cell(r, k, suffix, observations):
    if k == "category":
        return (
            f'<a rel="noreferrer" href="{escape(r["url"])}">{escape(r[k])}</a>'
            + (
                " <span>复核</span>"
                if r.get("focus_six", r["was_behind"]) == "True"
                else ""
            )
            + actions(r, observations)
        )
    value = float(r[k])
    f = (
        f"{value:g}{suffix}"
        if suffix
        else (f"{value:+.2f}" if k in {"gap", "delta_http"} else f"{value:.2f}")
    )
    if k == "new_http":
        return f'<b class="{"low" if value < 98 else ""}">{f}</b>'
    return f


def publish(out):
    with (out / "comparison.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    with (out / "replays.csv").open() as stream:
        observations = list(csv.DictReader(stream))
    stats = json.loads((out / "summary.json").read_text())
    a, b = stats["new"], stats["browsertrix"]
    wins = stats["previous_10"]
    total = stats["all"]
    if len(rows) != 20 or a["checks"] != 120 or b["checks"] != 120:
        raise ValueError("Incomplete comparison")
    previous = stats.get("previous_http")
    columns = COLUMNS.copy()
    focus_label = "上次落后"
    focus_result = f"上次落后的 10 站中，本次有 {wins['count_ge98']} 站达到 98 分。"
    baseline = "历史 HTTP 均分 93.45"
    previous_time = stats["prior"]["seconds"]
    note = "旧 HTTP 列沿用历史原始记录，详情见 CSV。"
    if previous:
        focus_label = "上轮低分"
        focus_result = (
            f"上轮低于 98 分的 6 站中，本次有 {stats['focus_ge98']} 站达到 98 分。"
        )
        previous_time = previous["seconds"]
        baseline = (
            f"上轮 {previous['score']:.3f}　变化 {a['score'] - previous['score']:+.3f}"
        )
        columns.remove(("old_http", "旧 HTTP", ""))
        columns[2:2] = [("previous_http", "上轮首屏", ""), ("delta_http", "较上轮", "")]
        columns.insert(
            columns.index(("new_s", "New 秒", "")) + 1, ("previous_s", "上轮秒", "")
        )
        note = "上轮为此前发布的下载包实测。固定图与 Browsertrix 对照沿用同一批文件，哈希已逐站核对。"
    head = "".join(
        f'<th><button type="button">{name}</button></th>' for k, name, s in columns
    )
    grid = "".join(
        '<tr data-focus="'
        + r.get("focus_six", r["was_behind"])
        + '" data-score="'
        + r["new_http"]
        + '">'
        + "".join(
            f'<td data-sort="{escape(r[k])}">{cell(r, k, s, observations)}</td>'
            for k, name, s in columns
        )
        + "</tr>"
        for r in rows
    )
    styles = """*{box-sizing:border-box}body{background:#eff6ef;color:#183229;font:15px/1.6 system-ui,sans-serif;margin:0}main{max-width:1280px;padding:4vw 3vw 48px;margin:auto}
    h1{letter-spacing:-.04em;font-size:clamp(29px,4vw,52px);line-height:1.17;margin:14px 0}h2{font-size:21px}p{max-width:890px}a{color:#046248;text-underline-offset:4px}header{color:#127053;font-weight:700;letter-spacing:.1em;font-size:13px}
    section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));margin:28px 0;gap:12px}article{padding:20px;background:#fff;border-radius:14px}
    article:first-child{background:#12583f;color:white}article strong{display:block;font-size:34px;font-weight:630;letter-spacing:-1px}
    small{font-size:13px;opacity:.87}button{color:inherit;font:inherit;cursor:pointer;border:0;background:transparent}nav button{border-radius:44px;padding:7px 16px;margin:0 6px 8px 0}
    nav [aria-pressed=true]{background:#174b37;color:white}nav button:hover{box-shadow:inset 0 0 0 1px #307d61}
    .wrap{background:white;overflow:auto;border:1px solid #d4e3d9;border-radius:15px;max-height:78vh}table{width:100%;border-spacing:0;white-space:nowrap;font-variant-numeric:tabular-nums}
    th,td{text-align:right;padding:12px 11px;border-bottom:1px solid #e5eee7}th{position:sticky;top:0;background:#dfede3;font-size:13px;z-index:2}
    th:first-child,td:first-child{text-align:left;padding-left:16px;position:sticky;left:0}th:first-child{z-index:3}td:first-child{background:white}tr:hover td{background:#f4faf2}
    td span{font-size:11px;background:#e6f4e7;color:#24734d;border-radius:6px;padding:2px 5px}th button{padding:0}th[aria-sort=descending] button:after{content:" ↓"}th[aria-sort=ascending] button:after{content:" ↑"} .low{color:#934713}
    details{font-size:12px;color:#465f54;text-align:left;margin-top:4px}summary{cursor:pointer;color:#126345}summary:focus-visible{outline:2px solid #cf8233}details b{display:block;margin-top:8px;color:#183229}
    footer{margin-top:22px;color:#3f574c;font-size:14px}footer a{margin-right:20px}button:focus-visible,a:focus-visible{outline:3px solid #cf8233;outline-offset:3px}
    @media(max-width:620px){main{padding:28px 15px}section{grid-template-columns:1fr 1fr;gap:8px}article{padding:12px;font-size:13px}article strong{font-size:25px}table{font-size:13px}th,td{padding:12px 8px}nav button{padding:6px 10px}}"""
    js = """const list=document.querySelector('tbody'),rows=[...list.rows],buttons=[...document.querySelectorAll('nav button')];
    buttons.forEach((b,i)=>b.onclick=()=>{buttons.forEach(x=>x.setAttribute('aria-pressed',String(b===x)));
      rows.forEach(row=>row.hidden=i===1?row.dataset.focus!=='True':i===2?+row.dataset.score>=98:false);
      document.querySelector('output').value=rows.filter(r=>!r.hidden).length+' 站'});
    document.querySelectorAll('th button').forEach((btn,i)=>btn.onclick=()=>{const el=btn.parentElement,dir=el.getAttribute('aria-sort')==='ascending'?-1:1;
       document.querySelectorAll('th').forEach(th=>th.removeAttribute('aria-sort'));el.setAttribute('aria-sort',dir===1?'ascending':'descending');
       rows.sort((a,b)=>{const x=a.cells[i].dataset.sort,y=b.cells[i].dataset.sort;return dir*(i?Number(x)-Number(y):x.localeCompare(y,'zh'))});list.append(...rows)});"""
    f = lambda values: " / ".join(f"{v:.3f}" for v in values)
    details = ""
    if (out / "gallery.csv").is_file():
        details += '<a href="gallery.csv">目录缩略图</a>'
    if (out / "timings.csv").is_file():
        details += '<a href="timings.csv">冷构建明细</a>'
    if (out / "iterations.csv").is_file():
        details += '<a href="iterations.csv">迭代记录</a>'
    for name, label in [
        ("external.csv", "外部预览"),
        ("motion.csv", "动画采样"),
        ("motion-repeat.csv", "动画重启"),
        ("zip-integrity.csv", "解压核验"),
    ]:
        if (out / name).is_file():
            details += f'<a href="{name}">{label}</a>'
    result = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Clonjurer New · 下载包验收</title><style>{styles}</style>
    <main><header>CLONJURER　/　NEW　　交付验证</header><h1>下载包还原得怎么样？</h1>
    <p>20 个公开动态示例，每份 ZIP 解压后独立启动 3 次。浏览器从本机 HTTP 根路径进入，禁止外部回源。所有分数均保留首屏全图，固定参考页与采集时的画面分列。</p>
    <section><article>固定参考页 · 满分 100<strong>{a["score"]:.3f}</strong><small>{baseline}</small></article>
    <article>采集时对照<strong>{a["paired"]:.3f}</strong><small>同一次访问的原始画面</small></article>
    <article>累计冷构建<strong>{a["seconds"]:.2f} 秒</strong><small>上轮 New {previous_time:.2f} 秒<br>Browsertrix {b["seconds"]:.2f} 秒</small></article>
    <article>交互状态一致<strong>{a["exact"]} / {a["checks"]}</strong><small>Browsertrix {b["exact"]} / {b["checks"]}</small></article></section>
    <h2>逐站结果</h2><p>20 站中有 {total["count_ge98"]} 站达到 98 分。与 Browsertrix 相比，有 {total["wins"]} 站领先、{total["ties"]} 站持平、{total["losses"]} 站落后。{focus_result}点击表头排序，展开操作明细可核对响应和状态。分差按 New 减 Browsertrix 计算。</p>
    <nav aria-label="筛选"><button aria-pressed="true">全部</button><button aria-pressed="false">{focus_label}</button><button aria-pressed="false">低于 98</button><output>20 站</output></nav>
    <div class="wrap" tabindex="0" role="region" aria-label="逐站比较"><table><thead><tr>{head}</tr></thead><tbody>{grid}</tbody></table></div>
    <footer><h2>如何读这份报告</h2><p>固定参考页的三轮分数为 {f(a["rounds"])}。采集时对照的三轮分数为 {f(a["paired_rounds"])}。“原站两次访问”比较固定参考与本次采集的原站首屏，均分为 {stats["source_at_capture"]:.3f}。随机数据、轮播和持续动画都可能改变画面。{note}</p>
    <p>每站验证两个指定操作，状态列按三轮共 6 次统计。时间为各站从冷启动到完成导出的耗时，不含回放。Browsertrix 读取实际 WARC 响应。地图使用同一套本地底图。仅验证本机只读交互版，公网共享仍显示静态快照。</p>
    <a href="comparison.csv">逐站数据</a><a href="replays.csv">回放记录</a><a href="artifacts.csv">文件校验</a><a href="zoom.csv">地图缩放</a>{details}<a href="README.md">测试说明</a></footer></main><script>{js}</script></html>"""
    (out / "index.html").write_text(result)


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
