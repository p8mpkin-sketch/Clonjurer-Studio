"""Same-source scoring of new, baseline and third-party archives. Exclude unavailable checks."""

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from statistics import mean, median

import numpy as np
from interaction import ACTIONS
from PIL import Image
from run import SITES

TOOLS = [
    "before",
    "new",
    "monolith",
    "scraper",
    "puppeteer",
    "singlefile",
    "maxweb",
    "httrack",
    "embedding",
    "browsertrix",
    "archivebox",
]
LABELS = [
    "改前",
    "New",
    "Monolith",
    "website-scraper",
    "含 Puppeteer",
    "SingleFile",
    "MaxWeb",
    "HTTrack",
    "webEmbedding",
    "Browsertrix",
    "ArchiveBox",
]


def read(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def step_flags(check, src):
    return "".join(
        "+" if a.get("ok") and i < len(src) and src[i].get("ok") else "-"
        for i, a in enumerate(check)
    )


def record(base, tool, n, *, root=None):
    source = base / "source" / str(n)
    job = (root or base) / tool / str(n)
    reference = read(source / "checks.json")
    info = read(job / "result.json")
    observed = read(job / "checks.json")
    if tool == "source" and observed:
        info = {"status": "ok"}
    rec = {
        "id": n,
        "category": SITES[n]["category"],
        "url": SITES[n]["url"],
        "tool": tool,
        "export": info.get("status", "pending"),
        "seconds": info.get("seconds", ""),
        "replay": observed.get("status", "unmeasured"),
        "score": "",
        "changed_pct": "",
        "actions": "",
        "exact": "",
        "pass_count": "",
        "match": "",
        "step_1": ACTIONS[n][0][0],
        "step_2": ACTIONS[n][1][0],
    }
    if (
        tool == "maxweb"
        and (job / "log").exists()
        and "private/local network" in (job / "log").read_text(errors="replace")
    ):
        rec["export"] = "environment"
    if rec["export"] != "ok" or rec["replay"] != "ok":
        return rec
    ref = source / "fold.png"
    shot = job / "fold.png"
    if not ref.exists() or not shot.exists():
        raise ValueError("Missing image")
    from core.clone.support import compute_visual_similarity

    s = compute_visual_similarity(ref, shot)
    with Image.open(ref) as a, Image.open(shot) as b:
        delta = np.abs(
            np.asarray(a.convert("RGB"), dtype=np.int16)
            - np.asarray(b.convert("RGB"), dtype=np.int16)
        )
    rec["changed_pct"] = round(100 * float((delta.max(axis=2) > 16).mean()), 3)
    rec["score"] = round(s["score"], 2)
    steps = observed["steps"]
    expected = reference["steps"]
    if (
        len(expected) != len(ACTIONS[n])
        or not all(a.get("ok") for a in expected)
        or [a["name"] for a in steps] != [a["name"] for a in expected]
    ):
        raise ValueError(f"invalid source {n}")
    rec["actions"] = step_flags(steps, expected)
    rec["pass_count"] = rec["actions"].count("+")
    rec["match"] = "".join(
        "+" if a.get("ok") and a.get("state") == b["state"] else "-"
        for a, b in zip(steps, expected)
    )
    rec["exact"] = rec["match"].count("+")
    return rec


def summary(selected):
    valid = [r for r in selected if r["pass_count"] != ""]
    seconds = [r["seconds"] for r in selected if r["export"] == "ok"]
    if not valid:
        return [len(seconds), 0, "—", "—", "—", "—", "—", "—"]
    return [
        len(seconds),
        len(valid),
        round(median(seconds), 2),
        round(sum(seconds), 2),
        round(mean(r["score"] for r in valid), 2),
        f"{sum(r['pass_count'] for r in valid)}/{len(valid) * 2}",
        sum(r["pass_count"] == 2 for r in valid),
        sum(r["exact"] for r in valid),
    ]


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def followups(base, target):
    if (base / "facets/new/12/checks.json").is_file():
        write_csv(
            target / "facets.csv", [record(base, "new", 12, root=base / "facets")]
        )
    paired = base / "paired"
    if paired.is_dir():
        rows = []
        for n in SITES:
            if not any(
                (paired / t / str(n) / "result.json").exists()
                for t in ("before", "new")
            ):
                continue
            pair = [record(base, t, n, root=paired) for t in ("before", "new")]
            if any(
                r["export"] == "pending"
                or (r["export"] == "ok" and r["replay"] == "unmeasured")
                for r in pair
            ):
                raise ValueError(f"Incomplete paired run at {n}")
            rows.extend(pair)
        if rows:
            write_csv(target / "paired.csv", rows)
            for t in ("before", "new"):
                print("paired", t, *summary([r for r in rows if r["tool"] == t]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--target", type=Path)
    p.add_argument("--require-complete", action="store_true")
    p.add_argument("--followups-only", action="store_true")
    args = p.parse_args()
    base = args.out.resolve()
    os.environ["CLONER_DATA_DIR"] = str(base / "report-state")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    target = args.target or base
    target.mkdir(exist_ok=True, parents=True)
    if args.followups_only:
        followups(base, target)
        return
    archive_player = (base / "archive-mode").is_file()
    names_for_run = (
        (["本机 ZIP（同一包）", "New 隔离归档"] + LABELS[2:])
        if archive_player
        else LABELS
    )
    rows = []
    for t, label in zip(TOOLS, names_for_run):
        selected = [record(base, t, n) for n in SITES]
        rows.extend(selected)
        print(t, *summary(selected), flush=True)
    if args.require_complete:
        missing = [
            (r["tool"], r["id"])
            for r in rows
            if r["export"] == "pending"
            or (r["export"] == "ok" and r["replay"] == "unmeasured")
        ]
        if missing:
            raise ValueError(f"Missing captures or checks: {missing}")
    write_csv(target / "measurements.csv", rows)
    for folder in (
        "iteration1",
        "iteration2",
        "iteration3",
        "iteration4",
        "iteration5",
        "iteration6",
        "iteration7",
    ):
        if (base / folder).is_dir():
            batch = [record(base, folder, n) for n in SITES]
            write_csv(target / f"{folder}.csv", batch)
            print(folder, *summary(batch), flush=True)
    if (base / "repeat" / "source").is_dir():
        references = [record(base, "source", n, root=base / "repeat") for n in SITES]
        write_csv(target / "source-repeat.csv", references)
    phases = []
    for variant in ("before", "new"):
        for n in SITES:
            job = base / variant / str(n)
            times = read(job / "phases.json")
            if not times:
                continue
            stage, phase = times["stage_times"], times["phase_times"]
            phases.append(
                {
                    "id": n,
                    "site": SITES[n]["category"],
                    "tool": variant,
                    "zip_bytes": (job / "site.zip").stat().st_size,
                    "assets": times.get("assets_total", ""),
                    "dom_s": stage.get("DOM渲染", ""),
                    "navigation_s": phase.get("采集-导航", ""),
                    "scroll_s": phase.get("采集-懒加载滚动", ""),
                    "narrow_s": round(
                        phase.get("采集-窄屏预处理", 0)
                        + phase.get("细分·窄屏收回与变体", 0),
                        2,
                    ),
                    "archive_first": times.get("archive_first", False),
                    "archive_s": phase.get("归档-资源封装", ""),
                    "verify_s": stage.get("断网验证", ""),
                    "download_s": stage.get("CAS并发下载", ""),
                    "rewrite_s": stage.get("资源重写", ""),
                    "pack_s": stage.get("Flask构建打包", ""),
                }
            )
    if phases:
        write_csv(target / "phases.csv", phases)
    retries = [
        record(base, t, n, root=base / "retries")
        for t in TOOLS
        for n in SITES
        if (base / "retries" / t / str(n) / "result.json").is_file()
    ]
    if retries:
        write_csv(target / "retries.csv", retries)
    index = {(r["id"], r["tool"]): r for r in rows}

    def cell(r):
        if r["export"] != "ok":
            return r["export"]
        if r["replay"] != "ok":
            return r["replay"]
        return f"{r['score']} / {r['pass_count']} / {r['seconds']:.1f}"

    md = [
        "# 固定 20 站离线回放对照",
        "",
        "| 工具 | 导出 | 可回放测量 | 中位秒 | 累计秒 | 首屏均分 | 动作通过 | 两项全过 | 状态完全相符 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t, l in zip(TOOLS, names_for_run):
        md.append(
            "| "
            + " | ".join(map(str, [l] + summary([r for r in rows if r["tool"] == t])))
            + " |"
        )
    md.extend(
        [
            "",
            "每格依次为首屏分、通过动作数（满分 2）、冷启动导出秒数。计时只统计成功导出，按任务累计。动作分母只计可测页面。environment 表示环境限制，timeout 表示超时，missing 表示没有可用入口。另列复测，不覆盖首次记录。",
            "",
        ]
    )
    for start, end in [(0, 6), (6, 11)]:
        names = names_for_run[start:end]
        md.extend(
            ["| 样例 | " + " | ".join(names) + " |", "| --- |" + " ---: |" * len(names)]
        )
        for n, site in SITES.items():
            md.append(
                "| ["
                + site["category"]
                + "]("
                + site["url"]
                + ") | "
                + " | ".join(cell(index[n, t]) for t in TOOLS[start:end])
                + " |"
            )
        md.append("")
    md.extend(
        [
            "## 逐站复核",
            "",
            "正值表示比改前省时或分数提高。状态匹配要求动作前后两次读数都与原站相同。",
            "",
            "| 站点 | 两个动作 | 节省秒数 | 首屏分变化 | 状态匹配（改前 → New） |",
            "| --- | --- | ---: | ---: | ---: |",
        ]
    )
    if archive_player:
        md = [s.replace("改前", "Browsertrix") for s in md]
        md.insert(
            2,
            "New 两种播放方式共用一次导出。地图为 Leaflet 原示例和本地伦敦底图。分数对应 1440 × 900 首屏，详情见 [测试说明](README.md)。",
        )
        md.insert(3, "")
    for n, site in SITES.items():
        old, new = (
            index[n, "browsertrix" if archive_player else "before"],
            index[n, "new"],
        )
        if old["score"] == "" or new["score"] == "":
            continue
        md.append(
            f"| {site['category']} | {new['step_1']}、{new['step_2']} | {old['seconds'] - new['seconds']:+.2f} | {new['score'] - old['score']:+.1f} | {old['exact']}/2 → {new['exact']}/2 |"
        )
    if retries:
        md.extend(
            [
                "",
                "## 独立复测",
                "",
                "| 工具 | 样例 | 首轮 | 复测（分 / 动作数 / 秒） |",
                "| --- | --- | --- | --- |",
            ]
        )
        for r in retries:
            md.append(
                f"| {r['tool']} | {r['category']} | {cell(index[r['id'], r['tool']])} | {cell(r)} |"
            )
    (target / "tables.md").write_text("\n".join(md))
    followups(base, target)


if __name__ == "__main__":
    main()
