"""Explicit professional render routes. Never charge for planning or use a fallback."""

from hashlib import sha256
from urllib.parse import urlsplit
import json
import os
import re
import time
import unicodedata

import requests
import config
from core.studio4.constraints import validate, _count, _NUMBER

FAL = {"video": "fal-ai/veo3.1/fast", "model": "fal-ai/hunyuan-3d/v3.1/pro/text-to-3d"}
LABELS = {"video": "fal · Veo 3.1 Fast", "model": "fal · Hunyuan 3D 3.1 Pro", "audio": "Sound · 原创器乐"}
MUSIC = r"配乐|音乐|纯音乐|器乐|\bbgm\b|\bsoundtrack\b|\binstrumental\b|\bmusic\b"
QUEUE = "https://queue.fal.run/"


def art_brief(kind, scene, text, guide):
    """Keep one copy of each scene direction and attach production constraints."""
    from core.studio4.directions import directions

    direction = directions()[scene] if scene else ""
    parts = [text, guide.strip()]
    if direction and direction not in text:
        parts.append(direction + "。")
    if kind == "model":
        parts.append("单个完整三维资产。前、侧、背面轮廓连贯，从各角度观察无破面或悬空部件。用物理材质表现表面细节，不烘焙投影或背景。")
        if scene in ("工业零件","现代家具","交通工具","太空飞船","机器人模型","商品外形"):
            parts.append("细化结构连接和倒角，区分不同材质，保留设计要求中的孔隙。")
    else:
        parts.append("无声，不含配乐和旁白。主体在构图安全区内，跨镜头维持色彩、光照方向、材质和视线连贯。")
        if scene in ("数据动画","市场增长","产品演示","演示短片","SaaS产品"):
            parts.append("数据、单位严格沿用提供的信息，不添加未经提供的数字或品牌。确保每个关键信息都有可读的停留时间。")
    return "\n".join(s for s in parts if s)


def shot_prompt(prompt, segments, i, version=2):
    if version == 1:
        # Existing receipts include the byte-exact request. Preserve that
        # format for tasks planned before shot transitions were introduced.
        lead = (f"本镜头负责全片第{sum(segments[:i])}到{sum(segments[: i + 1])}秒的内容，保持统一美术风格。"
                if len(segments) > 1 else "")
        return prompt + "\n" + lead
    if len(segments) == 1:
        return prompt
    start = sum(segments[:i])
    stop = start + segments[i]
    sequence = (
        "建立主视觉并保持动作延续，给后续镜头留出过渡，不提前结束。"
        if not i else
        "延续前一镜头的主视觉，完成最后的动作并保持结尾画面稳定。"
        if i == len(segments)-1 else
        "延续上一幕的构图和动作，展开中段，不重复开头或提前结束。"
    )
    return f"{prompt}\n只生成第 {i+1}/{len(segments)} 个镜头，覆盖全片 {start}–{stop} 秒。{sequence}"


def setting(name):
    if name not in {"FAL_KEY", "STUDIO4_SOUND_QUEUE", "STUDIO4_WEB_WRITER"}:
        raise ValueError("未知配置项")
    v = os.environ.get(name, "").strip()
    if not v:
        try:
            lines = (config.BASE_DIR / "studio.env").read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        for line in lines:
            k, sep, val = line.strip().removeprefix("export ").partition("=")
            if sep and k.strip() == name:
                v = val.strip().strip("\"'")
    return v if re.fullmatch(r"[!-~]+", v) else ""


def plan(kind, renderer, text, scene, sound_seconds=None):
    if renderer == "fal" and kind in FAL:
        opts = {"model": FAL[kind]}
        if kind == "video":
            doc = {}
            validate({"type": kind, "description": text, "scene": scene}, doc)
            seconds = doc.get("seconds", 8)
            if doc["aspect"] == "1:1":
                raise ValueError("Veo 支持横屏和竖屏，方形请选本地动态图形")
            if seconds % 2:
                raise ValueError("Veo 片长须为 4 到 30 之间的偶数秒")
            parts = []
            while seconds:
                duration = 6 if seconds == 10 else min(seconds, 8)
                parts.append(duration)
                seconds -= duration
            opts.update(segments=parts, aspect=doc["aspect"], resolution="1080p", shot_version=2)
            fmt = f"无声 MP4 · {doc['aspect']} · 1080p · 共 {sum(parts)} 秒 · {len(parts)} 次生成"
        else:
            opts.update(face_count=500000, enable_pbr=True)
            fmt = "PBR 材质 GLB + 离线预览 · 目标 50 万面"
        return opts, fmt, [] if setting("FAL_KEY") else ["fal 凭据 FAL_KEY"]
    if renderer == "sound" and kind == "audio":
        m = re.search(_NUMBER + r"\s*(?:秒|s\b|seconds?\b)", unicodedata.normalize("NFKC", text), re.I)
        sec = _count(m) if m else sound_seconds if sound_seconds is not None else 30
        if type(sec) is not int or not 1 <= sec <= 180:
            raise ValueError("Sound 器乐支持 1 至 180 秒")
        return (
            dict(model="Sound", duration=sec),
            f"原创器乐 WAV · {sec} 秒",
            ([] if setting("STUDIO4_SOUND_QUEUE") == "1" else ["Sound 本地队列工作端"]),
        )
    raise ValueError("引擎与类型不匹配")


def _save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    tmp.replace(path)


def private_dir(provider, task_id):
    root = config.DATA_DIR / ".studio-providers" / provider / str(int(task_id))
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def _queue_url(url):
    if (
        not isinstance(url, str)
        or not url.startswith(QUEUE)
        or not re.fullmatch(r"[a-zA-Z0-9/._-]+/requests/[a-zA-Z0-9_-]+(?:/status)?", url[len(QUEUE) :])
    ):
        raise ValueError("fal 队列回执地址无效")
    return url


def _remaining(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("专业引擎等待超时，已保留回执，重试原任务可继续读取")
    return left


def _fetch(session, url, deadline, target, kind):
    host = urlsplit(url)
    if host.scheme != "https" or not re.fullmatch(r"(?:[a-zA-Z0-9-]+\.)*fal\.media", host.netloc):
        raise ValueError("fal 文件地址无效")
    limit = (250 if kind == "model" else 100) * 1024 * 1024
    try:
        with session.get(url, stream=True, allow_redirects=False, timeout=min(60, _remaining(deadline))) as r:
            if r.status_code != 200:
                raise RuntimeError(f"fal 文件下载失败 HTTP {r.status_code}")
            with target.open("wb") as out:
                for chunk in r.iter_content(262144):
                    _remaining(deadline)
                    if out.tell() + len(chunk) > limit:
                        raise ValueError("fal 文件超过大小上限")
                    out.write(chunk)
    except requests.RequestException:
        raise RuntimeError("fal 文件下载中断，请重试原任务") from None


def fal_file(session, kind, payload, receipt, target, deadline, stage):
    key = setting("FAL_KEY")
    if not key:
        raise ValueError("未配置 FAL_KEY")
    headers = {"Authorization": "Key " + key}
    model = FAL[kind]
    digest = sha256(json.dumps([model, payload], sort_keys=True).encode()).hexdigest()
    if receipt.exists():
        state = json.loads(receipt.read_text())
        if state.get("digest") != digest or not state.get("request_id"):
            raise RuntimeError("fal 上次提交未确认或内容改变，已停止重复扣费，请核对服务商记录")
    else:
        timeout = min(_remaining(deadline), 40)
        _save(receipt, {"digest": digest})
        try:
            r = session.post(
                QUEUE + model, headers=headers, json=payload, timeout=timeout, allow_redirects=False
            )
            if r.status_code not in (200, 201, 202):
                if r.status_code in (400, 401, 403, 422, 429):
                    receipt.unlink()
                raise RuntimeError(f"fal 提交失败 HTTP {r.status_code}，请检查权限、余额与参数")
            data = r.json()
            state = dict(
                digest=digest,
                request_id=data["request_id"],
                status=_queue_url(data["status_url"]),
                result=_queue_url(data["response_url"]),
            )
            _save(receipt, state)
        except (requests.RequestException, KeyError, ValueError):
            raise RuntimeError("fal 提交结果无法确认，已停止自动重发，请核对服务商记录") from None

    def read(url):
        for retry in range(5):
            try:
                r = session.get(
                    _queue_url(url),
                    headers=headers,
                    timeout=min(35, _remaining(deadline)),
                    allow_redirects=False,
                )
                if r.status_code in (200, 202):
                    return r.json()
                if r.status_code not in (429, 500, 502, 503, 504):
                    raise RuntimeError(f"fal 任务读取失败 HTTP {r.status_code}")
            except (requests.RequestException, ValueError):
                pass
            time.sleep(min(_remaining(deadline), 2**retry))
        raise RuntimeError("fal 状态查询失败，请重试原任务继续读取")

    previous = None
    while True:
        data = read(state["status"])
        status = data.get("status")
        if status == "COMPLETED" and not data.get("error"):
            break
        if status not in ("IN_QUEUE", "IN_PROGRESS"):
            raise RuntimeError("fal 生成未成功，请核对服务商任务记录")
        if status != previous:
            stage("排队中" if status == "IN_QUEUE" else "生成中")
            previous = status
        time.sleep(min(4, _remaining(deadline)))
    result = read(state["result"])
    url = (result.get("video" if kind == "video" else "model_glb") or {}).get("url")
    if not url:
        raise ValueError("fal 未返回对应文件")
    _fetch(session, url, deadline, target, kind)
    return state["request_id"]


def document(job):
    title = job.get("brand") or job.get("scene") or LABELS[job["type"]]
    return dict(
        title=title,
        summary=job["description"][:160],
        prompt=job["prompt"],
        professional=True,
        colors=job.get("colors") or ["#102f29", "#56bc91", "#d1fadf", "#f6fbf6"],
    )


def render_fal(engine, job, doc, folder, cover, deadline):
    from core.studio4 import media, spatial

    kind = job["type"]
    opts = job["options"]
    private = private_dir("fal", engine.task_id)
    ids = []
    prompt = job["prompt"]
    with requests.Session() as session:
        session.trust_env = False

        def get(i, payload, path, total=1):
            def stage(msg):
                engine._stage(
                    f"fal · {i + 1}/{total} · {msg}",
                    32 + round((i + (0.4 if msg == "生成中" else 0)) * 46 / total),
                )

            ids.append(fal_file(session, kind, payload, private / f"{i}.json", path, deadline, stage))

        if kind == "model":
            path = folder / "object.glb"
            get(
                0,
                dict(prompt=prompt, generate_type="Normal", enable_pbr=True, face_count=opts["face_count"]),
                path,
            )
            engine._stage("检查几何与材质", 82)
            checks = spatial.render(doc, folder, False, engine.pool, cover, glb=path.read_bytes())
        else:
            segments = opts["segments"]
            files = []
            for i, duration in enumerate(segments):
                path = folder.parent / f"segment{i}.mp4"
                get(
                    i,
                    dict(
                        prompt=shot_prompt(prompt, segments, i, opts.get("shot_version", 1)),
                        aspect_ratio=opts["aspect"],
                        duration=f"{duration}s",
                        resolution=opts["resolution"],
                        generate_audio=False,
                    ),
                    path,
                    len(segments),
                )
                media.check_film(path, opts["aspect"], duration)
                files.append(path)
            engine._stage("核验成片", 84)
            checks = media.finish_film(files, folder, cover, opts)
    doc.update(provider="fal", options=opts)
    return dict(checks, method=LABELS[kind], requests=ids, provider="fal", model=opts["model"])
