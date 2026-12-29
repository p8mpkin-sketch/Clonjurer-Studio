"""Compress only the public workspace shell and static assets. No user data."""

import gzip
import re
from functools import lru_cache

from flask import request


@lru_cache(maxsize=80)
def _compress(source):
    return gzip.compress(source, compresslevel=5, mtime=0)


def prepare(response):
    if request.method != "GET" or request.endpoint not in (
        "static",
        "vendor_asset",
        "index_page",
        "full_console",
    ):
        return response
    if (
        request.endpoint in ("index_page", "full_console")
        and response.direct_passthrough
    ):
        return response
    if response.mimetype not in {
        "text/css",
        "text/javascript",
        "application/javascript",
        "text/html",
        "image/svg+xml",
    }:
        return response
    if re.fullmatch(r"/static/v2/app-[a-f0-9]{16}\.js", request.path):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if response.status_code not in (200, 304) or "Content-Encoding" in response.headers:
        return response
    response.vary.add("Accept-Encoding")
    if (
        response.status_code == 304
        or "Range" in request.headers
        or request.accept_encodings["gzip"] <= 0
    ):
        return response
    if not 1024 <= (response.content_length or 0) <= 1024**2:
        return response
    response.direct_passthrough = False
    source = response.get_data()
    compressed = _compress(source)
    if len(compressed) < len(source):
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        tag = response.get_etag()[0]
        if tag:
            response.set_etag(tag, weak=True)
    return response
