"""Regression checks for the isolated, opt-in public demo mode."""

import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from core.clone import demo
from core.uir.adapters.ink import background_bands, pill


class TestLocalDemo(unittest.TestCase):
    def test_opt_in_only(self):
        url = "https://docs.example.com/examples"
        cfg = {"offline_demo": True}
        self.assertTrue(demo.permitted(cfg, url))
        self.assertFalse(demo.permitted({}, url))
        for cfg_field in (
            "cookie",
            "bearer",
            "disable_hydration",
            "proxy_fallback",
            "package",
        ):
            self.assertFalse(demo.permitted({**cfg, cfg_field: True}, url))
        for u in (url + "?id=1", url + "/login", "http://example.com"):
            self.assertFalse(demo.permitted(cfg, u))

    def test_static_module_versions(self):
        self.assertTrue(demo.static_dictionary("/docs/versions.json"))
        self.assertTrue(demo.static_dictionary("/locale.json"))
        self.assertFalse(demo.static_dictionary("/api/versions.json"))
        self.assertFalse(demo.static_dictionary("/user/session.json"))
        for q in (
            "v=234",
            "1787820603732",
            "deps=%40demo%2Fpackage%401.0.0%2Ca%402.1.1",
        ):
            self.assertTrue(demo.public_version(q, True))
        for q in ("user=x", "deps=test", "deps=pkg@1.0.0&token=x", "v=1&extra=2"):
            self.assertFalse(demo.public_version(q, True))
        self.assertFalse(demo.public_version("deps=pkg@2.3.0", False))

    def test_exclude_forms(self):
        for field in (
            '<input type="password">',
            "<input autocomplete=one-time-code>",
            '<form method="post"><input type="text"></form>',
        ):
            self.assertTrue(demo.PRIVATE.search(demo.remove_exports(field)))
        self.assertEqual(
            demo.remove_exports(
                '<form method="POST"><input type="hidden"></form><h1>Demo</h1>'
            ),
            "<h1>Demo</h1>",
        )

    def test_archive_replay(self):
        from playwright.sync_api import sync_playwright

        doc = """<main><h1>Example article</h1><p>Docs</p><button>Search</button></main>
        <script src="/assets/app.js"></script>"""
        entry = "https://docs.example.com/examples"
        assets = [
            (
                "https://docs.example.com/assets/app.js",
                b"document.querySelector('p').textContent='Example script'",
                "application/javascript",
            )
        ]
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self.assertEqual(demo.write(ws, doc, entry, assets), 2)
            with ZipFile(ws / "task.zip", "w") as out:
                out.write(ws / demo.FILE, demo.FILE)
            with (
                sync_playwright() as pw,
                pw.chromium.launch() as browser,
                browser.new_context(
                    service_workers="block", accept_downloads=False
                ) as ctx,
            ):
                url = demo.replay(ctx, ws / "task.zip")
                page = ctx.new_page()
                page.set_default_timeout(3000)
                page.goto(url)
                self.assertFalse(page.evaluate("navigator.onLine"))
                self.assertEqual(page.locator("p").inner_text(), "Example script")
                page.get_by_role("button", name="Search").click()
                page.get_by_role("searchbox").fill("article")
                self.assertEqual(
                    page.get_by_role("dialog")
                    .get_by_role("button", name="Example article")
                    .count(),
                    1,
                )
                page.keyboard.press("Escape")
                self.assertEqual(page.get_by_role("dialog").count(), 0)

    def test_local_server_requires_opt_in_and_keeps_normal_archive_unchanged(self):
        from playwright.sync_api import sync_playwright

        from core.clone.demo_http import local_browser
        from core.prototype import app_for

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            page = (
                '<p>demo</p><script src="https://cdn.example.com/bundle.js"></script>'
            )
            demo.write(
                ws,
                page,
                "https://docs.example.com/deep/page",
                [
                    (
                        "https://cdn.example.com/bundle.js",
                        b"document.querySelector('p').textContent='active'",
                        "application/javascript",
                    )
                ],
            )
            path = ws / "example.zip"
            with ZipFile(path, "w") as out:
                out.writestr(
                    "example/prototype.json",
                    '{"routes":{"/":"index.html"},"version":1}',
                )
                out.writestr("example/templates/index.html", "regular")
                out.write(ws / demo.FILE, demo.FILE)
            self.assertEqual(app_for(path).test_client().get("/").data, b"regular")
            c = app_for(path, local_demo=True).test_client()
            self.assertEqual(c.get("/").status_code, 404)
            self.assertEqual(c.post("/deep/page").status_code, 405)
            with (
                sync_playwright() as pw,
                pw.chromium.launch() as browser,
                browser.new_context(
                    service_workers="block", accept_downloads=False
                ) as ctx,
                local_browser(ctx, path) as url,
            ):
                tab = ctx.new_page()
                resp = tab.goto(url)
                self.assertTrue(resp.ok)
                self.assertIn(
                    "form-action 'none'", resp.headers["content-security-policy"]
                )
                self.assertEqual(tab.locator("p").inner_text(), "active")
                self.assertTrue(tab.url.endswith("/deep/page"))
                self.assertIn("Offline", tab.locator("body").inner_text())

    def test_unshaded_and_button_geometry(self):
        p = np.full((360, 600, 3), 33, np.uint8)
        self.assertIsNone(background_bands(p, np.array([33] * 3)))
        p[90:130, 120:300] = 255
        p[108:110, 155:255] = 0
        self.assertEqual(
            pill(p, (155, 100, 255, 120), np.array([255] * 3)), (120, 90, 180, 40)
        )
