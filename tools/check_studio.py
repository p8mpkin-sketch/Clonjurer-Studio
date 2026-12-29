"""本机工作台冒烟测试。只访问随机回环端口，任务和产物均在临时目录。"""
import argparse
import json
import os
import secrets
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config


class QuietHandler(WSGIRequestHandler):
    def log_request(self, *args, **kwargs):
        pass


def check(url, folder, db):
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.set_default_timeout(7000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(msg.text[:320]) if msg.type == "error" else None)

        def snap(name):
            if folder:
                page.wait_for_timeout(320)
                page.screenshot(path=folder / (name + ".png"), full_page=True)

        def button(label):
            return page.get_by_role("button", name=label, exact=True).first

        page.goto(url)
        expect(button("开始克隆")).to_be_enabled()
        expect(page.locator(".sample")).to_have_count(4)
        for w in (1440, 1024, 768, 390, 320):
            page.set_viewport_size({"width": w, "height": 960 if w >= 768 else 844})
            page.wait_for_function("document.fonts.status === 'loaded'")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), w
            snap("workspace-" + str(w))
        page.set_viewport_size({"width": 1280, "height": 890})
        button("预览示例 Ridge").click()
        frame = page.locator(".sample-view iframe")
        expect(frame).to_be_visible()
        expect(frame).to_have_attribute("width", "1440")
        button("手机预览").click()
        expect(frame).to_have_attribute("width", "390")
        page.keyboard.press("Escape")
        button("文字生成").click()
        page.get_by_label("页面需求", exact=True).fill("工作室网站")
        button("截图生成").click()
        page.locator(".quick-shot input[type=file]").set_input_files(str(Path("static/studio/examples/pulse.webp").resolve()))
        expect(page.locator(".quick-shot img")).to_be_visible()
        button("文字生成").click()
        expect(page.get_by_label("页面需求", exact=True)).to_have_value("工作室网站")
        button("截图生成").click()
        expect(page.locator(".quick-shot img")).to_be_visible()
        button("移除截图").click()
        button("网站克隆").click()
        button("使用指南").click()
        expect(page.locator("dialog h2")).to_have_text("使用指南")
        page.keyboard.press("Escape")
        button("高级设置").click()
        demo = page.get_by_label("附加本地交互演示", exact=True)
        expect(demo).not_to_be_checked()
        demo.check()
        static = page.get_by_label("保留静态页面", exact=False)
        static.check()
        expect(demo).to_have_count(0)
        static.uncheck()
        expect(demo).to_be_checked()
        demo.uncheck()
        button("完成").click()
        field = page.get_by_label("网站地址", exact=True)
        field.fill("broken input")
        field.press("Enter")
        expect(page.locator(".error")).to_contain_text("第 1 行")
        field.fill(url+"\n"+url)
        expect(page.locator(".compose .hint")).to_contain_text("去重 1 个")
        button("清空网址").click()
        button("克隆").click()
        expect(page.locator(".tasks .card")).to_have_count(1)
        snap("running")
        button("查看进度").click()
        expect(page.locator(".verdict")).to_be_visible(timeout=90000)
        expect(page.locator("dialog").get_by_role("link", name="打开预览")).to_be_visible()
        page.get_by_label("调整左右对比范围").press("ArrowRight")
        expect(page.get_by_label("调整左右对比范围")).to_have_value("51")
        snap("result")
        button("差异热图").click()
        expect(page.locator(".viewer img")).to_have_attribute("alt", "差异热图")
        with page.expect_download() as info:
            page.get_by_text("下载 ZIP", exact=True).click()
        with zipfile.ZipFile(info.value.path()) as z:
            assert z.testzip() is None and any(name.endswith("templates/index.html") for name in z.namelist())
        with page.context.expect_page() as popup:
            page.locator("dialog").get_by_role("link", name="打开预览").click()
        preview = popup.value
        expect(preview.locator("h1")).to_contain_text("Beyond")
        assert preview.url.split("/")[2] != url.split("/")[2]
        preview.close()
        expect(page.locator("dialog .badge")).to_have_text("已完成", timeout=85000)
        print('克隆和交互检查完成', page.locator('.verdict').inner_text(), flush=True)
        button("编辑").click()
        page.get_by_label("任务名称").fill("旅行日志")
        button("保存").click()
        expect(page.locator("dialog:not(.large)")).to_have_count(0)
        expect(page.locator("dialog.large h2")).to_have_text("旅行日志")
        button("定时克隆").click()
        expect(page.locator("dialog h2")).to_have_text("新建定时任务")
        expect(page.locator("dialog textarea")).to_have_value(url + "/static/studio/examples/ridge.html")
        expect(page.locator("dialog input:not([type])").first).to_have_value("旅行日志")
        page.keyboard.press("Escape")
        button("历史库").click()
        expect(page.locator(".vault-row")).to_have_count(1)
        with page.context.expect_page() as window:
            page.locator(".vault-detail a.primary").click()
        frozen = window.value
        expect(frozen.locator("h1")).to_contain_text("Beyond")
        assert "/preview/history/" in frozen.url
        frozen.close()
        page.locator(".vault-index input").first.check()
        with page.expect_download() as bundle:
            page.locator(".vault .section-head a.primary").click()
        with zipfile.ZipFile(bundle.value.path()) as z:
            assert z.testzip() is None and json.loads(z.read("index.json"))["total"] == 1
        snap("history")
        button("任务库").click()
        page.get_by_label("搜索任务").fill("旅行日志")
        expect(page.locator(".tasks .card")).to_have_count(1)
        button("列表视图").click()
        expect(page.locator(".cards.rows")).to_be_visible()
        button("新建项目").click()
        page.get_by_label("项目名称").fill("测试项目")
        button("保存").click()
        expect(page.locator(".empty")).to_contain_text("没有匹配")
        button("定时任务").click()
        button("新建计划").click()
        page.locator("dialog input[type]:not([type=time]),dialog input:not([type])").first.fill("测试计划")
        page.locator("dialog textarea").fill(url+"/static/studio/examples/forma.html")
        button("保存计划").click()
        button("暂停").click()
        expect(page.locator(".plan")).to_contain_text("已暂停")
        button("删除").click()
        button("确认删除").click()
        expect(page.locator(".plan")).to_have_count(0)
        button("工作台").click()
        button("引擎就绪").click()
        button("暂停队列").click()
        expect(page.locator("dialog")).to_contain_text("恢复队列")
        page.keyboard.press("Escape")
        button("再次克隆").click()
        expect(page.locator(".tasks .card")).to_have_count(2)
        expect(page.locator(".tasks")).to_contain_text("排队中")
        # 暂停中的第二个任务作为失败夹具，避免为制造网络错误而访问外网。
        pending = db.task_page(workspace_id=1, status="pending", limit=1)[0][0]
        db.update_task(pending["id"], status="failed", error_msg="TargetUnreachable",
                       stats_json='{"failure":"unreachable"}')
        page.reload()
        button("查看原因").click()
        expect(page.locator("dialog")).to_contain_text("无法打开原站")
        page.locator("dialog").get_by_role("button", name="编辑网址", exact=True).click()
        expect(field).to_have_value(pending["target_url"])
        button("查看原因").click()
        button("重试").click()
        expect(page.locator("dialog .badge")).to_have_text("排队中")
        page.keyboard.press("Escape")
        button("全部工具").click()
        page.locator(".tool-map").get_by_role("button", name="引擎管理", exact=True).click()
        expect(page.locator(".pg-title:visible").first).to_have_text("浏览器池")
        button("平台设置").click()
        expect(page.locator("#cfg-api")).to_be_visible()
        button("工作区配额").click()
        expect(page.locator(".cfg-quota").first).to_be_visible()
        expect(page.locator(".cfg-quota button").first).to_be_disabled()
        button("资源缓存").click()
        expect(page.locator("#cfg-proxy")).to_contain_text("磁盘空间")
        button("并发与限制").click()
        expect(page.locator("#cfg-limits")).to_be_visible()
        button("工作台").click()
        expect(button("开始克隆")).to_be_enabled()
        button("查看结果").click()
        page.get_by_role("link", name="打开工程检查器").click()
        expect(page.locator(".task-head")).to_be_visible()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "task")
        with page.expect_response("**/api/tasks/*/assets") as assets:
            button("资源与接口").click()
        assert assets.value.ok
        expect(page.locator(".v-tree")).to_contain_text("index.html")
        button("工程与部署").click()
        expect(page.get_by_text("Flask 工程蓝图")).to_be_visible()
        button("预览").click()
        expect(page.locator(".pv-box").first).to_be_visible()
        button("全部工具").click()
        page.locator(".tool-map").get_by_role("button", name="团队管理", exact=True).click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "users")
        expect(page.locator(".v-subnav button")).to_have_count(4)
        button("日志审计").click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "audit")
        button("全部工具").click()
        page.locator(".tool-map").get_by_role("button", name="发布中心", exact=True).click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "docker")
        expect(page.locator(".v-subnav button")).to_have_count(3)
        button("远程发布").click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "remote")
        button("短链管理").click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "links")
        page.keyboard.press("Control+k")
        page.get_by_label("搜索功能名称").fill("界面生成")
        page.keyboard.press("Enter")
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "generate")
        page.locator(".v-suggest button").first.click()
        expect(page.get_by_label("描述你想创作的内容")).not_to_have_value("")
        expect(page.get_by_label("图片画幅")).to_be_visible()
        button("网页").click()
        expect(page.get_by_label("图片画幅")).to_have_count(0)
        button("自动判断").click()
        expect(page.get_by_label("图片画幅")).to_be_visible()
        button("界面截图").click()
        expect(page.locator(".shot-drop")).to_be_visible()
        button("实时日志").click()
        expect(page.locator(".v-terminal")).to_be_visible()
        button("实时日志").click()
        button("更多操作").click()
        button("使用帮助").click()
        expect(page.locator("dialog h2")).to_have_text("使用指南")
        page.keyboard.press("Escape")
        page.set_viewport_size({"width":390, "height":844})
        button("打开导航").click()
        button("工作台").click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "home")
        page.goto(url + "/console?module=browserpool")
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "browserpool")
        page.set_viewport_size({"width":1280, "height":890})
        page.goto(url + "/#tasks")
        expect(page.locator(".matrix-grid>.panel")).to_have_count(2)
        button("紧凑表格视图").click()
        expect(page.locator(".matrix-row")).to_have_count(2)
        page.get_by_label("全选本页").check()
        expect(page.locator(".matrix-pick")).to_contain_text("已选 2 项")
        page.get_by_label("搜索批量任务").fill("旅行日志")
        expect(page.locator(".matrix-row")).to_have_count(1)
        expect(page.locator(".matrix-pick .sel-bar")).to_have_count(0)
        expect(page.locator(".matrix-row")).to_contain_text("旅行日志")
        page.get_by_label("按状态筛选").select_option("pending")
        expect(page.locator(".matrix-empty")).to_contain_text("没有符合条件")
        button("清除筛选").click()
        expect(page.locator(".matrix-row")).to_have_count(2)
        button("网格卡片视图").click()
        button("预览").click()
        expect(page.locator(".v-stage")).to_have_attribute("data-view", "task")
        expect(page.locator(".pv-box").first).to_be_visible()
        button("工作台").click()
        button("外观").click()
        button("深色").click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        button("外观").click()
        button("浅色").click()
        button("更多操作").click()
        button("导入存档").click()
        expect(page.locator("#imp-proj")).to_be_visible()
        page.locator("form:has(#imp-proj)").get_by_text("取消", exact=True).click()
        button("工作区菜单").click()
        button("启用团队登录").click()
        expect(page.locator(".login-card")).to_be_visible()
        snap("login")
        page.locator("#login-user").fill("studio_test")
        page.locator("#login-pw").fill(secrets.token_hex(14) + "X7")
        button("创建管理员并进入").click()
        identity = page.locator(".v-identity")
        expect(identity).to_be_visible()
        original = identity.get_attribute("data-workspace")
        button("工作区菜单").click()
        button("邀请成员").click()
        expect(page.get_by_label("有效期", exact=True)).to_be_visible()
        button("只读").click()
        button("生成邀请链接").click()
        invitation = page.get_by_label("邀请链接", exact=True).input_value()
        assert invitation.startswith(url + "/?invite=")
        button("完成").click()
        button("工作区菜单").click()
        button("新建工作区").click()
        page.locator("#ws-new-name").fill("第二个测试空间")
        button("创建").click()
        expect(identity).to_have_attribute("data-workspace", "第二个测试空间")
        expect(page.locator(".sample")).to_have_count(4)
        button("工作区菜单").click()
        button(original).click()
        expect(identity).to_have_attribute("data-workspace", original)
        expect(page.locator(".tasks")).to_contain_text("旅行日志")
        button("外观").click()
        with page.expect_response(lambda r: r.url.endswith('/api/v4/theme') and r.request.method == 'PUT') as saved:
            button("深色").click()
        assert saved.value.ok
        page.reload()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        # 队列仍暂停，创建仅含本机地址的历史记录，不发出新采集请求。
        for n in range(13):
            db.create_batch(f"测试批次 {n}", [(url + "/test", "127.0.0.1")], {}, workspace_id=1)
        page.goto(url + "/#tasks")
        expect(page.locator(".matrix-grid>.panel")).to_have_count(12)
        button("下一页").click()
        expect(page.locator(".matrix-grid>.panel")).to_have_count(3)
        expect(page.locator(".matrix-grid")).to_contain_text("旅行日志")
        page.get_by_label("按批次筛选").select_option("1")
        expect(page.locator(".matrix-grid>.panel")).to_have_count(1)
        expect(page.locator(".matrix-grid")).to_contain_text("旅行日志")
        with page.expect_response("**/api/tasks/1?summary=1") as summary:
            button("预览").click()
        assert summary.value.ok
        expect(page.locator(".task-head")).to_contain_text("旅行日志")
        button("返回任务列表").click()
        expect(page.get_by_label("按批次筛选")).to_have_value("1")
        expect(page.locator(".matrix-grid>.panel")).to_have_count(1)
        button("清除筛选").click()
        expect(page.locator(".matrix-grid>.panel")).to_have_count(12)
        page.goto(url + "/#create")
        page.locator("#clone-urls").fill("不合法的网址")
        page.locator("#clone-urls").press("Control+Enter")
        expect(page.get_by_role("alert")).to_contain_text("第 1 行")
        expect(page.locator("#clone-urls")).to_have_value("不合法的网址")
        button("工作区菜单").click()
        button("退出登录").click()
        expect(page.locator(".login-title")).to_have_text("登录")
        # 用刚刚生成的本机邀请加入临时团队，核对同一份数据的只读入口。
        page.goto(invitation)
        page.locator("#login-user").fill("studio_viewer")
        page.locator("#login-pw").fill(secrets.token_hex(14) + "X7")
        button("创建账号并加入").click()
        expect(page.locator("#heroTitle")).to_have_text("工作区动态")
        expect(page.locator(".launch-box")).to_have_count(0)
        page.goto(url + "/#tasks")
        expect(page.locator(".matrix-grid>.panel")).to_have_count(12)
        page.get_by_label("全选本页").check()
        expect(button("打包存档")).to_be_visible()
        for label in ("新建克隆", "重建", "移动到项目", "删除"):
            expect(button(label)).to_have_count(0)
        page.goto(url + "/#settings")
        expect(page.locator("#heroTitle")).to_have_text("工作区动态")
        expect(page.locator(".v-config-panel")).to_have_count(0)
        assert not errors, errors
        browser.close()
        print("PASS · 示例克隆、对比、预览、ZIP、项目、定时、重试、工程检查器、批量管理、V2 导航、旧链接、主题、登录、工作区切换和只读角色")


def check_local_shot(url, folder, db):
    """临时模拟已有模型配置，明确选择本机，验证从输入到结果全程没有模型调用。"""
    from core.uir import llm
    errors = []
    with patch.object(llm, "resolve_ai_cfg", return_value={"model": "test-model"}), sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1300, "height": 880})
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("response", lambda res: errors.append(res.status) if res.status >= 400 else None)

        def button(label):
            return page.get_by_role("button", name=label, exact=True).first

        page.goto(url)
        button("截图生成").click()
        expect(button("本机解析")).to_have_attribute("aria-pressed", "true")
        button("使用模型").click()
        expect(page.locator(".generation-mode")).to_contain_text("test-model")
        sample = browser.new_page()
        sample.set_viewport_size({"width": 1024, "height": 600})
        sample.goto(url + "/static/studio/examples/pulse.html")
        screenshot = sample.screenshot()
        sample.close()
        page.locator(".quick-shot input[type=file]").set_input_files(
            {"name": "pulse.png", "mimeType": "image/png", "buffer": screenshot})
        page.get_by_label("补充页面要求").fill("仅供模型的要求")
        button("本机解析").click()
        expect(page.get_by_label("补充页面要求")).to_have_count(0)
        for width in (320, 390, 768, 1300):
            page.set_viewport_size({"width": width, "height": 880})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        if folder:
            page.screenshot(path=folder / "local-input.png")
        with page.expect_response("**/api/v4/generate") as response:
            button("开始生成").click()
        assert response.value.ok
        tid = response.value.json()["task_id"]
        spec = json.loads(db.get_batch(response.value.json()["batch_id"])["config_json"])["gen"]
        assert spec["screenshot_mode"] == "local" and not spec["description"]
        header = page.locator(".task-head")
        expect(header.get_by_role("button", name="下载", exact=True)).to_be_visible(timeout=120000)
        header.get_by_role("button", name="更多操作").click()
        with page.expect_download() as item:
            page.get_by_role("menuitem", name="下载生成报告").click()
        report = json.loads(item.value.path().read_text(encoding="utf8"))
        assert report["tier"] == "deterministic" and report["has_uir"] and report["rounds"]
        assert report["unread_lines"] >= 0 and report["recognized_lines"] >= 0
        assert not report.get("ai_model") and not report.get("calls")
        page.goto(url + "/?task=" + str(tid))
        expect(page.get_by_role("link", name="下载生成报告")).to_be_visible()
        if report["final_score"] < report["target_score"]:
            expect(page.locator("dialog .badge")).to_have_text("需核对")
            expect(page.locator("dialog .verdict")).to_contain_text("未达到")
        page.get_by_text("生成明细与评分", exact=True).click()
        expect(page.locator("dialog details[open]")).to_contain_text(f"保留了第 {report['best_round']} 轮")
        if folder:
            page.screenshot(path=folder / "local-shot.png")
        assert not errors, errors
        browser.close()
        print("PASS · 本机截图解析、模型选择、评分与报告下载", report["final_score"], report["best_round"])



def check_creation(url, folder, db):
    """Exercise one changing record and an in-flight token receipt without calling a paid model."""
    desc = "绘制一张竖版极地海报"
    batch = db.create_batch("创作记录验收", [("uir:generate:image:" + desc, "极地海报")],
                            {"gen": {"kind": "description", "description": desc, "target": "image"}},
                            workspace_id=1)
    tid = db.list_tasks(batch_id=batch, limit=1, workspace_id=1)[0]["id"]
    import time
    from core.uir.intent import image_plan
    trace = {"started_ms": int(time.time() * 1000), "model": "fixture", "plan": image_plan(desc),
             "events": [{"label": "发送提示词", "at": 0, "progress": 16}]}
    db.update_task(tid, status="running", stage="发送提示词", progress=16,
                   stats_json=json.dumps({"creation": trace}))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 820})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"{url}/#task/{tid}")
        record = page.get_by_role("complementary", name="创作记录")
        expect(record).to_contain_text("等待服务商回传")
        record.get_by_role("button", name="原始提示词").click()
        expect(record.locator(".cr-brief")).to_have_text(desc)
        db.add_token_usage(tid, "generate", "fixture", "预处理", 831, 215)
        trace["events"].append({"label": "绘制画面", "at": 1, "progress": 55})
        db.update_task(tid, stage="绘制画面", progress=55, stats_json=json.dumps({"creation": trace}))
        expect(record.get_by_role("progressbar")).to_have_attribute("aria-valuenow", "55")
        expect(record).to_contain_text("1,046")
        expect(record.locator(".cr-brief")).to_have_text(desc)
        record.get_by_text("阶段耗时", exact=False).first.click()
        expect(record.locator("ol").first).to_contain_text("发送提示词")
        record.get_by_role("button", name="发送内容").click()
        expect(record.locator(".cr-brief")).to_have_text(trace["plan"]["prompt"])
        for width in (1280, 768, 390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            assert record.evaluate("el => el.scrollWidth <= el.clientWidth"), width
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        trace["elapsed_s"] = 5.7
        db.update_task(tid, status="failed", error_msg="ImageError: 测试中断",
                       stats_json=json.dumps({"creation": trace}))
        expect(record).to_contain_text("生成中断")
        expect(record).to_contain_text("1,046")
        page.get_by_role("button", name="修改提示词").click()
        expect(page.locator("#art-brief")).to_have_value(desc)
        assert not errors, errors
        browser.close()
    print("PASS · 实时阶段、用量、提示词切换、移动端与失败后重用")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--creation", action="store_true", help="单独验收实时创作记录")
    parser.add_argument("--local-shot", action="store_true", help="单独验收本机截图生成和报告")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        config.WORKSPACE_ROOT = root / "ws"
        config.EXPORTS_DIR = root / "exports"
        config.CACHE_ROOT = root / "cache"
        config.DB_PATH = root / "studio.db"
        config.HOST = "127.0.0.1"
        config.PREVIEW_PUBLIC_URL = config.AI_API_KEY = ""
        config.ensure_dirs()
        from core.uir import settings
        settings.GEN_INPUTS_DIR = root / "inputs"
        os.environ["CLONER_SESSION_COOKIE"] = "studio_test"
        import app
        servers = [make_server(config.HOST, 0, app.app, threaded=True, request_handler=QuietHandler)
                   for _ in range(2)]
        config.PORT, config.PREVIEW_PORT = [srv.server_port for srv in servers]
        app._PREVIEW["on"] = True
        for srv in servers:
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            run = check_creation if args.creation else check_local_shot if args.local_shot else check
            run(f"http://127.0.0.1:{config.PORT}", args.screenshots, app.db)
        finally:
            for srv in servers:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    main()
