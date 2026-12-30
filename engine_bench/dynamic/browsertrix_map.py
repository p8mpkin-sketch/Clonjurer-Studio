"""Benchmark the real Leaflet demo with local, licensed imagery for Browsertrix."""

import sys
from argparse import Namespace
from pathlib import Path
from urllib.request import urlopen

from compare_archives import capture
from compare_live import SITES, serve

if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    job = root / "browsertrix" / "5"
    job.mkdir(parents=True, exist_ok=True)
    if (job / "result.json").exists():
        raise SystemExit("Map already captured")
    fragment = root / "maps"
    site = fragment / "site"
    site.mkdir(parents=True, exist_ok=True)
    if not (site / "tiles").exists():
        (site / "tiles").symlink_to((fragment / "tiles").resolve(strict=True))
    with urlopen(SITES[5]["url"], timeout=25) as response:
        html = response.read().decode()
    if html.count("https://tile.openstreetmap.org/") != 1:
        raise RuntimeError("Check the upstream example")
    html = html.replace("https://tile.openstreetmap.org/", "/tiles/").replace(
        "../../docs/images/favicon.svg", "https://leafletjs.com/docs/images/favicon.svg"
    )
    (site / "index.html").write_text(html)
    with serve(fragment) as url:
        SITES[5]["url"] = url.replace("127.0.0.1", "host.docker.internal")
        (job / "fixture-url.txt").write_text(SITES[5]["url"])
        capture(Namespace(out=root, tool="browsertrix"), 5)
