"""Give archive tools the original public Leaflet document with a loopback XYZ tile base."""

import sys
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copytree
from urllib.request import urlopen

import capture_live
import compare_archives
from compare_live import serve
from run import SITES

if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve()
    docurl = SITES[5]["url"]
    with urlopen(docurl, timeout=25) as r:
        html = r.read().decode("utf-8")
    fixture = base / "maps"
    folder = fixture / "site"
    folder.mkdir(exist_ok=True)
    if not (folder / "tiles").exists():
        copytree(fixture / "tiles", folder / "tiles")
    upstream = "https://tile.openstreetmap.org/"
    if html.count(upstream) != 1:
        raise ValueError("Leaflet source changed")
    html = html.replace(upstream, "/tiles/").replace(
        "../../docs/images/favicon.svg", "https://leafletjs.com/docs/images/favicon.svg"
    )
    (folder / "index.html").write_text(html)
    with serve(fixture) as url:

        def run(tool):
            docker = tool in ("browsertrix", "archivebox")
            target = url.replace("127.0.0.1", "host.docker.internal") if docker else url
            job = base / tool / "5"
            if (job / "result.json").exists():
                return
            job.mkdir(exist_ok=True, parents=True)
            (job / "fixture-url.txt").write_text(target)
            args = Namespace(
                out=base, tool=tool, tools=capture_live.ROOT / "engine_bench/offline"
            )
            if docker:
                compare_archives.capture(args, 5)
            else:
                capture_live.capture(args, 5)

        for tools in [
            ["browsertrix", "archivebox"],
            [
                "httrack",
                "embedding",
                "monolith",
                "maxweb",
                "scraper",
                "puppeteer",
                "singlefile",
            ],
        ]:
            SITES[5]["url"] = (
                url.replace("127.0.0.1", "host.docker.internal")
                if "browsertrix" in tools
                else url
            )
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(run, tools))
