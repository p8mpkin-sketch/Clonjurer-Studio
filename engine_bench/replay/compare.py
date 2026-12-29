"""Compare paired replays. Never drop failed or unmatched cases silently."""

import argparse
import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import mean, median
from urllib.parse import urlsplit


def fmt(n):
    if n is None:
        return "—"
    return str(Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def report(first, second):
    a, b = first["runs"], second["runs"]
    if not a or len(a) != len(b):
        raise ValueError("样本数量不同或没有样本")
    if (
        first["config"] != second["config"]
        or first["interaction_check"] != second["interaction_check"]
    ):
        raise ValueError("引擎参数不一致")
    if any(x["url"] != y["url"] or x["sha256"] != y["sha256"] for x, y in zip(a, b)):
        raise ValueError("快照或顺序不同，无法配对")
    if len({x["url"] for x in a}) != len(a):
        raise ValueError("有重复站点")

    def good(r):
        return r["status"] == "completed" and r["zip_ok"] and not r["blocked"]

    pairs = [(x, y) for x, y in zip(a, b) if good(x) and good(y)]
    lines = [
        "# 静态文档首页配对结果",
        "",
        f"两版均成功交付且未受阻的页面共 {len(pairs)} / {len(a)}。耗时、调用和交付统计包含全部样本。质量均值只纳入两侧都有分数的有效配对。",
        "",
        "| 指标 | 原始提交 | V2 |",
        "|---|---:|---:|",
    ]

    def row(name, values):
        lines.append(f"| {name} | {values[0]} | {values[1]} |")

    row("交付有效 ZIP", [sum(good(r) for r in runs) for runs in (a, b)])
    for field, title in [("score", "引擎还原度"), ("pixel_match", "整页 RGB 一致度")]:
        valid = [
            (x[field], y[field])
            for x, y in pairs
            if x.get(field) is not None and y.get(field) is not None
        ]
        row(
            f"{title}（{len(valid)} 对）",
            [fmt(mean(t[i] for t in valid)) if valid else "—" for i in (0, 1)],
        )
    times = [[r["seconds"] for r in runs] for runs in (a, b)]
    for func, label in [
        (sum, "总耗时"),
        (mean, "平均"),
        (median, "中位数"),
        (lambda t: sorted(t)[math.ceil(len(t) * 0.95) - 1], "P95"),
    ]:
        row(f"{label}（秒）", [fmt(func(t)) for t in times])
    for key, title in [
        ("assets", "交付资源数"),
        ("calls", "模型调用"),
        ("tokens", "记录的 Token"),
    ]:
        row(title, [sum((r.get(key) or 0) for r in runs) for runs in (a, b)])
    lines.extend(
        [
            "",
            "## 逐站结果",
            "",
            "| 站点 | 原始还原度 | V2 还原度 | 原始耗时（秒） | V2 耗时（秒） | 原始 RGB | V2 RGB |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for x, y in zip(a, b):
        name = urlsplit(x["url"]).netloc
        row_values = [
            fmt(r[k]) for k in ("score", "seconds", "pixel_match") for r in (x, y)
        ]
        flag = "" if good(x) and good(y) else " ⚠"
        lines.append("| " + name + flag + " | " + " | ".join(row_values) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("new", type=Path)
    args = parser.parse_args()
    print(
        report(json.loads(args.base.read_text()), json.loads(args.new.read_text())),
        end="",
    )
