"""Finite same-origin image sets referenced by client-side image switches.

Only expand finite literal image lists or calls of a named image setter. At least
one sibling must have loaded successfully. No script execution or URL guessing.
"""

import json
import os
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin, urlsplit

_NAME = r"[A-Za-z0-9_-]{1,96}"
_EXT = r"\.(?:webp|png|jpe?g|avif|gif)"
IMAGE = re.compile(_NAME + _EXT, re.IGNORECASE)
_DIR = r"(?:[a-zA-Z0-9_-]{1,40}/){0,3}"
_PATH = _DIR + _NAME + _EXT
ASSET = re.compile(_PATH, re.IGNORECASE)
ARRAY = re.compile(r"\b(?:var|const|let)\s+(\w{1,64})\s*=\s*\[([^\[\]]{1,4096})\]")
SETTER = re.compile(
    r"\bfunction\s+(\w{1,64})\s*\(\s*(\w{1,64})\s*\)\s*\{"
    r".{0,800}?\.src\s*=\s*(?:['\"]("
    + _DIR
    + r")['\"]\s*\+\s*)?\2\s*\+\s*['\"]("
    + _EXT
    + r")['\"](?=\s*(?:;|}|$))",
    re.IGNORECASE | re.DOTALL,
)
TEMPLATE = re.compile(
    r"\bfunction\s+(\w{1,64})\s*\(\s*(\w{1,64})\s*\)\s*\{"
    r".{0,800}?\.src\s*=\s*\x60(" + _DIR + r")\$\{\2\}(" + _EXT + r")\x60",
    re.IGNORECASE | re.DOTALL,
)
LITERAL = re.compile(
    r"""['"](""" + _PATH + r""")['"]""",
    re.IGNORECASE,
)
INDEX = ".image-aliases.json"


def declared_sets(script):
    if len(script) > 256 * 1024 or ".src" not in script:
        return
    for number, match in enumerate(ARRAY.finditer(script)):
        if number >= 16:
            break
        var, body = match.groups()
        values = [
            LITERAL.fullmatch(v.strip()) for v in body.rstrip().rstrip(",").split(",")
        ]
        if (
            2 <= len(values) <= 16
            and all(values)
            and re.search(r"\.src\s*=\s*" + re.escape(var) + r"\s*\[", script)
        ):
            yield {v[1] for v in values}
    for setter in (SETTER, TEMPLATE):
        for number, match in enumerate(setter.finditer(script)):
            if number >= 8:
                break
            fn, _, prefix, ext = match.groups()
            if re.search(r"\bfunction\b", match[0][8:]):
                continue
            pattern = r"\b" + re.escape(fn) + r"\s*\(\s*['\"](" + _NAME + r")['\"]\s*\)"
            names = {
                (prefix or "") + value + ext for value in re.findall(pattern, script)
            }
            if 2 <= len(names) <= 16:
                yield names


def permitted(name):
    reserved = {
        "static",
        "templates",
        "cache",
        "logs",
        "api",
        "auth",
        "admin",
        "private",
        "account",
        "session",
    }
    return bool(ASSET.fullmatch(name)) and not reserved.intersection(
        name.lower().split("/")
    )


def destination(folder, name):
    if not permitted(name):
        return None
    dest = folder / name
    if dest.exists() or dest.is_symlink() or dest.resolve() != folder.resolve() / name:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    return dest


def mirror(engine, ctx, origin, results):
    doc = urlsplit(engine._target)
    counts = getattr(engine, "_main_counts", {})
    if (
        doc.scheme not in ("https", "http")
        or doc.username
        or doc.password
        or doc.query
        or not counts.get("btn")
        or not counts.get("imgs")
        or engine.cfg.get("cookie")
        or engine.cfg.get("bearer")
        or engine.cfg.get("mode", "single") != "single"
    ):
        return 0
    seen = {
        url
        for url, kind in engine._live_seen.items()
        if kind == "image" and url in results
    }
    if not seen:
        return 0
    scripts = [
        getattr(engine, "_runtime_source", None)
        or getattr(engine, "_src_html", None)
        or ""
    ]
    total = 0
    for url, info in results.items():
        if info["ext"] not in (".js", ".mjs") or info.get("size", 0) > 128 * 1024:
            continue
        remote = urlsplit(url)
        if (remote.scheme, remote.netloc) != (doc.scheme, doc.netloc):
            continue
        total += info["size"]
        if total > 512 * 1024:
            break
        scripts.append(Path(info["abs_path"]).read_text(errors="ignore"))
    candidates = set()
    for script in scripts:
        if len(script) > 256 * 1024 or ".src" not in script:
            continue
        for names in declared_sets(script):
            urls = {urljoin(engine._target, name) for name in names}
            if (
                seen & urls
                and len(candidates | urls) <= 16
                and len({url.rsplit("/", 1)[0] for url in urls}) == 1
                and all(permitted(urlsplit(url).path.lstrip("/")) for url in urls)
            ):
                candidates.update(urls)
    if not candidates:
        return 0
    missing = candidates - results.keys()
    if missing:
        engine._materialize(missing, origin, ctx=ctx, results=results)
    aliases = {}
    for url in sorted(candidates):
        item = results.get(url)
        name = urlsplit(url).path.lstrip("/")
        if not item or item.get("cat") != "img":
            continue
        path = destination(engine.ws, name)
        if path is None:
            continue
        source = Path(item["abs_path"])
        try:
            os.link(source, path)
        except OSError:
            shutil.copyfile(source, path)
        aliases[name] = source.name
    if aliases:
        (engine.ws / INDEX).write_text(json.dumps(aliases))
    return len(aliases)


def package_aliases(workspace, build):
    index = workspace / INDEX
    if not index.is_file() or index.is_symlink() or index.stat().st_size > 8192:
        return
    aliases = json.loads(index.read_text())
    for name, source in aliases.items():
        if not IMAGE.fullmatch(source):
            continue
        image = build / "static" / "img" / source
        if image.is_file() and not image.is_symlink():
            path = destination(build, name)
            if path:
                shutil.copyfile(image, path)
