"""Brief to typed content. Only local renderers interpret the model's data."""

import json
import math
import re
import time

from core import llm_usage
from core.studio4.catalog import PALETTES
from core.studio4.constraints import validate, limits
from core.uir import llm

SYSTEM = """你是出版与数字创意工作室的内容总监。只输出一个有效 JSON 对象，不要 Markdown。
尊重原始语言、指定文案和品牌名。提供可以直接发布的具体内容，不写创作建议、占位符和模板说明。
不虚构事实、出处或业绩。没有依据的数字写明是假设或目标。基础字段 title (短标题，16字以内)、
summary (成品副标题，38字以内)、colors (四个 #RRGGBB，依次为深色、强调色、浅色和接近白色的纸张色)。"""
PAGES = """增加 pages 数组，每项为 {"heading":"短标题","lead":"用一句话概括本节","points":["要点","要点","要点"]}。
内容逐节推进，不重复标题，不嵌入列表编号。"""
GEOMETRY = """增加 parts 数组，设计 6 至 32 个可导出的基本几何体组成一件完整作品。每项为
{"shape":"box|sphere|cylinder|cone|torus","size":[宽,高,深],"at":[x,y,z],"rotate":[rx,ry,rz],"color":"#RRGGBB","orbit":0}。
Y朝上，正Z面向镜头，坐标原点在主体中心，整体约6单位高。尺寸为完整包围盒，单位0.02至12，
角度为度。圆柱和圆锥沿Y轴，圆环默认平放。为各部位准确安排相对位置与接触关系。orbit 是绕Y轴的公转角速度，
静止填0，卫星填0.1至0.7，同一部件需同步。"""
SCHEMAS = {
    "slides": PAGES
    + "封面由排版系统生成，不计入数组。若要6页则返回5项。每项的3个要点各36字以内，标题14字以内，lead 46字内。",
    "document": PAGES + "编写4至7节，每节提供3至5条具体可执行的内容，用完整句子，必要时给出判断标准和例子。",
    "brand": PAGES
    + "至少5节。额外返回 logo 字段作为一张正方形品牌标志的专业生图提示词，明确形态、颜色与字标。手册须引用相同的色值。",
    "video": """增加 seconds 字段为总秒数4到30，以用户要求为准。增加 frames 数组，3至8幕。
每幕包含 heading (主字幕，16个字以内)，lead (副字幕，32个字以内)，shape (取波浪、日出、光环、花瓣之一)。
严格遵守用户指定的幕数、顺序和信息，避免重复。""",
    "audio": """增加 speech 字段，只包含要朗读的台词，不放音乐提示、括号或说话人名字。指定逐字朗读时原样保留，否则按要求撰写，长度1000字以内。
另加 language (zh 或 en) 和 rate (每分钟120到230字)。""",
    "model": GEOMETRY,
    "webgl": GEOMETRY
    + "至少一个组件有明确运动，合理安排远近。粒子星系或流动波场等场景还可加 particles 字段为 stars、wave、galaxy 或 none。",
}


def clean(text, cap=400):
    if not isinstance(text, str):
        return ""
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", text).strip()[:cap]


def color(s, fallback):
    return s if isinstance(s, str) and re.fullmatch("#[0-9a-fA-F]{6}", s) else fallback


def vec(value, low, high):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("几何参数应为三维坐标")
    if not all(isinstance(v, (float, int)) and math.isfinite(v) and low <= v <= high for v in value):
        raise ValueError("三维参数超出可用范围")
    return value


def parse(raw, job):
    k = job["type"]
    if not isinstance(raw, dict) or not clean(raw.get("title")):
        raise ValueError("缺少作品标题")
    colors = job["colors"] or raw.get("colors")
    colors = colors if isinstance(colors, list) and len(colors) == 4 else PALETTES["mint"]
    colors = [color(c, f) for c, f in zip(colors, PALETTES["mint"])]
    if sum(bytes.fromhex(colors[0][1:])) > 433 or sum(bytes.fromhex(colors[3][1:])) < 600:
        colors = PALETTES["mint"]
    doc = dict(title=clean(raw["title"], 80), summary=clean(raw.get("summary"), 170), colors=colors)
    if k in ("document", "brand", "slides", "video"):
        key = "frames" if k == "video" else "pages"
        pages = raw.get(key)
        if not isinstance(pages, list) or not 2 <= len(pages) <= (8 if k == "video" else 24):
            raise ValueError("缺少足够的章节或分镜")
        doc[key] = []
        for page in pages:
            if not isinstance(page, dict) or not clean(page.get("heading")):
                raise ValueError("章节缺少标题")
            entry = dict(heading=clean(page["heading"], 82), lead=clean(page.get("lead"), 240))
            if k != "video":
                points = page.get("points")
                if not isinstance(points, list) or not 1 <= len(points) <= (4 if k == "slides" else 9):
                    raise ValueError("请按每页三个要点组织内容")
                entry["points"] = [clean(p) for p in points]
                if not all(entry["points"]):
                    raise ValueError("内容要点必须为完整字符串")
            else:
                entry["shape"] = clean(page.get("shape"), 8)
            doc[key].append(entry)
        if k == "video":
            doc["seconds"] = min(30, max(4, int(raw.get("seconds") or 12)))
        if k == "brand":
            doc["logo"] = clean(raw.get("logo"), 1500)
            if not doc["logo"]:
                raise ValueError("缺少标志提示词")
    elif k == "audio":
        speech = clean(raw.get("speech"), 4000)
        if not speech:
            raise ValueError("缺少朗读台词")
        doc.update(
            speech=speech,
            language="en" if raw.get("language") == "en" else "zh",
            rate=min(230, max(120, int(raw.get("rate") or 170))),
        )
    else:
        if not isinstance(raw.get("parts"), list) or not 2 <= len(raw["parts"]) <= 64:
            raise ValueError("需要 2 到 64 个三维部件")
        parts = []
        for part in raw["parts"]:
            shape = part["shape"]
            if shape not in ("box", "sphere", "cylinder", "cone", "torus"):
                raise ValueError("不支持的几何体，请只选用给定类型")
            parts.append(
                dict(
                    shape=shape,
                    size=vec(part["size"], 0.005, 100),
                    at=vec(part["at"], -100, 100),
                    rotate=vec(part.get("rotate", [0, 0, 0]), -720, 720),
                    color=color(part.get("color"), colors[1]),
                    orbit=min(2, max(-2, float(part.get("orbit") or 0))) if k == "webgl" else 0,
                )
            )
        if k == "model":
            for i, inner in enumerate(parts):
                for outer in parts:
                    if (
                        inner is outer
                        or outer["shape"] != "box"
                        or any(outer["rotate"])
                        or any(inner["rotate"])
                    ):
                        continue
                    if all(
                        abs(a - b) * 2 + w <= h + 1e-6
                        for a, b, w, h in zip(inner["at"], outer["at"], inner["size"], outer["size"])
                    ):
                        raise ValueError(
                            f"第 {i + 1} 个部件被长方体完全包裹。重新安排各部件坐标与尺寸，确保露出主体"
                        )
        doc.update(parts=parts, particles=clean(raw.get("particles"), 10))
    validate(job, doc)
    scene = job.get("scene", "")
    if k in ("slides", "document", "brand"):
        from core.studio4.constraints import _count, _NUMBER

        for page in doc["pages"]:
            for term in ("任务", "步骤", "练习", "要点", "问题", "例题"):
                stated = re.search(_NUMBER + r"(?:个|道|条|项)小?" + term, page["lead"])
                labels = [m[1] for t in page["points"] if (m := re.match(term + _NUMBER + "[、.：: ]", t))]
                if stated and labels and _count(stated) != len(set(labels)):
                    raise ValueError(f"章节「{page['heading']}」导语中{term}数量与编号不符，请按实际内容调整")
    if k == "slides" and "假设" in job.get("description", ""):
        for number, page in enumerate(doc["pages"], 2):
            copy = " ".join([page["heading"], page["lead"], *page["points"]])
            if re.search(r"[0-9]", copy) and not re.search(r"假设|示例|模拟", copy):
                raise ValueError(f"第 {number} 页数字的假设属性未交代，请在该页明确标注")
    if scene == "课程讲义":
        labels = [p["heading"] for p in doc["pages"]]
        if len(labels) != 5 or any(
            term not in h for h, term in zip(labels, ("概念", "例题", "练习", "解答", "拓展"))
        ):
            raise ValueError("依次安排概念、例题、练习、解答、课后拓展五节，标题含对应词")
    if k == "webgl":
        doc["scene"] = scene
        particles = {"粒子星系": "galaxy", "流动波场": "wave", "音波可视化": "wave"}.get(scene)
        if particles:
            doc["particles"] = particles
        if scene == "交互展厅":
            for part in doc["parts"]:
                x, y, z = part["at"]
                w, h, d = part["size"]
                if part["shape"] == "box" and w >= 4 and h >= 2 and z >= 0:
                    raise ValueError("前方有遮住展品的墙，保持正 Z 与上方完全开放。")
    return doc


def author(cfg, job, deadline):
    instruction = SYSTEM + "\n" + SCHEMAS[job["type"]]
    extra = {
        "课程讲义": "恰好五章，标题依次含概念、例题、练习、解答、拓展，围绕同一知识点，给出具体例子。",
        "产品解说": "若主题是展览开幕，从欢迎听众来参加开幕活动说起，再从听众遇到的具体问题出发。以主题相关的具体产品为主角，例如自助语音导览器。明确拿取、操作与听众获得的结果，不要只描述参观顺序。",
        "广播通知": "未提供联系方式时不要捏造电话号码。给出场内可以实际找到的咨询位置及人员，如入口服务台的值班人员。",
        "交互展厅": "开放式展厅。镜头在正Z略偏右上。地台高度小于0.2，后墙仅一面，位于负Z，正面和屋顶无遮挡。展品与墙有明显明暗、色温差。",
        "粒子星系": "场景会自动叠加大范围明亮螺旋星云，你只需要放置体积很小的核心星和疏落的伴星。不要遮挡旋臂，不要放底座、外环或实心地面。",
        "流动波场": "系统以动态粒子绘制完整波场，Y=0为波场中心。只构建极细的参考线和边界刻度，保留空旷的中央区域。",
    }
    instruction += "\n" + extra.get(job.get("scene"), "")
    if job["type"] == "slides" and "假设" in job.get("description", ""):
        instruction += "凡是含有数量的页面，均在页内注明假设属性，不能只在首尾声明。"
    if job["type"] == "model":
        instruction += "\n以包围盒计算相邻部件的位置，部件只在连接处少量交叠，避免遮住细节或埋入主体。"
        if "机器人" in job["description"]:
            instruction += "全身构图，默认只有一张脸、一双眼睛。分配头、躯干、外露的双腿和双脚各自的纵向区间。双脚踩在底座上。"
    constraints = limits(job["type"], job["description"])
    if "pages" in constraints:
        instruction += (
            f"\n本次 pages 必须恰好 {constraints['pages']} 项，封面由系统自动添加，第一项直接讲正文。"
        )
    if "speech" in constraints:
        instruction += f"\n台词含标点在 {constraints['speech']} 字以内，建议控制在 {int(constraints['speech'] * 0.8)} 字。"
    if "approx_speech" in constraints:
        instruction += (
            f"\n优先遵守用户的约 {constraints['approx_speech']} 字限制，将开场、动作、结果写成三句短句。"
        )
    correction = ""
    for attempt in range(3):
        with llm_usage.step("创意编排" if not attempt else "校正结构"):
            result = llm.chat_json(
                cfg,
                instruction,
                job["prompt"] + correction,
                max_tokens=6900,
                temperature=0.48,
                thinking=False,
                json_mode=True,
                deadline=min(deadline, time.monotonic() + 100),
            )
        try:
            return parse(result, job)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            correction = "\n上次返回格式无效，请严格核对全部字段：" + str(exc)[:120]
    raise ValueError("未通过交付校验。" + correction.partition("：")[2])


def script_json(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
