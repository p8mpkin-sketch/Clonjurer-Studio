"""Offline provider contract, fail-closed planning and artifact validation."""

import json
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import requests

from core.studio4 import catalog, professional as pro, spatial, media
from core.uir import llm
from tools.studio4_sound import register


class Providers(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        for p in (
            patch.object(catalog.llm, "resolve_ai_cfg", return_value={"model": "writer"}),
            patch.object(catalog.images, "provider", return_value={"model": "art"}),
            patch.object(pro.config, "DATA_DIR", self.root),
            patch.object(pro.config, "BASE_DIR", self.root),
            patch.dict(os.environ, {"FAL_KEY": "", "STUDIO4_SOUND_QUEUE": "", "STUDIO4_WEB_WRITER": ""}),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.video = dict(types=["video"], renderer="fal", description="竖版视频十二秒，无声")

    def test_planning(self):
        spec = catalog.plan(self.video, None)
        j = spec["jobs"][0]
        self.assertEqual(j["options"]["segments"], [8, 4])
        self.assertEqual(j["options"]["aspect"], "9:16")
        self.assertIn("fal 凭据 FAL_KEY", j["missing"])
        (self.root / "studio.env").write_text("export FAL_KEY='local:secret'\n")
        after = catalog.plan(self.video, None)
        self.assertNotEqual(spec["fingerprint"], after["fingerprint"])
        self.assertNotIn("local:secret", json.dumps(after))
        self.assertNotIn("fal 凭据 FAL_KEY", after["jobs"][0]["missing"])
        job = catalog.plan({"description": "高精度 3D 模型"}, None)["jobs"][0]
        self.assertTrue(job["options"]["enable_pbr"])
        self.assertEqual(job["options"]["face_count"], 500000)
        local = catalog.plan(dict(self.video, renderer="local"), None)["jobs"][0]
        self.assertEqual(local["renderer"], "local")

    def test_professional_campaign_briefs(self):
        from tools.studio4_campaign import cases
        from core.studio4.directions import directions

        tested = set()
        for c in cases():
            k = c["kind"]
            if k not in pro.FAL:
                continue
            with self.subTest(key=c["key"]):
                tested.add(c["key"])
                job = catalog.plan(dict(types=[k], scenes={k: c["scene"]},
                    description=c["prompt"], renderer="fal"), None)["jobs"][0]
                self.assertEqual(job["renderer"], "fal")
                self.assertIn("fal 凭据 FAL_KEY", job["missing"])
                self.assertIn(c["prompt"], job["prompt"])
                self.assertEqual(job["prompt"].count(directions()[c["scene"]]), 1)
                if k == "model":
                    self.assertTrue(job["options"]["enable_pbr"])
                    self.assertLessEqual(len(job["prompt"]), 1024)
                else:
                    self.assertTrue(all(s in (4, 6, 8) for s in job["options"]["segments"]))
                    self.assertIn("无声", job["prompt"])
        self.assertEqual(len(tested), 30)
        parts = [8, 6, 4]
        for i, span in enumerate(("0–8", "8–14", "14–18")):
            self.assertIn(span, pro.shot_prompt("场景", parts, i))
        self.assertEqual(pro.shot_prompt("单镜头", [4], 0), "单镜头")
        self.assertEqual(pro.shot_prompt("单镜头", [4], 0, 1), "单镜头\n")

    def test_retest_keeps_declines_and_blockers_visible(self):
        import csv
        from tools import studio4_audit as audit

        (self.root / "prior-web.json").write_text(json.dumps({"site-06": {"score": 84}}))
        earlier = dict(attempt=9, score=84, status="completed", issues=["评分低于 85"])
        latest = dict(earlier, attempt=10, score=75, evidence="=1+1")
        rows = [
            dict(kind="site", scene="餐厅菜单", key="site-06", prompt="菜单", selected=earlier, attempts=[earlier, latest]),
            dict(kind="video", scene="广告创意", key="video-01", prompt="短片", selected=None,
                 attempts=[dict(attempt=9, status="blocked", issues=["缺少配置"])]),
        ]
        with patch.object(audit, "RUN", self.root):
            audit.retest(rows)
        with (self.root / "retest.csv").open(encoding="utf-8-sig") as f:
            site, video = list(csv.DictReader(f))
        self.assertEqual((site["新分"], site["保留分"], site["分差"]), ("75", "84", "-9"))
        self.assertEqual(site["新稿设计评语"], "'=1+1")
        self.assertEqual((video["最新状态"], video["新分"], video["新稿验收"]), ("blocked", "", "缺少配置"))

    def test_sound_explicit_and_auto(self):
        for t in ("帮我做 18 秒原创展览配乐", "18 秒 instrumental music"):
            job = catalog.plan({"description": t}, None)["jobs"][0]
            self.assertEqual(job["renderer"], "sound")
            self.assertEqual(job["options"]["duration"], 18)
            self.assertIn("Sound 本地队列工作端", job["missing"])
        job = catalog.plan({"description": "不要音乐，只要旁白"}, None)["jobs"][0]
        self.assertEqual(job["renderer"], "local")
        with patch.dict(os.environ, {"STUDIO4_SOUND_QUEUE": "1"}):
            job = catalog.plan({"description": "请做原创音乐"}, None)["jobs"][0]
            self.assertNotIn("系统语音", job["missing"])

    def test_invalid(self):
        for body in [
            dict(self.video, renderer="sound"),
            dict(self.video, description="方形视频"),
            dict(self.video, description="7秒视频"),
            dict(self.video, types=["image"]),
            dict(self.video, renderers=[]),
            dict(self.video, types=["model"], description="大" * 1025),
            dict(description="音乐", sound_seconds=181),
            dict(description="音乐", sound_seconds=True),
        ]:
            with self.subTest(body=str(body)[:45]), self.assertRaises(ValueError):
                catalog.plan(body, None)

    def test_design_notes_respect_subject(self):
        from core.studio4.web import art_direction

        spec = {"type": "live", "scene": "单位换算器", "description": "长度换算"}
        text = art_direction(spec)
        for unrelated in ("温度计", "翻牌", "条形图", "20度"):
            self.assertNotIn(unrelated, text)
        self.assertIn("温度计", art_direction(dict(spec, description="制作温度尺")))

    def test_free_revision_worker_can_drain_queue(self):
        from threading import Event
        from tools.studio4_revision_batch import run_workers

        last = Event()
        completed = []
        cleanup = Mock()

        def work(i):
            if i == 0:
                self.assertTrue(last.wait(3))
            if i == 4:
                last.set()
            completed.append(i)

        run_workers(list(range(5)), 2, work, cleanup)
        self.assertEqual(sorted(completed), list(range(5)))
        self.assertEqual(cleanup.call_count, 2)

    def test_repeat_never_reuses_other_renderer_or_brief(self):
        from tools import studio4_campaign as campaign

        c = next(x for x in campaign.cases() if x["kind"] == "video")
        with patch.object(campaign, "RUN", self.root):
            campaign.atomic(self.root / (c["key"] + "-1.json"), dict(c, id=1, renderer="local"))
            self.assertEqual(campaign.submit(c, 1, "local")["id"], 1)
            with self.assertRaises(ValueError):
                campaign.submit(c, 1, "fal")
            with self.assertRaises(ValueError):
                campaign.submit(dict(c, prompt="new"), 1)

    def test_release_rejects_partial_or_substituted_outputs(self):
        from tools.studio4_audit import ready, cases

        rows = list(cases()) + [dict(key="sound-extra", kind="audio")]
        for row in rows:
            row["selected"] = dict(
                status="completed", sha256="a" * 64, score=85, issues=[],
                renderer="sound" if row["key"] == "sound-extra" else
                "fal" if row["kind"] in ("video", "model") else "local",
            )
        self.assertTrue(ready(rows))
        self.assertFalse(ready(rows[:-1]))
        page = next(r for r in rows if r["kind"] == "site")["selected"]
        page["score"] = 84.9
        self.assertFalse(ready(rows))
        page["score"] = 85
        next(r for r in rows if r["kind"] == "video")["selected"]["renderer"] = "local"
        self.assertFalse(ready(rows))

    def test_geometry(self):
        wrong = {"meshes": [{}], "images": [{"uri": "texture.png"}]}
        data = json.dumps(wrong).encode()
        with self.assertRaisesRegex(ValueError, "内嵌"):
            spatial.validate_glb(
                struct.pack("<4sIII4s", b"glTF", 2, 20 + len(data), len(data), b"JSON") + data
            )
        with self.assertRaisesRegex(ValueError, "文件头"):
            spatial.validate_glb(b"glTF")

    def test_untrusted_results(self):
        with self.assertRaises(ValueError):
            pro._queue_url("https://queue.fal.run.invalid/requests/test")
        for bad in ["https://invalid.test/", "http://fal.media/test", "https://fal.media@invalid.test/test"]:
            with self.assertRaises(ValueError):
                pro._fetch(Mock(), bad, time.monotonic() + 1, None, "video")

    @patch.dict(os.environ, {"FAL_KEY": "test:not-real"})
    def test_no_resubmit(self):
        session = Mock()
        url = pro.QUEUE + "fal-ai/veo3.1/requests/test"
        session.post.return_value = Mock(status_code=200)
        session.post.return_value.json.return_value = {
            "request_id": "test",
            "response_url": url,
            "status_url": url + "/status",
        }
        s = Mock(status_code=200)
        s.json.return_value = {"status": "COMPLETED"}
        r = Mock(status_code=200)
        r.json.return_value = {"video": {"url": "https://v3.fal.media/test.mp4"}}
        blob = Mock(status_code=200)
        blob.iter_content.return_value = [b"data"]
        ctx = Mock()
        ctx.__enter__ = Mock(return_value=blob)
        ctx.__exit__ = Mock(return_value=False)
        session.get.side_effect = [s, r, ctx, s, r, ctx]
        path = self.root / "clip.mp4"
        args = (
            session,
            "video",
            {"prompt": "demo"},
            self.root / "receipt.json",
            path,
            time.monotonic() + 5,
            Mock(),
        )
        for _ in range(2):
            self.assertEqual(pro.fal_file(*args), "test")
        self.assertEqual(session.post.call_count, 1)
        self.assertEqual(path.read_bytes(), b"data")
        self.assertNotIn("headers", session.get.call_args.kwargs)
        self.assertNotIn("test:not-real", (self.root / "receipt.json").read_text())

    @patch.dict(os.environ, {"FAL_KEY": "test:not-real"})
    def test_lost_receipt(self):
        sess = Mock()
        sess.post.side_effect = requests.Timeout()
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                pro.fal_file(
                    sess, "model", {}, self.root / "receipt.json", None, time.monotonic() + 3, Mock()
                )
        self.assertEqual(sess.post.call_count, 1)

    def test_sound_pair_integrity(self):
        private = pro.private_dir("sound", 7)
        job = {"options": {"duration": 12}, "prompt": "demo"}
        args = self.root / "args.json"
        args.write_text("{}")
        wav = self.root / "song.wav"
        dat = self.root / "song.dat"
        wav.write_bytes(b"not-a-track")
        dat.write_bytes(b"not-a-receipt")
        req = private / "request.json"
        req.write_text(json.dumps({"caption": {"description": "demo"}, "seconds": 12}))
        with self.assertRaisesRegex(ValueError, "回执"):
            register(7, args, wav, dat, "audiogen_test")
        register(7, req, wav, dat, "audiogen_test")
        with self.assertRaisesRegex(ValueError, "覆盖"):
            register(7, req, wav, dat, "audiogen_test")
        (private / "music.dat").write_bytes(b"changed")
        with (
            patch.dict(os.environ, {"STUDIO4_SOUND_QUEUE": "1"}),
            self.assertRaisesRegex(ValueError, "续作数据"),
        ):
            media.sound(Mock(task_id=7), job, {}, self.root, None, time.monotonic() + 1)

    def test_402_cooldown_is_scoped(self):
        cfg = {"base_url": "https://provider.invalid", "api_key": "first", "model": "m"}
        with (
            patch.dict(llm._NO_BALANCE, {}, clear=True),
            patch.object(llm.requests, "post", return_value=Mock(status_code=402)) as post,
        ):
            for key in ["first", "first", "other"]:
                call, _ = llm._transport(dict(cfg, api_key=key), "", [], 0, 1, time.monotonic() + 5, False)
                with self.assertRaisesRegex(requests.HTTPError, "402"):
                    call(15)
            self.assertEqual(post.call_count, 2)

    def test_hold_web_jobs_only(self):
        from models import Database

        db = Database(self.root / "test.db")
        try:
            db.create_batch(
                "web", [("uir:generate:description:app:test", "app")], {"studio_version": 4}, workspace_id=1
            )
            db.create_batch(
                "other", [("uir:generate:studio:model:test", "model")], {"studio_version": 4}, workspace_id=1
            )
            self.assertEqual(db.claim_next_task(hold_studio_web=True)["domain"], "model")
            self.assertIsNone(db.claim_next_task(hold_studio_web=True))
            self.assertEqual(db.claim_next_task()["domain"], "app")
        finally:
            db.close()

    def test_revision_scoped_to_same_workspace_and_prompt(self):
        from models import Database

        db = Database(self.root / "revision.db")
        try:
            original = {
                "description": "做一份中文餐厅菜单",
                "types": ["site"],
                "scenes": {"site": "餐厅菜单"},
            }
            items, cfg = catalog.batch_spec(catalog.plan(original, db), db)
            bid = db.create_batch("draft", items, cfg, workspace_id=1)
            tid = db.list_tasks(batch_id=bid, workspace_id=1)[0]["id"]
            data = dict(original, revision_of=tid)
            with self.assertRaises(ValueError):
                catalog.plan(data, db, 1)
            db.update_task(tid, status="completed")
            for wrong, wid in [
                (data, 2),
                (dict(data, description="另一个项目"), 1),
                (dict(data, revision_of=True), 1),
            ]:
                with self.assertRaises(ValueError):
                    catalog.plan(wrong, db, wid)
            p = catalog.plan(data, db, 1)
            self.assertEqual(p["jobs"][0]["revision_of"], tid)
            self.assertNotEqual(p["fingerprint"], catalog.plan(original, db, 1)["fingerprint"])
        finally:
            db.close()

    def test_audit_import_leaves_queue_untouched(self):
        import subprocess, sys
        from models import Database

        db = Database(self.root / "cloner.db")
        try:
            db.create_batch("keep", [("uir:generate:description:site:demo", "test")], {}, workspace_id=1)
            tid = db.claim_next_task()["id"]
            env = dict(
                os.environ, CLONER_STUDIO_AUDIT="1", CLONER_DATA_DIR=str(self.root), CLONER_AI_ENV_FILE=""
            )
            subprocess.run(
                [sys.executable, "-c", "import app; assert not app.scheduler._threads"],
                env=env,
                timeout=30,
                check=True,
                capture_output=True,
            )
            self.assertEqual(db.get_task(tid)["status"], "running")
        finally:
            db.close()

    def test_draft_workers_release_browsers(self):
        from concurrent.futures import ThreadPoolExecutor
        from core.browser_pool import SyncBrowserPool
        from core.uir.codegen import _evaluate_draft

        pool = SyncBrowserPool(2)

        def visit(i):
            with pool.context(viewport={"width": 390, "height": 820}) as ctx:
                tab = ctx.new_page()
                tab.set_content("<title>试稿</title><button>操作</button>")
                if i % 2:
                    raise ValueError("review failed")
                return tab.title()

        for _ in range(3):
            with ThreadPoolExecutor(2) as executor:
                ok, failed = [executor.submit(_evaluate_draft, pool, visit, i) for i in range(2)]
                self.assertEqual(ok.result(), "试稿")
                with self.assertRaisesRegex(ValueError, "review failed"):
                    failed.result()
            self.assertEqual(pool._registry, [])
            self.assertEqual(pool._drivers, {})
            self.assertEqual(pool.stats()["active"], 0)

    def test_assembled_film_decode_and_duration(self):
        import shutil, subprocess

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg not installed")
        clips = []
        for i, color in enumerate(["green", "gray"]):
            path = self.root / f"segment{i}.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color={color}:s=1920x1080:r=24:d=4",
                    "-threads",
                    "1",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-preset",
                    "ultrafast",
                    str(path),
                ],
                check=True,
                timeout=30,
            )
            clips.append(path)
        out = self.root / "delivery"
        out.mkdir()
        info = media.finish_film(clips, out, self.root / "cover.png", {"aspect": "16:9", "segments": [4, 4]})
        self.assertEqual(info["duration"], 8)
        self.assertTrue((self.root / "cover.png").stat().st_size > 0)
        with self.assertRaisesRegex(ValueError, "尺寸"):
            media.check_film(clips[0], "9:16", 4)

    def test_transparent_preview_ignores_hidden_rgb(self):
        from PIL import Image
        import base64, io

        path = self.root / "asset.png"
        im = Image.new("RGBA", (40, 40), (255, 0, 0, 0))
        im.putpixel((20, 20), (0, 0, 255, 255))
        im.save(path)
        payload = llm._image_part(path, 100)["image_url"]["url"]
        with Image.open(io.BytesIO(base64.b64decode(payload.split(",")[1]))) as actual:
            self.assertEqual(actual.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(actual.getpixel((20, 20)), (0, 0, 255))
        with Image.open(path) as original:
            self.assertEqual(original.mode, "RGBA")

    def test_approximate_length_and_data_labels(self):
        from core.studio4 import author
        from core.studio4.constraints import validate

        job = {"type": "audio", "description": "约60字"}
        validate(job, {"speech": "一" * 60, "language": "zh"})
        with self.assertRaises(ValueError):
            validate(job, {"speech": "一" * 150, "language": "zh"})
        job = {"type": "slides", "description": "假设数据", "scene": "招商演示", "colors": []}
        raw = {
            "title": "巡展",
            "summary": "计划",
            "pages": [{"heading": "目标", "points": ["完成演示", "30个场馆合作"]}] * 4,
        }
        with self.assertRaisesRegex(ValueError, "假设"):
            author.parse(raw, job)
