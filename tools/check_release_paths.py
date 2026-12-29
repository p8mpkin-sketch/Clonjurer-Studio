"""Disposable release acceptance scenarios. Run through tools/check_release.py."""

import io
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

from PIL import Image

if not __debug__:
    raise RuntimeError("Run with assertions enabled")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for key in list(os.environ):
    if key.startswith(("CLONER_", "OPENAI_", "ANTHROPIC_", "DEEPSEEK_")):
        del os.environ[key]


class Model(BaseHTTPRequestHandler):
    """Local protocol peer. Never log prompts, requests or credentials."""

    calls = 0

    def log_message(self, *a):
        pass

    def reply(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        assert self.path == "/v1/models"
        self.reply({"data": [{"id": "local-model"}]})

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert data["model"] == "local-model" and data["messages"]
        Model.calls += 1
        self.reply(
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "diagnosis": "fixture",
                                    "css": "",
                                    "js": "",
                                    "notes": [],
                                }
                            ),
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 12,
                    "completion_tokens": 6,
                    "total_tokens": 18,
                },
            }
        )


def call(path, method="POST", /, client=None, **data):
    with (client or admin).open(
        "/api/" + path, method=method, json=data or None
    ) as response:
        result = response.get_json()
        assert (
            200 <= response.status_code < 300
            and isinstance(result, dict)
            and "error" not in result
            and result.get("ok", True)
        ), (path, response.status_code, (result or {}).get("error", "")[:150])
        return result


os.environ.update(VERIFY_GROUP="separate", CLONER_AI_KEY="")
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(CLONER_DATA_DIR=tmp, CLONER_SECRET_FILE=tmp + "/.secret_key")
    from core.scheduler import Scheduler

    Scheduler.start = lambda self: None
    import app
    import config
    from core import flask_generator, history

    assert config.DB_PATH.parent == Path(tmp).resolve()
    admin = app.app.test_client()
    viewer = app.app.test_client()
    assert (
        admin.post(
            "/api/auth/bootstrap",
            json={"username": "temporarytest", "password": secrets.token_hex(14)},
        ).status_code
        == 201
    )
    assert (
        admin.patch("/api/v4/workspace/settings", json={"name": "归档临时测试"}).json[
            "workspace"
        ]["name"]
        == "归档临时测试"
    )
    pid = admin.post("/api/v4/projects", json={"name": "示例项目"}).json["project"][
        "id"
    ]
    assert (
        admin.patch("/api/v4/projects/" + str(pid), json={"name": "星光备份"}).json[
            "project"
        ]["name"]
        == "星光备份"
    )
    assert admin.get("/api/v4/projects/search?q=星光").json["projects"][0]["id"] == pid
    revoked = admin.post("/api/v4/invites", json={"role": "viewer"}).json
    assert admin.delete("/api/v4/invites/" + str(revoked["id"])).json["ok"]
    valid = admin.post("/api/v4/invites", json={"role": "viewer"}).json
    assert (
        viewer.post(
            "/api/auth/invite/" + valid["url"].split("invite=")[1],
            json={"username": "review_read", "password": secrets.token_hex(14)},
        ).status_code
        == 200
    )
    assert not viewer.get("/api/auth/state").json["capabilities"]["write"]
    print("temporary project, workspace, invites OK")
    app.db.create_batch(
        "例行归档",
        [("https://studio.example/", "studio.example")],
        {},
        pid,
        workspace_id=1,
    )
    tid = app.db.claim_next_task()["id"]
    ws = config.WORKSPACE_ROOT / str(tid)
    ws.mkdir()
    (ws / "site.json").write_text(
        json.dumps(
            {"upstream": "", "routes": {"/": "index.html"}, "proxy_enabled": False}
        )
    )
    (ws / "index.html").write_text(
        "<html><head></head><body>History demo</body></html>"
    )
    z = flask_generator.generate_project(tid, "", ws, {"/": "index.html"}, [], False)
    app.db.update_task(tid, status="completed", workspace_path=str(ws), zip_path=str(z))
    v = history.capture(
        app.db,
        app.db.get_task(tid),
        ws,
        {"_schedule_id": 905, "_schedule_name": "测试计划"},
        captured="2026-12-15T02:15:01Z",
    )
    prefix = "/api/studio/history/" + str(v)
    assert viewer.get("/api/studio/history?schedule_id=905").json["items"][0]["id"] == v
    assert viewer.delete(prefix).status_code == 403
    for path in (
        "/api/export_all",
        "/api/v4/projects/" + str(pid) + "/export",
        "/api/studio/history/export?schedule_id=905",
    ):
        with admin.get(path) as response:
            assert response.status_code == 200
            with zipfile.ZipFile(io.BytesIO(response.data)) as bundle:
                assert bundle.testzip() is None
                inner = next(n for n in bundle.namelist() if n.endswith(".zip"))
                assert bundle.read(inner) == z.read_bytes()
    assert admin.delete(prefix).json["ok"]
    assert admin.get("/api/studio/history").json["total"] == 0 and z.is_file()
    print("role and export checks OK")
    for path in (
        "/api/v4/workspace/llm-budget",
        "/api/v4/llm-pricing",
        "/api/v4/ai/repairs",
    ):
        with admin.get(path) as response:
            assert response.status_code == 200 and response.is_json
    with admin.get("/api/v4/admin/audit/export") as response:
        assert response.mimetype == "text/csv" and b"project.create" in response.data
    print("budget, pricing, repair list, audit export OK")
    assert all(
        p.resolve().is_relative_to(Path(tmp).resolve())
        for p in [ws, config.EXPORTS_DIR, config.CACHE_ROOT]
    )
    plan = next(iter(config.PLANS))
    assert (
        call("v4/admin/workspaces/1", "PATCH", plan=plan)["workspace"]["plan"] == plan
    )
    call("v4/workspaces/leave", client=viewer)
    assert not app.db.get_membership(
        1, app.db.get_user_by_username("review_read")["id"]
    )
    invite = call("v4/invites", role="viewer")
    call(
        "auth/invite/" + invite["url"].split("invite=")[1],
        client=app.app.test_client(),
        username="second_read",
        password=secrets.token_hex(14),
    )
    uid = app.db.get_user_by_username("second_read")["id"]
    call(f"v4/users/{uid}", "DELETE")
    assert not app.db.get_membership(1, uid)
    task = f"tasks/{tid}/"
    entry = call("v4/ai/mock-generate", scene="Books", path="/api/books", count=3)[
        "entry"
    ]
    assert call(task + "mock", **entry)["entry"]["path"] == "/api/books"
    css = "body{color:#127040}"
    call(task + "patch", css=css)
    assert call(task + "patch", "GET")["css"] == css
    with zipfile.ZipFile(z) as archive:
        assert any(
            css.encode() in archive.read(f)
            for f in archive.namelist()
            if f.endswith("/index.html")
        )
    (ws / "build_report.json").write_text(json.dumps({"artifacts": [{"file": z.name}]}))
    for endpoint in [task, f"v4/generate/{tid}/"]:
        with admin.get("/api/" + endpoint + "artifact/0") as resp:
            assert resp.status_code == 200 and resp.data == z.read_bytes()
    print("membership, mock, patch and registered downloads OK")
    try:
        deploy = call(task + "docker/deploy", mode="process", bind="127.0.0.1")[
            "deploy"
        ]
        assert deploy["status"] == "running"
        with urlopen(f"http://127.0.0.1:{deploy['port']}/", timeout=5) as page:
            assert css.encode() in page.read()
        assert any(c["task_id"] == tid for c in call("v4/docker", "GET")["containers"])
        assert "stats" in call("v4/docker/stats", "GET")
        assert call(f"v4/docker/{tid}/logs", "GET")["logs"]
        assert call("v4/docker/batch", action="stop", task_ids=[tid])["affected"] == 1
    finally:
        if app.db.get_docker(tid):
            call(task + "docker/destroy")
    print("process deploy, loopback HTTP, list, stats, logs, batch and destroy OK")
    for name, colour in (("original", "navy"), ("cloned", "white")):
        Image.new("RGB", (1440, 900), colour).save(ws / (name + "_preview.png"))
    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        config.AI_API_KEY = "local-test-only"
        config.AI_API_BASE_URL = f"http://127.0.0.1:{srv.server_port}/v1"
        config.AI_MODEL = "local-model"
        config.AI_REPAIR_MAX_ROUNDS = 1
        assert call("v4/admin/settings/reveal-key", "GET")["key"] == config.AI_API_KEY
        assert call("v4/ai/models", "GET")["models"] == ["local-model"]
        assert call("v4/admin/settings/test_ai")["models"] == ["local-model"]
        probe = call("v4/ai/test")
        assert probe["vision_ok"] and probe["chat_ok"]
        for route, args in (
            (task + "ai_repair", {}),
            ("v4/ai/batch_repair", {"task_ids": [tid]}),
            ("v4/ai/playground-repair", {"task_id": tid}),
        ):
            before = Model.calls
            report = ws / "ai_repair_report.json"
            report.unlink(missing_ok=True)
            accepted = call(route, **args)
            assert accepted.get("queued", 1) == 1
            for i in range(450):
                stage = app.db.get_task(tid)["stage"]
                job = app._ai_jobs.get(tid, {})
                if stage == "AI修复失败" or (
                    report.exists()
                    and stage == "完成"
                    and job.get("state", "done") != "running"
                ):
                    break
                time.sleep(0.1)
            result = call(task + "ai_report", "GET")
            assert (
                result["exists"]
                and stage == "完成"
                and job.get("state", "done") == "done"
            ), (route, stage, job.get("state"))
            rounds = result["report"]["rounds"]
            assert (
                Model.calls > before
                and rounds
                and not any(r.get("error") for r in rounds)
            ), (route, [r.get("error") for r in rounds])
            print(route, "completed using loopback model")
        srv.shutdown()
    call("v4/admin/settings/reset")
    pruned = call("v4/admin/storage/prune_exports")
    assert pruned["deleted"] >= 1 and not z.exists(), (pruned, z.exists())
    assert call("tasks/batch/rebuild", task_ids=[tid])["accepted"] == [tid]
    assert app.db.get_task(tid)["status"] == "pending"
    assert call("v4/admin/audit/purge", days=30)["days"] == 30
    call("cache/clear")
    assert call("pool/restart")["scheduled"]
    assert not call("scheduler/resume")["paused"]
    print("admin, queue, storage and scheduler OK")
