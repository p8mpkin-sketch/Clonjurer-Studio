"""Regression checks for V2 queue reads and the generation submit boundary."""

import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from models import Database
from tests._env import has_modules


class Dispatch(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db = Database(Path(root.name) / "test.db")
        self.addCleanup(self.db.close)

    def test_fifo_preview_over_200(self):
        self.db.create_batch(
            "other", [("https://other.example", "other")], {}, workspace_id=2
        )
        self.db.create_batch(
            "batch",
            [(f"https://my.example/{i}", "my") for i in range(235)],
            {"gen": {"description": "x" * 10000}},
            workspace_id=1,
        )
        self.db.update_task(2, status="running", progress=23)
        active, head, counts = self.db.live_queue(1)
        self.assertEqual([r["id"] for r in head], list(range(3, 15)))
        self.assertEqual(counts["pending"], 234)
        self.assertEqual(active[0]["progress"], 23)
        self.assertNotIn("stats_json", active[0])
        self.assertNotIn(
            "config_json", self.db.list_batches(workspace_id=1, include_config=False)[0]
        )
        self.assertIn("config_json", self.db.list_batches(workspace_id=1)[0])

    def test_running_deployments_and_usage_isolation(self):
        another = self.db.create_workspace("Other", None)
        self.db.create_batch(
            "mine", [("https://my.example", "my")] * 2, {}, workspace_id=1
        )
        self.db.create_batch(
            "their", [("https://other.example", "other")], {}, workspace_id=another
        )
        for task, status in [
            (1, "running"),
            (2, "stopped"),
            (3, "running"),
            (4, "running"),
        ]:
            self.db.upsert_docker(task, status=status)
        self.assertEqual(self.db.running_deployments(1), 1)
        self.assertEqual(self.db.running_deployments(another), 1)
        self.db._conn.executemany(
            "INSERT INTO usage_events(workspace_id, kind, amount, at) VALUES (?,?,?,?)",
            [
                (1, "clone", 4, "2026-02-01"),
                (1, "clone", 5, "2026-02-02"),
                (1, "clone", 3, "2025-12-01"),
                (another, "clone", 1, "2026-02-02"),
                (another, "deploy", 5, "2026-02-02"),
            ],
        )
        rows = self.db.workspace_usage_overview("2026-01-01")
        self.assertEqual([r["clones_month"] for r in rows], [9, 1])
        for row in rows:
            self.assertEqual(row["members"], self.db.workspace_members(row["id"])[1])

    def test_batch_is_atomic(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.create_batch(
                "invalid",
                [("https://my.example", "my"), (None, "invalid")],
                {},
                workspace_id=1,
            )
        self.assertFalse(self.db.list_batches(workspace_id=1))
        self.assertFalse(self.db.list_tasks(workspace_id=1))

    @unittest.skipUnless(
        has_modules("flask", "paramiko", "cryptography"), "需要平台依赖"
    )
    def test_generation_rollback_and_unique_paths(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                textwrap.dedent("""
            import tempfile, io, base64, json
            from pathlib import Path
            from PIL import Image
            from unittest.mock import patch
            import config
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                config.DB_PATH=root/'db'
                config.WORKSPACE_ROOT=root/'ws'
                config.EXPORTS_DIR=root/'exports'
                config.CACHE_ROOT=root/'cache'
                config.ensure_dirs()
                import app
                from core.uir import settings
                settings.GEN_INPUTS_DIR=root/'inputs'
                app.scheduler.start=lambda:None
                c=app.app.test_client()
                buf=io.BytesIO()
                Image.new("RGB",(128,128),"red").save(buf,format="PNG")
                data=dict(kind='screenshot',screenshot_mode='local',image_base64=base64.b64encode(buf.getvalue()).decode())
                def post(**kw):
                    return c.post('/api/v4/generate',json={**data,**kw})
                for kw in [dict(project_id=12345),dict(project_id='invalid'),dict(package='unknown'),
                           dict(time_budget='Infinity'),dict(target_score='NaN'),dict(image_base64='not_png')]:
                    assert post(**kw).status_code==400,kw
                assert not settings.GEN_INPUTS_DIR.exists()
                with patch.object(app.db,'create_batch',side_effect=RuntimeError('test rollback')),patch.object(app.app.logger,'exception'):
                    assert post().status_code==503
                assert not list(settings.GEN_INPUTS_DIR.iterdir())
                with patch.object(app.time,'time',return_value=1781520000):
                    for _ in range(2):
                        response=post()
                        assert response.status_code==201,response.json
                        spec=json.loads(app.db.get_batch(response.json['batch_id'])['config_json'])['gen']
                        assert Path(spec['image_path']).is_file()
                assert len(list(settings.GEN_INPUTS_DIR.iterdir()))==2
        """),
            ],
            check=True,
        )
