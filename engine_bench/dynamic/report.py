"""Aggregate the paired dynamic benchmark without copying page content or credentials."""

import argparse
import csv
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

from run import SITES, save

BATCHES = {
    "original": ("trials/base", "原版"),
    "v2": ("trials/v2", "V2 初测"),
    "pilot": ("trials/tuned", "低分复测"),
    "grid": ("final/tuned", "滚动与搜索复测"),
    "release": ("release/tuned", "优化后全量"),
    "quick": ("quick/tuned", "短补丁复测"),
    "delivery": ("delivery/tuned", "V2 最终全量"),
}
LABELS = {
    "no_gain": "未采用",
    "strategy": "策略跳过",
    "threshold": "已达标",
    "error": "失败",
    "retained": "采用",
}
RATE = "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/"
CST = timezone(timedelta(hours=8))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def money(units):
    return f"{Decimal(units) / 100000000:.8f}"


def unit_cost(u):
    # Integer hundred-millionths of CNY, Flash off-peak. No rounding per call.
    hit, miss, out = (
        u["prompt_cache_hit_tokens"],
        u["prompt_cache_miss_tokens"],
        u["completion_tokens"],
    )
    if hit + miss != u["prompt_tokens"] or hit + miss + out != u["total_tokens"]:
        raise ValueError("Inconsistent provider usage")
    return 2 * hit + 100 * miss + 400 * out


def actions(work):
    d = read(work / "actions.json")
    if d["status"] != "ok" or len(d["steps"]) != 2:
        raise ValueError(f"Incomplete action evidence at {work}")
    return [
        {k: a[k] for k in ("name", "ok", "reason", "state") if k in a}
        for a in d["steps"]
    ]


def load(run, stage, work, reference):
    d = read(work / "result.json")
    if (
        d["url"] != SITES[d["id"]]["url"]
        or d["status"] != "completed"
        or not d["zip_ok"]
        or d["blocked"]
    ):
        raise ValueError(f"Invalid delivery at {work}")
    steps = actions(work)
    if [a["name"] for a in steps] != [a["name"] for a in reference]:
        raise ValueError("Different action definitions")
    start = datetime.fromisoformat(d["started"]).astimezone(CST)
    end = start + timedelta(seconds=d["seconds"])
    if d["usage"] and (
        d["model"] != "deepseek-flash" or start.hour < 18 or start.date() != end.date()
    ):
        raise ValueError("Recheck model and time-of-day tariff")
    units = sum(unit_cost(u) for u in d["usage"])
    if d.get("ai") not in LABELS or (
        d["ai"] not in ("threshold", "strategy") and not d["usage"]
    ):
        raise ValueError("Unavailable usage cannot be counted as zero")
    return dict(
        batch=run,
        stage=stage,
        **{
            k: d[k]
            for k in (
                "id",
                "url",
                "category",
                "started",
                "status",
                "zip_ok",
                "visible_score",
                "seconds",
                "pattern",
                "ai",
                "model",
                "usage",
                "config",
            )
        },
        steps=steps,
        passed=sum(a["ok"] for a in steps),
        calls=len(d["usage"]),
        tokens=sum(u["total_tokens"] for u in d["usage"]),
        units=units,
        estimated_cny=money(units),
        runtime=d.get("runtime_trial"),
        ai_seconds=d["stage_times"].get("AI视觉修复", 0),
        repair=d.get("repair"),
    )


def totals(rows):
    rows = list(rows)

    def add(key):
        return sum(x[key] for x in rows)

    mean = sum(Decimal(str(x["visible_score"])) for x in rows) / len(rows)
    return dict(
        n=len(rows),
        mean_score=str(mean.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)),
        passed=add("passed"),
        sites_passing_both=sum(x["passed"] == 2 for x in rows),
        seconds=round(add("seconds"), 3),
        median_seconds=round(median(x["seconds"] for x in rows), 4),
        calls=add("calls"),
        tokens=add("tokens"),
        estimated_cny=money(add("units")),
    )


def main(root, dest):
    dest.mkdir(parents=True, exist_ok=True)
    ref = {i: actions(root / "trials/source" / str(i)) for i in SITES}
    if not all(a["ok"] for pair in ref.values() for a in pair):
        raise ValueError("Source control failed")
    runs = {}
    for name, (folder, caption) in BATCHES.items():
        if not (root / folder).exists():
            continue
        runs[name] = {
            i: load(name, caption, root / folder / str(i), ref[i])
            for i in SITES
            if (root / folder / str(i)).exists()
        }
    required = set(SITES)
    for batch in ["original", "v2", "delivery"]:
        if set(runs.get(batch, {})) != required:
            raise ValueError(f"Missing sites in {batch}")
    if "quick" in runs and set(runs["quick"]) != {
        n for n, r in runs["release"].items() if r["calls"]
    }:
        raise ValueError("Rerun every site that used AI")
    history = [x for batch in runs.values() for x in batch.values()]
    latest = runs["delivery"]
    summary = {k: totals(v.values()) for k, v in runs.items()}
    summary["all"] = totals(history)
    save(
        dest / "metrics.json",
        dict(
            original_revision="8f94ab5021998b65326939a3885052673e3763c6",
            tariff=dict(
                url=RATE,
                cache_hit_cny_per_million=0.02,
                cache_miss_cny_per_million=1,
                output_cny_per_million=4,
            ),
            reference=ref,
            summary=summary,
            latest_batch={k: x["batch"] for k, x in latest.items()},
            measurements=history,
        ),
    )
    with (dest / "measurements.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            [
                "批次",
                "站号",
                "类别",
                "网址",
                "启动时间 UTC",
                "最新",
                "还原度",
                "通过数",
                "操作一",
                "结果一",
                "操作二",
                "结果二",
                "秒",
                "AI",
                "调用数",
                "输入命中",
                "输入未命中",
                "输出",
                "总 Token",
                "估算人民币",
            ]
        )
        for r in history:
            writer.writerow(
                [
                    r["stage"],
                    r["id"],
                    r["category"],
                    r["url"],
                    r["started"],
                    int(latest[r["id"]] is r),
                    r["visible_score"],
                    r["passed"],
                    *[
                        v
                        for a in r["steps"]
                        for v in (a["name"], a.get("reason", "通过"))
                    ],
                    r["seconds"],
                    LABELS[r["ai"]],
                    r["calls"],
                    *[
                        sum(u[k] for u in r["usage"])
                        for k in [
                            "prompt_cache_hit_tokens",
                            "prompt_cache_miss_tokens",
                            "completion_tokens",
                        ]
                    ],
                    r["tokens"],
                    r["estimated_cny"],
                ]
            )
    lines = [
        "# 20 站动态页面逐站对照",
        "",
        "[核心结论与遗留问题](README.md) · [固定参考截图交叉复核](CROSSCHECK.md) · [全部运行明细](measurements.csv)",
        "",
        "以实际交付页计分。每站在原站和离线页各执行两个动作。金额按 [DeepSeek 官方费率]("
        + RATE
        + ") 和响应返回的用量折算，单位为人民币，未取得逐笔扣款。",
        "",
        "| 批次 | 站数 | 还原度均值 | 通过动作 | 两项全过的站 | 累计秒 | 中位秒 | AI 调用 | Token | 估算费用 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k in runs:
        title = BATCHES[k][1]
        s = summary[k]
        lines.append(
            f"| {title} | {s['n']} | {s['mean_score']} | {s['passed']}/{s['n'] * 2} | {s['sites_passing_both']} | {s['seconds']:.3f} | {s['median_seconds']:.3f} | {s['calls']} | {s['tokens']:,} | {s['estimated_cny']} |"
        )
    s = summary["all"]
    lines.extend(
        [
            "",
            f"总计实际运行 {s['n']} 次克隆，{s['calls']} 次有用量回执的模型调用，共 {s['tokens']:,} Token，估算 ¥{s['estimated_cny']}。总计包含失败重试和所有中间批次。最新列仅取最后一次完整运行的结果，不逐站挑选最高分。",
            "",
            "## 页面和交互",
            "",
            "三列依次为原版、V2 初测和最新复测。每格为还原度和通过数，最后一列的 ✓ 或 × 对应最新动作结果。",
            "",
            "| 页面 | 原版 | V2 初测 | 最新 | 验证动作 |",
            "|---|---:|---:|---:|---|",
        ]
    )
    groups = [runs["original"], runs["v2"], latest]

    def site(n):
        url = SITES[n]["url"]
        return f"[{urlsplit(url).netloc}]({url}) · {SITES[n]['category']}"

    for n in SITES:
        scores = " | ".join(
            f"{g[n]['visible_score']:.1f} · {g[n]['passed']}/2" for g in groups
        )
        checks = "、".join(
            ("✓ " if a["ok"] else "× ") + a["name"] for a in latest[n]["steps"]
        )
        lines.append(f"| {site(n)} | {scores} | {checks} |")
    lines.extend(
        [
            "",
            "## 耗时和模型开销",
            "",
            "每格依次为引擎耗时（秒）、实测 Token 和估算金额（人民币）。模型开关均打开，未触发调用的站点记 0。",
            "",
            "| 页面 | 原版 | V2 初测 | 最新 | 最新修复 |",
            "|---|---:|---:|---:|---|",
        ]
    )
    for n in SITES:
        metrics = " | ".join(
            f"{x['seconds']:.3f} · {x['tokens']:,} · {x['estimated_cny'] if x['calls'] else '0'}"
            for x in (g[n] for g in groups)
        )
        lines.append(f"| {site(n)} | {metrics} | {LABELS[latest[n]['ai']]} |")
    lines.extend(
        [
            "",
            "[方法与限制](README.md) · [全部运行明细](measurements.csv) · [动作证据与逐次模型用量](metrics.json)",
            "",
        ]
    )
    (dest / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[6:15]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    main(args.root, args.dest)
