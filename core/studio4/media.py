"""Scripted editorial motion graphics and offline narration. No background music."""

import json
import math
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from core.studio4.author import script_json


def command(args, *, content=None):
    result = subprocess.run(args, input=content, timeout=105, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"{args[0]} 转换失败，请确认运行环境与编码器")
    return result.stdout


def inspect(path, kind):
    media = json.loads(
        command(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)]
        )
    )
    duration = float(media["format"].get("duration", 0))
    streams = [s for s in media["streams"] if s["codec_type"] == kind]
    if not math.isfinite(duration) or not 0.2 <= duration <= 900 or not streams:
        raise ValueError("媒体缺少有效时长或轨道")
    command(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"])
    return {"duration": round(duration, 2), "codec": streams[0]["codec_name"], "check": "完整解码通过"}


def audio(doc, folder, cover):
    speech = doc["speech"]
    (folder / "script.txt").write_text(speech)
    voice = folder.parent / "narration.aiff"
    if shutil.which("say"):
        speaker = "Tingting" if doc["language"] == "zh" else "Samantha"
        command(
            ["say", "-v", speaker, "-r", str(doc["rate"]), "-o", str(voice), "-f", str(folder / "script.txt")]
        )
    else:
        speaker = "cmn" if doc["language"] == "zh" else "en-us"
        voice = voice.with_suffix(".wav")
        command(
            ["espeak-ng", "-v", speaker, "-s", str(doc["rate"]), "-w", str(voice), "--stdin"],
            content=speech.encode(),
        )
    path = folder / "narration.wav"
    command(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(voice),
            "-ar",
            "44100",
            "-ac",
            "1",
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:a",
            "pcm_s16le",
            str(path),
        ]
    )
    with wave.open(str(path)) as f:
        samples = np.abs(np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype(float))
    waveform(samples, doc["colors"], cover)
    return dict(inspect(path, "audio"), voice=speaker, method="AI 台本 · 系统语音")


def waveform(samples, colors, cover):
    if samples.size < 5000 or samples.max() < 256:
        raise ValueError("音轨为空，请检查音频源")
    im = Image.new("RGB", (1280, 720), colors[0])
    draw = ImageDraw.Draw(im)
    for j, block in enumerate(np.array_split(samples, 172)):
        r = round(4 + 205 * math.sqrt(block.max() / samples.max()))
        x = 125 + j * 6
        draw.rounded_rectangle((x, 360 - r, x + 3, 360 + r), 2, fill=colors[2] if j < 95 else colors[1])
    im.save(cover)


def video(doc, folder, cover, pool, stage):
    path = folder / "motion.mp4"
    (folder / "storyboard.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2))
    code = Path(__file__).with_name("motion.js").read_text()
    rate = 24
    total = rate * doc["seconds"]
    n = len(doc["frames"])
    width, height = {"9:16": (720, 1280), "1:1": (1080, 1080), "16:9": (1280, 720)}[doc["aspect"]]
    with pool.context(viewport={"width": width, "height": height}) as ctx:
        page = ctx.new_page()
        page.set_content(
            f'<style>body{{margin:0}}</style><canvas width="{width}" height="{height}"></canvas><script>const brief='
            + script_json(doc)
            + ";"
            + code
            + "</script>"
        )
        page.evaluate("seek(0.55)")
        page.locator("canvas").screenshot(path=str(cover))
        args = [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "image2pipe",
            "-framerate",
            str(rate),
            "-vcodec",
            "mjpeg",
            "-i",
            "pipe:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-threads",
            "3",
            str(path),
        ]
        import base64

        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            try:
                for frame in range(total):
                    if frame % rate == 0:
                        stage(
                            f"合成短片 · {frame // rate + 1}/{doc['seconds']} 秒",
                            42 + int(frame / total * 43),
                        )
                    jpg = page.evaluate(
                        "s=>{seek(s);return c.toDataURL('image/jpeg',.95).split(',')[1]}", frame * n / total
                    )
                    proc.stdin.write(base64.b64decode(jpg))
                proc.stdin.close()
                if proc.wait(40):
                    raise RuntimeError("视频编码失败")
            finally:
                if proc.poll() is None:
                    proc.kill()
    result = inspect(path, "video")
    if abs(result["duration"] - doc["seconds"]) > 0.1:
        raise ValueError("视频时长偏差过大")
    return dict(result, frames=total, method=f"AI 分镜 · {width}×{height} · 24 fps 动态图形 · 无声")


def check_film(path, aspect, seconds):
    info = inspect(path, "video")
    data = json.loads(
        command(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(path)])
    )
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    width, height = (1920, 1080) if aspect == "16:9" else (1080, 1920)
    if (video["width"], video["height"]) != (width, height) or abs(info["duration"] - seconds) > 0.22:
        raise ValueError("fal 视频成片时长或尺寸不符")
    if any(s["codec_type"] == "audio" for s in data["streams"]):
        raise ValueError("无声视频中出现了额外音轨")
    return dict(info, width=width, height=height)


def finish_film(files, folder, cover, opts):
    path = folder / "motion.mp4"
    manifest = folder.parent / "concat.txt"
    manifest.write_text("".join(f"file '{p.name}'\n" for p in files))
    command(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            str(manifest),
            "-an",
            "-c:v",
            "copy",
            "-movflags",
            "+faststart",
            str(path),
        ]
    )
    info = check_film(path, opts["aspect"], sum(opts["segments"]))
    command(["ffmpeg", "-nostdin", "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1", str(cover)])
    return info


def sound(engine, job, doc, folder, cover, deadline):
    """Use an operator-managed Sound relay. Receipts and .dat stay outside exports."""
    import time
    import re
    import hashlib
    from core.studio4.professional import private_dir, setting, _save, _remaining

    if setting("STUDIO4_SOUND_QUEUE") != "1":
        raise ValueError("请启用 Sound 本地工作端")
    private = private_dir("sound", engine.task_id)
    seconds = job["options"]["duration"]
    args = {"caption": {"description": job["prompt"]}, "seconds": seconds}
    request = private / "request.json"
    if request.exists() and json.loads(request.read_text()) != args:
        raise ValueError("Sound 任务内容改变，请新建任务")
    if not request.exists():
        _save(request, args)
    engine._stage("等待 Sound 工作端回传配乐", 40)
    result = private / "result.json"
    while not result.is_file():
        time.sleep(min(2, _remaining(deadline)))
    rec = json.loads(result.read_text())
    if not re.fullmatch(r"audiogen_[a-zA-Z0-9_-]{1,100}", str(rec.get("task_id", ""))):
        raise ValueError("Sound 未完成，请核对工作端回执")
    if rec.get("request_sha256") != hashlib.sha256(request.read_bytes()).hexdigest():
        raise ValueError("Sound 回执与原始请求不匹配")
    engine._stage("核验 Sound 原始文件", 80)
    for name, limit in [("music.wav", 116000000), ("music.dat", 10485760)]:
        src = private / name
        if (
            src.is_symlink()
            or not 0 < src.stat().st_size <= limit
            or rec.get(name) != hashlib.sha256(src.read_bytes()).hexdigest()
        ):
            raise ValueError("Sound 音频或续作数据与回执不匹配")
    path = folder / "music.wav"
    shutil.copyfile(private / "music.wav", path)
    check = inspect(path, "audio")
    if abs(check["duration"] - seconds) > 0.2:
        raise ValueError("Sound 音频长度不符")
    pcm = command(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"])
    samples = np.abs(np.frombuffer(pcm, dtype="<i2").astype(float))
    waveform(samples, doc["colors"], cover)
    doc.update(provider="Sound", options=job["options"])
    return dict(check, method="Sound · 原创器乐", provider="Sound", model="Sound", requests=[rec["task_id"]])
