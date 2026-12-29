"""Build actual indexed geometry in GLB. The preview reads the exported file verbatim."""

import base64
import json
import math
import struct
from html import escape
from pathlib import Path

import numpy as np
import trimesh

from core.studio4.author import script_json


def geometry(doc):
    scene = trimesh.Scene()
    for i, obj in enumerate(doc["parts"]):
        shape = obj["shape"]
        if shape == "box":
            mesh = trimesh.creation.box()
        elif shape == "sphere":
            mesh = trimesh.creation.icosphere(subdivisions=3)
        elif shape == "torus":
            mesh = trimesh.creation.torus(1, 0.1, major_sections=48, minor_sections=16)
        else:
            create = trimesh.creation.cone if shape == "cone" else trimesh.creation.cylinder
            mesh = create(radius=0.5, height=1, sections=40)
        if shape in ("torus", "cone", "cylinder"):
            mesh.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
        mesh.apply_translation(-mesh.bounds.mean(axis=0))
        mesh.apply_scale(np.array(obj["size"]) / mesh.extents)
        mesh.apply_transform(trimesh.transformations.euler_matrix(*np.deg2rad(obj["rotate"])))
        mesh.apply_translation(obj["at"])
        mesh.visual.vertex_colors = list(bytes.fromhex(obj["color"][1:])) + [255]
        scene.add_geometry(mesh, node_name=f"part_{i}", geom_name=f"mesh_{i}")
    return scene.export(file_type="glb")


def validate_glb(glb):
    if len(glb) < 24 or struct.unpack("<4sII", glb[:12]) != (b"glTF", 2, len(glb)):
        raise ValueError("GLB 文件头无效")
    size, kind = struct.unpack("<I4s", glb[12:20])
    if size > min(16777216, len(glb) - 20) or kind != b"JSON":
        raise ValueError("GLB 元数据不完整")
    data = json.loads(glb[20 : 20 + size])
    if any("uri" in obj for key in ("buffers", "images") for obj in data.get(key, [])):
        raise ValueError("GLB 必须内嵌资源")
    if not data.get("meshes"):
        raise ValueError("GLB 缺少网格")
    return data


def render(doc, folder, live, pool, cover, glb=None):
    professional = glb is not None
    if not professional:
        glb = geometry(doc)
    model = validate_glb(glb)
    path = folder / "object.glb"
    path.write_bytes(glb)

    scene = trimesh.load_scene(path)
    faces = sum(len(m.faces) for m in scene.geometry.values())
    if not faces or not np.isfinite(scene.bounds).all():
        raise ValueError("场景缺少有效几何体")
    if professional and (faces < 40000 or not model.get("materials") or not model.get("textures")):
        raise ValueError("未达到高精度网格与纹理要求")
    root = Path(__file__).parent
    title = escape(doc["title"])
    payload = script_json(dict(doc=doc, live=live, binary=base64.b64encode(glb).decode()))
    js = (root / "viewer.min.js").read_text().replace("</script", r"<\/script")
    license_text = (root / "three-LICENSE.txt").read_text()
    page = f"""<!doctype html><html lang="zh"><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{margin:0;overflow:hidden;font:14px system-ui;color:{"#fff" if live else "#182921"}}}
canvas{{width:100vw;height:100dvh;touch-action:none}}header,footer{{position:absolute;left:5%;right:5%;display:flex;gap:10px;align-items:center}}
header{{top:5%;pointer-events:none}}footer{{bottom:5%}}h1{{font-size:clamp(20px,3vw,36px);margin:0}}span{{margin-right:auto}}
button{{font:inherit;color:inherit;border:1px solid;border-radius:24px;padding:9px 18px;background:transparent;cursor:pointer}}
</style><canvas aria-label="拖动旋转模型"></canvas><header><h1>{title}</h1></header>
<footer><span>拖动旋转 · 滚轮缩放</span><button id="motion">播放</button><button id="reset">复位</button></footer>
<script>window.studioModel={payload};</script><script>/*{license_text}*/\n{js}</script></html>"""
    (folder / "index.html").write_text(page)
    with pool.context(viewport={"width": 1200, "height": 780}) as ctx:
        tab = ctx.new_page()
        tab.set_content(page)
        try:
            tab.wait_for_function("window.studioReady > 0", timeout=60000 if professional else 15000)
        except Exception as exc:
            raise ValueError("GLB 已生成，浏览器未能渲染 WebGL2 场景，请检查图形驱动") from exc
        tab.screenshot(path=str(cover))
        motion = tab.locator("#motion")
        prev = motion.inner_text()
        motion.click()
        if prev == motion.inner_text():
            raise ValueError("播放控件无响应")
    return {
        "method": "AI 参数化建模 · Three.js",
        "faces": faces,
        "objects": len(scene.geometry),
        "check": "GLB 回读、WebGL 渲染与播放控制通过",
    }
