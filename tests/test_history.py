"""Point-in-time archive and the read-only ZIP runner. All data is temporary."""

import gzip
import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from PIL import Image

import config
from core import flask_generator, history, prototype, ui_delivery
from models import Database


class Versions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)
        self.ws = path / "workspace"
        (self.ws / "static").mkdir(parents=True)
        (self.ws / "static" / "mini.css").write_text("p {color:green}")
        Image.new("RGB", (128, 64), "green").save(self.ws / "original_preview.png")
        self.enterContext(patch.object(config, "EXPORTS_DIR", path / "exports"))
        self.enterContext(
            patch.dict(os.environ, CLONER_HISTORY_DIR=str(path / "history"))
        )
        self.db = Database(path / "db.sqlite")
        self.addCleanup(self.db.close)
        self.addCleanup(history.reader.cache_clear)
        self.wid = 1
        self.visible = True
        self.isolated = True
        self.events = []
        self.app = Flask(__name__)
        self.app.testing = True
        history.register(
            self.app,
            lambda: self.db,
            lambda: self.wid,
            lambda wid: self.visible,
            lambda: self.isolated,
            lambda: "http://localhost:9001",
            lambda *a: self.events.append(a),
        )
        self.c = self.app.test_client()
        self.path = "/api/studio/history"
        self.time = "2026-12-10T03:04:05Z"

    def save(self, text="first", cfg=None, timestamp=None, records=None):
        (self.ws / "index.html").write_text(
            "<h1>"
            + text
            + "</h1>"
            + "<p>site</p>" * 1024
            + '<script data-clone-preview="state-restore">session-restore-test</script>'
        )
        z = flask_generator.generate_project(
            7, "", self.ws, {"/": "index.html"}, records or [], False
        )
        task = {
            "id": 7,
            "workspace_id": self.wid,
            "project_id": 1,
            "batch_id": 12,
            "zip_path": str(z),
            "target_url": "https://demo.example/about",
            "similarity_score": 98.0,
        }
        return history.capture(
            self.db, task, self.ws, cfg or {}, captured=timestamp or self.time
        )

    def test_recordings_are_read_only_and_version_specific(self):
        def capture(value):
            return self.save(
                records=[
                    {
                        "path": "/schedule",
                        "query": "day=1&lang=en",
                        "method": "GET",
                        "response_body": value,
                    },
                    {
                        "path": "/schedule",
                        "query": "day=2",
                        "method": "GET",
                        "response_body": "[2]",
                    },
                    {"path": "/write", "method": "POST", "response_body": "[3]"},
                    {"path": "/markup", "method": "GET", "response_body": "<html>"},
                    {
                        "path": "/mock_data.json",
                        "method": "GET",
                        "response_body": "[4]",
                    },
                ]
            )

        old = capture("[1]")
        new = capture("[5]")
        url = f"/preview/history/{old}/"
        response = self.c.get(url + "schedule?lang=en&day=1")
        self.assertEqual(response.json, [1])
        self.assertEqual(response.headers["X-Mock-Api"], "recorded")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.c.get(url + "schedule?day=2").json, [2])
        self.assertEqual(
            self.c.get(f"/preview/history/{new}/schedule?lang=en&day=1").json, [5]
        )
        for path in (
            "schedule?day=3",
            "write",
            "markup",
            "mock_data.json",
            "../schedule?day=2",
        ):
            self.assertEqual(self.c.get(url + path).status_code, 404)
        self.assertEqual(self.c.post(url + "schedule?day=2").status_code, 405)
        self.wid = 2
        self.assertEqual(self.c.get(url + "schedule?day=2").status_code, 404)

    def test_standalone_public_reader_does_not_serve_recordings(self):
        self.save(records=[{"method": "GET", "path": "/items", "response_body": "[1]"}])
        client = prototype.app_for(config.EXPORTS_DIR / "7.zip").test_client()
        self.assertEqual(client.get("/items").json, [1])
        remote = client.get("/items", environ_overrides={"REMOTE_ADDR": "192.0.2.9"})
        self.assertEqual(remote.status_code, 404)
        for header in ("Forwarded", "X-Forwarded-For"):
            self.assertEqual(
                client.get("/items", headers={header: "192.0.2.9"}).status_code, 404
            )

    def test_same_second_and_rebuild(self):
        old = self.save()
        self.assertEqual(self.c.delete(f"{self.path}/0").status_code, 404)
        new = self.save("new site")
        (config.EXPORTS_DIR / "7.zip").unlink()
        rows = self.c.get(self.path).json
        self.assertEqual((rows["sites"], rows["total"]), (1, 2))
        self.assertEqual([r["id"] for r in rows["items"]], [new, old])
        self.assertEqual(len({r["folder"] for r in rows["items"]}), 2)
        for r in rows["items"]:
            self.assertTrue(r["cover"])
            folder = history.folder(r)
            self.assertIn("ws-1/2026/12/10/demo.example/030405Z_", r["folder"])
            self.assertEqual(
                hashlib.sha256((folder / "prototype.zip").read_bytes()).hexdigest(),
                r["digest"],
            )
            self.assertEqual(
                json.loads((folder / "manifest.json").read_text())["task_id"], 7
            )
            self.assertEqual(r["originals"], 1)
        rsp = self.c.get(f"/preview/history/{old}/")
        self.assertIn(b"first", rsp.data)
        self.assertNotIn(b"session-restore-test", rsp.data)
        self.assertIn(b"new site", self.c.get(f"/preview/history/{new}/").data)
        self.assertTrue(self.c.delete(f"{self.path}/{old}").json["ok"])
        self.assertEqual(self.c.get(f"/preview/history/{old}/").status_code, 404)
        self.assertEqual(self.c.get(f"/preview/history/{new}/").status_code, 200)

    def test_schedule_date_and_filters(self):
        first = self.save(cfg={"_schedule_id": 9, "_schedule_name": "晨间计划"})
        self.save("second", timestamp="2026-12-11T03:04:05Z")
        for params in (
            {"source": "schedule"},
            {"q": "晨间"},
            {"schedule_id": 9},
            {"end": "2026-12-11T11:04:05+08:00", "start": self.time},
            {"size": 1, "page": 2},
            {"ids": first},
        ):
            rows = self.c.get(self.path, query_string=params).json["items"]
            self.assertEqual([r["id"] for r in rows], [first])
        self.assertEqual(self.c.get(self.path + "?source=manual").json["total"], 1)
        self.assertEqual(self.c.get(self.path + "?start=invalid").status_code, 400)

    def test_private_or_unavailable(self):
        for key in ("cookie", "bearer"):
            self.assertIsNone(self.save(cfg={key: "test"}))
        self.assertFalse(history.root().exists())
        v = self.save()
        self.isolated = False
        self.assertFalse(self.c.get(self.path).json["items"][0]["preview"])
        self.assertEqual(self.c.get(f"/preview/history/{v}/").status_code, 404)
        self.isolated = True
        self.visible = False
        self.assertEqual(self.c.get(f"/preview/history/{v}/").status_code, 404)
        self.visible = True
        self.wid = 2
        self.assertEqual(self.c.get(self.path).json["total"], 0)
        self.assertEqual(self.c.get(f"{self.path}/{v}/prototype.zip").status_code, 404)
        self.assertEqual(self.c.delete(f"{self.path}/{v}").status_code, 404)
        self.assertEqual(self.c.get(self.path + f"/export?ids={v}").status_code, 404)

    def test_stream_bundle(self):
        version = self.save()
        self.save("next")
        response = self.c.get(self.path + f"/export?ids={version}")
        self.assertTrue(response.is_streamed)
        with zipfile.ZipFile(io.BytesIO(response.data)) as bundle:
            self.assertIsNone(bundle.testzip())
            index = json.loads(bundle.read("index.json"))
            self.assertEqual(index["total"], 1)
            prefix = index["items"][0]["folder"] + "/"
            self.assertIn(prefix + "original.png", bundle.namelist())
            self.assertIn(prefix + "cover.webp", bundle.namelist())
            with zipfile.ZipFile(
                io.BytesIO(bundle.read(prefix + "prototype.zip"))
            ) as inner:
                self.assertIn("clone_site_7/prototype.json", inner.namelist())
        self.assertEqual(self.events[0][0], "history.export")
        self.assertEqual(
            self.c.get(self.path + "/export?ids=" + ",".join(["2"] * 501)).status_code,
            400,
        )
        row = self.db.site_versions(1, {"id": version})["items"][0]
        (history.folder(row) / "prototype.zip").unlink()
        self.assertEqual(self.c.get(self.path + "/export").status_code, 409)

    def test_rollback_on_index_error_and_link_fallback(self):
        with patch.object(history.os, "link", side_effect=OSError):
            self.save()
        with (
            patch.object(self.db, "record_version", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self.save()
        self.assertEqual(len(list(history.root().rglob("prototype.zip"))), 1)
        self.assertEqual(len(list(history.root().rglob(".writing-*"))), 0)

    def test_read_only_and_cache(self):
        self.save()
        c = prototype.app_for(config.EXPORTS_DIR / "7.zip").test_client()
        self.assertTrue(c.get("/__healthz").json["ok"])
        r = c.get("/", headers={"Accept-Encoding": "gzip"})
        self.assertIn(b"first", gzip.decompress(r.data))
        self.assertIn("form-action 'none'", r.headers["Content-Security-Policy"])
        css = c.get("/static/mini.css")
        self.assertIn(b"green", css.data)
        self.assertEqual(
            c.get(
                "/static/mini.css", headers={"If-None-Match": css.headers["ETag"]}
            ).status_code,
            304,
        )
        for key in (
            "app.py",
            "mock_data.json",
            "prototype.json",
            "templates/index.html",
            "../app.py",
        ):
            self.assertEqual(c.get("/" + key).status_code, 404)
        self.assertEqual(c.post("/").status_code, 405)

    def test_platform_compression_only_public_shell(self):
        self.app.after_request(ui_delivery.prepare)

        @self.app.get("/")
        def index_page():
            return "hello" * 1000

        @self.app.get("/api/user")
        def private_response():
            return "private" * 1000

        headers = {"Accept-Encoding": "gzip"}
        self.assertEqual(
            gzip.decompress(self.c.get("/", headers=headers).data), b"hello" * 1000
        )
        self.assertNotIn(
            "Content-Encoding", self.c.get("/api/user", headers=headers).headers
        )
        self.assertEqual(self.c.get("/").data, b"hello" * 1000)
