"""Build local Leaflet test tiles from the ODbL Geofabrik Greater London PBF, without a tile API."""

import math
import sys
from pathlib import Path

import osmium
from PIL import Image, ImageDraw, ImageFont

LON, LAT = -0.09, 51.505
WIDTH, HEIGHT = 10, 8


def project(lon, lat, z):
    return (
        (lon + 180) / 360 * 2**z,
        (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z,
    )


def read_data(file):
    paths = []
    ways = (
        osmium.FileProcessor(file)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
    )
    ways = ways.with_filter(
        osmium.filter.KeyFilter(
            "highway",
            "natural",
            "leisure",
            "waterway",
            "landuse",
            "railway",
            "building",
        )
    )
    for w in ways:
        if len(w.nodes) < 2:
            continue
        first = w.nodes[0].location
        if (
            not first.valid()
            or abs(first.lon - LON) > 0.52
            or abs(first.lat - LAT) > 0.31
        ):
            continue
        x, y = first.lon, first.lat
        t = w.tags
        road = t.get("highway")
        if t.get("natural") == "water" or t.get("waterway") == "riverbank":
            layer = 2
        elif t.get("leisure") in ("park", "garden", "pitch", "nature_reserve") or t.get(
            "landuse"
        ) in ("grass", "forest", "recreation_ground", "meadow"):
            layer = 1
        elif t.get("waterway") in ("canal", "river"):
            layer = 3
        elif road in ("motorway", "trunk", "primary"):
            layer = 9
        elif road in ("secondary", "tertiary"):
            layer = 8
        elif road in (
            "residential",
            "unclassified",
            "living_street",
            "service",
            "pedestrian",
        ):
            layer = 7
        elif t.get("railway") == "rail":
            layer = 6
        elif abs(x - LON) < 0.14 and abs(y - LAT) < 0.09 and "building" in t:
            layer = 4
        elif (
            abs(x - LON) < 0.1
            and abs(y - LAT) < 0.06
            and road in ("cycleway", "footway", "path")
        ):
            layer = 5
        else:
            continue
        xy = [project(n.lon, n.lat, 12) for n in w.nodes if n.location.valid()]
        if len(xy) > 1:
            paths.append((layer, xy, t.get("name", "")))
    return sorted(paths, key=lambda item: item[0])


def render(paths, z, root):
    cx, cy = project(LON, LAT, z)
    x0, y0 = int(cx) - WIDTH // 2, int(cy) - HEIGHT // 2
    scale = 2 ** (z - 12)
    im = Image.new("RGB", (WIDTH * 256, HEIGHT * 256), "#eeeae3")
    draw = ImageDraw.Draw(im)
    labels = []
    for k, coords, name in paths:
        x, y = coords[0]
        if not (-2 < x * scale - x0 < WIDTH + 2 and -2 < y * scale - y0 < HEIGHT + 2):
            continue
        if k in (4, 5) and z < 14 or k == 7 and z < 13:
            continue
        pts = [
            (round((a * scale - x0) * 256), round((b * scale - y0) * 256))
            for a, b in coords
        ]
        if k in (1, 2, 4):
            if len(pts) > 2 and pts[0] == pts[-1]:
                draw.polygon(pts, fill={1: "#badba8", 2: "#8ecbe5", 4: "#dacfbe"}[k])
        else:
            wide = max(1, round((z - 11) * 0.86))
            width = {3: wide * 3, 5: 1, 6: 1, 7: wide, 8: wide + 1, 9: wide + 2}[k]
            color = {
                3: "#8ecbe5",
                5: "#dbbfb3",
                6: "#888c8a",
                7: "white",
                8: "#ffe8a9",
                9: "#fac28d",
            }[k]
            if k >= 8:
                draw.line(pts, "#dbb078", width=width + 2, joint="curve")
            draw.line(pts, color, width=width, joint="curve")
        if name and (k in (8, 9) or (k == 7 and z >= 14) or k == 1):
            labels.append((name, pts[len(pts) // 2]))
    font = ImageFont.load_default(size=12)
    occupied = set()
    for name, (x, y) in reversed(labels):
        if len(name) > 32 or not (0 < x < im.width and 0 < y < im.height):
            continue
        cell = (x // 140, y // 52)
        if cell in occupied:
            continue
        occupied.add(cell)
        draw.text(
            (x, y),
            name,
            fill="#485451",
            font=font,
            anchor="mm",
            stroke_width=2,
            stroke_fill="#faf9f4",
        )
    for i in range(WIDTH):
        folder = root / str(z) / str(i + x0)
        folder.mkdir(parents=True, exist_ok=True)
        for j in range(HEIGHT):
            im.crop((i * 256, j * 256, i * 256 + 256, j * 256 + 256)).save(
                folder / f"{j + y0}.png"
            )


if __name__ == "__main__":
    data = read_data(sys.argv[1])
    print(len(data), "ways", flush=True)
    for level in range(12, 16):
        render(data, level, Path(sys.argv[2]))
        print("rendered", level, flush=True)
