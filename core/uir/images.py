"""Single-image provider. Only trusted server settings choose the endpoint and credentials."""

import base64
import binascii
import hashlib
import io
import json
import os
import re
import time
from urllib.parse import urlsplit

import requests
from PIL import Image

from core import llm_usage, websec
from core.uir import llm

DEFAULT_BASE = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-image-2"
SIZES = ("auto", "1024x1024", "1536x1024", "1024x1536")
QUALITIES = ("auto", "low", "medium", "high")
MAX_BYTES = 25 * 1024 * 1024
SETTING = "image_provider_v1"


class ImageError(RuntimeError):
    pass


def _validate(base, model):
    parsed = urlsplit(base)
    if (
        not parsed.hostname
        or parsed.scheme != "https"
        and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"})
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or len(base) > 512
        or any(c.isspace() for c in base)
        or "\\" in base
        or websec.forbidden_target(parsed.hostname)
    ):
        raise ValueError("请填写 HTTPS 接口根地址，本机服务可用 http://127.0.0.1")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,119}", model):
        raise ValueError("请填写有效的生图模型名")


def _stored(db):
    return json.loads(db.get_setting(SETTING, "") or "{}")


def save_provider(db, data):
    from core import security

    mode = data.get("mode")
    if mode not in ("custom", "shared", "environment", "off"):
        raise ValueError("请选择生图服务来源")
    protocol = data.get("protocol", "images")
    if protocol not in ("images", "responses"):
        raise ValueError("请检查生图接口类型")
    item = {"mode": mode, "protocol": protocol}
    if mode in ("custom", "shared"):
        model = str(data.get("model", "")).strip()
        if mode == "shared":
            cfg = llm.resolve_ai_cfg() or {}
            if not cfg.get("api_key"):
                raise ValueError("请先设置网页模型服务，或选择独立接口")
            _validate(cfg["base_url"], model)
            item.update(model=model, base=cfg["base_url"])
        else:
            base = str(data.get("base_url", "")).strip().rstrip("/")
            _validate(base, model)
            previous = _stored(db)
            key = str(data.get("api_key") or "").strip()
            if key and (len(key) > 4096 or not key.isascii() or any(c.isspace() for c in key)):
                raise ValueError("生图密钥格式不正确")
            encrypted = (
                security.encrypt_value(key)
                if key
                else (previous.get("key") if previous.get("base") == base else "")
            )
            if not encrypted:
                raise ValueError("首次配置或更改地址时需要填写对应的生图密钥")
            item.update(base=base, model=model, key=encrypted)
    db.set_setting(SETTING, json.dumps(item))


def provider(db):
    from core import security

    item = _stored(db)
    mode = item.get("mode", "environment")
    protocol = item.get("protocol", "images")
    base = item.get("base", DEFAULT_BASE)
    model = item.get("model", DEFAULT_MODEL)
    key = ""
    if mode == "shared":
        cfg = llm.resolve_ai_cfg() or {}
        if cfg.get("base_url") == base:
            key = cfg.get("api_key", "")
    elif mode == "custom":
        key = security.decrypt_value(item.get("key", ""))
    elif mode == "environment":
        protocol = os.getenv("CLONER_IMAGE_PROTOCOL", "images")
        base = os.getenv("CLONER_IMAGE_BASE_URL", DEFAULT_BASE).strip().rstrip("/")
        model = os.getenv("CLONER_IMAGE_MODEL", DEFAULT_MODEL).strip()
        key = os.getenv("CLONER_IMAGE_API_KEY", "").strip()
        if not key and base == DEFAULT_BASE:
            key = os.getenv("OPENAI_API_KEY", "").strip()
    try:
        _validate(base, model)
        if protocol not in ("images", "responses"):
            raise ValueError
    except ValueError:
        return {"mode": mode, "model": DEFAULT_MODEL, "base_url": DEFAULT_BASE, "api_key": ""}
    return {"mode": mode, "model": model, "base_url": base, "api_key": key, "protocol": protocol}


def public_info(db, admin=False):
    cfg = provider(db)
    info = {"ready": bool(cfg["api_key"]), "model": cfg["model"], "protocol": cfg.get("protocol", "images")}
    if admin:
        info.update(mode=cfg["mode"], base_url=cfg["base_url"])
    return info


def provider_id(cfg):
    """A queued prompt must not silently move to a different endpoint."""
    destination = [cfg["base_url"], cfg["model"], cfg.get("protocol", "images")]
    return hashlib.sha256(json.dumps(destination).encode()).hexdigest()


def _decode(encoded):
    if not isinstance(encoded, str) or len(encoded) > MAX_BYTES * 4 // 3 + 4:
        raise ImageError("生图接口未返回有效的 Base64 图片，或图片超过 25 MB")
    try:
        data = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as im:
            if min(im.size) < 64 or im.width * im.height > 16_777_216 or getattr(im, "is_animated", False):
                raise ImageError("生图接口返回的图片尺寸或帧数不符合要求")
            im.load()
            out = io.BytesIO()
            im.convert("RGBA" if im.has_transparency_data else "RGB").save(out, format="PNG")
            return out.getvalue(), im.size
    except (binascii.Error, OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise ImageError("生图接口返回了无法解码的图片") from None


def _response_body(response, responses, deadline, notify):
    """Consume bounded SSE once. Handle split UTF-8, JSON-only gateways and missing final output."""
    completed, output = {}, []
    buf = bytearray()
    total = cursor = 0
    raw = not responses
    for piece in response.iter_content(16384):
        if time.monotonic() > deadline:
            raise ImageError("生图等待超时，请先确认服务商的任务状态")
        total += len(piece)
        if total > (72 if responses else 36) * 1024 * 1024:
            raise ImageError("生图响应超过大小限制")
        buf.extend(piece)
        if raw:
            continue
        if cursor == 0 and buf.lstrip().startswith(b"{"):
            raw = True
            continue
        while (end := buf.find(b"\n", cursor)) != -1:
            line = bytes(buf[:end]).rstrip()
            del buf[:end+1]
            cursor = 0
            if line.startswith(b"data:"):
                _consume(line[5:].strip(), completed, output, notify)
        cursor = len(buf)
    if raw:
        return json.loads(buf)
    if buf.startswith(b"data:"):
        _consume(buf[5:].strip(), completed, output, notify)
    if not completed.get("output"):
        completed["output"] = output
    return completed


def _consume(data, completed, output, notify):
    if not data or data == b"[DONE]":
        return
    event = json.loads(data)
    if not isinstance(event, dict):
        raise TypeError
    kind = event.get("type")
    if kind in ("response.failed", "error", "response.incomplete"):
        raise ImageError("网关未能完成图片工具调用，请检查模型权限与额度")
    if kind == "response.output_item.done":
        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "image_generation_call":
            output.append(item)
            notify("接收原图", 83)
    elif kind == "response.completed":
        if not isinstance(event["response"], dict):
            raise TypeError
        completed.update(event["response"])
    elif kind in ("response.created", "response.in_progress"):
        notify("服务已接收", 30)
    elif kind == "response.image_generation_call.in_progress" or (
        kind == "response.output_item.added" and (event.get("item") or {}).get("type") == "image_generation_call"
    ):
        notify("准备绘制", 42)
    elif kind == "response.image_generation_call.generating":
        notify("绘制画面", 55)
    elif kind == "response.image_generation_call.partial_image":
        notify("细化画面", 70)
    elif kind == "response.image_generation_call.completed":
        notify("接收原图", 83)


def generate(cfg, prompt, size, quality, deadline, background="auto", on_event=None):
    if not cfg["api_key"]:
        raise ImageError("请在设置中配置生图服务")
    if size not in SIZES or quality not in QUALITIES or background not in ("auto", "opaque", "transparent"):
        raise ImageError("不支持该画幅或质量")
    _validate(cfg["base_url"], cfg["model"])
    responses = cfg.get("protocol") == "responses"
    path = "/responses" if responses else "/images/generations"
    options = {"size": size, "quality": quality}
    if background != "auto":
        options["background"] = background
    payload = {"model": cfg["model"], "prompt": prompt, "n": 1, **options}
    if responses:
        payload = {
            "model": cfg["model"],
            "input": prompt,
            "store": False,
            "stream": True,
            "tools": [{"type": "image_generation", **options}],
            "tool_choice": {"type": "image_generation"},
        }
    progress = 0

    def notify(stage, percent, revised=""):
        nonlocal progress
        if on_event and percent > progress:
            progress = percent
            on_event(stage, percent, revised if isinstance(revised, str) else "")

    usage = None
    try:
        # No redirects or retries. A request may already have been billed.
        with (
            websec.guard_session(requests.Session()) as session,
            session.post(
                cfg["base_url"] + path,
                json=payload,
                headers={"Authorization": "Bearer " + cfg["api_key"]},
                allow_redirects=False,
                stream=True,
                timeout=(10, max(1, deadline - time.monotonic())),
            ) as response,
        ):
            status = response.status_code
            if status != 200:
                hint = {
                    401: "请核对生图密钥",
                    403: "请检查模型权限",
                    404: "请检查接口地址和模型名称",
                    429: "请检查额度或稍后重试",
                    400: "请检查模型、画幅与提示词",
                }.get(status, "请检查生图服务")
                raise ImageError(f"生图接口返回 HTTP {status}，{hint}")
            notify("服务已连接", 24)
            body = _response_body(response, responses, deadline, notify)
            if isinstance(body, dict) and isinstance(body.get("usage"), dict):
                usage = body["usage"]
            if responses:
                item = next(
                    (
                        part
                        for part in body["output"]
                        if isinstance(part, dict) and part.get("type") == "image_generation_call"
                    ),
                    None,
                )
                encoded = (item or {}).get("result")
                if not encoded:
                    raise ImageError("模型没有返回图像，请确认网关支持 image_generation 工具")
            else:
                item = body["data"][0]
                encoded = item["b64_json"]
            notify("校验图像", 89, item.get("revised_prompt"))
    except requests.Timeout:
        raise ImageError("生图等待超时，请先确认服务商的任务状态") from None
    except requests.RequestException:
        raise ImageError("无法连接生图服务，请检查网络和接口地址") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise ImageError("生图响应格式不匹配，请检查服务商支持的接口类型") from None
    finally:
        llm_usage.record(cfg, usage, step_name="生成图片")
    png, dimensions = _decode(encoded)
    tokens = llm_usage.tokens_of(usage) if usage else None
    return png, dimensions, tokens
