"""Offline checks for external gallery cards and canvas start reconciliation."""

import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

from PIL import Image
from playwright.sync_api import sync_playwright

from core.clone import archive, chart_state, demo, motion
from core.clone.demo_http import compile_local, delivered_browser
from core.clone.gallery_preview import declared_previews, public_preview, vector_preview

ORIGIN = "https://docs.example.com"
CDN = "https://images.example.com"
PREVIEW = CDN + "/https%3A%2F%2Fpublic.example.org%2F/showcase"
ART = ORIGIN + "/hero.riv"
LIB = ORIGIN + "/rive.wasm"
VECTOR = b'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="40"><g fill="#fff"><path d="M0 0h32v32z"/></g></svg>'
LOADER = b'const host="https://public.example.org/";document.querySelector("img").src=`https://images.example.com/${encodeURIComponent(host)}/showcase`;'


class PreviewRules(unittest.TestCase):
    def test_navigation_reserves_time_for_dcl(self):
        page = Mock()
        self.assertIs(archive.navigate(page, ORIGIN, 12000), page.goto.return_value)
        page.goto.assert_called_once_with(ORIGIN, wait_until="commit", timeout=6000)
        self.assertGreater(page.wait_for_load_state.call_args.kwargs["timeout"], 11000)
        page.wait_for_load_state.side_effect = archive.BrowserTimeout("render")
        with self.assertRaisesRegex(archive.NavigationStall, "初始化"):
            archive.navigate(page, ORIGIN, 18000)
        page.goto.side_effect = archive.BrowserTimeout("connect")
        with self.assertRaisesRegex(archive.NavigationStall, "入口响应"):
            archive.navigate(page, ORIGIN, 18000)
        self.assertEqual(page.goto.call_args.kwargs["timeout"], 10000)

    def test_only_explicit_images(self):
        self.assertFalse(
            declared_previews(
                f'<a href="{PREVIEW}">link</a><script>let img=`<img src="{PREVIEW}">`</script>',
                {PREVIEW},
            )
        )
        self.assertEqual(
            declared_previews(f'<img src="{PREVIEW}">', {PREVIEW}), {PREVIEW}
        )

    def test_urls_are_bounded_and_query_free(self):
        self.assertTrue(public_preview(PREVIEW))
        for item in [
            PREVIEW + "?preview=1",
            PREVIEW.replace("https%3A", "http%3A"),
            PREVIEW.replace("public.", "user%40public."),
            PREVIEW.replace("images.", "user@images."),
            PREVIEW.replace("org%2F", "org%2F..%2F"),
            PREVIEW.replace("https://", "http://"),
        ]:
            self.assertFalse(public_preview(item))

    def test_vector_must_contain_only_static_geometry(self):
        self.assertIn(b"<path", vector_preview(VECTOR))
        for item in (
            b"<script/>",
            b"<image/>",
            b"<use/>",
            b'<path fill="url(#file)"/>',
            b'<g onclick="open()"/>',
            b"<style/>",
            b'<path d="invalid"/>',
        ):
            self.assertIsNone(
                vector_preview(VECTOR.replace(b"</svg>", item + b"</svg>"))
            )
        self.assertIsNone(vector_preview(VECTOR.replace(b'width="80"', b'width="1"')))
        self.assertIsNone(vector_preview(b"<!DOCTYPE svg>" + VECTOR))

    def test_only_public_completed_gallery_images(self):
        page = Mock()
        buf = BytesIO()
        Image.new("RGB", (160, 80)).save(buf, format="JPEG")
        for included, header, mime, data, expected in [
            (True, {}, "image/jpeg", buf.getvalue(), True),
            (True, {}, "image/svg+xml", VECTOR, True),
            (False, {}, "image/svg+xml", VECTOR, False),
            (True, {"cache-control": "private"}, "image/svg+xml", VECTOR, False),
            (True, {"set-cookie": "ignored"}, "image/jpeg", buf.getvalue(), False),
            (True, {"vary": "Cookie"}, "image/jpeg", buf.getvalue(), False),
            (True, {}, "image/jpeg", b"invalid", False),
        ]:
            with (
                self.subTest(included=included, headers=header, mime=mime),
                tempfile.TemporaryDirectory() as path,
            ):
                page.viewport_size = None
                cap = demo.Capture(page, ORIGIN)
                for url, body, kind, typ in [
                    (ORIGIN + "/app.js", LOADER, "application/javascript", "script"),
                    (PREVIEW, data, mime, "image"),
                ]:
                    req = Mock(url=url, resource_type=typ, method="GET")
                    req.response.return_value = Mock(
                        status=200, headers={"content-type": kind, **header}
                    )
                    req.response.return_value.body.return_value = body
                    cap.observe(req)
                html = (
                    '<html><body><img src="'
                    + (PREVIEW if included else "")
                    + '"></body></html>'
                )
                self.assertEqual(cap.save(Path(path), html, ORIGIN), 2 + int(expected))
                with ZipFile(Path(path) / demo.FILE) as z:
                    self.assertEqual(
                        bool(json.loads(z.read(demo.INDEX)).get("preview_prefixes")),
                        expected,
                    )

    def test_artboard_sample_must_be_local_and_complete(self):
        page = Mock()
        page.evaluate.return_value = [ART, LIB, 191]
        self.assertEqual(motion.capture(page, {ART, LIB}), ("/hero.riv", 191))
        self.assertIsNone(motion.capture(page, {ART}))
        page.evaluate.return_value = [ART, LIB, 1300]
        self.assertEqual(motion.capture(page, {ART, LIB}), ("/hero.riv", 500))
        page.evaluate.return_value = [ART, LIB, 1500]
        self.assertIsNone(motion.capture(page, {ART, LIB}))
        self.assertEqual(motion.apply("<html></html>", None), "<html></html>")


class Playback(unittest.TestCase):
    def test_visible_preload_beats_background_fetch(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page()
            page.set_content(
                '<canvas width="635" height="622"></canvas><div style="height:150vh"></div><canvas></canvas>'
            )
            page.evaluate("""()=>{
                window.sample=[
                    {name:location.origin+"/poster.641_x_629.a.riv",startTime:100,responseEnd:246,initiatorType:"link"},
                    {name:location.origin+"/rive.wasm",startTime:110,responseEnd:248,initiatorType:"fetch"},
                    {name:location.origin+"/other_420x680.riv",startTime:262,responseEnd:396,initiatorType:"fetch"}
                ];
                performance.getEntriesByType=k=>k==='resource'?sample:[{domContentLoadedEventEnd:80}];
            }""")
            result = page.evaluate(motion.OBSERVE)
            self.assertIn("poster", result[0])
            self.assertEqual(result[2], 168)
            self.assertEqual(result[3][0][1], 316)
            page.evaluate(
                "sample.push({...sample[0],name:location.origin+'/alt_640x625.riv'})"
            )
            self.assertIsNone(page.evaluate(motion.OBSERVE))

    def test_competing_decodes(self):
        sample = [
            ART,
            LIB,
            160,
            [
                [ORIGIN + "/bg.riv", 320],
                [CDN + "/hidden.riv", 280],
                [ORIGIN + "/absent.riv", 250],
            ],
        ]
        page = Mock()
        page.evaluate.return_value = sample
        capture = motion.capture(
            page, {ART, LIB, ORIGIN + "/bg.riv", CDN + "/hidden.riv"}
        )
        self.assertEqual(capture, ("/hero.riv", 160, [("/bg.riv", 320)]))
        doc = motion.apply("<html><head></head></html>", capture)
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            p = browser.new_page()
            # Remember the native function before any markup (including our head script).
            p.add_init_script("window.native=window.fetch")
            p.route(
                "**/*",
                lambda r: (
                    r.fulfill(body=doc, content_type="text/html")
                    if r.request.url == ORIGIN + "/"
                    else r.fulfill(body="riv")
                ),
            )
            p.goto(ORIGIN)
            trace = p.evaluate("""async()=>{
              const events=[];
              await Promise.all(['bg','hero'].map(name=>fetch('/'+name+'.riv').then(r=>events.push(name))));
              return [events,fetch===native];
            }""")
            self.assertEqual(trace, [["hero", "bg"], True])
            p.reload()
            trace = p.evaluate("""async()=>{
              const a=fetch('/bg.riv'),b=fetch('/hero.riv');
              window.dispatchEvent(new Event('wheel'));
              await Promise.all([a,b]);
              return [fetch===native,performance.now()-performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd];
            }""")
            self.assertTrue(trace[0])
            self.assertLess(trace[1], 290)

    def test_dynamic_thumbnail_and_native_fetch_restore(self):
        doc = '<html><head><script>window.originalFetch=window.fetch</script></head><body><img><script src="/app.js"></script></body></html>'
        gate = motion.apply("<head></head>", ("/hero.riv", 425))[6:-7]
        doc = doc.replace("</head>", gate + "</head>")
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            demo.write(
                base,
                doc,
                ORIGIN,
                [
                    (PREVIEW, VECTOR, "image/svg+xml"),
                    (ORIGIN + "/app.js", LOADER, "application/javascript"),
                    (ART, b"RIVE", "application/octet-stream"),
                ],
            )
            dest = base / "bundle"
            (dest / "templates").mkdir(parents=True)
            local = compile_local(base / demo.FILE, dest)
            (dest / "prototype.json").write_text(
                json.dumps({"routes": {"/": "index.html"}, "local": local})
            )
            with (
                sync_playwright() as pw,
                pw.chromium.launch() as browser,
                delivered_browser(browser, dest, {"width": 800, "height": 600}) as (
                    ctx,
                    url,
                ),
            ):
                page = ctx.new_page()
                page.goto(url)
                result = page.evaluate("""async()=>{
                  const original=originalFetch;
                  const start=performance.now();
                  const r=await fetch('/hero.riv');
                  const ms=performance.now()-performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd;
                  return [await r.text(),fetch===original,ms,document.querySelector('img').naturalWidth];
                }""")
                self.assertEqual(result[:2], ["RIVE", True])
                self.assertEqual(result[3], 80)
                self.assertGreater(result[2], 365)
                page.reload()
                self.assertTrue(
                    page.evaluate("""async()=>{
                  const request=fetch('/hero.riv');
                  window.dispatchEvent(new Event('pointerdown'));
                  const r=await request;return fetch===originalFetch && r.ok;
                }""")
                )

    def test_deferred_chart_and_user_edits(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            for edit in [False, True]:
                p = browser.new_page()
                script = chart_state.RESTORE.replace(
                    "LOOKUP", chart_state.LOOKUP
                ).replace("PAYLOAD", '[[0,"line",[[4,5]]]]')
                p.set_content(
                    """<canvas></canvas><script>
                const canvas=document.querySelector('canvas');
                canvas.$chartjs={};window.example={canvas,config:{type:'line'},data:{datasets:[]},update(){this.calls++},calls:0};
                window.Chart={getChart:()=>window.example};
                </script>"""
                    + script
                )
                if edit:
                    p.keyboard.press("ArrowLeft")
                p.evaluate("example.data.datasets=[{data:[1,2]}]")
                if not edit:
                    p.wait_for_function("example.calls===1", timeout=1400)
                else:
                    p.wait_for_timeout(160)
                self.assertEqual(
                    p.evaluate("example.data.datasets[0].data"),
                    [1, 2] if edit else [4, 5],
                )
                p.close()

    def test_delayed_public_sidebar(self):
        # Allow the first paint, then finish the request after the JS quiet window.
        doc = '<html><body>Ready<aside></aside><script src="/boot.js"></script></body></html>'
        boot = """fetch('/learn.json').then(r=>r.json()).then(data=>{
            document.querySelector('aside').textContent=data.text});
            setTimeout(()=>fetch('/tick'),870);"""
        held = []

        def serve(route):
            path = route.request.url.removeprefix(ORIGIN)
            if path == "/":
                route.fulfill(body=doc, content_type="text/html")
            elif path == "/boot.js":
                route.fulfill(body=boot, content_type="application/javascript")
            elif path == "/learn.json":
                held.append(route)
            elif path == "/tick":
                held.pop().fulfill(
                    body='{"text":"Sidebar loaded"}', content_type="application/json"
                )
                route.fulfill(body="ok")
            else:
                route.abort()

        engine = Mock(_target=ORIGIN + "/")
        with (
            tempfile.TemporaryDirectory() as temp,
            sync_playwright() as pw,
            pw.chromium.launch() as browser,
            browser.new_context(service_workers="block") as ctx,
        ):
            ctx.on("page", lambda p: p.route("**/*", serve))
            archive.grab(engine, ctx, Path(temp))
            self.assertIn(
                "Sidebar loaded", (Path(temp) / "original_text.txt").read_text()
            )
            with ZipFile(Path(temp) / demo.FILE) as z:
                self.assertIn("/learn.json", json.loads(z.read(demo.INDEX))["files"])
