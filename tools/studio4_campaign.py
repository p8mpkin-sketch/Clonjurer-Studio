"""Resumable loopback-only acceptance campaign. Each submitted plan may incur a charge."""

from pathlib import Path
from hashlib import sha256
import json
import argparse
import time
import requests
from core.studio4.catalog import TYPES, scenarios, WEB
from core.studio4.directions import directions

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((ROOT / "static/studio4/examples.json").read_text())
RUN = ROOT / "dist/studio4-validation"
PORT = 8899
THEMES = {
    "site": "独立生活方式品牌「岛屿通信」，围绕海岸与旅行文化",
    "app": "「留白」个人与小团队日常工具，中文，提供本地可操作的真实流程",
    "prototype": "「灯塔」社区服务产品，虚构演示数据，手机与电脑均可操作",
    "chart": "城市骑行计划，使用明确标注的模拟数据，展示单位和可交互读数",
    "game": "原创单机小游戏「夜航」，太空观测站主题，支持触控与键盘",
    "live": "「日常实验室」简洁实用的交互工具，中文标签，默认值、边界反馈和复位",
    "image": "原创视觉，海边小镇清晨与柑橘色细节，编辑部艺术指导，角色均为着装完整的成年人，避免品牌水印",
    "brand": "海岸植物工作室「青岬」，以海风和松针为意象，鲜明而实用",
    "webgl": "原创科普展品「潮间带」，用户可旋转观察，色调为海蓝和琥珀",
    "slides": "市民图书馆的流动阅读车项目，面向运营团队，六页中文，所有未提供的数据标明假设",
    "document": "城市图书馆的社区共读活动，面向新成员，采用中文，区分计划目标和事实",
    "audio": "城市自然展览开幕，约60字的完整台词，语气亲切自然",
    "video": "原创城市自然博物馆春季展，短标题，留白，八秒短片，没有音乐",
    "model": "博物馆科普展览原创设计，以深海探索为创意，材质清晰，立体部件完整，单个主体",
}


def cases():
    for kind in TYPES:
        for i, scene in enumerate(scenarios(kind)):
            sample, original = EXAMPLES[kind]
            prompt = original if scene == sample else f"{THEMES[kind]}。创作{scene}。{directions()[scene]}。"
            yield dict(
                key=f"{kind}-{i + 1:02}", kind=kind, scene=scene, prompt=prompt, baseline=scene == sample
            )


def atomic(path, record):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2))
    tmp.replace(path)


def submit(c, attempt, media=None, refine=False):
    base = f"http://127.0.0.1:{PORT}/api/"
    session = requests.Session()
    session.trust_env = False
    run = RUN / f"{c['key']}-{attempt}.json"
    if run.exists():
        rec = json.loads(run.read_text())
        if rec["prompt"] != c["prompt"] or rec.get("sound_seconds") != c.get("sound_seconds"):
            raise ValueError("本轮提示词或时长不同，请指定新的 --attempt")
        if media and (rec.get("renderer") or "local") != media:
            raise ValueError("同一轮已使用其他引擎，请指定新的 --attempt")
        if rec.get("id"):
            return rec
    data = dict(
        types=[c["kind"]], scenes={c["kind"]: c["scene"]} if c["scene"] else {}, description=c["prompt"]
    )
    if refine:
        data["web_quality"] = "refine"
    if media:
        data["renderer"] = media
    if "sound_seconds" in c:
        data["sound_seconds"] = c["sound_seconds"]
    r = session.post(base + "v4/studio/plan", json=data, timeout=20, allow_redirects=False)
    r.raise_for_status()
    plan = r.json()
    job = plan["jobs"][0]
    assert job["scene"] == c["scene"] and job["type"] == c["kind"]
    sid = sha256(f"studio4-release-v1-{c['key']}-{attempt}".encode()).hexdigest()[:32]
    if media and job.get("renderer") != media:
        raise RuntimeError("所选引擎未生效，未提交")
    rec = {
        **c,
        "port": PORT,
        "renderer": job.get("renderer"),
        "attempt": attempt,
        "submission_id": sid,
        "fingerprint": plan["fingerprint"],
        "missing": job["missing"],
        "format": job["format"],
    }
    if job["missing"]:
        rec["status"] = "blocked"
    else:
        rec["status"] = "submitting"
    atomic(run, rec)
    if job["missing"]:
        return rec
    r = session.post(
        base + "v4/studio/create",
        json=dict(data, submission_id=sid, fingerprint=plan["fingerprint"]),
        timeout=30,
        allow_redirects=False,
    )
    if not r.ok:
        raise RuntimeError((r.status_code, r.json().get("error", "")[:100]))
    rec.update(id=r.json()["tasks"][0]["id"], status="pending")
    atomic(run, rec)
    return rec


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kinds", nargs="*")
    cli.add_argument("--submit", action="store_true")
    cli.add_argument("--pick", choices=["all", "six", "rest"], default="all")
    cli.add_argument("--attempt", type=int, default=1)
    cli.add_argument("--renderer")
    cli.add_argument("--refine", action="store_true")
    cli.add_argument("--port", type=int, choices=[8899, 8919, 8929], default=8899)
    opt = cli.parse_args()
    PORT = opt.port
    RUN.mkdir(parents=True, exist_ok=True)
    for c in cases():
        six = c["baseline"] and c["kind"] in WEB
        if opt.kinds and c["kind"] not in opt.kinds and c["key"] not in opt.kinds:
            continue
        if opt.pick == "six" and not six or opt.pick == "rest" and six:
            continue
        if not opt.submit:
            print(c["key"], c["scene"])
            continue
        rec = submit(c, opt.attempt, opt.renderer, opt.refine)
        print(c["key"], c["scene"], rec.get("id"), rec["status"], rec.get("missing"), flush=True)
        time.sleep(0.2)
