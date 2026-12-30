"""Build a standalone, non-networked comparison view from reviewed summary CSVs."""

import argparse
import csv
import json
from pathlib import Path


def build(target):
    with (target / "measurements.csv").open() as f:
        rows = list(csv.DictReader(f))
    data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    html = Path(__file__).with_name("compare_view.html").read_text()
    if (target / "zoom.csv").exists():
        html = html.replace(
            "before:'改前',new:'New'",
            "before:'New 本机 ZIP（同一包）',new:'New 隔离归档'",
        )
        html = html.replace(
            "el('tool').onchange=",
            "el('tool').value='browsertrix';el('tool').onchange=",
        )
        html = html.replace(
            "结果仅适用于本次配置及样本。",
            "主测是 New 隔离归档，另列同一 ZIP 的本机 HTTP 回放。地图使用 Leaflet 公开示例和自建伦敦底图。结果仅适用于本次配置及样本。",
        )
        html = html.replace(
            "<h2>全部工具</h2>",
            '<p class="small">可查看 <a href="README.md">测试说明</a>、<a href="measurements.csv">逐站明细</a>、<a href="zoom.csv">地图往返验证</a> 和 <a href="catalog.csv">目录筛选核对</a>。</p><h2>全部工具</h2>',
        )
    if (target / "summary.json").exists():
        info = json.loads((target / "summary.json").read_text())
        current, reference = info["new"], info["browsertrix"]
        with (target / "zoom.csv").open() as f:
            trace = list(csv.DictReader(f))

        def count(tool):
            return sum(x["tool"] == tool and x["passed"] == "True" for x in trace)

        metrics = f"""
        <h2>重复播放核验</h2>
        <p>同一批归档分别打开三次。时间只记一次冷导出，下方逐站矩阵保留第一次播放结果。</p>
        <div class="scroll"><table><thead><tr><th>播放器</th><th>三次首屏均分</th><th>动作响应</th><th>状态匹配</th><th>地图往返</th></tr></thead>
        <tbody><tr class="primary"><td>New 隔离归档</td><td>{current["mean_score"]:.2f}</td><td>{current["responses"]}/120</td><td>{current["matches"]}/120</td><td>{count("new")}/7</td></tr>
        <tr><td>Browsertrix WARC</td><td>{reference["mean_score"]:.2f}</td><td>{reference["responses"]}/120</td><td>{reference["matches"]}/120</td><td>{count("browsertrix")}/7</td></tr></tbody></table></div>
        <p class="small">New 的导出时间在 {info["speedup"]["win"]} 站更短。三次首屏均分逐站比较，New 在 {info["mean_diff"]["win"]} 站更高、{info["mean_diff"]["tie"]} 站持平、{info["mean_diff"]["loss"]} 站更低。<a href="paired.csv">下载配对数据</a></p>"""
        html = html.replace(
            '<div class="pair" id="summary"></div>',
            '<div class="pair" id="summary"></div>' + metrics,
        )
    (target / "index.html").write_text(html.replace("/* RESULTS */[]", data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
