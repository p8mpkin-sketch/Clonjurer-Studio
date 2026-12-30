"""Regression cases for the exported Flask application. No upstream access."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import config
from core.clone import chart_state, demo, intro, public_widgets
from core.clone.demo_http import delivered_browser
from core.flask_generator import generate_project

SITE = "https://docs.example.org"
CDN = "https://cdn.example.org"
ROOT = demo.local_prefix(CDN)
SCRIPT = (SITE + "/init.js", b"document.title='Ready'", "application/javascript")
BODY = '<!doctype html><html><head></head><body><button>Example offline page</button><script src="/init.js"></script></body></html>'
BASE = "http://127.0.0.1:50111"


class Delivery(unittest.TestCase):
    def setUp(self):
        self.ws = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.build = self.ws / "flask_app"
        (self.ws / "index.html").write_text("Read-only copy")
        self.enterContext(patch.object(config, "EXPORTS_DIR", self.ws / "downloads"))

    def build_project(self, body=BODY, assets=(), panel=None, validate=None):
        demo.write(
            self.ws, body, SITE + "/test#intro", [SCRIPT, *assets], initial_dialog=panel
        )
        generate_project(
            48, SITE, self.ws, {"/": "index.html"}, [], False, validate_local=validate
        )
        return runpy.run_path(str(self.build / "app.py"))["app"].test_client()

    def test_pinned_optional_version(self):
        path = "/npm/@company/demo-font"

        def asset(v):
            return (
                CDN + path + "@" + v + "/regular.woff2",
                b"wOF2" + v.encode(),
                "font/woff2",
            )

        local = ROOT + path + "/regular.woff2"
        client = self.build_project(assets=[asset("1.2.3")])
        self.assertEqual(client.get(local, base_url=BASE).data, b"wOF21.2.3")
        for url in (local + "?v=1", local.replace("regular", "bold")):
            self.assertEqual(client.get(url, base_url=BASE).status_code, 404)
        client = self.build_project(assets=[asset("1.2.3"), asset("1.2.4")])
        self.assertEqual(client.get(local, base_url=BASE).status_code, 404)
        self.assertEqual(
            client.get(ROOT + path + "@1.2.3/regular.woff2", base_url=BASE).data,
            b"wOF21.2.3",
        )

    def test_documentation_versions_are_local_and_limited_to_captured_package(self):
        from urllib.parse import urlsplit

        origin = "https://data.jsdelivr.com"
        base = "/v1/package/npm/"
        url = origin + base + "ui.chart"
        self.assertTrue(demo.npm_index(urlsplit(url)))
        for bad in (url + "?private=1", url + "/more", url.replace("data.", "dev.")):
            self.assertFalse(demo.npm_index(urlsplit(bad)))
        clean = demo.release_index(
            b'{"tags":{"latest":"3.0.0"},"versions":["3.0.0"],"extra":"omit"}'
        )
        self.assertNotIn(b"extra", clean)
        self.assertIsNone(
            demo.release_index(b'{"tags":{"latest":"4.0.0"},"versions":["3.0.0"]}')
        )
        self.assertIsNone(
            demo.release_index(b'{"versions":["unknown"],"tags":{"beta":"unknown"}}')
        )
        client = self.build_project(
            BODY.replace(
                "</body>", f'<script>let release="{origin}{base}"+name;</script></body>'
            ),
            [(url, clean, "application/json")],
        )
        local = demo.local_prefix(origin) + base
        self.assertIn(local, client.get("/test", base_url=BASE).text)
        self.assertEqual(client.get(local + "ui.chart", base_url=BASE).data, clean)
        self.assertEqual(client.get(local + "other", base_url=BASE).status_code, 404)

    def test_matching_paths_and_encoded_css(self):
        css = "/css2?family=Demo:wght@300;400&display=swap"
        img = "/pics/afts/img/A*abcdef0123456789/original"
        doc = BODY.replace(
            "</head>",
            f'<link rel="stylesheet" href="{CDN + css.replace("&", "&amp;")}"></head>',
        ).replace("<button>", f'<img src="{CDN + img}"><button>')
        styles = b"@font-face{src:url(https://docs.example.org/fonts/test.woff2)}"
        client = self.build_project(
            doc,
            [
                (CDN + css, styles, "text/css"),
                (SITE + "/fonts/test.woff2", b"wOF2", "font/woff2"),
                (CDN + img, b"png", "image/png"),
            ],
        )
        page = client.get("/test", base_url=BASE).text
        self.assertNotIn(CDN, page)
        self.assertIn(ROOT + img, page)
        self.assertIn((ROOT + css).replace("&", "&amp;"), page)
        self.assertIn(
            "url(/fonts/test.woff2)", client.get(ROOT + css, base_url=BASE).text
        )
        self.assertEqual(client.get(ROOT + img, base_url=BASE).data, b"png")

    def test_validation_precedes_publication(self):
        def reject(path, info):
            self.assertTrue((path / "app.py").is_file())
            self.assertEqual(info["anchor"], "intro")
            raise ValueError("invalid local playback")

        with self.assertRaisesRegex(ValueError, "invalid local"):
            self.build_project(validate=reject)
        self.assertFalse((config.EXPORTS_DIR / "48.zip").exists())

        self.assertFalse(list(config.EXPORTS_DIR.glob("*.part")))

    def test_parallel_write_never_replaces_a_good_export_on_error(self):
        from threading import Event, get_ident

        config.EXPORTS_DIR.mkdir()
        previous = config.EXPORTS_DIR / "48.zip"
        previous.write_bytes(b"previous")
        owner = get_ident()
        writing, checked = Event(), Event()

        def broken_writer(_build, path, _folder):
            path.write_bytes(b"partial")
            writing.set()
            self.assertTrue(checked.wait(3))
            raise OSError("disk full")

        def verify(_build, _info):
            self.assertEqual(get_ident(), owner)
            self.assertTrue(writing.wait(3))
            self.assertEqual(previous.read_bytes(), b"previous")
            checked.set()

        with (
            patch("core.flask_generator._compress_project", broken_writer),
            self.assertRaisesRegex(OSError, "disk full"),
        ):
            self.build_project(validate=verify)
        self.assertEqual(previous.read_bytes(), b"previous")
        self.assertFalse(list(config.EXPORTS_DIR.glob("*.part")))

    def test_responsive_card_retains_wrapped_rows_and_no_remote_css(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page()
            page.route("**/*", lambda route: route.abort())
            slot = '<script id="_carbonads_js"></script>'
            body = f'<body style="width:180px">{slot}</body>'
            page.set_content(
                body.replace(
                    "</body>",
                    """
              <div id="carbonads"><div class="carbon-responsive--narrow">
                <div class="carbon-responsive-wrap"
                     style="display:flex;flex-wrap:wrap;gap:8px;background-image:linear-gradient(blue,navy)">
                    <a class="carbon-img" style="flex:0 0 100%"><img width="150" height="96"></a>
                    <a class="carbon-text" style="flex:1 1 120px;color:white"><span
                        class="carbon-description">Example offline content</span></a>
                </div>
                <a class="carbon-poweredby">Example</a>
              </div></div></body>""",
                )
            )
            expected = page.locator(".carbon-text").bounding_box()
            doc = public_widgets.preserve_card(page, body, {})
            page.locator(".carbon-responsive-wrap").evaluate(
                """el=>el.style.backgroundImage="url(https://cdn.example.org/example.jpg)" """
            )
            self.assertNotIn(
                "cdn.example.org", public_widgets.preserve_card(page, body, {})
            )
            page.set_content(doc)
            self.assertEqual(page.locator(".carbon-text").bounding_box(), expected)
            self.assertIn(
                "linear-gradient",
                page.locator(".carbon-responsive-wrap").evaluate(
                    "el=>getComputedStyle(el).backgroundImage"
                ),
            )
            self.assertEqual(page.locator("#carbonads a[href]").count(), 0)

    def test_title_anchor_dialog_keyboard_and_chart(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            p = browser.new_page()
            modal = '<div role="dialog" aria-modal="true"><h1>Welcome</h1><button>Close</button></div>'
            p.set_content(modal)
            snapshot = p.evaluate(intro.OBSERVE)
            self.assertTrue(snapshot)
            for extra in ("<form></form>", "<input>", "Sign in", "Accept cookies"):
                p.set_content(modal.replace("Welcome", extra))
                self.assertIsNone(p.evaluate(intro.OBSERVE))
            test = """<canvas></canvas><script>
                const canvas=document.querySelector("canvas");
                canvas.$chartjs={};
                const example={canvas,config:{type:"line"},data:{datasets:[{data:[5,7,9],label:"unused"}]},update(){this.done=true}};
                window.Chart={getChart:()=>example};
            </script>"""
            p.set_content(test)
            preserved = chart_state.preserve(
                p,
                BODY.replace("</body>", test.replace("[5,7,9]", "[1,1,1]") + "</body>"),
            )
            p.close()
            self.build_project(preserved, panel=snapshot)
            with delivered_browser(
                browser, self.build, {"width": 810, "height": 620}
            ) as (ctx, url):
                page = ctx.new_page()
                page.set_default_timeout(4000)
                page.goto(url)
                panel = page.locator("[data-offline-intro]")
                panel.wait_for()
                self.assertEqual(page.url, url + "test#intro")
                self.assertEqual(page.title(), "[离线 Offline] Ready")
                self.assertEqual(
                    page.evaluate("example.data.datasets[0].data"), [5, 7, 9]
                )
                self.assertTrue(page.evaluate("example.done"))
                page.keyboard.press("Escape")
                self.assertEqual(panel.count(), 0)
                page.locator("button").focus()
                page.keyboard.press("Alt+Shift+o")
                self.assertIn(
                    "无法提交", page.locator("[data-archive-status]").inner_text()
                )
                page.keyboard.press("Escape")
                self.assertEqual(
                    page.evaluate("document.activeElement.localName"), "button"
                )
                self.assertEqual(
                    page.evaluate("fetch('/unknown').then(r=>r.status)"), 404
                )
                self.assertFalse(
                    page.evaluate(
                        "fetch('https://cdn.example.org').then(()=>true,()=>false)"
                    )
                )
                page.goto(url)
                page.keyboard.press("ArrowUp")
                page.wait_for_timeout(1000)
                self.assertEqual(panel.count(), 0)
            self.assertFalse(browser.contexts)

    def test_fallback_uses_only_versioned_local_objects(self):
        from core.clone.download import DownloadMixin

        instance = DownloadMixin()
        instance._target = SITE + "/test"
        instance.cfg = {"offline_demo": True}
        instance.ws = self.ws
        instance._live_seen = {}
        self.build_project()
        js = "/_app/immutable/entry/start.Abcde_Q-.js"
        css = "/_app/immutable/assets/Style.Kq9rs_8-.css"
        font = "/_app/immutable/assets/font.Kq9rs_8-.woff2"
        results = {}
        for i, (path, cat, content) in enumerate(
            [
                (js, "js", b"window.booted=true"),
                (css, "css", b"h1{color:teal}"),
                (font, "fonts", b"wOF2example"),
                ("/_app/immutable/entry/unversioned.js", "js", b"bad"),
                ("/_app/immutable/nodes/2.__Abcd12.js?other=1", "js", b"bad"),
            ]
        ):
            f = self.ws / str(i)
            f.write_bytes(content)
            results[SITE + path] = {"cat": cat, "abs_path": f, "size": len(content)}
        self.assertEqual(instance._mirror_runtime_paths(results), 3)
        client = self.build_project()
        for url, kind in (
            (js, "application/javascript"),
            (css, "text/css"),
            (font, "font/woff2"),
        ):
            self.assertEqual(client.get(url, base_url=BASE).mimetype, kind)
        self.assertEqual(
            client.get(
                "/_app/immutable/nodes/2.__Abcd12.js", base_url=BASE
            ).status_code,
            404,
        )

    def test_failed_fallback_excludes_broken_attachment(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from zipfile import ZipFile

        from core.clone import archive

        self.build_project()
        engine = SimpleNamespace(task_id=48, ws=self.ws, log=Mock())
        path = archive.build_fallback(
            engine, SITE, {"width": 850, "height": 650}, {"/": "index.html"}, []
        )
        self.assertTrue(engine._delivery_probe["unavailable"])
        with ZipFile(path) as z:
            self.assertNotIn(demo.FILE, z.namelist())
            self.assertFalse(any("/.local/" in file for file in z.namelist()))
            self.assertNotIn(
                "local", json.loads(z.read("clone_site_48/prototype.json"))
            )

    def test_wait_for_second_mount_after_server_content(self):
        from core.clone import archive

        server = "First application shell " * 160
        finished = "Mounted calendar " * 220

        def root(text):
            return (
                "<main><h1>Schedule example</h1><button>Next week</button><p>"
                + text
                + "</p></main>"
            )

        body = BODY.replace(
            "<button>Example offline page</button>",
            '<div id="root"><!--$-->' + root(server) + "<!--/$--></div>",
        )
        body = body.replace(
            "</body>",
            '<script>window.__UMI_LOADER_DATA__={};window.__UMI_METADATA_LOADER_DATA__={}</script><script src="/app.js"></script></body>',
        )
        src = """const settings={hydrate:!0,useStream:!0,routes:[]};
        const el=document.getElementById("root");
        if(!settings.hydrate){
          setTimeout(()=>el.innerHTML="<p>Loading content in background</p>",600);
          setTimeout(()=>el.innerHTML=MARKUP,1050);
        }""".replace("MARKUP", json.dumps(root(finished)))
        self.build_project(body, [(SITE + "/app.js", src.encode(), "text/javascript")])
        index = json.loads((self.build / "prototype.json").read_text())["local"]
        self.assertTrue(index["client_boot"])
        size = {"width": 900, "height": 620}
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            ref = browser.new_page(viewport=size)
            ref.set_content("<!DOCTYPE html>" + root(finished))
            ref.screenshot(path=self.ws / "original_preview.png")
            ref.close()
            (self.ws / "original_text.txt").write_text(finished)
            score = archive.probe(browser, self.ws, size, self.build, index)
            self.assertGreaterEqual(score["score"], 98)
            self.assertIn(finished.strip(), (self.ws / "cloned_text.txt").read_text())
