"""工作台与引擎改动的本地回归用例，使用临时目录，不访问外站。"""
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from core import diff_regions, pixel_calibrator as pc
from core.clone import localize, scoring
from core.cloner_engine import ClonerEngine
from models import Database
from tests._env import has_modules


class EngineChanges(unittest.TestCase):
    def test_banded_rgb_exact(self):
        rng = np.random.default_rng(42)
        for cw, ch in ((20, 20), (60, 220), (259, 25)):
            # 不齐整尺寸，跨分带，以及必须用 float64 累加的极宽格。
            im = Image.fromarray(rng.integers(256, size=(14 * ch + 5, 24 * cw + 3, 3), dtype=np.uint8))
            grid = pc._grid_stats_np(im, cw, ch)
            for y, row in enumerate(grid):
                for x, cell in enumerate(row):
                    self.assertEqual(cell, pc._cell_stats(im, (x*cw, y*ch, (x+1)*cw, (y+1)*ch)))

    def test_diff_area_has_common_denominator(self):
        with tempfile.TemporaryDirectory() as path:
            a, b = Path(path)/"a.png", Path(path)/"b.png"
            Image.new("RGB", (256, 128), "white").save(a)
            Image.new("RGB", (256, 256), "black").save(b)
            self.assertEqual(diff_regions.compute(a, b)["area_pct"], 100)
            Image.new("RGB", (256, 256), "white").save(b)
            self.assertEqual(diff_regions.compute(a, b)["area_pct"], 50)
            self.assertEqual(diff_regions.compute(b, a)["area_pct"], 50)

    def test_alias_reuse_only_on_exact_match(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            engine = localize.LocalizeMixin()
            engine.ws = root
            a, b = root / "hash.js", root / "bundle.js"
            result = {"https://example.com/mod.js": {"abs_path": a, "local": "/bundle.js", "ext": ".js"}}
            for same in (True, False):
                a.write_text('let a="https://example.com/item";')
                b.write_text(a.read_text() if same else 'let b="https://example.com/item";')
                with patch.object(localize, "rewrite_js_navigation", wraps=localize.rewrite_js_navigation) as rewrite:
                    engine._rewrite_js_files(result, [("https://example.com/item", "/item")])
                    self.assertEqual(rewrite.call_count, 1 if same else 2)
                self.assertEqual(a.read_text(), 'let a="/item";')
                self.assertEqual(b.read_text(), a.read_text() if same else 'let b="/item";')

    def test_selected_static_image_matches_delivery(self):
        with tempfile.TemporaryDirectory() as path:
            ws = Path(path)
            engine = Mock(spec=ClonerEngine)
            engine.ws = ws
            engine._fidelity_score = 98
            engine._strategy_pack = Mock(net_tape=False)
            html = '<html><script>run()</script>hello</html>'
            entry = ws / "index.html"
            entry.write_text(html)
            engine._main_page_file.return_value = entry
            (ws / "original_preview.png").write_bytes(b"original")
            clone = ws / "cloned_preview.png"
            clone.write_bytes(b"interactive")
            engine._full_shot.side_effect = lambda _p, f, _l: f.write_bytes(b"static")
            with patch.object(scoring, "_LocalPreviewServer"), patch.object(scoring, "compute_visual_similarity") as score:
                score.return_value = {"score": 40}
                self.assertIsNone(scoring.ScoringMixin._try_static_track(engine, Mock(), 45))
                self.assertEqual(entry.read_text(), html)
                self.assertEqual(clone.read_bytes(), b"interactive")
                score.return_value = {"score": 96}
                self.assertEqual(scoring.ScoringMixin._try_static_track(engine, Mock(), 45), 96)
                self.assertNotIn("<script>", entry.read_text())
                self.assertEqual(clone.read_bytes(), b"static")
                self.assertEqual((ws / "interactive_preview.png").read_bytes(), b"interactive")


class StudioData(unittest.TestCase):
    def test_pagination_counts_scope_and_search(self):
        with tempfile.TemporaryDirectory() as path:
            db = Database(Path(path) / "test.db")
            try:
                bid = db.create_batch("工作台", [(f"https://example.com/{i}", "example.com")
                                              for i in range(405)], {}, workspace_id=1)
                db.create_batch("其他空间", [("https://example.com/z", "example.com")], {}, workspace_id=2)
                db.update_task(1, status="completed", alias="自定义名称")
                rows, totals = db.task_page(workspace_id=1, limit=12, offset=400)
                self.assertEqual([r["id"] for r in rows], [5, 4, 3, 2, 1])
                self.assertEqual(totals, {"pending": 404, "completed": 1})
                rows, counts = db.task_page(workspace_id=1, limit=12, q="自定义", batch_id=bid)
                self.assertEqual(len(rows), 1)
                self.assertEqual(counts, {"completed": 1})
                rows, _ = db.task_page(workspace_id=1, limit=12, status="pending", q="其他空间")
                self.assertEqual(rows, [])
                for n in range(15):
                    db.create_batch(str(n), [("https://one.test/", "one.test")], {}, workspace_id=1)
                self.assertEqual(len(db.batch_choices(1)), 16)
                pid = db.get_batch(bid)["project_id"]
                rows, info = db.task_matrix(workspace_id=1, limit=12, page=100, batch_id=bid, project_id=pid)
                self.assertEqual((info["page"], info["total"], rows[-1]["id"]), (34, 405, 1))
                self.assertEqual(db.task_matrix(workspace_id=1, limit=12, q="自定义")[0][0]["id"], 1)
                self.assertFalse(db.task_matrix(workspace_id=2, limit=12, batch_id=bid)[0])
                self.assertFalse(db.task_matrix(workspace_id=1, limit=12, project_id=pid+1, batch_id=bid)[0])
                db.update_task(1, similarity_score=96)
                db.update_task(2, status="completed", similarity_score=80)
                rows, info = db.task_matrix(workspace_id=1, limit=1, by_score=True)
                self.assertEqual((rows[0]["id"], info["average"], info["scored"]), (1, 88, 2))
                rows, info = db.task_matrix(workspace_id=1, limit=12, grouped=True, by_score=True, status="completed")
                self.assertEqual(([r["id"] for r in rows], info["average"]), ([2], 80))
                self.assertEqual(db.task_matrix(workspace_id=1, limit=12, grouped=True)[1]["total"], 2)
            finally:
                db.close()

    @unittest.skipUnless(has_modules("flask", "paramiko", "cryptography"), "需要平台依赖")
    def test_payload_and_busy_guard(self):
        script = textwrap.dedent("""
            import config, tempfile
            from pathlib import Path
            from core.scheduler import Scheduler
            from core import live
            with tempfile.TemporaryDirectory() as temp:
                base = Path(temp)
                config.DB_PATH = base / 'test.db'
                config.WORKSPACE_ROOT = base / 'ws'
                config.EXPORTS_DIR = base / 'exports'
                config.ensure_dirs()
                Scheduler.start = lambda *_: None
                import app
                client = app.app.test_client()
                assert b'workspace-template' in client.get('/').data
                assert b'workspace-template' in client.get('/?invite=').data
                for path in ['/', '/console', '/console?module=browserpool']:
                    html = client.get(path).data
                    assert b'platform-template' in html and b'/static/v2/main.js' in html
                    assert b'href="/console' not in html
                urls = ['http://127.0.0.1/A', 'http://127.0.0.1/a', 'http://127.0.0.1/A']
                created = client.post('/api/batches',json={'urls':urls,'config':{'cookie':'do-not-copy'}})
                assert created.json['accepted'] == 2
                assert created.json['task_ids'] == [1, 2]
                assert client.get('/api/auth/state').json['capabilities'] == dict(
                    write=True, manage_workspace=True, manage_platform=True)
                assert 'do-not-copy' not in client.get('/api/telemetry').text
                assert 'config_json' not in client.get('/api/batches?summary=1').json['batches'][0]
                assert client.get('/api/v4/theme').json['theme'] == 'light'
                assert client.put('/api/v4/theme',json={'theme':'system'}).status_code == 200
                assert client.get('/api/v4/theme').json == {'theme':'system', 'saved':True}
                assert client.post('/api/v4/generate', json={'kind':'description', 'screenshot_mode':'local'}).status_code == 400
                assert client.post('/api/v4/generate', json={'kind':'screenshot', 'screenshot_mode':'unknown'}).status_code == 400
                generated = dict(target_url='uir:generate:screenshot:demo', status='completed', similarity_score=71)
                assert app._needs_review(generated, {'generate': {'target_score': 80}})
                assert not app._needs_review(generated, {'generate': {'target_score': 70}})
                assert app._needs_review(generated, {'generate': {'remaining_defects': ['layout']}})
                many = ['http://127.0.0.1/' + str(i) for i in range(51)]
                assert client.post('/api/batches',json={'urls':many}).status_code == 400
                bad = {'name':'bad','urls':[urls[0], 'bad url'],'strict_urls':True}
                assert client.post('/api/v4/schedules',json=bad).status_code == 400
                assert not client.get('/api/v4/schedules').json['schedules']
                assert client.post('/api/tasks/batch/rebuild', json={'task_ids':[1]*101}).status_code == 400
                app.db.update_task(1,status='completed',stage='交互检查')
                live.begin(1,0)
                try:
                    data = client.get('/api/studio/tasks?status=completed').json
                    assert len(data['tasks']) == 1 and data['tasks'][0]['active']
                    assert 'workspace_path' not in data['tasks'][0]
                    assert 'config_json' not in data['tasks'][0]
                    matrix = client.get('/api/tasks?page=10&size=2&status=completed&sort=score').json
                    assert matrix['total'] == 1 and matrix['page'] == 1 and matrix['tasks'][0]['active']
                    assert matrix['tasks'][0]['project_id'] == data['tasks'][0]['project_id']
                    detail = client.get('/api/tasks/1').json['task']
                    assert detail['active'] and 'cookie' not in detail['clone_options']
                    light = client.get('/api/tasks/1?summary=1').json['task']
                    assert light == {k:v for k,v in detail.items() if k not in ('site', 'live')}
                    assert client.post('/api/tasks/1/rebuild').status_code == 409
                    assert client.delete('/api/tasks/1').status_code == 409
                finally:
                    live.end(1)
                app.db.update_task(1, similarity_score=81.5)
                assert client.get('/api/studio/tasks?status=completed').json['tasks'][0]['warning']
                assert client.get('/api/tasks/1').json['task']['warning']
                assert not client.get('/api/tasks/1').json['task']['active']
                assert client.post('/api/tasks/1/rebuild').status_code == 200
        """)
        subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1],
                       check=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
