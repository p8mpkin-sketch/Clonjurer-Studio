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

from core.clone import intro
from core.clone.demo import BADGE_JS, FILE, INDEX, LIMIT, PREFIX, SINGLE, local_prefix
from core.clone.gallery_preview import TEMPLATE
from core.clone.offline_controls import LOCAL_FIND_JS

ABSOLUTE = re.compile(rb"https://[A-Za-z0-9%_.,/@+~:;*|?=&{}$-]{3,8192}")
IMPORT = re.compile(rb"""(\b(?:from|import)\s*(?:\(\s*)?['"])/(?=[\w@])""")
WORKER = re.compile(r"/[\w./-]*worker[\w.-]*\.m?js", re.IGNORECASE)
SVELTE_CHUNK = re.compile(
    r"/_app/immutable/(?:chunks/[\w-]{8}|(?:entry|nodes)/[\w-]+\.[\w-]{8})\.js"
)
VERSIONED_STYLE = re.compile(
    r"/(?:_app/immutable/assets|assets)/[\w.-]+[.-][\w-]{8,16}\.(?:css|woff2)"
)
PUBLIC_CHUNK = re.compile(
    r"/(?:assets/(?:js/)?|_next/static/chunks/)(?:[\w-]+/){0,6}[\w.-]+[.-][0-9a-f]{8,40}\.m?js",
    re.IGNORECASE,
)
TILE_LAYER = re.compile(
    rb"""(\b(?:new\s+(?:L\.)?TileLayer|(?:L\.)?tileLayer)\s*\(\s*['"]"""
    rb"""((?:https://[\w.-]+)?/[\w./-]{0,480}\{z\}/\{x\}/\{y\}\.(?:png|webp|jpg))['"]\s*,\s*\{)"""
    rb"""([^{}]{0,1800})(?=\})"""
)


def native_tiles(body, levels):
    """Use the renderer's native scaling instead of empty image requests."""

    def clamp(match):
        path = match[2]
        if path.startswith(b"https://"):
            src = urlsplit(path.decode("ascii"))
            path = (local_prefix("https://" + src.netloc) + src.path).encode()
        level = levels.get(sha256(path).hexdigest())
        bounds = level if isinstance(level, list) else [level, level]
        if (
            len(bounds) != 2
            or not all(type(z) is int for z in bounds)
            or not 0 <= bounds[0] <= bounds[1] <= 24
            or b"NativeZoom" in match[3]
            or b"..." in match[3]
            or b"zoomOffset" in match[3]
            or b"zoomReverse" in match[3]
        ):
            return match[0]
        return (
            match[1]
            + f"maxNativeZoom:{bounds[1]},minNativeZoom:{bounds[0]},".encode()
            + match[3]
        )

    return TILE_LAYER.sub(clamp, body)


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
        self.native_zoom = index.get("native_zoom", {})
        if (
            len(self.files) > 660
            or self.entry not in self.files
            or not re.fullmatch(r"/(?!/)[\w%./+@~-]*", self.entry)
        ):
            raise ValueError("无效的演示入口")
        self.origin = index.get("origin", "")
        self.cdn_prefixes = {path[0] for path in (self.local_paths or {}).values()}
        self.dictionaries = {
            "https://" + host for host in index.get("dictionary_origins", ())
        }
        self.anchor = index.get("anchor", "")
        self.intro = index.get("intro")
        self.client_boot = index.get("client_boot") is True
        self.font_aliases = {
            fp: key
            for fp, key in index.get("font_aliases", {}).items()
            if re.fullmatch("[a-f0-9]{64}", fp)
            and key.startswith("ext:")
            and key in self.files
            and self.files[key][1].startswith("font/")
        }
        self.previews = self.cdn_prefixes.intersection(
            index.get("preview_prefixes", {})
        )
        self.origins = {}
        self.asset = lru_cache(maxsize=64)(self._read)

    def _alias(self, m):
        raw = m[0].replace(b"&amp;", b"&")
        url = raw.decode("ascii")
        try:
            u = urlsplit(url)
        except ValueError:
            return m[0]
        origin = "https://" + u.netloc
        prefix = local_prefix(origin)
        # Dotted version queries and CDN bases are often split across strings.
        # Only map actual captured objects and declared package namespaces.
        if self.origin == origin and u.path in self.files and u.path != self.entry:
            item = self.files[u.path]
            if item[1].startswith(("font/", "image/")) or item[1] in (
                "text/css",
                "application/font-woff",
            ):
                return m[0][len(origin) :]
        resource_base = prefix in self.cdn_prefixes and (
            (
                origin in self.dictionaries
                and not u.query
                and (
                    not u.path
                    or (
                        origin == "https://data.jsdelivr.com"
                        and u.path == "/v1/package/npm/"
                    )
                )
            )
            or re.fullmatch(r"/npm/@[a-zA-Z0-9._-]+", u.path)
            and not u.query
        )
        # Tiled maps and versioned CDN modules interpolate parameters in the browser.
        # Resolve the finished URL only against the archive's digest index.
        template = b"{" in raw and re.fullmatch(
            rb"https://[a-zA-Z0-9.-]+/[^?]{1,450}\.(?:png|webp|jpe?g|m?js)",
            raw,
            re.IGNORECASE,
        )
        if (
            not template
            and not resource_base
            and "ext:" + sha256(raw).hexdigest() not in self.files
        ):
            return m[0]
        self.origins[prefix[len(PREFIX) :]] = origin
        return prefix.encode() + m[0][len(origin) :]

    def _preview_base(self, match):
        origin = match[0][:-1].decode("ascii")
        prefix = local_prefix(origin)
        if prefix not in self.previews:
            return match[0]
        self.origins[prefix[len(PREFIX) :]] = origin
        return prefix.encode() + b"/"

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
            if self.previews and b"encodeURIComponent(" in body:
                body = TEMPLATE.sub(self._preview_base, body)
            body = ABSOLUTE.sub(self._alias, body)
            if self.native_zoom and isinstance(self.native_zoom, dict):
                body = native_tiles(body, self.native_zoom)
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
            if key not in self.files and not request.query_string:
                key = self.font_aliases.get(
                    sha256(request.path.encode()).hexdigest(), key
                )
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
                anchor = ""
                if isinstance(bundle.anchor, str) and re.fullmatch(
                    r"[A-Za-z0-9_-]{1,64}", bundle.anchor
                ):
                    anchor = (
                        "if(!location.hash)history.replaceState(history.state,'','#"
                        + bundle.anchor
                        + "');"
                    )
                controls = (
                    "<script>"
                    + anchor
                    + BADGE_JS
                    + "\n"
                    + LOCAL_FIND_JS
                    + "\n;"
                    + intro.script(bundle.intro)
                    + "</script>"
                ).encode()
                head = re.search(rb"<head\b[^>]*>", data, re.IGNORECASE) or re.search(
                    rb"<!doctype[^>]*>", data, re.IGNORECASE
                )
                pos = head.end() if head else 0
                data = data[:pos] + controls + data[pos:]
            emit(path, data, mime)
        for fp, key in bundle.font_aliases.items():
            if len(objects) >= 660:
                break
            objects.setdefault(
                "ext:" + fp, objects["ext:" + bundle.local_paths[key][1]]
            )
        # A prefetch can evict a response from Chromium before body() runs.
        # Use only already mirrored, versioned chunks and workers in this build.
        remaining = LIMIT - sum(
            f.stat().st_size for f in folder.iterdir() if f.is_file()
        )
        referenced_fonts = set()
        for script in sorted(build.rglob("*"), key=lambda p: p.suffix == ".woff2"):
            path = "/" + script.relative_to(build).as_posix()
            if path in objects or not (
                WORKER.fullmatch(path)
                or PUBLIC_CHUNK.fullmatch(path)
                or SVELTE_CHUNK.fullmatch(path)
                or VERSIONED_STYLE.fullmatch(path)
                or path in referenced_fonts
            ):
                continue
            if (
                len(objects) >= 660
                or not script.is_file()
                or script.is_symlink()
                or not script.resolve().is_relative_to(build.resolve())
                or not 0 < script.stat().st_size <= min(SINGLE, remaining)
            ):
                continue
            data = script.read_bytes()
            if data.lstrip().startswith(b"<"):
                continue
            if path.endswith(".woff2"):
                if not data.startswith(b"wOF2"):
                    continue
                mime = "font/woff2"
            else:
                if b"\x00" in data:
                    continue
                mime = "text/css" if path.endswith(".css") else "application/javascript"
                if mime == "text/css":
                    referenced_fonts.update(
                        m.decode()
                        for m in re.findall(rb"/static/fonts/[0-9a-f]{16}\.woff2", data)
                    )
            emit(path, data, mime)
            remaining -= len(data)
        info = {"entry": unquote(bundle.entry), "objects": objects}
        if any(key.endswith(".riv") for key in bundle.files):
            entry, _mime = bundle.asset(bundle.entry, "")
            if b'data-offline-motion="rive"' in entry:
                info["has_motion"] = True
        if bundle.intro:
            info["has_intro"] = True
        if bundle.client_boot:
            info["client_boot"] = True
        if isinstance(bundle.anchor, str) and re.fullmatch(
            r"[A-Za-z0-9_-]{1,64}", bundle.anchor
        ):
            info["anchor"] = bundle.anchor
        return info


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


@contextmanager
def delivered_browser(browser, build, viewport):
    """Check the compiled route table and actual project files without executing app.py."""
    from flask import Flask

    from core.clone.portable import portable_response

    manifest = json.loads((build / "prototype.json").read_text("utf-8"))
    index = manifest.get("local")
    if not index:
        raise ValueError("缺少独立交互工程")
    app = Flask("delivery", static_folder=None)

    @app.before_request
    def deliver():
        response = portable_response(
            index, manifest["routes"], lambda name: (build / name).read_bytes()
        )
        if response is None:
            abort(404)
        return response

    with make_server(
        "127.0.0.1", 0, app, threaded=True, request_handler=Quiet
    ) as server:
        url = f"http://127.0.0.1:{server.server_port}/"

        def guard(route):
            req = route.request
            if req.method not in ("GET", "HEAD") or not req.url.startswith(url):
                return route.abort()
            return route.continue_()

        thread = Thread(target=server.serve_forever, args=(0.025,), daemon=True)
        thread.start()
        try:
            with browser.new_context(
                viewport=viewport, service_workers="block", accept_downloads=False
            ) as ctx:
                ctx.route("**/*", guard)
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                yield ctx, url
        finally:
            server.shutdown()
            thread.join()
