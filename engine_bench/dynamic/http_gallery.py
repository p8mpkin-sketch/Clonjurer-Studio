"""Count real rendered gallery thumbnails separately from catalog membership."""

import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from delivered_http import ROOT, local_check, project, sync_playwright

sys.path.insert(0, str(ROOT))
from core.clone.demo import gallery_paths, local_prefix
from core.clone.gallery_preview import public_preview

SCROLL_ALL = """async () => {
  const wait=ms=>new Promise(r=>setTimeout(r,ms));
  const root=document.documentElement;
  for(let y=0;y<Math.min(root.scrollHeight,60*innerHeight);y+=innerHeight) {
    window.scrollTo({top:y,behavior:'instant'});
    await wait(135);
  }
  await wait(1400);
  return [...document.querySelectorAll('main li .card__image img')].map(el=>{
    const raw=el.currentSrc || el.getAttribute('src');
    const url=raw&&new URL(raw,location.href);
    return [url&&url.origin===location.origin?url.pathname:null,
            el.complete&&el.naturalWidth>0&&el.getClientRects().length>0];
  });
}"""


def audit(base):
    job = base / "new/11"
    with ZipFile(job / "state/workspaces/1/offline-demo.zip") as z:
        files = json.loads(z.read("demo.json"))["files"]
        doc = next(
            z.read(k).decode() for k, mime in files.values() if mime == "text/html"
        )
        paths = set(gallery_paths(doc))
        stored = paths.intersection(files)
        external = {}
        for url in re.findall(r"""<img\b[^>]*?\ssrc=["'](https://[^"']+)["']""", doc):
            if not public_preview(url):
                continue
            src = urlsplit(url)
            route = local_prefix("https://" + src.netloc) + src.path
            item = files.get("ext:" + hashlib.sha256(url.encode()).hexdigest())
            external[route] = item or ("", "missing")

    def inspect(page, url, n):
        page.goto(url, wait_until="domcontentloaded", timeout=18000)
        page.wait_for_timeout(2400)
        return page.evaluate(SCROLL_ALL)

    with (
        sync_playwright() as pw,
        pw.chromium.launch() as browser,
        project(job) as (url, _),
    ):
        entries = local_check(browser, url, job, 11, inspect_page=inspect)
    visible = {path for path, ok in entries if ok and path in paths}
    loaded = {path for path, ok in entries if ok and path in external}
    with (base / "external.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["index", "local_path_sha256", "content_sha256", "type", "rendered"]
        )
        for i, (route, (digest, mime)) in enumerate(external.items(), 1):
            writer.writerow(
                [
                    i,
                    hashlib.sha256(route.encode()).hexdigest(),
                    digest,
                    mime,
                    route in loaded,
                ]
            )
    counts = {
        "image_elements": len(entries),
        "declared_local": len(paths),
        "archived_local": len(stored),
        "rendered_local": len(visible),
        "other_loaded": sum(ok and path not in paths for path, ok in entries),
        "external_declared": len(external),
        "external_loaded": len(loaded),
        "external_vector": sum(external[path][1] == "image/svg+xml" for path in loaded),
        "external_raster": sum(
            external[path][1] in ("image/jpeg", "image/png", "image/webp")
            for path in loaded
        ),
    }
    print(counts)
    with (base / "gallery.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(counts), lineterminator="\n")
        writer.writeheader()
        writer.writerow(counts)


if __name__ == "__main__":
    audit(Path(sys.argv[1]).resolve())
