"""Serve a captured prototype straight from its ZIP. Never import or execute archived Python."""

import gzip
import io
import json
import mimetypes
import os
import re
from functools import lru_cache
from weakref import finalize
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from flask import Flask, Response, abort, request, send_file
from werkzeug.utils import safe_join

PROTOTYPE_POLICY = (
    "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; "
    "style-src 'self' 'unsafe-inline'; form-action 'none'; connect-src 'self' data: blob:; "
    "object-src 'none'; frame-src 'self' data: blob:; base-uri 'self'"
)
BLOCKED = {
    "cache",
    "logs",
    "app.py",
    "requirements.txt",
    "known_dead.json",
    "mock_data.json",
    "prototype.json",
    "Dockerfile",
    "templates",
    "docker-compose.yml",
    "run.sh",
    "run.bat",
    "README.md",
}


class Prototype:
    def __init__(self, archive):
        self.z = ZipFile(archive)
        finalize(self, self.z.close)
        roots = [
            n[: -len("prototype.json")]
            for n in self.z.namelist()
            if n.endswith("/prototype.json") and n.count("/") == 1
        ]
        if len(roots) != 1:
            self.z.close()
            raise ValueError("需要含 prototype.json 的新版导出工程")
        self.root = roots[0]
        manifest = json.loads(self.z.read(self.root + "prototype.json"))
        self.pages = manifest["routes"]
        self.local = manifest.get("local")
        if manifest["version"] != 1 or "/" not in self.pages:
            raise ValueError("无效的离线原型")
        archive_file = self.z

        @lru_cache(maxsize=12)
        def compressed(name):
            return gzip.compress(archive_file.read(name), compresslevel=4, mtime=0)

        self.compressed = compressed

    def read_local(self, name):
        info = self.z.getinfo(self.root + name)
        if info.file_size > 16 * 1024**2:
            abort(404)
        return self.z.read(info)

    def serve(self, subpath="", private=False):
        path = subpath.strip("/")
        route = "/" + path
        rel = self.pages.get(route) or self.pages.get(route + "/")
        if not rel and path:
            if path.split("/")[0] in BLOCKED or not PurePosixPath(path).suffix:
                abort(404)
        key = ("templates/" + rel) if rel else path
        if safe_join("", key) is None or "\\" in key or ".." in key.split("/"):
            abort(404)
        name = self.root + key
        try:
            info = self.z.getinfo(name)
        except KeyError:
            abort(404)
        if info.is_dir() or info.file_size > 256 * 1024**2:
            abort(404)
        mime = mimetypes.guess_type(key)[0] or "application/octet-stream"
        is_doc = mime == "text/html"
        text = mime.startswith("text/") or mime in {
            "application/javascript",
            "application/json",
            "image/svg+xml",
        }
        zipped = (
            text
            and 1024 <= info.file_size <= 4 * 1024**2
            and request.accept_encodings["gzip"] > 0
            and "Range" not in request.headers
        )
        tag = f"{info.CRC:x}-{info.file_size:x}-{int(zipped)}"
        if request.if_none_match.contains(tag):
            response = Response(status=304)
        elif zipped:
            response = Response(self.compressed(name), mimetype=mime)
            response.headers["Content-Encoding"] = "gzip"
        elif info.file_size > 1024 * 1024 and "Range" not in request.headers:
            fh = self.z.open(info)
            response = send_file(fh, mimetype=mime, conditional=False)
            response.content_length = info.file_size
        else:
            response = send_file(
                io.BytesIO(self.z.read(info)), mimetype=mime, conditional=True
            )
        response.set_etag(tag)
        response.vary.add("Accept-Encoding")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = PROTOTYPE_POLICY
        response.headers["Cache-Control"] = (
            "private, no-store"
            if private
            else "public, max-age=31536000, immutable"
            if re.search(r"[0-9a-f]{16,}\.", path) and not is_doc
            else "no-cache"
        )
        return response


def app_for(path, *, local_demo=False):
    site = Prototype(Path(path))
    app = Flask("prototype", static_folder=None)

    if local_demo:
        from core.clone.demo_http import LocalArchive
        app.extensions["offline_demo"] = LocalArchive(site)

    @app.get("/__healthz")
    def health():
        return {"ok": True}

    @app.get("/", defaults={"resource": ""})
    @app.get("/<path:resource>")
    def read(resource):
        if local_demo:
            return app.extensions["offline_demo"].serve(PROTOTYPE_POLICY)
        if site.local:
            from core.clone.portable import portable_response

            response = portable_response(site.local, site.pages, site.read_local)
            if response is not None:
                return response
        return site.serve(resource)

    with app.test_request_context("/", headers={"Accept-Encoding": "gzip"}):
        site.serve().close()
    return app


if __name__ == "__main__":
    import waitress

    waitress.serve(
        app_for(os.environ.get("SITE_ZIP", "/site.zip")),
        host="0.0.0.0",
        port=8000,
        threads=6,
    )
