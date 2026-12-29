"""A second, structured design candidate for compatible briefs.

All user text remains data. Content generation is separate from the offline UI
runtime. The other candidate still has complete freedom to write a custom page.
"""

from html import escape
from pathlib import Path
import json
import math
import re
import time

from core.uir import codegen

ROOT = Path(__file__).parent / "components"
CAPABILITIES = {
    "menu": "横向山水画、舟和苇草，菜名与价格对齐，分类过滤、详情弹窗和焦点恢复。",
    "booking": "课程和时段在同一页选择，下一步核对，确认得到带编号的凭证，允许返回修改和重新选择。",
    "list": "单页活页簿，日期、总数与完成计数，添加、删除、完成、撤销删除，三种筛选和本地保存。",
    "temperature": "摄氏输入、华氏读数和摄氏华氏双刻度液柱。非法输入和超量程有提示，支持方向键和预设温度。",
    "bars": "竖向柱状图、数值直接标注、合计和最高项、整组动画排序、恢复原序、点选分类看占比。",
    "pairs": "海洋线描、键盘翻牌、四对洗牌、错配延时、匹配保留、步数、通关和重玩。",
}
# Reusable capabilities, not a lookup table of sample prompts or exports.
SCHEMAS = {
    "餐厅菜单": (
        "menu",
        r"水墨|江南|小舟|山水|苇草",
        "水墨餐馆菜单。title 仅店名，subtitle 仅菜系或小馆定位。items 为菜品对象数组，每项 name 菜名、category 菜类、price 人民币数字、ingredients 主要食材字符串、taste 简短具体的风味描述。至少八道，三至四个分类。",
    ),
    "预约流程": (
        "booking",
        r"陶艺|陶土|陶瓷|制陶",
        "陶艺预约，title 工作室名称，subtitle 一句自然的课程引言。items 是课程对象数组，每项 name 简短课程名，note 描述实际动作与制品（14字内）。slots 是可选时段中文字符串数组，沿用原话。无需价格和真实支付。",
    ),
    "任务管理": (
        "list",
        r"活页|记事|便签|手账|笔记|清单|待办",
        "可筛选并保存在设备上的待办簿，title 应用名、subtitle 空状态文案、hint 新增输入提示。没有初始任务。",
    ),
    "单位换算器": (
        "temperature",
        r"摄氏|温度尺|温度计",
        "摄氏输入华氏输出的温度仪表，title 产品名、subtitle 简短说明，initial 默认摄氏度数字。items 是预设温度数组，每项 name 中文名称、value 摄氏数字，完整保留用户的预设。",
    ),
    "分类柱状图": (
        "bars",
        r"柱状|柱形|条形",
        "单系列非负数竖向柱状图，可按数值降序或原序排列。title 图表名、subtitle 数据背景（勿虚构年份地点）、unit 单位。items 为按原始顺序的分类对象数组，每项 name（简短分类）、value 数字。给定了具体数据时绝不能改数字。",
    ),
    "记忆翻牌": (
        "pairs",
        r"海洋|海湾|帆船|海星|海边|海底",
        "海洋线描卡片，title 游戏名、subtitle 一句游戏规则。items 为四个不同的图案ID，选择自 shell,fish,star,boat,moon,wave，对应贝壳、小鱼、海星、帆船、月亮、海浪。",
    ),
}


def choose(job):
    rule = SCHEMAS.get(job.get("scene"))
    text = job.get("description", "")
    if (
        not rule
        or not (ROOT / (rule[0] + ".html")).is_file()
        or not re.search(rule[1], text)
        or not re.search(r"[一-龥]", text)
    ):
        return None
    if job.get("brand") or job.get("palette", "auto") != "auto":
        return None
    if re.search(r"英文版|英语版|全英文|暗色|深色|夜间模式|黑底", text):
        return None
    return rule[0]


def validate(kind, obj):
    def string(x):
        return isinstance(x, str) and bool(x.strip()) and len(x) <= 180

    def number(x):
        return type(x) in (int, float) and math.isfinite(x) and abs(x) < 1e9

    def check(ok):
        if not ok:
            raise ValueError("候选构图无法表达此需求")

    check(isinstance(obj, dict) and string(obj.get("title")) and string(obj.get("subtitle")))
    check(obj.get("compatible") is True)
    if kind == "list":
        check(string(obj.get("hint")))
        return obj
    items = obj.get("items")
    check(isinstance(items, list) and 2 <= len(items) <= 50)
    if kind == "pairs":
        check(
            len(items) == 4
            and all(string(x) for x in items)
            and len(set(items)) == 4
            and set(items) <= {"boat", "fish", "star", "shell", "moon", "wave"}
        )
        return obj
    check(all(isinstance(i, dict) and string(i.get("name")) for i in items))
    check(len({i["name"] for i in items}) == len(items))
    if kind == "menu":
        check(
            all(
                number(i.get("price"))
                and i["price"] >= 0
                and all(string(i.get(k)) for k in ("category", "taste", "ingredients"))
                for i in items
            )
        )
        check(len({i["category"] for i in items}) >= 2)
    elif kind == "booking":
        check(all(string(i.get("note")) for i in items))
        check(
            isinstance(obj.get("slots"), list)
            and 2 <= len(obj["slots"]) <= 12
            and all(string(x) for x in obj["slots"])
        )
    elif kind in {"temperature", "bars"}:
        check(all(number(i.get("value")) for i in items))
        if kind == "temperature":
            check(number(obj.get("initial")) and len(items) <= 6)
        else:
            check(string(obj.get("unit")) and len(items) <= 12 and min(i["value"] for i in items) >= 0)
    return obj


def compose(kind, obj):
    if kind not in CAPABILITIES:
        raise ValueError("未知排版组件")
    validate(kind, obj)
    data = (
        json.dumps(obj, ensure_ascii=False, allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    title = escape(obj["title"])
    template = (ROOT / (kind + ".html")).read_text()
    common = (ROOT / "base.css").read_text()
    runtime = (ROOT / "runtime.js").read_text()
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{common}</style></head>
<body data-composition="{kind}"><script type="application/json" id="content">{data}</script>
<script>{runtime}</script>{template}</body></html>"""


def generate(job, cfg, deadline, on_delta):
    start = time.monotonic()
    kind = choose(job)
    usage = {}
    system = """你是网页内容编辑和信息设计师。以下是一个可用的交互组件及其能力描述。依据实际用户原文创作组件所需的数据，不能用其他产品名、增加无关流程或用假数字代替已给数据。所有字段为纯文本或数字，禁止输出 HTML。若其核心能力、语言或风格不符合要求，返回 {"compatible":false}。否则返回一个 JSON 对象，必须有 compatible:true，以及下述字段。遵照要求中的专名、单位和排列顺序，文案准确、简洁。"""
    user = SCHEMAS[job["scene"]][2] + "\n用户原文：\n" + job["description"]
    obj = codegen._json_call(cfg, system, user, deadline, lambda x: x, usage, temperature=0.35)
    html = compose(kind, obj)
    if kind == "bars":
        # Respect ordered datasets supplied verbatim by the user. A hallucinated
        # value or a permutation should force a new implementation.
        sequences = re.findall(r"(?<![\d.])\d+(?:\.\d+)?(?:\s*[,，、]\s*\d+(?:\.\d+)?)+",job["description"])
        if sequences:
            supplied = [float(x.strip()) for x in re.split("[,，、]",max(sequences,key=len))]
            if supplied != [row["value"] for row in obj["items"]]:
                raise ValueError("分类图数值与用户提供的原序列不一致")
    if on_delta:
        on_delta("content", html)
    return html, dict(elapsed=round(time.monotonic() - start, 2), usage=usage)
