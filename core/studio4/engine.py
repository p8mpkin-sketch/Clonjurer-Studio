"""Studio specialty outputs share the existing scheduler, scoped usage ledger and progress events."""

import json
import time
import tempfile
import zipfile
from contextlib import suppress

import config
from core.studio4 import author
from core.uir import images, llm

LABELS = {
    "book.docx": "Word 源文件",
    "print.pdf": "印刷 PDF",
    "deck.pptx": "PowerPoint 源文件",
    "index.html": "离线网页",
    "logo.png": "品牌标志",
    "object.glb": "三维模型",
    "music.wav": "Sound 原创配乐",
    "narration.wav": "配音音轨",
    "motion.mp4": "视频",
    "storyboard.json": "分镜脚本",
    "script.txt": "配音文稿",
    "source.json": "创作源数据",
}


def execute(engine, budget):
    spec, ws = engine.spec, engine.ws
    job = spec["studio"]
    kind = job["type"]
    cfg = llm.resolve_ai_cfg(engine.cfg)
    route = job.get("renderer", "local")
    professional = route in ("fal", "sound")
    if not cfg and not professional:
        raise RuntimeError("生成模型不可用，请先检查模型设置")
    deadline = time.monotonic() + budget
    engine.creation["model"] = job["options"]["model"] if professional else cfg["model"]
    stage = engine._stage
    stage("创意编排", 9)
    from core.studio4 import professional as providers

    doc = providers.document(job) if professional else author.author(cfg, job, deadline)
    engine._set_title(doc)
    engine.creation["brief"] = {"summary": doc["summary"], "concept": " · ".join(doc["colors"])}
    stage("整理创作内容", 29)
    # Publish only validated outputs. Rebuilds never inherit files from old drafts.
    with tempfile.TemporaryDirectory(dir=ws.parent, prefix=f".draft-{engine.task_id}-") as tmp:
        from pathlib import Path

        draft = Path(tmp)
        folder = draft / "delivery"
        folder.mkdir()
        cover = draft / "cloned_preview.png"
        if kind == "brand":
            provider = images.provider(engine.db)
            if not provider["api_key"] or images.provider_id(provider) != spec["provider_id"]:
                raise ValueError("生图配置变化，请重新提交")
            stage("绘制品牌标志", 38)
            prompt = (
                doc["logo"]
                + "。输出一枚独立标志，正方形构图，无样机，无场景。色板："
                + " ".join(doc["colors"])
            )
            doc["logo_prompt"] = prompt
            png, _, _ = images.generate(provider, prompt, "1024x1024", "auto", deadline, "opaque")
            (folder / "logo.png").write_bytes(png)
        if route == "fal":
            checks = providers.render_fal(engine, job, doc, folder, cover, deadline)
        elif route == "sound":
            from core.studio4 import media

            checks = media.sound(engine, job, doc, folder, cover, deadline)
        elif kind in ("document", "brand", "slides"):
            from core.studio4 import publishing

            stage("排版并生成可编辑文件", 66)
            checks = publishing.render(doc, folder, kind, engine.pool, cover)
        elif kind in ("webgl", "model"):
            from core.studio4 import spatial

            stage("构建三维场景", 48)
            checks = spatial.render(doc, folder, kind == "webgl", engine.pool, cover)
        elif kind in ("video", "audio"):
            from core.studio4 import media

            stage("制作音轨" if kind == "audio" else "绘制分镜", 40)
            checks = (
                media.audio(doc, folder, cover)
                if kind == "audio"
                else media.video(doc, folder, cover, engine.pool, stage)
            )
        else:
            raise ValueError("不支持的 Studio 类型")
        stage("核验文件并打包", 93)
        (folder / "source.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False))
        files = [
            {"name": k, "label": v, "bytes": (folder / k).stat().st_size}
            for k, v in LABELS.items()
            if (folder / k).is_file()
        ]
        if not cover.is_file() or len(files) < 2 or any(not f["bytes"] for f in files):
            raise ValueError("生成文件不完整")
        archive = config.EXPORTS_DIR / f"{engine.task_id}.zip"
        from core.flask_generator import build_zip

        with tempfile.TemporaryDirectory(dir=archive.parent, prefix=".studio-") as staging:
            pending = Path(staging) / archive.name
            build_zip(folder, pending, f"studio_{engine.task_id}")
            with zipfile.ZipFile(pending) as zf:
                if zf.testzip() or not {f["name"] for f in files}.issubset(
                    {Path(p).name for p in zf.namelist()}
                ):
                    raise ValueError("ZIP 校验未通过")
            pending.replace(archive)
        target = ws / "delivery"
        if target.exists():
            target.replace(draft / "old")
        folder.replace(target)
        cover.replace(ws / "cloned_preview.png")
    report = {
        "kind": "description",
        "track": "studio4",
        "target": kind,
        "description": job["description"],
        "prompt": job["prompt"],
        "files": files,
        "checks": checks,
        "ai_model": engine.creation["model"],
        "renderer": route,
        "brief": engine.creation.pop("brief"),
        "colors": doc["colors"],
        "scene": job["scene"],
    }
    (ws / "generate_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    stats = {"generate": report, "creation": engine._finish_trace(), "pattern": "STUDIO4"}
    engine.db.update_task(
        engine.task_id,
        status="completed",
        stage="完成",
        progress=100,
        similarity_score=None,
        zip_path=str(archive),
        workspace_path=str(ws),
        stats_json=json.dumps(stats, ensure_ascii=False),
    )
    with suppress(Exception):
        engine.db.increment_completed(engine.db.get_task(engine.task_id)["batch_id"])
    return report
