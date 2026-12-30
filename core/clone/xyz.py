"""Read optional, administrator-supplied local XYZ layers. Never prefetch tiles from a network."""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error

TILE = re.compile(r"/([0-9]{1,2})/([0-9]{1,9})/([0-9]{1,9})\.png")
MAX_BYTES = 1024**2


class LocalTiles:
    def __init__(self):
        directory = os.getenv("CLONER_XYZ_DIR")
        self.root = Path(directory).resolve(strict=True) if directory else None
        self.host = os.getenv("CLONER_XYZ_HOST", "tile.openstreetmap.org").lower()
        if not re.fullmatch(r"[a-z0-9.-]+", self.host):
            raise ValueError("Invalid XYZ host")
        self.loads = {}
        self.levels = set()
        self.center = None
        self.footprints = {}

    def accepts(self, url):
        src = urlsplit(url)
        return (
            src.scheme == "https"
            and src.netloc == self.host
            and not src.query
            and bool(TILE.fullmatch(src.path))
        )

    def read(self, z, x, y):
        if self.root is None or not (
            0 <= z <= 24 and 0 <= min(x, y) <= max(x, y) < 2**z
        ):
            return None
        p = self.root / str(z) / str(x) / f"{y}.png"
        if not p.is_file() or p.resolve() != p or p.stat().st_size > MAX_BYTES:
            return None
        data = p.read_bytes()
        return data if data.startswith(b"\x89PNG\r\n\x1a\n") else None

    def route(self, route):
        req = route.request
        try:
            m = TILE.fullmatch(urlsplit(req.url).path)
            if req.method != "GET" or not m or not self.accepts(req.url):
                return route.abort()
            key = tuple(map(int, m.groups()))
            data = self.read(*key)
            if not data:
                return route.abort()
            if len(self.loads) < 96:
                self.loads[key] = req.url
            route.fulfill(
                content_type="image/png",
                body=data,
                headers={"Access-Control-Allow-Origin": "*"},
            )
        except (OSError, Error):
            try:
                route.abort()
            except Error:
                pass

    def locate(self, page):
        if not self.loads:
            return
        # Use the centre of the enclosing map viewport, even for embedded maps.
        row = page.evaluate(
            """urls => {
            for (const img of document.images) {
                const url=img.currentSrc || img.src;
                if (!urls.includes(url) || !img.naturalWidth) continue;
                const box=img.getBoundingClientRect();
                const map=img.closest('.leaflet-container')?.getBoundingClientRect();
                if (box.width && box.height) return [url,
                    ((map ? map.left+map.width/2 : innerWidth/2)-box.left)/box.width,
                    ((map ? map.top+map.height/2 : innerHeight/2)-box.top)/box.height];
            }
        }""",
            list(self.loads.values()),
        )
        if row:
            for (z, x, y), url in self.loads.items():
                if url == row[0]:
                    self.center = z, x + row[1], y + row[2]
                    break

    def extras(self):
        if not self.loads:
            return
        # Require complete footprints. A missing edge must never override the
        # last usable native level. Keep the same visible centre at each zoom.
        z = max(k[0] for k in self.loads)
        xs = [x for level, x, y in self.loads if level == z]
        ys = [y for level, x, y in self.loads if level == z]
        if len(xs) < 4:
            return
        cx, cy = (min(xs) + max(xs) + 1) / 2, (min(ys) + max(ys) + 1) / 2
        if self.center and self.center[0] == z:
            _, cx, cy = self.center
        self.levels.add(z)
        self.footprints[z] = {
            (str(x), str(y)) for level, x, y in self.loads if level == z
        }
        budget = 14 * 1024**2
        for d in (1, -1, 2):
            if z + d < 0 or z + d > 24 or (d == 2 and z + 1 not in self.levels):
                continue

            def span(center, values, d=d):
                mid = int(center * (2**d))
                half = (max(values) - min(values) + 2) // 2 + 1
                return range(mid - half, mid + half)

            cols, rows = span(cx, xs), span(cy, ys)
            if len(cols) * len(rows) > 100:
                continue
            keys = [(z + d, x, y) for x in cols for y in rows]
            data = {}
            size = 0
            for k in keys:
                tile = self.read(*k)
                if not tile or size + len(tile) > budget:
                    break
                size += len(tile)
                data[k] = tile
            if len(data) != len(keys):
                continue
            budget -= size
            self.levels.add(z + d)
            self.footprints[z + d] = {(str(x), str(y)) for level, x, y in keys}
            for (level, x, y), body in data.items():
                yield f"https://{self.host}/{level}/{x}/{y}.png", body, "image/png"
