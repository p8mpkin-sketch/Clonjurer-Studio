"""Self-authored offline project fixtures, including the generated Flask entry."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import config
from core.clone import demo
from core.flask_generator import generate_project
from core.prototype import app_for

LOCAL = "http://127.0.0.1:52091"
START = "https://docs.example.org/lesson"
ORIGIN = "https://assets.example.org"
CDN = demo.local_prefix(ORIGIN)
SHELL = '<!--$?--><template id="B:1"></template> __UMI_LOADER_DATA__ __UMI_METADATA_LOADER_DATA__'


class PortableProject(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.ws = Path(work.name)
        self.build = self.ws / "flask_app"
        (self.ws / "index.html").write_text("snapshot")
        self.enterContext(patch.object(config, "EXPORTS_DIR", self.ws / "downloads"))

    def export(self, proxy=False):
        demo.write(
            self.ws,
            '<!doctype html><html><head><script type="module" src="'
            + ORIGIN
            + '/pkg/index.js?v=1"></script></head><body>Lesson</body></html>',
            START,
            [
                (
                    ORIGIN + "/pkg/index.js?v=1",
                    b'import "/chunk.js"',
                    "text/javascript",
                ),
                (ORIGIN + "/chunk.js", b"window.started=true", "text/javascript"),
                ("https://docs.example.org/theme.css", b"h1{color:teal}", "text/css"),
            ],
        )
        return generate_project(
            1, "https://docs.example.org", self.ws, {"/": "index.html"}, [], proxy
        )

    def verify_local(self, client):
        entry = client.get("/", base_url=LOCAL)
        self.assertEqual(entry.status_code, 302)
        self.assertEqual(entry.location, "/lesson")
        doc = client.get("/lesson", base_url=LOCAL)
        self.assertIn("离线演示", doc.text)
        self.assertIn(CDN + "/pkg/index.js?v=1", doc.text)
        self.assertNotIn(ORIGIN, doc.text)
        self.assertIn("form-action 'none'", doc.headers["Content-Security-Policy"])
        self.assertEqual(client.post("/lesson", base_url=LOCAL).status_code, 405)
        script = client.get(CDN + "/pkg/index.js?v=1", base_url=LOCAL)
        self.assertIn(CDN + "/chunk.js", script.text)
        self.assertEqual(
            client.get(CDN + "/pkg/index.js?v=2", base_url=LOCAL).status_code, 404
        )
        self.assertEqual(client.get("/theme.css", base_url=LOCAL).mimetype, "text/css")
        self.assertEqual(client.get("/api/other", base_url=LOCAL).status_code, 404)

    def test_zip_independent_of_player(self):
        project = self.export()
        path = self.ws / "stripped.zip"
        with ZipFile(project) as src, ZipFile(path, "w") as out:
            for f in src.namelist():
                if f != demo.FILE:
                    out.writestr(f, src.read(f))
            self.assertNotIn(demo.FILE, out.namelist())
        self.verify_local(app_for(path).test_client())

    def test_standalone_generated_flask(self):
        self.export()
        client = runpy.run_path(str(self.build / "app.py"))["app"].test_client()
        self.verify_local(client)
        self.assertTrue(client.get("/__healthz", base_url=LOCAL).json["ok"])

    def test_shared_access_keeps_snapshot(self):
        client = app_for(self.export()).test_client()
        for opts in [
            {"base_url": "https://example.org"},
            {"base_url": LOCAL, "environ_overrides": {"REMOTE_ADDR": "192.0.2.1"}},
            {"base_url": LOCAL, "headers": {"X-Forwarded-For": "192.0.2.2"}},
        ]:
            self.assertEqual(client.get("/", **opts).data, b"snapshot")
            self.assertEqual(client.get("/theme.css", **opts).status_code, 404)

    def test_no_active_copy_with_proxy(self):
        client = app_for(self.export(proxy=True)).test_client()
        self.assertEqual(client.get("/", base_url=LOCAL).data, b"snapshot")
        self.assertFalse((self.build / "templates/.local").exists())

    def test_reject_changed_content(self):
        self.export()
        manifest = json.loads((self.build / "prototype.json").read_text())
        key = manifest["local"]["objects"]["/theme.css"][0]
        (self.build / "templates/.local" / key).write_text("changed")
        client = runpy.run_path(str(self.build / "app.py"))["app"].test_client()
        self.assertEqual(client.get("/theme.css", base_url=LOCAL).status_code, 404)

    def test_streaming_client_render_scoped_to_umi(self):
        src = b"hydrate:!0,useStream:!0,routes:[]"
        for html, expected in [
            (SHELL, demo.client_render(src)),
            ("<h1>Docs</h1>", src),
        ]:
            demo.write(self.ws, html, START, [(START + ".js", src, "text/javascript")])
            with ZipFile(self.ws / demo.FILE) as z:
                digest, _ = json.loads(z.read(demo.INDEX))["files"]["/lesson.js"]
                self.assertEqual(z.read(digest), expected)
        self.assertIn(b"hydrate:!1", demo.client_render(src))
