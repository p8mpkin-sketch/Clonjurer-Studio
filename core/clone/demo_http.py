"""Private browser transport for an explicitly requested demo. Never used by the VPS web server."""

import json
import re
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from threading import Thread
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from flask import Response, abort, redirect, request
from werkzeug.serving import WSGIRequestHandler, make_server

from core.clone.demo import BADGE_JS, FILE, INDEX, LIMIT, PREFIX, SINGLE, local_prefix
from core.clone.offline_controls import LOCAL_FIND_JS

ABSOLUTE = re.compile(rb"https://[A-Za-z0-9%_.,/@+~:?=&{}$-]{3,8192}")
IMPORT = re.compile(rb"""(\b(?:from|import)\s*(?:\(\s*)?['"])/(?=[\w@])""")
WORKER = re.compile(r"/[\w./-]*worker[\w.-]*\.m?js", re.IGNORECASE)


class LocalArchive:
    """Resolve paths in memory. No upstream access. The caller owns the containing ZIP."""

    def __init__(self, site=None, *, archive=None):
        self.site = site
        if archive is None:
            if site.z.getinfo(FILE).file_size > LIMIT + 16 * 1024 * 1024:
                raise ValueError("演示包超出容量上限")
            archive = ZipFile(BytesIO(site.z.read(FILE)))
        self.archive = archive
        if self.archive.getinfo(INDEX).file_size > 1_000_000:
            raise ValueError("无效的演示索引")
        index = json.loads(self.archive.read(INDEX))
        self.files = index["files"]
        self.local_paths = index.get("local_paths")
        self.entry = index["entry"]
        if (
            len(self.files) > 660
            or self.entry not in self.files
            or not re.fullmatch(r"/(?!/)[\w%./+@~-]*", self.entry)
        ):
            raise ValueError("无效的演示入口")
        self.origins = {}
        self.asset = lru_cache(maxsize=64)(self._read)

    def _alias(self, m):
        raw = m[0]
        # Tiled maps and versioned CDN modules interpolate parameters in the browser.
        # Resolve the finished URL only against the archive's digest index.
        template = b"{" in raw and re.fullmatch(
            rb"https://[a-zA-Z0-9.-]+/[^?]{1,450}\.(?:png|webp|jpe?g|m?js)",
            raw,
            re.IGNORECASE,
        )
        if not template and "ext:" + sha256(raw).hexdigest() not in self.files:
            return raw
        url = raw.decode("ascii")
        origin = "https://" + urlsplit(url).netloc
        prefix = local_prefix(origin)
        self.origins[prefix[len(PREFIX) :]] = origin
        return (prefix + url[len(origin) :]).encode()

    def _read(self, key, prefix):
        digest, mime = self.files[key]
        if (
            not re.fullmatch("[0-9a-f]{64}", digest)
            or self.archive.getinfo(digest).file_size > SINGLE
        ):
            abort(404)
        body = self.archive.read(digest)
        if sha256(body).hexdigest() != digest:
            abort(404)
        if key != self.entry and mime == "text/html":
            abort(404)
        if "javascript" in mime or mime.startswith("text/"):
            body = ABSOLUTE.sub(self._alias, body)
            # Absolute imports inside a CDN module resolve against the CDN, not the document.
            if prefix and "javascript" in mime:
                body = IMPORT.sub(lambda m: m[1] + prefix.encode() + b"/", body)
        return body, mime

    def serve(self, policy):
        if (
            request.remote_addr != "127.0.0.1"
            or not re.fullmatch(r"127\.0\.0\.1:\d+", request.host)
            or request.headers.get("X-Local-Playback") != "1"
        ):
            abort(404)
        key = request.environ.get("RAW_URI", request.path).split("?", 1)[0]
        if key == "/" and self.entry != "/":
            return redirect(self.entry)
        prefix = ""
        if key.startswith(PREFIX):
            token, slash, suffix = key[len(PREFIX) :].partition("/")
            if not slash or token not in self.origins:
                abort(404)
            prefix = PREFIX + token
            url = self.origins[token] + "/" + suffix
            if request.query_string:
                url += "?" + request.query_string.decode("ascii")
            key = "ext:" + sha256(url.encode()).hexdigest()
        if key in self.files:
            body, mime = self.asset(key, prefix)
            response = Response(body, mimetype=mime)
        elif WORKER.fullmatch(key) and ".." not in key.split("/"):
            response = self.site.serve(key, private=True)
        else:
            abort(404)
        response.headers.update(
            {
                "Content-Security-Policy": policy.replace(
                    "connect-src 'self' data: blob:", "connect-src 'self'"
                ).replace("frame-src 'self' data: blob:", "frame-src 'none'")
                + "; frame-ancestors 'none'; worker-src 'self' blob:",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
                "Referrer-Policy": "no-referrer",
            }
        )
        return response


def compile_local(source, build):
    """Materialize localized project files at export. The project needs no player."""
    with ZipFile(source) as archive:
        bundle = LocalArchive(archive=archive)
        if bundle.local_paths is None:  # older archives retain snapshot behaviour
            return None
        folder = build / "templates" / ".local"
        folder.mkdir(exist_ok=True)
        objects = {}

        def emit(path, data, mime):
            digest = sha256(data).hexdigest()
            target = folder / digest
            if not target.exists():
                target.write_bytes(data)
            objects[path] = [digest, mime]

        for key in bundle.files:
            prefix = ""
            path = unquote(key)
            if key.startswith("ext:"):
                prefix, fingerprint = bundle.local_paths[key]
                path = "ext:" + fingerprint
            data, mime = bundle._read(key, prefix)
            if key == bundle.entry:
                controls = (
                    "<script>" + BADGE_JS + "\n" + LOCAL_FIND_JS + "</script>"
                ).encode()
                head = re.search(rb"<head\b[^>]*>", data, re.IGNORECASE) or re.search(
                    rb"<!doctype[^>]*>", data, re.IGNORECASE
                )
                pos = head.end() if head else 0
                data = data[:pos] + controls + data[pos:]
            emit(path, data, mime)
        # A worker can finish between the navigation response and asset harvesting.
        for worker in build.rglob("*worker*.js"):
            path = "/" + worker.relative_to(build).as_posix()
            if (
                path not in objects
                and WORKER.fullmatch(path)
                and worker.stat().st_size <= SINGLE
            ):
                emit(path, worker.read_bytes(), "application/javascript")
        return {"entry": unquote(bundle.entry), "objects": objects}


class Quiet(WSGIRequestHandler):
    def log_request(self, *args, **kw):
        pass


@contextmanager
def local_browser(ctx, path):
    from core.clone.demo import install_controls
    from core.prototype import app_for

    app = app_for(path, local_demo=True)
    with make_server(
        "127.0.0.1", 0, app, threaded=True, request_handler=Quiet
    ) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"

        def internal(route):
            req = route.request
            if not req.url.startswith(origin + "/") or req.method not in (
                "GET",
                "HEAD",
            ):
                return route.abort()
            route.continue_(headers={**req.headers, "X-Local-Playback": "1"})

        try:
            ctx.route("**/*", internal)
            ctx.route_web_socket("**/*", lambda ws: ws.close())
            install_controls(ctx)
            yield origin + "/"
        finally:
            server.shutdown()
            thread.join()
            app.extensions["offline_demo"].archive.close()
            app.extensions["offline_demo"].site.z.close()
