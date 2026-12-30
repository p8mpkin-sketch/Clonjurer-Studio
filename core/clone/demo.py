"""Optional, local-only replay of public educational examples. No browser storage or account APIs."""

import json
import re
import socket
from contextlib import contextmanager, suppress
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from core.clone.gallery_preview import declared_previews, public_preview, vector_preview

FILE = "offline-demo.zip"
INDEX = "demo.json"
LIMIT = 36 * 1024 * 1024
SINGLE = 12 * 1024 * 1024
EXT = re.compile(
    r"\.(?:css|[cm]?js|svg|webp|png|gif|ico|jpe?g|woff2?|ttf|otf|avif|wasm)$",
    re.IGNORECASE,
)
CDN_IMAGE = re.compile(r"/(?:[\w.-]+/){0,3}afts/img/[A-Za-z0-9*_-]{12,96}/original")
PINNED_PACKAGE = re.compile(r"^(/npm/(?:@[\w.-]+/)?[\w.-]+)@\d+\.\d+\.\d+/")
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
BINARY = {
    ".wasm": (b"\x00asm", "application/wasm"),
    ".riv": (b"RIVE", "application/octet-stream"),
}
FONT_PATH = re.compile(
    r"/fonts/(?:[\w.-]+/){0,5}[\w.-]+[-.][0-9a-f]{12,64}\.woff2$", re.IGNORECASE
)


def public_binary(p, host):
    """Only compiled static assets requested by the page itself, never an API."""
    return (
        p.netloc == host
        and not p.query
        and re.fullmatch(r"/(?:[\w.-]+/)*[\w.-]+\.(?:riv|wasm)", p.path)
        and not re.search(
            r"/(?:api|auth|admin|account|session|user|private|\.\.?)/",
            p.path,
            re.IGNORECASE,
        )
    )


def local_prefix(origin):
    return PREFIX + sha256(origin.encode()).hexdigest()[:24]


def streaming_shell(doc):
    # A streamed shell cannot resume React's original server stream offline.
    # Only select Umi's client renderer if both loader payloads are available.
    if not all(
        marker in doc
        for marker in ("__UMI_LOADER_DATA__", "__UMI_METADATA_LOADER_DATA__")
    ):
        return False
    # A resolved React suspense stream still contains server URLs, locale and
    # other origin-dependent state. Rebuild it using its own Umi client router.
    return '<!--$?--><template id="B:' in doc or (
        '<div id="root"><!--$-->' in doc
        and "<!--/$-->" in doc
        and "window.__UMI_METADATA_LOADER_DATA__" in doc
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


def icon_set(p):
    return (
        p.netloc == "api.iconify.design"
        and re.fullmatch(r"/[a-z0-9-]{1,48}\.json", p.path)
        and re.fullmatch(
            r"icons=[a-z0-9-]{1,64}(?:,[a-z0-9-]{1,64}){0,60}", unquote(p.query)
        )
    )


def public_font_css(p):
    """Only the documented stylesheet parameters, no free text or auth fields."""
    return (
        p.netloc == "fonts.googleapis.com"
        and p.path in ("/css", "/css2", "/icon")
        and len(p.query) <= 1024
        and "family=" in p.query
        and all(
            re.fullmatch(
                r"(?:family=[A-Za-z0-9+.:,@_;| -]{1,240}|display=(?:swap|auto|optional|block|fallback)|subset=[a-z,-]{1,64})",
                unquote(a),
            )
            for a in p.query.split("&")
        )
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


def npm_index(p):
    """Public release index for a named package, with no search or version query."""
    return (
        p.scheme == "https"
        and p.netloc == "data.jsdelivr.com"
        and not p.query
        and not p.fragment
        and bool(
            re.fullmatch(
                r"/v1/package/npm/(?:@[a-z0-9][a-z0-9._-]{0,80}/)?[a-z0-9][a-z0-9._-]{0,139}",
                p.path,
            )
        )
    )


def release_index(data):
    """Retain only version numbers and distribution tags used in documentation."""
    if len(data) > 256_000:
        return None
    try:
        info = json.loads(data)
    except (ValueError, RecursionError):
        return None
    if not isinstance(info, dict):
        return None
    versions, tags = info.get("versions"), info.get("tags")
    if (
        not isinstance(versions, list)
        or not 1 <= len(versions) <= 6000
        or not isinstance(tags, dict)
        or not 1 <= len(tags) <= 100
    ):
        return None
    if not all(
        isinstance(v, str)
        and re.fullmatch(
            r"[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}(?:[-+][a-zA-Z0-9.+-]{1,56})?", v
        )
        for v in versions
    ):
        return None
    known = set(versions)
    if not all(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,31}", k)
        and isinstance(v, str)
        and v in known
        for k, v in tags.items()
    ):
        return None
    return json.dumps(
        {"versions": versions, "tags": tags}, separators=(",", ":")
    ).encode()


def static_dictionary(path):
    # Only named, public documentation and language dictionaries. No API routes.
    return bool(
        re.fullmatch(
            r"/(?:[\w.@-]+/)*(?:learn|versions|locales?|i18n|sponsors|mathmaps/[a-z0-9_-]+)\.json",
            path,
            re.IGNORECASE,
        )
        and not re.search(
            r"/(?:api|auth|admin|account|session|user|private)/", path, re.IGNORECASE
        )
    )


FACETS = frozenset(("/api/categories", "/api/tags"))


def catalog_terms(data):
    """Accept only a bounded slug -> short search terms vocabulary."""
    if len(data) > 1_000_000:
        return None
    try:
        obj = json.loads(data)
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or not 2 <= len(obj) <= 12000:
        return None
    for slug, words in obj.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", slug):
            return None
        if not isinstance(words, list) or len(words) > 128:
            return None
        for word in words:
            if (
                not isinstance(word, str)
                or not 0 < len(word) <= 64
                or re.search(
                    r"[\x00-\x1f]|[^\s@]@[\w.-]+|://|[a-zA-Z0-9]{28,}|<\w", word
                )
            ):
                return None
    return obj


def gallery_bitmap(data, mime):
    """Check the real image format and dimensions before retaining a thumbnail."""
    from io import BytesIO

    from PIL import Image

    formats = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
    if mime not in formats:
        return False
    try:
        with Image.open(BytesIO(data), formats=[formats[mime]]) as img:
            if min(img.size) < 32 or max(img.size) > 4096:
                return False
            img.verify()
            return True
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        return False


def gallery_paths(doc):
    """Only explicit, same-origin, fingerprinted fallback images for lazy galleries."""
    images = re.findall(
        r"""<noscript>\s*<img\b[^>]{0,1200}?\ssrc=["'](/(?:assets|static)/(?:[A-Za-z0-9_-]+/){0,4}[A-Za-z0-9_][A-Za-z0-9_.-]{0,150}[-.][a-f0-9]{7,32}(?:[.][0-9]{2,4})?[.](?:png|webp|jpe?g))["'][^>]{0,1200}>\s*</noscript>""",
        doc,
        re.IGNORECASE,
    )
    return list(dict.fromkeys(p for p in images if ".." not in p))[:320]


class Capture:
    def __init__(self, page, url):
        self.host = urlsplit(url).netloc
        self.viewport = getattr(page, "viewport_size", None)
        self.finished = {}
        self.responses = {}
        self.gallery = set()
        self.previews = set()
        page.on("requestfinished", self.observe)

    def observe(self, req):
        p = urlsplit(req.url)
        if (
            req.method == "GET"
            and req.resource_type == "image"
            and len(self.previews) < 128
            and public_preview(req.url)
        ):
            self.previews.add(req.url)
        icons = req.resource_type in ("fetch", "xhr") and icon_set(p)
        font_css = req.resource_type == "stylesheet" and public_font_css(p)
        dictionary = (
            req.resource_type in ("fetch", "xhr")
            and not p.query
            and (
                static_dictionary(p.path)
                or req.url in self.gallery
                or npm_index(p)
                or (p.netloc == self.host and p.path in FACETS)
            )
        )
        binary = req.resource_type in ("fetch", "xhr", "other") and public_binary(
            p, self.host
        )
        if (
            req.method != "GET"
            or not (dictionary or binary or icons)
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
                or icons
                or font_css
                or binary
                or req.url in self.previews
                or EXT.search(p.path)
                or (
                    req.resource_type == "image"
                    and not p.query
                    and CDN_IMAGE.fullmatch(p.path)
                )
                or (
                    req.resource_type == "script"
                    and re.fullmatch(
                        r"/(?:@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+(?:[-.][\w.-]+)?(?:/[\w./-]+)?",
                        p.path,
                    )
                )
            )
            # A product name in a hashed thumbnail filename can contain
            # "analytics". Only the predeclared same-origin image list may
            # match there. Keep excluding telemetry hosts and directories.
            or SKIP.search(
                req.url.rsplit("/", 1)[0] if req.url in self.gallery else req.url
            )
            or not (
                icons
                or font_css
                or public_version(p.query, req.resource_type == "script")
            )
        ):
            return
        # Keep the first completed request. A later prefetch of the same URL
        # may only expose a cache-validation response with no readable body.
        self.finished.setdefault(req.url, req)

    def save(
        self, ws, doc, entry, *, harvested=None, local_tiles=None, initial_dialog=None
    ):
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

        preview_images = declared_previews(doc, self.previews)

        def assets():
            catalogs = {}
            for url, req in list(self.finished.items()):
                with suppress(Exception):
                    # A completed response may already have been read by the
                    # capture listener. Avoid a second browser RPC for it.
                    resp = self.responses.get(id(req)) or req.response()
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
                    if url in self.previews:
                        if (
                            url not in preview_images
                            or req.resource_type != "image"
                            or "set-cookie" in resp.headers
                            or re.search(
                                "private|no-store",
                                resp.headers.get("cache-control", ""),
                                re.IGNORECASE,
                            )
                            or re.search(
                                "cookie|authorization",
                                resp.headers.get("vary", ""),
                                re.IGNORECASE,
                            )
                        ):
                            continue
                        data = (harvested or {}).get(id(req))
                        if data is None:
                            data = resp.body()
                        if mime == "image/svg+xml":
                            safe = vector_preview(data)
                            if safe:
                                yield url, safe, mime
                        elif len(data) <= 1_000_000 and gallery_bitmap(data, mime):
                            yield url, data, mime
                        continue
                    if url in self.gallery:
                        if (
                            mime not in {"image/png", "image/webp", "image/jpeg"}
                            or "set-cookie" in resp.headers
                            or re.search(
                                "private|no-store",
                                resp.headers.get("cache-control", ""),
                                re.IGNORECASE,
                            )
                            or re.search(
                                "cookie|authorization",
                                resp.headers.get("vary", ""),
                                re.IGNORECASE,
                            )
                        ):
                            continue
                        data = (harvested or {}).get(id(req))
                        if data is None:
                            data = resp.body()
                        if len(data) <= 1_000_000 and gallery_bitmap(data, mime):
                            yield url, data, mime
                        continue
                    if CDN_IMAGE.fullmatch(urlsplit(url).path) and (
                        mime
                        not in (
                            "image/jpeg",
                            "image/png",
                            "image/gif",
                            "image/webp",
                            "image/avif",
                            "image/svg+xml",
                        )
                        or re.search(
                            r"private|no-store",
                            resp.headers.get("cache-control", ""),
                            re.IGNORECASE,
                        )
                    ):
                        continue
                    if public_binary(urlsplit(url), self.host):
                        if mime not in (
                            "application/wasm",
                            "application/octet-stream",
                            "application/x-rive",
                        ) or re.search(
                            r"private|no-store",
                            resp.headers.get("cache-control", ""),
                            re.IGNORECASE,
                        ):
                            continue
                        signature, kind = BINARY[Path(url).suffix]
                        data = resp.body()
                        if data.startswith(signature) and len(data) <= SINGLE:
                            yield url, data, kind
                        continue
                    if req.resource_type in ("fetch", "xhr"):
                        if mime not in ("application/json", "text/plain") or re.search(
                            "private|no-store",
                            resp.headers.get("cache-control", ""),
                            re.IGNORECASE,
                        ):
                            continue
                        data = resp.body()
                        path = urlsplit(url).path
                        if npm_index(urlsplit(url)):
                            if (
                                mime == "application/json"
                                and "set-cookie" not in resp.headers
                                and not re.search(
                                    "cookie|authorization",
                                    resp.headers.get("vary", ""),
                                    re.IGNORECASE,
                                )
                            ):
                                public = release_index(data)
                                if public:
                                    yield url, public, "application/json"
                            continue
                        if path in FACETS:
                            if (
                                mime == "application/json"
                                and urlsplit(url).netloc == self.host
                                and not urlsplit(url).query
                                and "set-cookie" not in resp.headers
                                and not re.search(
                                    "cookie|authorization",
                                    resp.headers.get("vary", ""),
                                    re.IGNORECASE,
                                )
                            ):
                                values = catalog_terms(data)
                                if values:
                                    catalogs[path] = values
                            continue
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
                    # Only reuse exactly this browser request, never a URL-only cache hit.
                    cached = (harvested or {}).get(id(req))
                    yield url, cached if cached is not None else resp.body(), mime
            # The search index is meaningful only as a matching pair. Do not
            # expose a general API, raw headers or any unvalidated response.
            if (
                catalogs.keys() == FACETS
                and catalogs["/api/categories"].keys() == catalogs["/api/tags"].keys()
            ):
                for path, values in catalogs.items():
                    body = json.dumps(
                        values, ensure_ascii=False, separators=(",", ":")
                    ).encode()
                    yield "https://" + self.host + path, body, "application/json"

        def complete():
            yield from assets()
            if local_tiles is not None:
                yield from local_tiles.extras()

        return write(
            ws,
            doc,
            entry,
            complete(),
            local_tiles=local_tiles,
            viewport=self.viewport,
            initial_dialog=initial_dialog,
        )


def write(
    ws, doc, entry, assets, *, local_tiles=None, viewport=None, initial_dialog=None
):
    p = urlsplit(entry)
    index = {
        "entry": p.path or "/",
        "files": {},
        "local_paths": {},
        "origin": "https://" + p.netloc,
    }
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", p.fragment):
        index["anchor"] = p.fragment
    if initial_dialog and len(json.dumps(initial_dialog)) < 48000:
        index["intro"] = initial_dialog
    if isinstance(viewport, dict):
        index["viewport"] = viewport
    render = streaming_shell(doc)
    total = 0
    seen = set()
    fonts = {}
    font_aliases = {}
    tile_groups = {}
    tmp = Path(ws) / (FILE + ".part")
    with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=3) as out:

        def put(key, data, mime):
            digest = sha256(data).hexdigest()
            if digest not in seen:
                # The bundle is itself packaged in the downloadable project.
                # Deflating compressed bitmaps twice wastes CPU on large galleries.
                if mime in {
                    "image/jpeg",
                    "image/png",
                    "image/webp",
                    "image/avif",
                    "font/woff2",
                }:
                    out.writestr(digest, data, compress_type=ZIP_STORED)
                else:
                    out.writestr(digest, data)
                seen.add(digest)
            index["files"][key] = [digest, mime]

        for url, data, mime in assets:
            if (
                not data
                or len(data) > SINGLE
                or total + len(data) > LIMIT
                or len(index["files"]) >= 659
            ):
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
                if public_preview(url) and mime.startswith("image/"):
                    index.setdefault("preview_prefixes", {})[prefix] = True
                # Some font loaders compute an unversioned package path from
                # import.meta.url. Bind it only when a single captured version exists.
                if (
                    not src.query
                    and mime.startswith("font/")
                    and data.startswith((b"wOF2", b"wOFF"))
                ):
                    alt = PINNED_PACKAGE.sub(r"\1/", unquote(src.path))
                    if alt != unquote(src.path):
                        route_hash = sha256((prefix + alt).encode()).hexdigest()
                        font_aliases.setdefault(route_hash, set()).add(key)
            elif render and "javascript" in mime:
                updated = client_render(data)
                if updated != data:
                    index["client_boot"] = True
                    data = updated
            if mime == "application/json" and src.netloc != p.netloc:
                origins = index.setdefault("dictionary_origins", [])
                if src.netloc not in origins:
                    origins.append(src.netloc)
            put(key, data, mime)
            # Record actual public XYZ imagery only. Never request adjacent
            # tiles or infer the contents of an unobserved zoom level.
            if mime.startswith("image/") and not src.query:
                tile = re.fullmatch(
                    r"(/[\w./-]*/|/)(\d{1,2})/(\d{1,9})/(\d{1,9})(\.(?:png|webp|jpg))",
                    src.path,
                )
                if tile:
                    base, z, x, y, ext = tile.groups()
                    if 0 <= int(z) <= 24 and max(int(x), int(y)) < 2 ** int(z):
                        route = (
                            (prefix if src.netloc != p.netloc else "")
                            + base
                            + "{z}/{x}/{y}"
                            + ext
                        )
                        tile_groups.setdefault(route, {}).setdefault(int(z), set()).add(
                            (x, y)
                        )
            # Some webfont loaders prepend a CDN base at runtime and fall back
            # to the same hashed /fonts/... path offline. Do not guess by family.
            if src.netloc != p.netloc and data.startswith(b"wOF2") and not src.query:
                font = FONT_PATH.search(src.path)
                if font and ".." not in font[0].split("/"):
                    fonts.setdefault(font[0], set()).add(index["files"][key][0])
            total += len(data)
        index["font_aliases"] = {
            fp: next(iter(keys)) for fp, keys in font_aliases.items() if len(keys) == 1
        }
        for path, digests in fonts.items():
            if (
                len(digests) == 1
                and path not in index["files"]
                and len(index["files"]) < 659
            ):
                index["files"][path] = [next(iter(digests)), "font/woff2"]
        for route, levels in tile_groups.items():
            if (
                local_tiles
                and route.startswith(local_prefix("https://" + local_tiles.host) + "/")
                and local_tiles.levels
            ):
                keys = sorted(
                    z
                    for z, coords in local_tiles.footprints.items()
                    if coords and coords.issubset(levels.get(z, set()))
                )
                local_tiles.levels = set(keys)
                if (
                    keys
                    and keys == list(range(keys[0], keys[-1] + 1))
                    and all(len(levels[z]) >= 4 for z in keys)
                ):
                    index.setdefault("native_zoom", {})[
                        sha256(route.encode()).hexdigest()
                    ] = [keys[0], keys[-1]]
                    continue
            if len(levels) == 1:
                z, coords = next(iter(levels.items()))
                if len(coords) >= 4:
                    index.setdefault("native_zoom", {})[
                        sha256(route.encode()).hexdigest()
                    ] = z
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


@contextmanager
def isolated(browser, path, viewport=None):
    """Open the original URL only in a disposable, offline browser context."""
    # The virtual server is reachable, even though the external network is not.
    # Reserve a non-listening socket as the fail-closed upstream. Unhandled HTTP,
    # including loopback, cannot connect even outside the request handler.
    with socket.socket() as deny:
        deny.bind(("127.0.0.1", 0))
        proxy = {
            "server": f"http://127.0.0.1:{deny.getsockname()[1]}",
            "bypass": "<-loopback>",
        }
        with browser.new_context(
            viewport=viewport,
            locale="en-US",
            service_workers="block",
            accept_downloads=False,
            proxy=proxy,
        ) as ctx:
            yield (
                ctx,
                _mount(ctx, path, preserve_origin=True, restore_size=viewport is None),
            )


def replay(ctx, path):
    ctx.set_offline(True)
    return _mount(ctx, path, preserve_origin=False)


def _mount(ctx, path, *, preserve_origin, restore_size=False):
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
        if restore_size:
            size = index.get("viewport", {"width": 1440, "height": 900})
            if isinstance(size, dict) and all(
                type(size.get(k)) is int and 240 <= size[k] <= 4096
                for k in ("width", "height")
            ):
                ctx.on(
                    "page",
                    lambda page: page.set_viewport_size(
                        {k: size[k] for k in ("width", "height")}
                    ),
                )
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
        origin = ORIGIN
        if preserve_origin:
            archived = index.get("origin", ORIGIN)
            if not re.fullmatch(r"https://[a-zA-Z0-9.-]{1,253}", archived):
                raise ValueError("归档没有可用的公开 HTTPS 来源")
            origin = archived

        def guard(route):
            req = route.request
            if req.method != "GET":
                return route.abort()
            url = urlsplit(req.url)
            local = url.scheme == "https" and "https://" + url.netloc == origin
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
            if index.get("native_zoom") and (
                mime == "text/html" or "javascript" in mime
            ):
                from core.clone.demo_http import native_tiles

                body = native_tiles(body, index["native_zoom"])
            headers = {
                "Content-Security-Policy": f"form-action 'none'; object-src 'none'; frame-src 'none'; base-uri 'self'; {connect}; worker-src 'self' blob:; frame-ancestors 'none'",
                "Referrer-Policy": "no-referrer",
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "no-store",
            }
            route.fulfill(content_type=mime, body=body, headers=headers)

        ctx.route("**/*", guard)
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        install_controls(ctx)
        ctx.on("close", lambda *_: stack.close())
        anchor = index.get("anchor", "")
        suffix = (
            "#" + anchor
            if isinstance(anchor, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", anchor)
            else ""
        )
        return origin + index["entry"] + suffix
    except Exception:
        stack.close()
        raise


BADGE_JS = Path(__file__).with_name("offline_status.js").read_text(encoding="utf-8")


def install_controls(ctx):
    from core.clone.offline_controls import LOCAL_FIND_JS

    ctx.add_init_script(LOCAL_FIND_JS)
    ctx.add_init_script(BADGE_JS)
