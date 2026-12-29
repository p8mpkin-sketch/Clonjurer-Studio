"""Offline tests for artwork, independent from the user's AI credentials and workspace."""

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from core.uir import images, intent

LOGO = (
    "米白粗纹纸上绘制复古日式居酒屋品牌标志：朱红方框内，一只白色拟人猫咪夸张地举起长柄酒杯，"
    "头向右倾，尖耳、不规则黑线眼睛和胡须，陶醉又滑稽；方框左上连接倾斜红色圆形杯口。"
    "右侧竖排朱红日文“居酒屋”。黑色略抖动手绘粗轮廓、朱红平涂、米白留白，轻微旧印刷颗粒，昭和餐饮招牌气质。"
    " 负面关键词：不要写实猫、3D、渐变、霓虹、过多色彩、畸形肢体、错误日文、拥挤、水印或样机。"
)


def fixture():
    buf = io.BytesIO()
    Image.new("RGB", (100, 80), "green").save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


class Routing(unittest.TestCase):
    def test_outputs(self):
        for brief in (
            LOGO,
            "绘制一只猫",
            "海报设计，不要网页",
            "请给公司官网设计一枚标志",
            "一只睡在月亮上的小猫，电影感，浅景深",
            "生成一张雪山日落",
            "an illustration of autumn",
            "website banner",
            "做一张官网首页的设计稿",
            "生成网页截图",
        ):
            with self.subTest(prompt=brief):
                self.assertEqual(intent.decide(brief)["output"], "image")
        for brief in (
            "展示居酒屋标志的官网",
            "开发一个可以预览海报的网页",
            "一个在线图片编辑器，带控制台",
            "做一个图片生成器",
            "Build a website with a logo and a photo",
            "做一个番茄钟",
            "海报展示网页",
            "HTML 页面，带图片轮播",
            "landing page for a logo designer",
        ):
            with self.subTest(prompt=brief):
                self.assertEqual(intent.decide(brief)["output"], "web")
        self.assertEqual(intent.decide(LOGO, "web")["output"], "web")
        self.assertEqual(intent.decide("网站", "image")["output"], "image")
        with self.assertRaises(ValueError):
            intent.decide(LOGO, "unrecognized")
        self.assertTrue(intent.image_prompt(LOGO).startswith(LOGO))
        self.assertEqual(intent.background(LOGO), "opaque")
        self.assertEqual(intent.background("生成透明背景的贴纸"), "transparent")
        self.assertEqual(intent.background("咖啡馆标志"), "auto")

    def test_protocols(self):
        image = fixture()
        item = {"type": "image_generation_call", "result": image}
        events = [
            {"type": "response.output_item.done", "item": item},
            {"type": "response.completed", "response": {"usage": {"input_tokens": 8, "output_tokens": 4}}},
        ]
        stream = "".join("data: " + json.dumps(e) + "\n\n" for e in events).encode()
        for api, body in [
            ("responses", stream),
            ("responses", json.dumps({"output": [item]}).encode()),
            ("images", json.dumps({"data": [{"b64_json": image}]}).encode()),
        ]:
            with self.subTest(api=api):
                data, dims, tokens = self._generate(api, body)
                self.assertEqual(dims, (100, 80))
                self.assertTrue(data.startswith(b"\x89PNG"))
                self.assertEqual(tokens, (8, 4) if body is stream else None)

    def test_design_guides_and_priority(self):
        poster = "竖版中文招贴，标题“潮汐之间”。不要添加其他文字。"
        photo = "为品牌官网首页做一张横幅，产品摄影，左侧留白后续加标题用。无字，无商标。"
        for brief in (poster, photo, "给首页做一张商店的产品图", "独立品牌字标"):
            self.assertEqual(intent.decide(brief)["output"], "image")
        self.assertEqual(intent.decide("做一个可交互的产品摄影官网")["output"], "web")
        self.assertEqual(intent.image_plan(poster)["size"], "1024x1536")
        self.assertEqual(intent.image_plan(poster, "1024x1024")["size"], "1024x1024")
        self.assertEqual(intent.image_plan("方图，不要横版")["size"], "1024x1024")
        self.assertEqual(intent.image_plan("海报，负面关键词：横版，商标")["size"], "auto")
        self.assertIn("文字", intent.image_plan(poster)["guides"])
        self.assertIn("层次", intent.image_plan("剪贴簿海报")["guides"])
        plan = intent.image_plan(photo)
        self.assertEqual(plan["size"], "1536x1024")
        self.assertEqual(set(plan["guides"]), {"无字", "材质", "留白"})
        self.assertTrue(plan["prompt"].startswith(photo))

    def test_stream_activity_is_monotonic_and_bounded(self):
        item = {"type": "image_generation_call", "revised_prompt": "鲸鱼", "result": fixture()}
        events = [
            {"type": "response.created"},
            {"type": "response.image_generation_call.generating"},
            {"type": "response.in_progress"},
            {"type": "response.image_generation_call.generating"},
            {"type": "response.output_item.done", "item": item},
            {"type": "response.completed", "response": {"usage": {"input_tokens": 9, "output_tokens": 7}}},
        ]
        body = b"\r\n".join(b"data: " + json.dumps(e, ensure_ascii=False).encode() for e in events)
        progress = []
        result = self._generate("responses", body, progress=progress)
        self.assertEqual(result[2], (9, 7))
        self.assertEqual([e[1] for e in progress], [24, 30, 55, 83, 89])
        self.assertEqual(progress[-1][2], "鲸鱼")
        self.assertNotIn(item["result"], str(progress))
        with self.assertRaises(images.ImageError):
            self._generate("responses", b'data: {"type":"response.failed"}')

    def _generate(self, api, body, status=200, progress=None):
        cfg = {"protocol": api, "model": "demo", "base_url": "https://example.com/v1", "api_key": "test-value"}
        session = MagicMock()
        post = session.__enter__.return_value.post
        reply = post.return_value.__enter__.return_value
        reply.status_code = status
        reply.iter_content.return_value = [body[i:i+3] for i in range(0, len(body), 3)]
        with patch.object(images.websec, "guard_session", return_value=session):
            result = images.generate(cfg, LOGO, "auto", "auto", time.monotonic() + 3,
                                     on_event=(lambda *ev: progress.append(ev)) if progress is not None else None)
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        self.assertTrue(
            post.call_args.args[0].endswith("responses" if api == "responses" else "images/generations")
        )
        return result

    def test_errors_are_explicit(self):
        for body in (
            b"{}",
            b"<html>",
            b'{"data":[{"url":"http://localhost/"}]}',
            b'{"data":[{"b64_json":"fake"}]}',
        ):
            with self.assertRaises(images.ImageError):
                self._generate("images", body)
        with self.assertRaisesRegex(images.ImageError, "HTTP 404"):
            self._generate("images", b"secret error body", 404)
        with self.assertRaisesRegex(images.ImageError, "没有返回图像"):
            self._generate("responses", b'{"output":[{"type":"message"}]}')

    def test_task_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                **os.environ,
                "CLONER_DATA_DIR": tmp,
                "CLONER_SECRET_FILE": str(Path(tmp) / "key"),
                "CLONER_IMAGE_API_KEY": "",
                "OPENAI_API_KEY": "",
                "CLONER_AI_ENV_FILE": "",
            }
            subprocess.run(
                [sys.executable, "-c", "from tests.test_image_generation import check_api; check_api()"],
                env=env,
                cwd=Path(__file__).resolve().parents[1],
                check=True,
            )


def check_api():
    from core.scheduler import Scheduler
    from core.uir.generate import GenerateEngine

    Scheduler.start = lambda *_: None
    import app

    client = app.app.test_client()
    settings = "/api/v4/admin/image-provider"
    submit = "/api/v4/generate"
    assert not client.get(settings).json["ready"]
    assert client.post(submit + "/intent", json={"description": LOGO}).json["output"] == "image"
    assert client.post(submit, json={"description": LOGO}).status_code == 409
    assert client.post(submit, json={"kind": "screenshot", "output": "image"}).status_code == 400
    assert (
        client.post(submit, json={"description": LOGO, "output": "auto", "expected_output": "web"}).status_code
        == 409
    )
    assert (
        client.post(submit, json={"description": LOGO, "target": "image", "size": "invalid"}).status_code == 400
    )
    cfg = {
        "mode": "custom",
        "base_url": "https://example.org/v1",
        "model": "image-demo",
        "api_key": "dedicated-test-key",
    }
    assert client.put(settings, json=cfg).json["ready"]
    assert cfg["api_key"] not in client.get(settings).text
    assert cfg["api_key"] not in app.db.get_setting(images.SETTING)
    assert (
        client.put(settings, json={**cfg, "base_url": "https://example.com/v1", "api_key": ""}).status_code == 400
    )
    assert client.put(settings, json={**cfg, "base_url": "http://example.org"}).status_code == 400
    assert client.post(submit, json={"description": LOGO, "output": "image", "package": "apk"}).status_code == 400
    r = client.post(submit, data={"description": LOGO, "output": "auto", "expected_output": "image"})
    assert r.status_code == 201 and r.json["target"] == "image", r.json
    tid = r.json["task_id"]
    pending = client.get(f"/api/tasks/{tid}?summary=1").json["task"]
    assert pending["request"]["description"] == LOGO and pending["usage"]["calls"] == 0
    assert cfg["api_key"] not in str(pending) and "provider_id" not in pending["request"]
    assert cfg["api_key"] not in app.db.get_batch(r.json["batch_id"])["config_json"]
    url = f"{submit}/{tid}/image"
    assert client.get(url).status_code == 404
    buf = io.BytesIO()
    Image.new("RGBA", (100, 180), (10, 20, 30, 90)).save(buf, format="PNG")
    png = buf.getvalue()
    with (
        patch.object(images, "generate", return_value=(png, (100, 180), (4, 8))),
        patch.object(images.llm, "resolve_ai_cfg", side_effect=AssertionError),
    ):
        GenerateEngine(tid, app.db, app.bus, None).run()
    task = client.get(f"/api/tasks/{tid}").json["task"]
    assert task["usage"] == client.get(f"/api/tasks/{tid}/tokens").json
    assert task["stats"]["creation"]["events"][-1]["label"] == "保存原图"
    assert task["stats"]["creation"]["elapsed_s"] >= 0
    assert task["status"] == "completed" and task["similarity_score"] is None
    assert task["stats"]["generate"]["description"] == LOGO and task["stats"]["generate"]["width"] == 100
    assert not (Path(task["workspace_path"]) / "index.html").exists()
    assert client.get(url).data == png
    with Image.open(io.BytesIO(client.get(f"/api/tasks/{tid}/thumb/cloned").data)) as im:
        assert im.mode == "RGBA" and im.height > im.width
    assert client.get(url + "?download=1").headers["Content-Disposition"].startswith("attachment")
    assert client.get(f"/api/download/{tid}").data.startswith(b"PK")
    assert client.get(f"{submit}/{tid}/report").status_code == 200
    with patch.object(images.llm, "resolve_ai_cfg", return_value={"model": "test"}):
        r = client.post(submit, json={"description": LOGO, "target": "html_css"})
        assert r.status_code == 201 and r.json["target"] == "html_css"
        r = client.post(submit, json={"description": "展示照片的官网", "output": "auto"})
        assert r.status_code == 201 and r.json["target"] == "html_css"
    assert client.put(settings, json={"mode": "off"}).json["ready"] is False


if __name__ == "__main__":
    unittest.main()
