"""Optional, local-only replay of public educational examples. No browser storage or account APIs."""

import json
import re
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

FILE = "offline-demo.zip"
INDEX = "demo.json"
LIMIT = 36 * 1024 * 1024
SINGLE = 12 * 1024 * 1024
EXT = re.compile(
    r"\.(?:css|[cm]?js|svg|webp|png|gif|ico|jpe?g|woff2?|ttf|otf|avif|wasm)$",
    re.IGNORECASE,
)
SKIP = re.compile(
    r"analytics|beacon|tracking|gtag|pixel\.|clarity\.ms|telemetry|facebook\.net|hotjar|doubleclick|sentry",
    re.IGNORECASE,
)
PRIVATE = re.compile(
    r"""<input\b[^>]*(?:\btype\s*=\s*["']?password|\bautocomplete\s*=\s*["']?(?:one-time-code|current-password|cc-))|<form\b[^>]*\bmethod\s*=\s*["']?post|(?:csrf|xsrf)[-_]token""",
    re.IGNORECASE,
)
ORIGIN = "https://preview.invalid"
PREFIX = "/__offline_asset/"


def local_prefix(origin):
    return PREFIX + sha256(origin.encode()).hexdigest()[:24]


def streaming_shell(doc):
    # A streamed shell cannot resume React's original server stream offline.
    # Only select Umi's client renderer if both loader payloads are available.
    return all(
        marker in doc
        for marker in (
            '<!--$?--><template id="B:',
            "__UMI_LOADER_DATA__",
            "__UMI_METADATA_LOADER_DATA__",
        )
    )


def client_render(data):
    return re.sub(
        rb"\bhydrate:!0,useStream:!0,(?=routes:)",
        b"hydrate:!1,useStream:!1,",
        data,
        count=1,
    )


def permitted(cfg, url):
    p = urlsplit(url)
    return (
        cfg.get("offline_demo") is True
        and cfg.get("mode", "single") == "single"
        and not any(
            cfg.get(x)
            for x in (
                "cookie",
                "bearer",
                "disable_hydration",
                "proxy_fallback",
                "package",
            )
        )
        and p.scheme == "https"
        and p.hostname
        and not (p.query or p.username or p.password)
        and not re.search(
            r"/(?:login|signin|signup|account|checkout|auth|admin)(?:/|$)",
            p.path,
            re.IGNORECASE,
        )
    )


def remove_exports(doc):
    """Drop hidden-only POST widgets (e.g. export example code). Fail closed on user forms."""

    def scrub(m):
        form = m[0]
        if re.search(r"<(?:textarea|select)\b", form, re.IGNORECASE):
            return form
        inputs = re.findall(r"<input\b[^>]*>", form, re.IGNORECASE)
        if all(
            re.search(r"""\btype\s*=\s*["']?hidden\b""", x, re.IGNORECASE)
            for x in inputs
        ):
            return ""
        return form

    return re.sub(
        r"""<form\b[^>]*\bmethod\s*=\s*["']?post\b[^>]*>(?:(?!<form\b).)*?</form\s*>""",
        scrub,
        doc,
        flags=re.IGNORECASE | re.DOTALL,
    )


def public_version(query, script):
    if not query or re.fullmatch(
        r"(?:(?:v|version|hash)=[\w.-]{1,48}|[0-9]{10,14})", query
    ):
        return True
    if not script or len(query) > 8192 or not query.startswith("deps="):
        return False
    pins = unquote(query[5:]).split(",")
    return len(pins) <= 128 and all(
        re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+(?:[-.][\w.-]+)?", pin)
        for pin in pins
    )


def static_dictionary(path):
    # Only named, public documentation and language dictionaries. No API routes.
    return bool(
        re.fullmatch(
            r"/(?:[\w.@-]+/)*(?:learn|versions|locales?|i18n|mathmaps/[a-z0-9_-]+)\.json",
            path,
            re.IGNORECASE,
        )
        and not re.search(
            r"/(?:api|auth|admin|account|session|user|private)/", path, re.IGNORECASE
        )
    )


class Capture:
    def __init__(self, page, url):
        self.host = urlsplit(url).netloc
        self.finished = {}
        page.on("requestfinished", self.observe)

    def observe(self, req):
        p = urlsplit(req.url)
        dictionary = (
            req.resource_type in ("fetch", "xhr")
            and not p.query
            and static_dictionary(p.path)
        )
        if (
            req.method != "GET"
            or not dictionary
            and req.resource_type
            not in (
                "script",
                "stylesheet",
                "font",
                "image",
                "other",
            )
        ):
            return
        if (
            len(self.finished) >= 650
            or p.scheme != "https"
            or p.username
            or p.password
            or not (
                dictionary
                or EXT.search(p.path)
                or (
                    req.resource_type == "script"
                    and re.fullmatch(
                        r"/(?:@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+(?:[-.][\w.-]+)?(?:/[\w./-]+)?",
                        p.path,
                    )
                )
            )
            or SKIP.search(req.url)
            or not public_version(p.query, req.resource_type == "script")
        ):
            return
        self.finished.setdefault(req.url, req)

    def save(self, ws, doc, entry):
        if not doc or len(doc) > 4_000_000:
            return 0
        doc = remove_exports(doc)
        if PRIVATE.search(doc):
            return 0
        p = urlsplit(entry)
        if (
            p.netloc != self.host
            or p.scheme != "https"
            or not permitted({"offline_demo": True}, entry)
            or p.username
            or p.password
            or not re.fullmatch(r"/(?!/)[\w%./+@~-]*", unquote(p.path or "/"))
            or ".." in unquote(p.path).split("/")
        ):
            return 0

        def assets():
            for url, req in list(self.finished.items()):
                with suppress(Exception):
                    resp = req.response()
                    if (
                        not resp
                        or resp.status != 200
                        or int(resp.headers.get("content-length") or 0) > SINGLE
                    ):
                        continue
                    mime = (
                        resp.headers.get("content-type", "")
                        .split(";")[0]
                        .strip()
                        .lower()
                    )
                    if req.resource_type in ("fetch", "xhr"):
                        if mime not in ("application/json", "text/plain") or re.search(
                            "private|no-store",
                            resp.headers.get("cache-control", ""),
                            re.IGNORECASE,
                        ):
                            continue
                        data = resp.body()
                        if (
                            len(data) <= 1_000_000
                            and isinstance(json.loads(data), (dict, list))
                            and not re.search(
                                rb'"(?:access_token|password|secret|cookie|authorization|session|email)"\s*:',
                                data,
                                re.IGNORECASE,
                            )
                        ):
                            yield url, data, "application/json"
                        continue
                    if (
                        "javascript" not in mime
                        and not mime.startswith(("image/", "font/"))
                        and mime
                        not in {
                            "text/css",
                            "application/wasm",
                            "application/font-woff",
                            "application/octet-stream",
                        }
                    ):
                        continue
                    yield url, resp.body(), mime

        return write(ws, doc, entry, assets())


def write(ws, doc, entry, assets):
    p = urlsplit(entry)
    index = {"entry": p.path or "/", "files": {}, "local_paths": {}}
    render = streaming_shell(doc)
    total = 0
    seen = set()
    tmp = Path(ws) / (FILE + ".part")
    with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=3) as out:

        def put(key, data, mime):
            digest = sha256(data).hexdigest()
            if digest not in seen:
                out.writestr(digest, data)
                seen.add(digest)
            index["files"][key] = [digest, mime]

        for url, data, mime in assets:
            if not data or len(data) > SINGLE or total + len(data) > LIMIT:
                continue
            src = urlsplit(url)
            # Store foreign asset identifiers as digests. No request headers or full URL logs.
            key = (
                src.path
                if src.netloc == p.netloc
                else "ext:" + sha256(url.encode()).hexdigest()
            )
            if src.netloc != p.netloc:
                prefix = local_prefix("https://" + src.netloc)
                route = (
                    prefix + unquote(src.path) + ("?" + src.query if src.query else "")
                )
                index["local_paths"][key] = [prefix, sha256(route.encode()).hexdigest()]
            elif render and "javascript" in mime:
                data = client_render(data)
            if mime == "application/json" and src.netloc != p.netloc:
                origins = index.setdefault("dictionary_origins", [])
                if src.netloc not in origins:
                    origins.append(src.netloc)
            put(key, data, mime)
            total += len(data)
        if not any("javascript" in v[1] for v in index["files"].values()):
            count = 0
        else:
            put(index["entry"], doc.encode(), "text/html")
            out.writestr(INDEX, json.dumps(index))
            count = len(index["files"])
    if count:
        tmp.replace(Path(ws) / FILE)
    else:
        tmp.unlink(missing_ok=True)
    return count


def replay(ctx, path):
    """One disposable Chromium context. No web server, network, profiles or downloads."""
    from contextlib import ExitStack
    from io import BytesIO

    stack = ExitStack()
    try:
        archive = stack.enter_context(ZipFile(path))
        package = archive
        root = next(
            (
                n.removesuffix("prototype.json")
                for n in package.namelist()
                if n.endswith("/prototype.json") and n.count("/") == 1
            ),
            None,
        )
        if FILE in archive.namelist():
            if archive.getinfo(FILE).file_size > LIMIT + 16 * 1024 * 1024:
                raise ValueError("演示包超出容量上限")
            archive = stack.enter_context(ZipFile(BytesIO(archive.read(FILE))))
        if (
            INDEX not in archive.namelist()
            or archive.getinfo(INDEX).file_size > 1_000_000
        ):
            raise ValueError("没有离线演示，请在单页高级设置启用后重新生成")
        index = json.loads(archive.read(INDEX))
        files = index["files"]
        if (
            len(files) > 660
            or not index["entry"].startswith("/")
            or index["entry"].startswith("//")
        ):
            raise ValueError("无效的离线演示")

        hosts = [
            "https://" + host
            for host in index.get("dictionary_origins", [])[:12]
            if isinstance(host, str) and re.fullmatch(r"[a-zA-Z0-9.-]{1,253}", host)
        ]
        connect = "connect-src 'self' " + " ".join(hosts)

        def guard(route):
            req = route.request
            if req.method != "GET":
                return route.abort()
            url = urlsplit(req.url)
            local = url.scheme == "https" and url.netloc == "preview.invalid"
            key = url.path if local else "ext:" + sha256(req.url.encode()).hexdigest()
            match = files.get(key)
            if not match:
                # A worker may finish downloading after the main document settles.
                # Only consult static scripts from this same ZIP. Never fetch missing data.
                if (
                    local
                    and root
                    and not req.is_navigation_request()
                    and re.fullmatch(
                        r"/[\w./-]*worker[\w.-]*\.m?js", key, re.IGNORECASE
                    )
                    and ".." not in key.split("/")
                ):
                    name = root + key[1:]
                    with suppress(KeyError):
                        if package.getinfo(name).file_size <= SINGLE:
                            return route.fulfill(
                                body=package.read(name),
                                content_type="application/javascript",
                                headers={
                                    "Content-Security-Policy": "connect-src 'none'; form-action 'none'"
                                },
                            )
                return route.abort()
            digest, mime = match
            if (
                not re.fullmatch("[a-f0-9]{64}", digest)
                or archive.getinfo(digest).file_size > SINGLE
            ):
                return route.abort()
            if req.is_navigation_request() and (not local or key != index["entry"]):
                return route.abort()
            body = archive.read(digest)
            if sha256(body).hexdigest() != digest:
                return route.abort()
            headers = {
                "Content-Security-Policy": f"form-action 'none'; object-src 'none'; frame-src 'none'; base-uri 'self'; {connect}; worker-src 'self' blob:; frame-ancestors 'none'",
                "Referrer-Policy": "no-referrer",
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "no-store",
            }
            route.fulfill(content_type=mime, body=body, headers=headers)

        ctx.set_offline(True)
        ctx.route("**/*", guard)
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        install_controls(ctx)
        ctx.on("close", lambda *_: stack.close())
        return ORIGIN + index["entry"]
    except Exception:
        stack.close()
        raise


BADGE_JS = """document.addEventListener('submit', e => e.preventDefault(),true);
        document.addEventListener('DOMContentLoaded',()=>{
          const tag=document.createElement('span');
          tag.textContent='离线演示 · Offline';
          tag.style.cssText='position:fixed;bottom:5px;right:6px;z-index:2147483647;font:12px/22px system-ui;background:#143c30;color:white;border-radius:8px;padding:0 9px;pointer-events:none';
          document.body?.append(tag);
        },{once:true});"""


def install_controls(ctx):
    from core.clone.offline_controls import LOCAL_FIND_JS

    ctx.add_init_script(LOCAL_FIND_JS)
    ctx.add_init_script(BADGE_JS)
