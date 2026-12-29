"""Loopback-only reader shared by the trusted ZIP server and generated Flask projects.

This file is also embedded verbatim in app.py. Keep dependencies to Flask and stdlib.
"""

import hashlib
import re

from flask import Response, abort, redirect, request

LOCAL_POLICY = (
    "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; "
    "style-src 'self' 'unsafe-inline'; form-action 'none'; connect-src 'self'; "
    "object-src 'none'; frame-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
    "worker-src 'self' blob:"
)


def portable_response(index, routes, read_object):
    """Return None to use the ordinary snapshot on any non-local shared server."""
    if (
        request.remote_addr != "127.0.0.1"
        or not re.fullmatch(r"(?:127\.0\.0\.1|localhost):\d+", request.host)
        or request.headers.get("Forwarded")
        or request.headers.get("X-Forwarded-For")
    ):
        return None
    if request.method not in ("GET", "HEAD"):
        abort(405)
    if request.headers.get("Service-Worker") == "script":
        abort(404)
    path = request.path
    entry = index["entry"]
    if not re.fullmatch(r"/(?!/)[\w%./+@~-]*", entry) or ".." in entry.split("/"):
        abort(404)
    if path != entry and path in routes:
        return redirect(entry, 302)
    # External modules and tiles are indexed by the hash of their local URL,
    # including pinned version queries. Never resolve an upstream host at runtime.
    if path.startswith("/__offline_asset/"):
        url = path.encode()
        if request.query_string:
            url += b"?" + request.query_string
        path = "ext:" + hashlib.sha256(url).hexdigest()
    item = index["objects"].get(path)
    if not item:
        abort(404)
    digest, mime = item
    if not re.fullmatch("[0-9a-f]{64}", digest):
        abort(404)
    if not re.fullmatch(r"[\w.+-]+/[\w.+-]+", mime) or (
        mime == "text/html" and path != entry
    ):
        abort(404)
    try:
        body = read_object("templates/.local/" + digest)
    except (KeyError, OSError):
        abort(404)
    if hashlib.sha256(body).hexdigest() != digest:
        abort(404)
    response = Response(body, mimetype=mime)
    response.headers.update(
        {
            "Content-Security-Policy": LOCAL_POLICY,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
        }
    )
    return response
