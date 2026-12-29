"""Component generation, safety and offline UX with independent example briefs."""

from pathlib import Path
from unittest.mock import patch
import json
import tempfile
import unittest

from core.browser_pool import SyncBrowserPool
from core.studio4 import composition as c
from core.studio4.web import StudioProfile
from tools.studio4_campaign import cases, WEB

DATA = {
    "booking": dict(
        items=[dict(name="拉坯体验", note="制作杯子"), dict(name="彩绘", note="自选釉色")],
        slots=["周五晚", "周一清晨"],
    ),
    "list": dict(hint="新任务"),
    "bars": dict(unit="批", items=[dict(name=v, value=n) for v, n in zip("甲乙丙", [1, 5, 3])]),
    "pairs": dict(items=["wave", "moon", "star", "fish"]),
    "temperature": dict(initial=-10, items=[dict(value=10, name="晨间"), dict(value=45, name="午后")]),
    "menu": dict(
        items=[
            dict(name=n, price=18, ingredients="米、盐", taste="清淡", category=k)
            for n, k in [("梅子粥", "主食"), ("芦笋", "素菜")]
        ]
    ),
}


def payload(k):
    return dict(compatible=True, title="夏初日记", subtitle="试用", **DATA[k])


class Composition(unittest.TestCase):
    def test_compatible_candidates_only(self):
        self.assertEqual(
            set(
                c.choose(dict(scene=i["scene"], description=i["prompt"]))
                for i in cases()
                if i["kind"] in WEB and i["baseline"]
            ),
            set(DATA),
        )
        self.assertIsNone(c.choose(dict(scene="单位换算器", description="长度单位转换")))
        self.assertIsNone(c.choose(dict(scene="记忆翻牌", description="城市建筑配对")))
        with self.assertRaises(ValueError):
            c.compose("unknown", {})
        for k in DATA:
            with self.subTest(kind=k):
                data = payload(k)
                html = c.compose(k, dict(data, title="</title><test>", subtitle="</script><test>"))
                self.assertNotIn("<test>", html)
                with self.assertRaises(ValueError):
                    c.compose(k, dict(data, compatible=False))
        with self.assertRaises(ValueError):
            c.compose(
                "bars",
                dict(payload("bars"), items=[dict(name="甲", value=float("nan")), dict(name="乙", value=3)]),
            )

    def test_fallback_and_stream(self):
        p = StudioProfile(dict(scene="单位换算器", description="摄氏与华氏转换", type="live"))
        trace = []
        with patch.object(c.codegen, "_json_call", return_value=payload("temperature")):
            html, meta = p.write({}, "t", {}, 20, on_delta=lambda *pair: trace.append(pair))
            self.assertEqual([("content", html)], trace)
            self.assertIn("usage", meta)
        with (
            patch.object(c.codegen, "_json_call", return_value={"compatible": False}),
            patch.object(c.codegen, "write_page", return_value=("custom", {})),
        ):
            self.assertEqual(p.write({}, "t", {}, 20)[0], "custom")

    def test_reuse_approved_plan_and_replan_after_timeout(self):
        with tempfile.TemporaryDirectory() as folder, patch("config.WORKSPACE_ROOT", Path(folder)):
            path = Path(folder) / "5"
            path.mkdir()
            (path / "similarity_detail.json").write_text("{}")
            report = dict(
                calls=[dict(step="plan")],
                brief={"checklist": [dict(text="查看已发布内容", must=True, type="content")]},
            )

            def save():
                (path / "generate_report.json").write_text(json.dumps(report))

            save()
            p = StudioProfile(dict(revision_of=5, type="app"))
            self.assertEqual(p.plan({}, "t", {}, {})["checklist"][0]["text"], "查看已发布内容")
            report["calls"][0]["error"] = "timeout"
            save()
            with patch.object(c.codegen, "_json_call", return_value="new"):
                self.assertEqual(p.plan({}, "t", {}, {}), "new")


class ComponentsOffline(unittest.TestCase):
    def test_browser_layout_and_actions(self):
        pool = SyncBrowserPool(1)
        self.addCleanup(pool.close_current_thread)
        for k in DATA:
            with self.subTest(kind=k), pool.context(viewport={"width": 390, "height": 844}) as ctx:
                html = c.compose(k, payload(k))
                errors = []
                ctx.route(
                    "**/*",
                    lambda r: (
                        r.fulfill(body=html, content_type="text/html;charset=utf-8")
                        if r.request.url == "https://local.invalid/"
                        else r.abort()
                    ),
                )
                p = ctx.new_page()
                p.set_default_timeout(2600)
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.goto("https://local.invalid/")
                for w in (1280, 320, 390):
                    p.set_viewport_size(dict(width=w, height=844))
                    self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))

                def el(key):
                    return p.locator('[data-studio="' + key + '"]')

                if k == "temperature":
                    self.assertEqual(el("result").inner_text(), "14")
                    el("input").fill("invalid")
                    self.assertEqual(el("result").inner_text(), "—")
                    el("preset").last.click()
                    self.assertEqual(el("result").inner_text(), "113")
                    self.assertTrue(p.locator(".side span").evaluate("e=>e.offsetHeight<30"))
                if k == "menu":
                    el("category").last.click()
                    self.assertEqual(el("dish").count(), 1)
                    el("dish").click()
                    self.assertIn("芦笋", el("detail").inner_text())
                    p.keyboard.press("Escape")
                    self.assertFalse(el("detail").is_visible())
                if k == "booking":
                    el("course").first.click()
                    el("slot").last.click()
                    el("next").click()
                    el("confirm").click()
                    p.reload()
                    self.assertIn("周一清晨", el("receipt").inner_text())
                    el("reset").click()
                    self.assertTrue(el("course").first.is_visible())
                if k == "bars":
                    self.assertEqual(p.locator("#sum").inner_text(), "9")
                    el("sort").click()
                    p.wait_for_timeout(100)
                    self.assertTrue(p.locator(".name").evaluate_all(
                        """els=>{const r=els.map(e=>e.getBoundingClientRect()).sort((a,b)=>a.left-b.left);
                        return r.every((e,i)=>!i||e.left>=r[i-1].right)}"""
                    ))
                    p.wait_for_timeout(650)
                    self.assertEqual(el("bar").evaluate_all(
                        "els=>els.sort((a,b)=>a.getBoundingClientRect().x-b.getBoundingClientRect().x).map(e=>Number(e.dataset.value))"
                    ), [5, 3, 1])
                    self.assertEqual(el("bar").first.get_attribute("data-value"), "5")
                    el("sort").click()
                    self.assertEqual(el("bar").first.get_attribute("data-value"), "1")
                if k == "list":
                    el("input").fill("测试项目")
                    el("add").click()
                    el("toggle").click()
                    p.reload()
                    el("done").click()
                    self.assertIn("测试项目", el("item").inner_text())
                    el("delete").click()
                    p.locator("#undo").click()
                    self.assertEqual(el("item").count(), 1)
                if k == "pairs":
                    el("start").click()
                    el("card").first.click()
                    p.keyboard.press("r")
                    self.assertEqual(p.locator(".up").count(), 0)
                    self.assertEqual(el("moves").inner_text(), "0")
                self.assertFalse(errors)
