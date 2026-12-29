"""Offline release inventory. Generate one row per scene and retain every attempt."""

import csv
import hashlib
import io
import json
import math
import sqlite3
from collections import Counter
from zipfile import ZipFile

from PIL import Image
from core.uir import probe
from tools.studio4_campaign import RUN, WEB, cases, atomic
from tools.check_studio4_fresh import source

CACHE = RUN / "audit-cache"
QUALITY = 85


def require(ok, why):
    if not ok:
        raise ValueError(why)


def inspect_media(kind, ws, report, archive):
    if kind == "image":
        raw = archive.read("artwork.png")
        require(raw == (ws / "cloned_preview.png").read_bytes(), "导出与预览不一致")
        with Image.open(io.BytesIO(raw)) as img:
            img.load()
            require(
                img.format == "PNG"
                and min(img.size) >= 512
                and img.convert("L").getextrema()[0] != img.convert("L").getextrema()[1],
                "图片尺寸或像素异常",
            )
            return f"PNG {img.width}×{img.height}"
    folder = ws / "delivery"
    for f in report["files"]:
        path = folder / f["name"]
        require(
            path.stat().st_size == f["bytes"] > 0
            and path.read_bytes() == archive.read("studio_" + ws.name + "/" + path.name),
            "文件内容与导出不一致",
        )
    doc = json.loads((folder / "source.json").read_text())
    if kind in ("slides", "document", "brand"):
        from pypdf import PdfReader

        pdf = PdfReader(folder / "print.pdf")
        require(
            len(pdf.pages) == report["checks"]["pages"]
            and all(page.extract_text().strip() for page in pdf.pages),
            "PDF 缺页或空页",
        )
        if kind == "slides":
            from pptx import Presentation

            require(len(Presentation(str(folder / "deck.pptx")).slides) == len(pdf.pages), "幻灯片页数错误")
        else:
            from docx import Document

            require(len(Document(str(folder / "book.docx")).paragraphs) > 2, "Word 空文档")
            if kind == "brand":
                with Image.open(folder / "logo.png") as im:
                    im.verify()
        return f"PDF {len(pdf.pages)} 页及可编辑源文件"
    if kind in ("webgl", "model"):
        from core.studio4.spatial import validate_glb
        import trimesh

        path = folder / "object.glb"
        validate_glb(path.read_bytes())
        obj = trimesh.load_scene(path)
        faces = sum(len(x.faces) for x in obj.geometry.values())
        require(
            faces > 0
            and faces == report["checks"]["faces"]
            and all(math.isfinite(x) for x in obj.bounds.flat),
            "网格回读失败",
        )
        require("studioReady" in (folder / "index.html").read_text(), "无三维预览")
        return f"GLB {faces} 面与 WebGL 预览"
    from core.studio4.media import inspect

    name = (
        "motion.mp4"
        if kind == "video"
        else "music.wav"
        if report.get("renderer") == "sound"
        else "narration.wav"
    )
    info = inspect(folder / name, kind)
    if kind == "video":
        require(
            abs(info["duration"] - (doc["seconds"] if "seconds" in doc else sum(doc["options"]["segments"])))
            < 0.25,
            "实际时长不符",
        )
    return f"{name} 解码 {info['duration']} 秒"


def inspect_case(c):
    if not c.get("id"):
        return dict(c, issues=c.get("missing") or ["未提交"])
    root = source(c)
    db = sqlite3.connect(f"file:{root}/cloner.db?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    tid = c["id"]
    row = db.execute("select * from clone_tasks where id=?", (tid,)).fetchone()
    stats = json.loads(row["stats_json"] or "{}")
    usage = db.execute(
        "select model,sum(tokens_in),sum(tokens_out),sum(cost),count(*)-count(cost) from token_usage where task_id=? group by model",
        (tid,),
    ).fetchall()
    batch = db.execute("select config_json from batch_jobs where id=?", (row["batch_id"],)).fetchone()
    db.close()
    c = dict(
        c,
        status=row["status"],
        stage=row["stage"],
        score=row["similarity_score"],
        issues=[],
        elapsed=stats.get("creation", {}).get("elapsed_s"),
        usage=[
            dict(model=m, input=i, output=o, estimated_cost=cost if not unknown else None)
            for m, i, o, cost, unknown in usage
        ],
    )
    issues = c["issues"]
    if row["status"] != "completed":
        issues.append((row["error_msg"] or row["stage"] or "待执行")[:160])
        return c
    ws = root / "workspaces" / str(tid)
    archive = root / "exports" / f"{tid}.zip"
    report = json.loads((ws / "generate_report.json").read_text())
    spec = json.loads(batch["config_json"])["studio_specs"][row["target_url"]]["studio"]
    require(
        spec["description"] == c["prompt"] and spec["scene"] == c["scene"] and spec["type"] == c["kind"],
        "任务与原提示词或场景不符",
    )
    c["model"] = report.get("ai_model")
    c["renderer"] = report.get("renderer", "local")
    c["zip"] = str(archive)
    kind = c["kind"]
    stamp = hashlib.sha256(archive.read_bytes()).hexdigest()
    cache = CACHE / f"{stamp}.json"
    c["sha256"] = stamp
    if kind not in WEB:
        if not cache.exists():
            with ZipFile(archive) as z:
                require(not z.testzip(), "ZIP 校验失败")
                evidence = inspect_media(kind, ws, report, z)
            atomic(cache, {"evidence": evidence})
        c.update(json.loads(cache.read_text()))
        if kind not in ("video", "model") and c["key"] != "sound-extra":
            proof = RUN / "content" / f"{c['key']}-{c['attempt']}.json"
            if not proof.exists():
                issues.append("待核对成品与要求")
            else:
                check = json.loads(proof.read_text())
                require(check["sha256"] == stamp, "评审后成品已变更")
                c["content_review"] = check
                result = check["review"]
                if result["result"] != "pass":
                    issues.append(
                        "内容复核 " + (result.get("problem") or result.get("evidence") or "未确认")[:120]
                    )
        if kind in ("video", "model") and c["renderer"] != "fal":
            issues.append("仅本地对照，未完成 fal 专业生成")
        if c["renderer"] == "fal":
            require(report["checks"].get("requests"), "缺少 fal 回执")
        return c
    with ZipFile(archive) as z:
        require(not z.testzip(), "ZIP 校验失败")
        exported_html = z.read(next(n for n in z.namelist() if n.endswith("templates/index.html")))
    require((ws / "index.html").read_bytes() == exported_html, "导出网页与已评审网页不一致")
    c["composition"] = b"<body data-composition=" in exported_html
    detail = json.loads((ws / "similarity_detail.json").read_text())
    rep = json.loads((ws / "gen_probe.json").read_text())
    facts = probe.facts(rep)
    c.update(
        judge=report.get("judge_model"),
        design=detail["design"],
        review=detail["review_mode"],
        facts=facts,
        evidence=detail["design_comment"],
        findings=detail["issues"],
    )
    if report.get("calls") and report["calls"][0].get("error"):
        issues.append("需求拆解回退，需复核完整清单")
    if detail["review_mode"] != "vision":
        issues.append("缺少看图评审")
    if not c.get("score") or c["score"] < QUALITY:
        issues.append("评分低于 85")
    if any(
        facts[x]
        for x in ("errors", "blank", "external", "frozen", "overflow_mobile", "overflow_desktop", "overlap")
    ):
        issues.append("浏览器检测异常")
    if any(x.get("severity") == "high" for x in detail["issues"]):
        issues.append("评审有严重问题")
    browser = RUN / "browser" / f"{c['key']}-{c['attempt']}.json"
    if not browser.exists():
        issues.append("待独立浏览器复测")
    else:
        c["browser"] = json.loads(browser.read_text())
        if browser.stat().st_mtime_ns <= archive.stat().st_mtime_ns:
            issues.append("导出件在回放后有变更，待独立浏览器复测")
        expected_widths = {390, 1280, 320} if c["baseline"] else {390, 1280}
        if {b["width"] for b in c["browser"]} != expected_widths or not all(
            b["passed"] or b["errors"] for b in c["browser"]
        ):
            issues.append("待独立浏览器补齐全部尺寸")
        if c["baseline"] and any(b["passed"] == ["页面加载"] for b in c["browser"]):
            issues.append("待独立浏览器补齐窄屏交互")
        issues.extend(f"{test['width']}px {err[:65]}" for test in c["browser"] for err in test["errors"])
    return c


def inventory():
    CACHE.mkdir(parents=True, exist_ok=True)
    verified = RUN / "verification.json"
    followup = json.loads(verified.read_text()) if verified.is_file() else []
    rows = []
    for c in list(cases()) + [dict(key="sound-extra", kind="audio", scene="原创配乐", baseline=False)]:
        attempts = []
        for path in sorted(RUN.glob(c["key"] + "-*.json")):
            sub = json.loads(path.read_text())
            try:
                require(
                    all(sub.get(k) == c[k] for k in ("key", "kind", "baseline"))
                    and (c["key"] == "sound-extra" or (sub.get("scene"), sub.get("prompt")) == (c["scene"], c["prompt"])),
                    "与当前场景或原始提示词不符",
                )
                r = inspect_case(sub)
            except Exception as exc:
                r = dict(sub, status="error", issues=[f"{type(exc).__name__} {str(exc)[:155]}"])
            attempts.append(r)
        attempts.sort(key=lambda a: a["attempt"])
        for candidate in attempts:
            if c["kind"] not in WEB or c["baseline"] or not candidate.get("sha256"):
                continue
            targeted = RUN / "targeted" / candidate["sha256"]
            for record in sorted(targeted.glob("*.json")):
                sample = json.loads(record.read_text())
                if sample.get("sha256") == candidate["sha256"] and sample.get("key") == c["key"]:
                    candidate.setdefault("targeted", []).append(sample)
                    if sample.get("errors"):
                        candidate["issues"].append(f'{sample["width"]}px 专项回放未通过')
            actions = RUN / "actions" / (candidate["sha256"] + ".json")
            candidate["actions"] = json.loads(actions.read_text()) if actions.is_file() else []
            if {x["width"] for x in candidate["actions"]} != {390, 1280}:
                candidate["issues"].append("待操作抽测")
            for x in candidate["actions"]:
                if x["errors"]:
                    candidate["issues"].append(f'{x["width"]}px 操作报错 {x["errors"][0][:65]}')
                elif not x.get("response"):
                    candidate["issues"].append(f'{x["width"]}px 未确认操作响应')
        best = max(
            attempts,
            key=lambda r: (
                not r["issues"],
                r["status"] == "completed",
                r.get("renderer") == "fal",
                not any("px " in i or "严重" in i or "检测异常" in i for i in r["issues"]),
                not any("待独立" in i or "待操作" in i for i in r["issues"]),
                not any("回退" in i or "缺少看图" in i for i in r["issues"]),
                r.get("score") or 0,
                r["attempt"],
            ),
            default=None,
        )
        if c["kind"] in WEB and not c["baseline"] and best and best.get("sha256"):
            best["followup"] = [x for x in followup if x["sha256"] == best["sha256"]]
            trace = RUN / "flow-evidence" / best["sha256"] / "record.json"
            if trace.is_file():
                best["flow_replay"] = json.loads(trace.read_text())
        rows.append(dict(**c, selected=best, attempts=attempts))
    return rows


def retest(rows):
    """One line per originally open case. Never substitute a retained winner for a retry."""
    prior = RUN / "prior-web.json"
    if not prior.is_file():
        return
    baseline = json.loads(prior.read_text())
    columns = ["编号", "场景", "原提示词", "原分", "最新轮次", "运行库端口", "任务号", "最新状态", "新分", "分差",
               "保留轮次", "保留分", "实际生成方式", "需求符合度评审", "设计分（满分10）", "独立回放通过尺寸",
               "操作抽测响应尺寸", "耗时秒", "本次任务Token", "本轮全部任务Token", "新稿验收", "新稿设计评语",
               "新稿待解决问题", "新稿ZIP", "新稿SHA256", "本轮历史", "专项回放（不替代原评分）"]
    lines = []
    for row in rows:
        if row["key"] not in baseline and row["kind"] not in {"video", "model"}:
            continue
        old = baseline.get(row["key"], {})
        retained = row.get("selected") or {}
        history = [a for a in row["attempts"] if a["attempt"] >= 9]
        new = history[-1] if history else {}
        score = new.get("score")
        diff = round(score - old["score"], 1) if score is not None and old.get("score") is not None else None
        completed = new.get("status") == "completed"
        engine = new.get("renderer") if completed else None
        if row["kind"] in WEB and completed:
            engine = "组件" if new.get("composition") else "整页"
        tokens = [sum(u["input"] + u["output"] for u in a.get("usage", [])) for a in history]
        lines.append([
            row["key"], row["scene"], row["prompt"], old.get("score"), new.get("attempt"),
            new.get("port"), new.get("id"), new.get("status"), score, diff,
            retained.get("attempt"), retained.get("score"), engine, new.get("review"),
            round(new["design"] * 10, 2) if "design" in new else None,
            " / ".join(str(x["width"]) for x in new.get("browser", []) if x["passed"] and not x["errors"]),
            " / ".join(str(x["width"]) for x in new.get("actions", []) if x.get("response") and not x["errors"]),
            new.get("elapsed"), tokens[-1] if new.get("usage") else None, sum(tokens) or None,
            "，".join(new.get("issues", [])) or ("通过" if completed else "未完成"), new.get("evidence"),
            "；".join(x.get("problem", "") for x in new.get("findings", [])), new.get("zip"), new.get("sha256"),
            " / ".join(f'{a["attempt"]} · {a.get("score") or a.get("status")}' for a in history),
            " / ".join(f'{x["width"]}px ' + ("未通过" if x.get("errors") else
                      " → ".join(step["label"] for step in x["steps"])) for x in new.get("targeted", [])),
        ])
    path = RUN / "retest.csv"
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        out = csv.writer(f)
        out.writerow(columns)
        for line in lines:
            out.writerow(["'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v for v in line])
    tmp.replace(path)
    web = [r for r in rows if r["key"] in baseline and r.get("attempts")]
    if len(web) != 72:
        return
    attempts = [a for r in rows for a in r["attempts"] if a["attempt"] >= 9 and a.get("id")]
    events = [u for a in attempts for u in a.get("usage", [])]
    fixed = [r for r in web if r["baseline"]]
    latest = [r["attempts"][-1] for r in web]
    blocked = [r for r in rows if r["kind"] in {"model", "video"} and r["attempts"]
               and r["attempts"][-1].get("status") == "blocked"]
    def changes(field):
        ds = []
        for r in web:
            a = r["selected"] if field == "selected" else r["attempts"][-1]
            if a and a.get("score") is not None:
                ds.append(a["score"] - baseline[r["key"]]["score"])
        return f'上升 {sum(d>0 for d in ds)} · 持平 {ds.count(0)} · 下降 {sum(d<0 for d in ds)}'
    def passed(a):
        return a.get("status") == "completed" and a.get("issues") == []
    def verified(a):
        return len(a.get("browser", [])) == 3 and all(
            t["passed"] and t["passed"] != ["页面加载"] and not t["errors"] for t in a["browser"]
        )
    report = [
        "# New 网页和专业媒体复测",
        "",
        f'网页最新稿通过 {sum(map(passed, latest))}/72，固定六案达到 85 分 {sum((r["attempts"][-1].get("score") or 0)>=QUALITY for r in fixed)}/6。'
        f'专业生成在提交前受阻 {len(blocked)}/30。完整发布结论见 [总表](REPORT.md)。',
        "",
        "## 固定六案",
        "",
        "|场景|本轮前|最新任务|新分|保留稿|三尺寸交互断言|最新耗时（秒）|",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in fixed:
        a = r["attempts"][-1]
        checks = sum(len(t["passed"]) for t in a["browser"]) if verified(a) else "待复核"
        report.append(f'|{r["scene"]}|{baseline[r["key"]]["score"]}|{a.get("id")}|{a.get("score") or "—"}|'
                      f'{r["selected"].get("score")}|{checks}|{a.get("elapsed") or "—"}|')
    report += [
        "",
        "## 72 个网页与第 9 轮前的保留稿比较",
        "",
        "- 各场景最新稿 " + changes("latest"),
        "- 按验收条件挑选后保留的稿件 " + changes("selected"),
        f'- 其余 66 项有 {sum(len(a.get("actions", [])) == 2 and all(t.get("response") and not t["errors"] for t in a["actions"]) for a in latest)} 项确认了桌面与手机的操作响应。抽测只验证交互后发生可见变化。',
        f'- 最新稿中有 {sum("浏览器检测异常" in a.get("issues", []) for a in latest)} 项浏览器检测异常，'
        f'{sum("评审有严重问题" in a.get("issues", []) for a in latest)} 项有严重评审意见。两类可能重叠。',
        "",
        "## 仍需处理的保留稿",
        "",
    ]
    for r in web:
        a = r["selected"]
        extra = [x for x in a["issues"] if x != "评分低于 85"]
        if extra:
            report.append(f'- {r["key"]} {r["scene"]}　' + "，".join(extra) + "。"
                          + str(a.get("evidence") or "")[:270].replace("\n", " "))
    report += ["", "## 专项回放", "", "以下验证只补充具体业务动作的证据，原评审记录仍然保留。", ""]
    for r in web:
        a = r["attempts"][-1]
        for sample in a.get("targeted", []):
            links = " → ".join(f'[{step["label"]}](targeted/{a["sha256"]}/{step["image"]})'
                               for step in sample["steps"])
            report.append(f'- {r["scene"]} {sample["width"]}px　' + links)
    report += [
        "", "## 统计口径", "",
        f'第 9 轮起有任务号的生成与精修共 {len(attempts)} 次。'
        f'任务流水共 {sum(u["input"] + u["output"] for u in events):,} Token。'
        f'有单价的记录估算为 ¥{sum(u.get("estimated_cost") or 0 for u in events):.4f}，'
        f'{sum(u.get("estimated_cost") is None for u in events)} 组未定价。实际费用以服务商账单为准。',
        "",
        "网页仍按 req-fit-v2 计算。设计 8/10 时，需求符合度与运行健康度即使均满分，总分也只有 84。"
        "未对历史任务重新打分。视频和三维的本地对照不算 fal 成品。",
        "",
        "[逐项明细](retest.csv) · [查看所有作品与历次截图](index.html)",
    ]
    (RUN / "RETEST.md").write_text("\n".join(report) + "\n")


def save(rows):
    summary = Counter()
    from collections import defaultdict

    ledger = defaultdict(lambda: dict(tokens=0, estimated=0, unpriced=0))
    for r in rows:
        for a in r["attempts"]:
            usage = a.get("usage", []) + ([a["content_review"]] if a.get("content_review") else [])
            for event in usage:
                line = ledger[event["model"]]
                line["tokens"] += event["input"] + event["output"]
                if event.get("estimated_cost") is None:
                    line["unpriced"] += 1
                else:
                    line["estimated"] += event["estimated_cost"]
    md = [
        "# Studio V4 场景验收记录",
        "",
        "网页沿用 req-fit-v2 评分，85 分为门槛。六个原始案例另需交互回放。其他网页检查加载、运行错误、溢出与视觉评审，并在两种尺寸抽测点击前后文字、控件状态或页内地址的变化。抽测不能证明完整业务流程正确。文件类检查容器、源文件和解码，并按实际可见证据核对内容。旁白只核对台本和解码。自动检查不代表人工审美签收。视频和三维模型必须有 fal 成片或网格与回执。音乐单列，未计入 174 项。",
        "",
        "|场景|运行库 / 任务号|引擎|评分|用时秒|Token|自动检查|",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for row in rows:
        s = row["selected"] or {}
        if row["key"] == "sound-extra":
            md.extend(
                [
                    "",
                    "### 附加音乐样例",
                    "",
                    "|场景|运行库 / 任务号|引擎|评分|用时秒|Token|自动检查|",
                    "|---|---|---|---:|---:|---:|---|",
                ]
            )
        else:
            summary[
                ("检查通过" if not s.get("issues") else "待处理")
                if s.get("status") == "completed"
                else s.get("status", "未提交")
            ] += 1
        why = "，".join(s.get("issues", ["未提交"])) or "通过"
        use = sum(u["input"] + u["output"] for u in s.get("usage", []))
        values = [
            row["key"] + " " + row["scene"],
            {8899: "New", 8919: "隔离 A", 8929: "隔离 B", 8939: "精修", 8949: "隔离复测"}.get(s.get("port", 8899), "其他")
            + " / "
            + str(s.get("id", "—")),
            s.get("model") or "—",
            s.get("score") or "—",
            s.get("elapsed") or "—",
            use or "未报告",
            why,
        ]
        md.append("|" + "|".join(str(t).replace("|", "/").replace("\n", " ") for t in values) + "|")
    md.extend(
        [
            "",
            "### 记录范围",
            "",
            "表中列出每个场景保留下来的候选。先检查操作和内容，并优先选取有完整需求清单与看图评审的作品，再按分数选择。所有尝试、原提示词、评语、ZIP 文件位置和 SHA-256 见 inventory.json。隔离库的任务号仅用于追溯，不能直接在 New 中打开。",
            "",
            "下表仅汇总保留的任务流水和成品评审回执。未包含连接测试、已替换的旧评审和无回执的用量。按本地价表估算，不能作为实付账单。",
            "",
            "|模型|Token|已知单价部分估算|未定价记录|",
            "|---|---:|---:|---:|",
        ]
    )
    for model, line in sorted(ledger.items()):
        cost = round(line["estimated"], 4) if line["estimated"] else "—"
        md.append(f"|{model}|{line['tokens']}|{cost}|{line['unpriced']}|")
    atomic(RUN / "inventory.json", dict(summary=summary, ledger=ledger, rows=rows))
    retest(rows)
    md.insert(2, " · ".join(f"{key} {n}" for key, n in summary.items()) + "\n")
    (RUN / "REPORT.md").write_text("\n".join(md) + "\n")
    from tools.studio4_dashboard import render

    render(rows)
    print(summary)
    for r in rows:
        s = r["selected"] or {}
        if (r["baseline"] and r["kind"] in WEB) or s.get("status") == "error":
            print(r["key"], s.get("score"), str(s.get("issues"))[:90])


def ready(rows):
    required = {c["key"] for c in cases()} | {"sound-extra"}
    return (
        len(rows) == len(required) == 175
        and {row["key"] for row in rows} == required
        and all(
            (s := row["selected"])
            and s.get("status") == "completed"
            and s.get("issues") == []
            and bool(s.get("sha256"))
            and (row["kind"] not in WEB or (s.get("score") or 0) >= QUALITY)
            and (row["kind"] not in ("model", "video") or s.get("renderer") == "fal")
            and (row["key"] != "sound-extra" or s.get("renderer") == "sound")
            for row in rows
        )
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--require-pass", action="store_true", help="自动验收不完整或未通过时返回非零状态")
    args = cli.parse_args()
    rows = inventory()
    save(rows)
    if args.require_pass and not ready(rows):
        raise SystemExit("未通过自动验收，详见 REPORT.md")
