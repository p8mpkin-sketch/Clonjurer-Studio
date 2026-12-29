"""Durable, workspace-scoped point-in-time website exports."""

import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from functools import lru_cache
from urllib.parse import urlsplit

from flask import Response, abort, jsonify, request, send_file
from PIL import Image

import config
from core.prototype import Prototype


def root():
    return Path(
        os.environ.get("CLONER_HISTORY_DIR") or config.EXPORTS_DIR / "history"
    ).resolve()


def folder(row):
    path = (root() / row["folder"]).resolve()
    if (
        not path.is_relative_to(root() / f"ws-{row['workspace_id']}")
        or not re.fullmatch(
            r"ws-\d+/\d{4}/\d{2}/\d{2}/[a-z0-9._-]+/\d{6}Z_b\d+_t\d+_[a-f0-9]{10}",
            row["folder"],
        )
        or path != root() / row["folder"]
    ):
        abort(404)
    return path


def capture(db, task, workspace, cfg, *, captured):
    if cfg.get("cookie") or cfg.get("bearer") or not task.get("zip_path"):
        return None
    source = Path(task["zip_path"])
    u = urlsplit(task["target_url"])
    if u.scheme not in ("http", "https") or u.username or u.password:
        return None
    if (
        not source.resolve().is_relative_to(config.EXPORTS_DIR.resolve())
        or not source.is_file()
    ):
        raise ValueError("缺少原始交付包")
    stamp = datetime.fromisoformat(captured.replace("Z", "+00:00")).astimezone(
        timezone.utc
    )
    wid = task["workspace_id"]
    host = re.sub(r"[^a-z0-9._-]+", "_", u.hostname or "").strip(".")[:100] or "site"
    parent = root() / f"ws-{wid}" / stamp.strftime("%Y/%m/%d") / host
    parent.mkdir(parents=True, exist_ok=True)
    output = parent / (
        stamp.strftime("%H%M%SZ")
        + f"_b{task['batch_id']}_t{task['id']}_"
        + secrets.token_hex(5)
    )
    staging = Path(tempfile.mkdtemp(prefix=".writing-", dir=parent))
    try:
        target = staging / "prototype.zip"
        try:
            os.link(source, target)
        except OSError:
            shutil.copyfile(source, target)
        with zipfile.ZipFile(target) as z:
            if f"clone_site_{task['id']}/prototype.json" not in z.namelist():
                raise ValueError("旧格式需要重新导出")
        with target.open("rb") as fh:
            digest = hashlib.file_digest(fh, "sha256").hexdigest()
        originals = 0
        for bit, kind in enumerate(("original", "cloned")):
            screenshot = workspace / f"{kind}_preview.png"
            if screenshot.is_file() and not screenshot.is_symlink():
                shutil.copyfile(screenshot, staging / (kind + ".png"))
                originals |= 1 << bit
        if originals:
            try:
                with Image.open(
                    staging / ("original.png" if originals & 1 else "cloned.png")
                ) as im:
                    crop = im.crop(
                        (0, 0, im.width, min(im.height, round(im.width * 0.60)))
                    )
                    crop.thumbnail((720, 432))
                    crop.convert("RGB").save(staging / "cover.webp", quality=79)
            except (ValueError, OSError, Image.DecompressionBombError):
                pass
        change = (
            json.loads(task.get("stats_json") or "{}").get("change_since_last") or {}
        )
        row = dict(
            workspace_id=wid,
            project_id=task.get("project_id"),
            batch_id=task["batch_id"],
            task_id=task["id"],
            schedule_id=cfg.get("_schedule_id"),
            schedule_name=cfg.get("_schedule_name") or "",
            url=task["target_url"],
            domain=host,
            captured=stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            folder=output.relative_to(root()).as_posix(),
            score=task.get("similarity_score"),
            verdict=change.get("verdict", ""),
            digest=digest,
            originals=originals,
            bytes=sum(f.stat().st_size for f in staging.iterdir()),
        )
        (staging / "manifest.json").write_text(
            json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        staging.rename(output)
        try:
            return db.record_version(row)
        except Exception:
            shutil.rmtree(output, ignore_errors=True)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def filters():
    result = {
        key: request.args.get(key, "").strip()
        for key in (
            "q",
            "url",
            "project_id",
            "batch_id",
            "schedule_id",
            "source",
            "task_id",
        )
    }
    try:
        for k in ("start", "end"):
            if request.args.get(k):
                ts = datetime.fromisoformat(request.args[k].replace("Z", "+00:00"))
                result[k] = ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if "ids" in request.args:
            ids = request.args["ids"].split(",")
            if len(ids) > 500:
                raise ValueError()
            result["ids"] = [int(n) for n in ids]
            if not all(0 < n < 2**63 for n in result["ids"]):
                raise ValueError()
    except (ValueError, OverflowError):
        abort(400)
    return result


@lru_cache(maxsize=12)
def reader(path):
    return Prototype(path)


def find(db, wid, version):
    row = db.get_version(wid, version) if 0 < version < 2**63 else None
    if not row:
        abort(404)
    return row


def view(db, wid, version, path):
    row = find(db, wid, version)
    archive = folder(row) / "prototype.zip"
    if not archive.is_file() or archive.is_symlink():
        abort(404)
    return reader(archive).serve(path, private=True)


class _Stream:
    """A non-seekable ZIP sink. Flush payloads to the client one chunk at a time."""

    def __init__(self):
        self.chunks = []

    def write(self, data):
        if data:
            self.chunks.append(data)
        return len(data)

    def flush(self):
        pass

    def take(self):
        chunks, self.chunks = self.chunks, []
        return chunks


def stream_export(query, entries):
    sink = _Stream()
    with zipfile.ZipFile(sink, "w", allowZip64=True) as output:
        output.writestr("index.json", json.dumps(query, ensure_ascii=False, indent=2))
        yield from sink.take()
        for path, name in entries:
            info = zipfile.ZipInfo.from_file(path, name)
            with path.open("rb") as source, output.open(info, "w") as dest:
                while chunk := source.read(1024**2):
                    dest.write(chunk)
                    yield from sink.take()
            yield from sink.take()
    yield from sink.take()


def register(app, get_db, current, can_see, isolated, preview_base, audit):
    @app.get("/api/studio/history")
    def versions():
        size = min(80, max(1, request.args.get("size", 24, type=int)))
        page = min(10**9, max(1, request.args.get("page", 1, type=int)))
        data = get_db().site_versions(current(), filters(), size, (page - 1) * size)
        for row in data["items"]:
            row["preview"] = (
                f"{preview_base()}/preview/history/{row['id']}/" if isolated() else ""
            )
            row["cover"] = (folder(row) / "cover.webp").is_file()
        return jsonify(data)

    @app.get("/api/studio/history/<int:version>/<kind>")
    def snapshot_file(version, kind):
        row = find(get_db(), current(), version)
        if kind not in (
            "original.png",
            "cloned.png",
            "cover.webp",
            "prototype.zip",
            "manifest.json",
        ):
            abort(404)
        f = folder(row) / kind
        if not f.is_file() or f.is_symlink():
            abort(404)
        download = kind == "prototype.zip"
        return send_file(
            f,
            as_attachment=download,
            download_name=(row["domain"] + "-" + f.parent.name + ".zip")
            if download
            else kind,
        )

    @app.get("/preview/history/<int:version>/", defaults={"path": ""})
    @app.get("/preview/history/<int:version>/<path:path>")
    def historical_prototype(version, path):
        if not isolated() or not can_see(current()):
            abort(404)
        response = view(get_db(), current(), version, path)
        if response.mimetype == "text/html":
            if request.cookies.get("clone_pv"):
                response.delete_cookie("clone_pv")
            response.set_cookie(
                "history_ref", str(version), httponly=True, samesite="Lax"
            )
        return response

    @app.get("/api/studio/history/export")
    def bundle():
        query = get_db().site_versions(current(), filters(), limit=500)
        if not query["total"]:
            return jsonify(error="没有可以导出的历史版本"), 404
        if query["total"] > 500 or query["bytes"] > 8 * 1024**3:
            return jsonify(error="请缩短日期范围，每包最多 500 版或 8 GiB"), 413
        entries = []
        for row in query["items"]:
            directory = folder(row)
            for name in (
                "manifest.json",
                "prototype.zip",
                "original.png",
                "cloned.png",
                "cover.webp",
            ):
                f = directory / name
                if f.is_file() and not f.is_symlink():
                    entries.append((f, row["folder"] + "/" + name))
                elif name in ("manifest.json", "prototype.zip"):
                    return jsonify(
                        error=f"版本 #{row['id']} 的文件缺失，请检查历史目录挂载"
                    ), 409
        audit("history.export", f"导出 {query['total']} 个历史版本")
        filename = "history-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".zip"
        return Response(
            stream_export(query, entries),
            mimetype="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Accel-Buffering": "no",
            },
        )

    @app.delete("/api/studio/history/<int:version>")
    def remove_version(version):
        wid = current()
        row = find(get_db(), wid, version)
        directory = folder(row)
        if directory.exists():
            shutil.rmtree(directory)
        get_db().forget_version(wid, version)
        reader.cache_clear()
        audit("history.delete", f"删除历史版本 #{version}")
        return jsonify(ok=True)
