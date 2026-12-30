"""No Internet, credentials or persistent browser profile needed."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from core.clone import archive, demo, public_widgets
from core.clone.xyz import LocalTiles

SITE = "https://static.example.org"
SCRIPT = (
    SITE + "/entry.js",
    b"document.querySelector('button').onclick=()=>document.title='pressed'",
    "application/javascript",
)
PNG = b"\x89PNG\r\n\x1a\nfixture"


class ArchivePolicies(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)
        env = patch.dict(
            os.environ, CLONER_XYZ_DIR=tmp.name, CLONER_XYZ_HOST="tiles.example.org"
        )
        env.start()
        self.addCleanup(env.stop)

    def test_opt_in(self):
        cfg = {"archive_first": True, "offline_demo": True}
        self.assertTrue(archive.eligible(cfg, SITE))
        for key in [
            "proxy_fallback",
            "ai_vision_repair",
            "interaction_sim",
            "user_agent",
            "cookie",
            "bearer",
            "disable_hydration",
            "package",
        ]:
            self.assertFalse(archive.eligible({**cfg, key: True}, SITE))
        for url in [SITE + "/account", SITE + "/?q=a", "http://example.org/"]:
            self.assertFalse(archive.eligible(cfg, url))
        for key in ("archive_first", "similarity", "offline_demo"):
            self.assertFalse(archive.eligible({**cfg, key: False}, SITE))

    def test_only_public_urls(self):
        self.assertTrue(
            demo.public_font_css(
                urlsplit(
                    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500&display=swap"
                )
            )
        )
        self.assertFalse(
            demo.public_font_css(
                urlsplit("https://fonts.googleapis.com/css?family=Inter&text=private")
            )
        )
        self.assertTrue(
            demo.icon_set(
                urlsplit("https://api.iconify.design/demo.json?icons=happy%2Cmoon")
            )
        )
        self.assertFalse(
            demo.icon_set(
                urlsplit("https://api.iconify.design/demo.json?icons=moon&extra=1")
            )
        )
        page = Mock()
        public_widgets.warm_catalog(page, [b"/api/categories"], {})
        page.evaluate.assert_not_called()

    def test_static_reader_rewrites_styles_without_external_fallback(self):
        css = (
            SITE + "/css/a.css",
            b"body{background:url(../logo.png)}p{background:url(/missing.png)}",
            "text/css",
        )
        image = (SITE + "/logo.png", PNG, "image/png")
        rows = [SCRIPT, css, image]
        demo.write(self.ws, "hello", SITE, rows)
        paths = archive.static_files(self.ws, SITE, [r[0] for r in rows])
        content = (self.ws / paths[css[0]].lstrip("/")).read_text()
        self.assertNotIn(SCRIPT[0], paths)
        self.assertIn(paths[image[0]], content)
        self.assertNotIn("missing", content)

    def test_tiles_reject_untrusted_paths(self):
        t = LocalTiles()
        self.assertTrue(t.accepts("https://tiles.example.org/3/2/1.png"))
        for url in (
            "http://tiles.example.org/3/2/1.png",
            "https://tiles.example.org/3/2/1.png?x=1",
            "https://external.example.org/3/2/1.png",
        ):
            self.assertFalse(t.accepts(url))
        self.assertIsNone(t.read(0, 0, 1))
        self.assertIsNone(t.read(-1, 0, 0))
        folder = self.ws / "3/2"
        folder.mkdir(parents=True)
        (folder / "1.png").write_bytes(PNG)
        (folder / "2.png").symlink_to(folder / "1.png")
        self.assertIsNone(t.read(3, 2, 2))
        self.assertEqual(t.read(3, 2, 1), PNG)

    def test_never_advertise_partial_tile_levels(self):
        t = LocalTiles()
        t.loads = {
            (6, x, y): f"https://{t.host}/6/{x}/{y}.png"
            for x in (20, 21)
            for y in (20, 21)
        }
        t.center = (6, 20.8, 20.8)
        with patch.object(
            t, "read", side_effect=lambda z, x, y: PNG if z == 7 and x != 41 else None
        ):
            self.assertEqual(list(t.extras()), [])
        self.assertEqual(t.levels, {6})
        with patch.object(
            t, "read", side_effect=lambda z, x, y: PNG if z == 7 else None
        ):
            additions = list(t.extras())
        self.assertEqual(t.levels, {6, 7})
        rows = [SCRIPT] + [(u, PNG, "image/png") for u in t.loads.values()]
        demo.write(self.ws, "test", SITE, rows + additions[:-1], local_tiles=t)
        with ZipFile(self.ws / demo.FILE) as z:
            self.assertEqual(
                list(json.loads(z.read(demo.INDEX))["native_zoom"].values()), [[6, 6]]
            )

    def test_clean_offline_context(self):
        url = SITE + "/post#example"
        doc = '<html><body><button>Check archive playback in a fresh context</button><script src="/entry.js"></script></body></html>'
        demo.write(self.ws, doc, url, [SCRIPT])
        with sync_playwright() as pw, pw.chromium.launch() as b:
            for _ in range(2):
                with demo.isolated(
                    b, self.ws / demo.FILE, {"width": 800, "height": 600}
                ) as (ctx, entry):
                    self.assertEqual(entry, url)
                    page = ctx.new_page()
                    page.goto(entry)
                    self.assertFalse(page.evaluate("localStorage.length>0"))
                    page.evaluate("localStorage.setItem('test','1')")
                    self.assertIn("Offline", page.locator("body").inner_text())
                    page.locator("button").click(timeout=2000)
                    self.assertEqual(page.title(), "[离线 Offline] pressed")
                    for path in (
                        "/unknown",
                        "https://absent.invalid/",
                        "http://127.0.0.1:1/",
                    ):
                        self.assertFalse(
                            page.evaluate(
                                "path=>fetch(path).then(()=>true,()=>false)", path
                            )
                        )
                    self.assertFalse(
                        page.evaluate(
                            "fetch('/entry.js',{method:'POST'}).then(()=>true,()=>false)"
                        )
                    )
            self.assertEqual(b.contexts, [])

    def test_fallback_discards_failed_attempt(self):
        workspace = self.ws / "work"
        workspace.mkdir()
        engine = SimpleNamespace(
            cfg={"archive_first": True, "offline_demo": True},
            _target=SITE,
            pool=Mock(),
            ws=workspace,
            _set=Mock(),
            log=Mock(),
        )
        from contextlib import nullcontext

        engine.pool.context.return_value = nullcontext()

        def fail(engine, ctx, tmp):
            (tmp / "partial").write_text("incomplete")
            raise archive.Incomplete()

        with patch.object(archive, "grab", side_effect=fail):
            self.assertIsNone(
                archive.attempt(engine, SITE, {"width": 900, "height": 640})
            )
        self.assertEqual(list(self.ws.iterdir()), [workspace])
        self.assertEqual(list(workspace.iterdir()), [])

    def test_gallery_retrieves_only_marked_static_alternatives(self):
        size = {"width": 900, "height": 610}
        engine = SimpleNamespace(
            _target=SITE + "/", _set=Mock(), _phase=lambda name, t: t
        )
        from io import BytesIO

        from PIL import Image

        def thumbnail(size):
            raw = BytesIO()
            Image.new("RGB", size).save(raw, format="PNG")
            return raw.getvalue()

        valid = thumbnail((160, 80))
        self.assertFalse(demo.gallery_bitmap(valid, "image/jpeg"))
        self.assertFalse(demo.gallery_bitmap(thumbnail((1, 1)), "image/png"))
        self.assertFalse(demo.gallery_bitmap(PNG, "image/png"))
        path = "/assets/img/example-analytics.abcdef01.640.png"
        private = "/assets/img/hidden.abcdef01.640.png"
        invalid = [
            "/assets/img/other.png",
            path + "?key=1",
            "https://outside.example.org" + path,
            "/assets/../" + path,
            "/api/" + path,
        ]
        targets = [path, private, path, *invalid]
        markup = "".join(f'<noscript><img src="{v}"></noscript>' for v in targets)
        self.assertEqual(demo.gallery_paths(markup), [path, private])
        doc = (
            '<body><main style="height:920vh">Item list'
            + "<li>Item</li>" * 62
            + markup
            + '</main><script src="/entry.js"></script></body>'
        )
        visited = []

        def serve(route):
            req = route.request
            visited.append(req.url)
            if req.url == SITE + "/":
                route.fulfill(content_type="text/html", body=doc)
            elif req.url == SCRIPT[0]:
                route.fulfill(content_type=SCRIPT[2], body=SCRIPT[1])
            elif req.url in {SITE + path, SITE + private}:
                route.fulfill(
                    content_type="image/png",
                    body=valid,
                    headers={
                        "Cache-Control": "private"
                        if req.url.endswith(private)
                        else "public"
                    },
                )
            else:
                route.abort()

        with (
            sync_playwright() as pw,
            pw.chromium.launch() as browser,
            browser.new_context(viewport=size, service_workers="block") as ctx,
        ):
            ctx.on("page", lambda p: p.route("**/*", serve))
            archive.grab(engine, ctx, self.ws)
        with ZipFile(self.ws / demo.FILE) as bundle:
            files = json.loads(bundle.read("demo.json"))["files"]
            self.assertIn(path, files)
            self.assertNotIn(private, files)
        self.assertEqual(visited.count(SITE + path), 1)
        self.assertFalse(any(v.endswith(bad) for v in visited for bad in invalid))

    def test_lazy_scroll_visits_each_screen_and_returns_to_top(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={"width": 840, "height": 610})
            page.set_content("""<style>body{margin:0}section{height:100vh}</style>
                <main></main><script>
                const seen=new Set();
                const io=new IntersectionObserver(entries=>{
                  for(const entry of entries)if(entry.isIntersecting){
                    seen.add(entry.target.id);
                    const img=document.createElement("img");
                    img.src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=";
                    entry.target.append(img);
                    io.unobserve(entry.target);
                  }
                },{threshold:.65});
                for(let k=0;k<11;k++){
                  const section=document.createElement("section");
                  section.id="screen"+k;
                  section.innerHTML="<article></article>".repeat(6);
                  document.querySelector("main").append(section);
                  io.observe(section);
                }
                </script>""")
            page.wait_for_function("seen.size>0")
            self.assertTrue(page.evaluate(archive.SCROLL))
            self.assertEqual(page.evaluate("seen.size"), 11)
            self.assertEqual(page.evaluate("scrollY"), 0)
            page.set_content("<main>Short example</main>")
            self.assertFalse(page.evaluate(archive.SCROLL))

    def test_capture_waits_for_ready_ui_and_round_trips_viewport(self):
        size = {"width": 840, "height": 610}
        engine = SimpleNamespace(
            _target=SITE + "/", _set=Mock(), _phase=lambda name, t: t
        )
        doc = """<html><body>Loading...<script src="/boot.js"></script></body></html>"""
        source = b"""setTimeout(()=>{document.body.innerHTML='<button>An interactive example for visitors</button>';
          document.querySelector('button').onclick=()=>document.title='OK';},650);"""

        def serve(route):
            if route.request.url == SITE + "/":
                route.fulfill(content_type="text/html", body=doc)
            elif route.request.url == SITE + "/boot.js":
                route.fulfill(content_type="application/javascript", body=source)
            else:
                route.abort()

        with sync_playwright() as pw, pw.chromium.launch() as b:
            with b.new_context(viewport=size, service_workers="block") as ctx:
                ctx.on("page", lambda p: p.route("**/*", serve))
                url, count, levels = archive.grab(engine, ctx, self.ws)
                self.assertEqual(count, 2)
                self.assertEqual(url, SITE + "/")
                self.assertFalse(levels)
            self.assertNotIn("<script", (self.ws / "index.html").read_text())
            self.assertIn(
                "interactive example", (self.ws / "original_text.txt").read_text()
            )
            report = archive.probe(b, self.ws, size)
            self.assertGreater(report["score"], 65)
            with demo.isolated(b, self.ws / demo.FILE) as (ctx, entry):
                page = ctx.new_page()
                page.goto(entry)
                self.assertEqual(page.viewport_size, size)
                page.locator("button").click(timeout=3500)
                self.assertEqual(page.title(), "[离线 Offline] OK")

    def test_transient_navigation_only_retries_once(self):
        from contextlib import nullcontext

        engine = SimpleNamespace(
            cfg={"archive_first": True, "offline_demo": True},
            _target=SITE,
            pool=Mock(),
            ws=self.ws / "ws",
            _set=Mock(),
            log=Mock(),
        )
        engine.pool.context.side_effect = lambda **kw: nullcontext()
        with patch.object(
            archive, "grab", side_effect=archive.NavigationStall()
        ) as grab:
            self.assertIsNone(
                archive.attempt(engine, SITE, {"width": 800, "height": 600})
            )
            self.assertEqual(grab.call_count, 2)
            self.assertEqual(engine.pool.context.call_count, 2)
