"""由工作台的纸飞机标志生成浏览器和主屏幕图标。

运行 python3 tools/brand/build_brand.py。依赖 Playwright Chromium 和 Pillow。
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "static_vendor" / "brand"
MARK = (ROOT / "static/studio/mark.svg").read_text(encoding="utf-8")


def tile_svg(rx=14):
    artwork = MARK.split(">", 1)[1].split("</svg>")[0]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<rect width="64" height="64" rx="{rx}" fill="#e9fcf0"/>'
            f'<g transform="translate(4 4) scale(1.4)">{artwork}</g></svg>')


def rasterize(jobs):
    """jobs: [(svg, px, path)] 用 Chromium 截图出透明底 PNG。"""
    js = """
const {chromium}=require('playwright');(async()=>{const jobs=JSON.parse(process.argv[1]);
const b=await chromium.launch();for(const [svg,px,out] of jobs){const p=await b.newPage({viewport:{width:px,height:px}});
await p.setContent('<style>html,body{margin:0;background:transparent}svg{display:block;width:'+px+'px;height:'+px+'px}</style>'+svg);
await p.screenshot({path:out,omitBackground:true});await p.close();}await b.close();})();"""
    subprocess.run(["node", "-e", js, json.dumps(jobs)], check=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(tile_svg() + "\n", encoding="utf-8")
    # iOS 主屏图标自带圆角裁切, 给满版方底; 其余保留圆角
    full = tile_svg(rx=0)
    jobs = [(tile_svg(), 16, OUT / "favicon-16.png"), (tile_svg(), 32, OUT / "favicon-32.png"),
            (tile_svg(), 48, OUT / "_48.png"), (full, 180, OUT / "apple-touch-icon.png"),
            (tile_svg(), 192, OUT / "icon-192.png"), (tile_svg(), 512, OUT / "icon-512.png")]
    rasterize([(s, px, str(p)) for s, px, p in jobs])
    from PIL import Image
    imgs = [Image.open(OUT / n).convert("RGBA") for n in ("favicon-16.png", "favicon-32.png", "_48.png")]
    imgs[2].save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=imgs[:2])
    (OUT / "_48.png").unlink()
    manifest = {"name": "Clonjurer Engine", "short_name": "Clonjurer",
                "icons": [{"src": "/vendor/brand/icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "/vendor/brand/icon-512.png", "sizes": "512x512", "type": "image/png"}],
                "theme_color": "#eaf9ef", "background_color": "#eaf9ef", "display": "standalone"}
    (OUT / "site.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
