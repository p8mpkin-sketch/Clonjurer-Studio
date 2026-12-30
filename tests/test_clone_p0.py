"""Regression checks for small apps, local assets and the scored delivery track."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from core.clone import demo, image_sets, scoring
from core.clone.capture import CaptureMixin
from core.cloner_engine import ClonerEngine


class CloneP0(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)

    def test_small_app_needs_visible_ready_controls(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            p = browser.new_page()
            check = CaptureMixin._small_app_ready
            for props in (
                "hidden",
                "disabled",
                'aria-busy="true"',
                'class="skeleton"',
                "",
            ):
                p.set_content(
                    f"<main>Choose a plan</main><button {props}>Next</button>"
                )
                self.assertEqual(check(p, 2, {"btn": 1, "text": 12}), not props)
            self.assertFalse(check(p, 15, {"btn": 1, "text": 12}))
            self.assertFalse(check(p, 2, {"btn": 1, "text": 180}))
            self.assertFalse(check(p, 2, {"btn": 0, "text": 12}))

    def test_interactive_track_keeps_script(self):
        engine = Mock(spec=ClonerEngine)
        engine.ws = self.ws
        entry = self.ws / "index.html"
        entry.write_text("<button>Next</button><script>run()</script>")
        (self.ws / "original_preview.png").write_bytes(b"base")
        engine._main_page_file.return_value = entry
        engine._fidelity_score = 99
        engine._runtime_test = {"selected": True}
        with patch.object(scoring, "_strip_hydration_html") as strip:
            self.assertIsNone(
                scoring.ScoringMixin._try_static_track(engine, Mock(), 50)
            )
            strip.assert_not_called()

    def test_controlled_finite_sets(self):
        sources = [
            """function pic(n){ el.src='photos/'+n+'.png'; } pic("a");pic("b")""",
            """function pic(n){ el.src=\x60photos/\x24{n}.png\x60; } pic("a");pic("b")""",
            """const pics=['photos/a.png', 'photos/b.png']; el.src = pics[i]""",
        ]
        for src in sources:
            self.assertEqual(
                list(image_sets.declared_sets(src)), [{"photos/a.png", "photos/b.png"}]
            )
        for src in (
            "let pics=['a.png','b.png']; x.src = unknown[i]",
            "let pics=['a.png','../b.png']; x.src = pics[i]",
            "let pics=['a.png','//other.com/b.png']; x.src = pics[i]",
            "const pics=['a.png', getImage()]; x.src=pics[i]",
        ):
            self.assertFalse(list(image_sets.declared_sets(src)))
        for name in ("../a.png", "static/a.png", "private/a.png", "a.py"):
            self.assertIsNone(image_sets.destination(self.ws, name))

    def test_no_network_for_unseen_images_or_authenticated_work(self):
        engine = Mock(
            _target="https://example.org/",
            _live_seen={"https://example.org/c.png": "image"},
            _main_counts={"btn": 1, "imgs": 1},
            cfg={},
            _runtime_source="let pics=['a.png','b.png']; el.src=pics[i]",
        )
        results = {"https://example.org/c.png": {"ext": ".png"}}
        self.assertEqual(image_sets.mirror(engine, None, None, results), 0)
        engine.cfg = {"cookie": "set"}
        engine._live_seen = {"https://example.org/a.png": "image"}
        self.assertEqual(
            image_sets.mirror(
                engine, None, None, {"https://example.org/a.png": {"ext": ".png"}}
            ),
            0,
        )
        engine._materialize.assert_not_called()

    def test_public_binaries_and_body_reuse(self):
        url = "https://example.org/"
        cap = demo.Capture(Mock(), url)

        def load(path, data, kind="fetch", cache="public"):
            req = Mock(method="GET", url=url + path, resource_type=kind)
            response = req.response.return_value
            response.status = 200
            response.headers = {
                "content-type": "application/javascript"
                if kind == "script"
                else "application/octet-stream",
                "cache-control": cache,
            }
            response.body.return_value = data
            cap.observe(req)
            return req

        js = load("main.js", b"main()", "script")
        load("main.wasm", b"\0asm...")
        load("assets/intro.riv", b"RIVE...")
        load("api/intro.riv", b"RIVE...")
        load("invalid.riv", b"mismatch")
        load("private.wasm", b"\0asm...", "fetch", "private, no-store")
        load("accounts.json", b"[]")
        self.assertEqual(
            cap.save(self.ws, "<body>Demo</body>", url, harvested={id(js): b"main()"}),
            4,
        )
        js.response.return_value.body.assert_not_called()
        with ZipFile(self.ws / demo.FILE) as z:
            self.assertEqual(
                set(json.loads(z.read(demo.INDEX))["files"]),
                {"/", "/main.js", "/main.wasm", "/assets/intro.riv"},
            )

    def test_font_alias_only_when_unambiguous(self):
        url = "https://example.org/"
        path = "/fonts/example-123456abcdef.woff2"
        files = [
            (url + "app.js", b"run()", "application/javascript"),
            ("https://cdn.example.org/a" + path, b"wOF2data", "font/woff2"),
        ]
        for expected in (True, False):
            demo.write(self.ws, "<h1>Page</h1>", url, files)
            with ZipFile(self.ws / demo.FILE) as z:
                self.assertEqual(
                    path in json.loads(z.read(demo.INDEX))["files"], expected
                )
            files.append(
                ("https://cdn.example.org/b" + path, b"wOF2other", "font/woff2")
            )

    def test_offline_tiles_only_clamp_an_observed_layer(self):
        from core.clone.demo_http import compile_local

        host = "https://tiles.example.org"
        entry = "https://docs.example.org/"
        js = b"new TileLayer('https://tiles.example.org/{z}/{x}/{y}.png',{maxZoom: 19})"
        assets = [(entry + "bundle.js", js, "application/javascript")]
        assets.extend(
            (f"{host}/3/{x}/{y}.png", b"test", "image/png")
            for x in range(2)
            for y in range(2)
        )
        for extra in (False, True):
            if extra:
                assets.append((host + "/4/0/1.png", b"other", "image/png"))
            demo.write(self.ws, "<html>map</html>", entry, assets)
            build = self.ws / str(extra)
            (build / "templates").mkdir(parents=True)
            index = compile_local(self.ws / demo.FILE, build)
            digest = index["objects"]["/bundle.js"][0]
            result = (build / "templates/.local" / digest).read_bytes()
            self.assertEqual(b"maxNativeZoom:3" in result, not extra)
            self.assertIn(b"maxZoom: 19", result)

    def test_missing_prefetch_uses_only_local_public_versioned_script(self):
        from core.clone.demo_http import compile_local
        from core.clone.download import DownloadMixin

        entry = "https://docs.example.org/"
        demo.write(
            self.ws,
            "<html></html>",
            entry,
            [(entry + "index.js", b"start()", "application/javascript")],
        )
        engine = DownloadMixin()
        engine.cfg = {"offline_demo": True}
        engine._target = entry
        engine._live_seen = {}
        engine.ws = self.ws
        chunk = self.ws / "static/js/orig.js"
        chunk.parent.mkdir(parents=True)
        chunk.write_bytes(b"feature()")
        actual = "assets/js/search.abcd1234.js"
        urls = [
            entry + actual,
            entry + "assets/js/file.js",
            entry + "account/account.abcdef12.js",
            entry + "assets/js/private.abc12345.js?query=1",
            "https://other.example.org/" + actual,
        ]
        results = {u: {"abs_path": chunk, "cat": "js", "size": 9} for u in urls}
        self.assertEqual(engine._mirror_runtime_paths(results), 1)
        (self.ws / "templates").mkdir()
        index = compile_local(self.ws / demo.FILE, self.ws)
        self.assertEqual(set(index["objects"]), {"/", "/index.js", "/" + actual})
        self.assertEqual((self.ws / actual).read_bytes(), b"feature()")

    def test_scroll_keeps_delayed_feed_and_bottom(self):
        from playwright.sync_api import sync_playwright

        from core.clone.capture import SCROLL_STEP_JS

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            p = browser.new_page(viewport={"width": 900, "height": 900})
            p.set_content(
                '<style>body{margin:0;height:6800px}</style><main aria-busy="true"></main>'
            )
            p.evaluate(
                """()=>addEventListener('scroll',()=>setTimeout(()=>document.body.style.height='7700px',180),{once:true})"""
            )
            self.assertEqual(p.evaluate(SCROLL_STEP_JS, [1800, True]), 7700)
            p.evaluate("document.querySelector('main').remove()")
            p.evaluate(SCROLL_STEP_JS, [2700, True])
            self.assertEqual(p.evaluate("scrollY"), 2700)
            p.evaluate(
                """()=>addEventListener('scroll',()=>setTimeout(()=>document.body.style.height='8600px',180),{once:true})"""
            )
            self.assertEqual(p.evaluate(SCROLL_STEP_JS, [7200, True]), 8600)

    def test_search_vocabularies_require_a_matching_public_pair(self):
        base = "https://demo.example.org/"

        def run(index, headers=None, origin=base, query=""):
            capture = demo.Capture(Mock(), base)
            for path, body in (
                ("main.js", b"run()"),
                ("api/categories", b'{"cat":["animals"],"cow":["animals"]}'),
                ("api/tags", index),
            ):
                script = path.endswith(".js")
                req = Mock(
                    method="GET",
                    resource_type="script" if script else "fetch",
                    url=base + path if script else origin + path + query,
                )
                resp = req.response.return_value
                resp.status = 200
                resp.headers = {
                    "content-type": "application/javascript"
                    if script
                    else "application/json"
                }
                if not script:
                    resp.headers.update(headers or {})
                resp.body.return_value = body
                capture.observe(req)
            capture.save(self.ws, "<main></main>", base)
            with ZipFile(self.ws / demo.FILE) as z:
                return set(json.loads(z.read(demo.INDEX))["files"])

        valid = b'{"cat":["pet"],"cow":["farm"]}'
        self.assertEqual(run(valid), {"/", "/main.js", "/api/categories", "/api/tags"})
        for kw in (
            {"origin": "https://cdn.example.org/"},
            {"query": "?lang=de"},
            {"headers": {"cache-control": "private"}},
            {"headers": {"vary": "Cookie"}},
            {"headers": {"set-cookie": "x=1"}},
        ):
            self.assertEqual(run(valid, **kw), {"/", "/main.js"})
        for invalid in (
            b"{}",
            b'{"cat":["pet"],"dog":["pet"]}',
            b'{"cat":["pet"],"cow":"farm"}',
            b'{"cat":["a@b.org"],"cow":["farm"]}',
        ):
            self.assertEqual(run(invalid), {"/", "/main.js"})
