"""Server-owned catalog and reproducible project planning. Never charge for a preview."""

import hashlib
import json
import re
import shutil
from importlib.util import find_spec

from core.studio4.constraints import limits
from core.studio4 import professional
from core.studio4.directions import directions
from core.uir import images, intent, llm

# Each item is a concrete creative direction. Stable IDs survive reordering of the gallery.
TYPES = {
    "image": (
        "图像",
        "PNG",
        "品牌标志 人像摄影 商业静物 中文海报 绘本插画 角色设定 包装效果图 官网横幅 杂志封面 社交配图 建筑表现 透明贴纸",
    ),
    "site": (
        "网站",
        "HTML",
        "企业官网 品牌落地页 电商首页 设计师作品集 展览专题 餐厅菜单 产品发布 招聘站 课程介绍 SaaS官网 独立博客 旅行指南",
    ),
    "prototype": (
        "产品原型",
        "交互 HTML",
        "移动端原型 下单流程 预约流程 登录原型 搜索体验 结算原型 注册引导 地图选址 消息中心 内容发布 会员中心 工单处理",
    ),
    "live": (
        "实时工具",
        "交互 HTML",
        "配方计算器 预算计算器 时间转换器 单位换算器 色彩混合器 排版实验室 路线估算 模拟实验 计时器 日历规划器 概率模拟 参数调节器",
    ),
    "app": (
        "应用程序",
        "本地 Web 应用",
        "任务管理 习惯打卡 个人记账 读书笔记 客户管理 库存管理 排班助手 番茄专注 旅行清单 灵感收藏 学习卡片 项目看板",
    ),
    "chart": (
        "数据可视化",
        "交互图表",
        "趋势折线图 分类柱状图 份额环形图 项目甘特图 数据大屏 转化漏斗 月度热力图 对比雷达图 散点关系图 财务看板 进度仪表盘 数据故事",
    ),
    "game": (
        "游戏",
        "HTML 游戏",
        "记忆翻牌 数字拼图 节奏点击 迷宫寻路 反应训练 单词接龙 颜色匹配 星空探索 躲避障碍 物理弹跳 图形推理 棋盘策略",
    ),
    "slides": (
        "幻灯片",
        "PPTX · PDF",
        "融资路演 产品提案 年度汇报 商业计划书 培训课件 项目复盘 品牌发布 设计评审 市场分析 技术分享 招商演示 研究答辩",
    ),
    "document": (
        "文档",
        "DOCX · PDF",
        "产品需求 技术方案 项目计划 白皮书 调研报告 使用手册 会议纪要 运营方案 课程讲义 采访提纲 活动策划 入职指南",
    ),
    "brand": (
        "品牌设计",
        "标志 PNG · 品牌手册",
        "品牌视觉系统 标志规范 配色指南 字体规范 门店招牌 餐饮物料 创意周边 品牌故事 品牌定位 社交规范 包装规范 视觉提案",
    ),
    "webgl": (
        "WebGL",
        "实时 3D 场景",
        "粒子星系 交互展厅 流动波场 星球轨道 光影装置 空间雕塑 数字橱窗 动态几何 音波可视化 漂浮岛屿 分子演示 商品旋转台",
    ),
    "audio": (
        "音频",
        "系统语音旁白 WAV",
        "中文旁白 英文旁白 产品解说 播客开场 有声导览 睡前故事 教学朗读 广播通知 品牌宣言 活动预告 冥想引导 城市漫游",
    ),
    "video": (
        "视频",
        "无声动态图形 MP4 · 4–30 秒",
        "广告创意 氛围动效 动画短片 电影叙事 数据动画 解说演示 通用短片 片头片尾 营销短片 市场增长 动态图形 演示短片 产品展示 产品演示 SaaS产品 社交与梗图 社交短视频 特效与奇幻",
    ),
    "model": (
        "3D 模型",
        "几何建模 GLB · 交互预览",
        "低多边形角色 几何建筑 桌面摆件 现代家具 工业零件 太空飞船 机器人模型 交通工具 抽象雕塑 商品外形 游戏道具 微缩景观",
    ),
}
GUIDE = {
    "image": "指定主体、材质与构图，文字逐字核对，完整保留主体。",
    "site": "计算首屏信息层级，突出一个主要操作。所有导航、按钮和表单有真实反馈。",
    "prototype": "可点击的端到端产品原型，至少三个可达状态，能前进、确认、返回和重新开始。桌面自适应分区，移动端充满宽度，避免重复的禁用按钮。",
    "live": "参数改变立即更新数值和图形。正确处理边界值、非法输入、复位和单位。",
    "app": "可离线运行的单页应用，真实执行核心业务，支持新增、修改、删除、筛选和本机持久化。存储不可用时保留内存操作并提示。",
    "chart": "图表应按容器宽高重新排版，窄屏下数据字号至少 13px，避免缩小整个 SVG。按用户的数值绘制 SVG 或 Canvas 图表，保留单位，支持筛选、悬停或点击读数。没有实际数据时清楚标注示例。",
    "game": "原创可玩的单机游戏，有明确目标、开始、计分或进度、结束与重玩。控制面板、开始键和主棋盘在常用视口同时可见，支持键盘和触摸，避免外部素材。",
    "slides": "先给结论，每页一个观点和可讲述的证据。结尾给出具体行动。",
    "document": "按读者和使用情境编排连续章节，覆盖要求、操作步骤、风险与验收。",
    "brand": "构建一套可复用的品牌识别系统，包含标志、品牌主张、色彩、字体、应用和禁用规范。",
    "webgl": "原创三维构图，设计主体、景深与运动方式，支持实时旋转与缩放。",
    "audio": "撰写适合朗读的自然台词，控制句长和停顿，不读舞台提示。",
    "video": "支持横屏、竖屏、方形的无声动态图形，时长 4 至 30 秒。规划短片的开场、核心信息与收尾，分镜字幕精短明确，保持连贯的品牌语言。",
    "model": "设计可由基础几何体组成的原创三维造型，结构可辨识，连接自然，尺度统一。",
}
PATTERNS = {
    "slides": r"幻灯片|演示文稿|路演|pptx?|slide deck|presentation",
    "video": r"视频|短片|动效广告|动态图形|宣传片|分镜|动画片|mp4|video|motion graphics",
    "audio": professional.MUSIC + r"|音频|播客|配音|朗读|语音|旁白|有声|wav\b|podcast|narrat|voiceover",
    "model": r"glb\b|gltf|(?:三维|3d).{0,9}(?:模型|建模)|建模|3d model",
    "webgl": r"webgl|three\.?js|3d场景|三维场景|交互展厅|粒子系统",
    "document": r"文档|白皮书|说明书|报告|使用手册|纪要|docx?|pdf|document|proposal",
    "brand": r"品牌(?:设计|手册|系统|全案|识别|视觉|套装)|整套品牌|视觉识别|\bvi\b|brand (?:kit|identity)",
    "game": r"游戏|闯关|\bgame\b|翻牌|迷宫",
    "prototype": r"原型|交互稿|线框图|prototype|wireframe",
    "chart": r"可视化|图表|数据大屏|数据看板|柱状图|折线图|chart|dashboard",
    "live": r"计算器|模拟器|计时器|转换器|换算|在线工具|实时工具|调节器|calculator|converter",
    "app": r"应用程序|小程序|应用$|管理系统|记账|打卡|待办|\bapp\b|web app|todo",
    "site": r"网站|网页|官网|落地页|website|landing page",
}
WEB = {"site", "prototype", "live", "app", "chart", "game"}
VISUAL = {"image", "brand"}
PALETTES = {
    "mint": ["#123B32", "#148565", "#DDF2E7", "#FAFCF8"],
    "ocean": ["#172F65", "#235BD6", "#DDE9FC", "#FAFAF4"],
    "sunset": ["#48231D", "#D84C29", "#FAD9BA", "#FFFAEE"],
    "iris": ["#35255C", "#7751BC", "#EAE2FD", "#FBF8FD"],
}


def scenarios(kind):
    return TYPES[kind][2].split()


def detect(text):
    s = intent._positive(text)
    for kind, (name, _, _) in TYPES.items():
        if any(s.endswith(t.lower()) for t in [name, *scenarios(kind)]):
            return kind
    if intent.decide(text)["output"] == "image" and re.search(
        r"(?:网站|网页|官网|视频|游戏|播客|文章|app).{0,12}(?:封面|海报|标志|图标|商品图|横幅|配图|截图|设计稿)",
        s,
    ):
        return "image"
    for k, pattern in PATTERNS.items():
        if re.search(pattern, s):
            return k
    for kind in TYPES:
        if any(scene.lower() in s for scene in scenarios(kind)):
            return kind
    return "image" if intent.decide(text)["output"] == "image" else "site"


def auto_types(text):
    # Only multiple explicit deliverables trigger a batch. A feature list inside
    # one artifact ("带搜索和筛选的网站") must stay one request.
    positive = intent._positive(text)
    terms = {
        "image": "海报|标志|插画|照片|图像|logo",
        "site": "网站|网页|落地页|官网",
        "slides": "幻灯片|演示文稿|pptx?",
        "document": "手册|文档|白皮书|报告|指南",
        "brand": "品牌手册|品牌设计|品牌视觉系统",
        "audio": "音频|配音|旁白|播客|音乐|配乐",
        "video": "短片|视频",
        "app": "应用程序|小程序|app",
        "game": "游戏",
        "chart": "可视化|图表",
        "live": "实时工具|计算器|换算器",
        "prototype": "原型",
        "webgl": "webgl",
        "model": "3d ?模型",
    }
    for line in re.split(r"[。；，,;\n]", positive):
        clauses = re.split(r"、|以及|和|与|并附|同时生成|\s*\+\s*", line)
        if len(clauses) < 2:
            continue
        keys = []
        for part in clauses:
            matches = [k for k, pat in terms.items() if re.search(r"(?:" + pat + r")\s*$", part)]
            if matches:
                keys.append("brand" if "brand" in matches else matches[0])
        if len(set(keys)) >= 2:
            return list(dict.fromkeys(keys))
    return [detect(text)]


def capabilities(db):
    cfg = llm.resolve_ai_cfg() or {}
    art = images.provider(db)
    out = []
    for k, (label, fmt, _) in TYPES.items():
        missing = []
        if k not in WEB and k != "image" and not find_spec("core.studio4.engine"):
            missing.append("Studio 渲染组件")
        if k != "image" and not cfg:
            missing.append("文字模型")
        if k in VISUAL and not art.get("api_key"):
            missing.append("生图模型")
        for module in {
            "model": ["trimesh"],
            "webgl": ["trimesh"],
            "brand": ["docx", "pypdf"],
            "document": ["docx", "pypdf"],
            "slides": ["pptx", "pypdf"],
        }.get(k, []):
            if not find_spec(module):
                missing.append(module)
        if k in ("video", "audio"):
            for tool in ("ffmpeg", "ffprobe"):
                if not shutil.which(tool):
                    missing.append(tool)
        if k == "audio" and not (shutil.which("say") or shutil.which("espeak-ng")):
            missing.append("系统语音")
        out.append(
            dict(
                id=k,
                label=label,
                format=fmt,
                scenes=scenarios(k),
                hint=GUIDE[k],
                missing=missing,
                directions={s: directions()[s] for s in scenarios(k)},
            )
        )
    return {
        "types": out,
        "refine_model": professional.setting("STUDIO4_WEB_WRITER"),
        "palettes": PALETTES,
        "model": cfg.get("model", ""),
        "image_model": art["model"],
        "count": sum(len(t["scenes"]) for t in out),
    }


def plan(data, db, workspace_id=None):
    if not isinstance(data, dict) or not isinstance(data.get("description"), str):
        raise ValueError("请输入创作要求")
    text = data["description"].strip()
    if not 1 <= len(text) <= 4000:
        raise ValueError("创作要求应为 1 至 4000 字")
    kinds = data.get("types", [])
    if not isinstance(kinds, list) or not all(isinstance(k, str) and k in TYPES for k in kinds):
        raise ValueError("请选择有效的创作类型")
    kinds = list(dict.fromkeys(kinds)) or auto_types(text)
    routes = data.get("renderers", {})
    if not isinstance(routes, dict) or any(
        k not in professional.LABELS or not isinstance(v, str) or v not in ("auto", "local", "fal", "sound")
        for k, v in routes.items()
    ):
        raise ValueError("请选择有效的生成引擎")
    if "renderer" in data:
        if (
            len(kinds) != 1
            or kinds[0] not in professional.LABELS
            or data["renderer"] not in ("local", "fal", "sound")
        ):
            raise ValueError("单项引擎只适用于音频、视频和三维模型")
        routes = {kinds[0]: data["renderer"]}
    scenes = data.get("scenes", {})
    if not isinstance(scenes, dict) or any(
        k not in TYPES or v not in scenarios(k) for k, v in scenes.items()
    ):
        raise ValueError("场景与创作类型不匹配")
    brand = data.get("brand", "")
    palette = data.get("palette", "auto")
    if (
        not isinstance(brand, str)
        or len(brand) > 60
        or not isinstance(palette, str)
        or palette not in (*PALETTES, "auto")
    ):
        raise ValueError("请检查品牌名与色板")
    if any(k not in kinds for k in scenes):
        raise ValueError("存在未选类型的场景")
    shared = (
        palette
        if palette != "auto"
        else ("mint" if len(kinds) > 1 and not re.search(r"色|#[a-fA-F0-9]{6}", text) else "")
    )
    look = PALETTES.get(shared, [])
    guide = "统一品牌名为「" + brand.strip() + "」。" if brand.strip() else ""
    if look:
        guide += "整套作品统一参考以下主色、强调色、浅色和纸面色：" + "、".join(look) + "。"
    cap = capabilities(db)
    options = {c["id"]: c for c in cap["types"]}
    if data.get("web_quality", "standard") not in ("standard", "refine"):
        raise ValueError("未知网页创作模式")
    jobs = []
    for k in kinds:
        label, fmt, _ = TYPES[k]
        scene = scenes.get(k) or next((s for s in scenarios(k) if s in text), "")
        route = routes.get(k, "auto")
        if route == "auto":
            if k == "audio" and re.search(professional.MUSIC, intent._positive(text), re.I):
                route = "sound"
            elif k in professional.FAL and (
                professional.setting("FAL_KEY") or re.search(r"高精度|\bfal\b|\bVeo\b", text, re.I)
            ):
                route = "fal"
            else:
                route = "local"
        if route != "sound":
            limits(k, text)
        if route != "local":
            opts, fmt, missing = professional.plan(k, route, text, scene, data.get("sound_seconds"))
            missing += [x for x in options[k]["missing"] if x not in ("文字模型", "系统语音")]
            if route == "sound":
                if re.search(r"翻唱|复刻原曲|原版旋律|原曲旋律|照搬旋律|克隆音色", text):
                    raise ValueError("Sound 模式可创作原创器乐，请描述情绪、乐器与节奏")
                prompt = text
            else:
                prompt = professional.art_brief(k, scene, text, guide)
            if k == "model" and len(prompt) > 1024:
                raise ValueError("含场景说明的 fal 三维模型提示词不能超过 1024 字")
            jobs.append(
                dict(
                    type=k,
                    label=label,
                    scene=scene,
                    format=fmt,
                    prompt=prompt,
                    missing=missing,
                    renderer=route,
                    engine=professional.LABELS[k],
                    options=opts,
                )
            )
            continue
        advice = "若不与原始要求冲突，" + directions()[scene] + "。" if scene else ""
        prompt = f"{text}\n\n本次只制作{label}。{('场景为' + scene + '。') if scene else ''}{GUIDE[k]}{advice}{guide}"
        missing = list(options[k]["missing"])
        if k in WEB and data.get("web_quality") == "refine" and not cap["refine_model"]:
            missing.append("精修写作模型 STUDIO4_WEB_WRITER")
        jobs.append(
            dict(
                type=k,
                label=label,
                scene=scene,
                format=fmt,
                prompt=prompt,
                renderer="local",
                missing=missing,
                **(
                    {
                        "web_quality": data.get("web_quality", "standard"),
                        "writer": (
                            cap["refine_model"]
                            if data.get("web_quality") == "refine"
                            else ""
                        )
                        or cap["model"]
                    }
                    if k in WEB
                    else {}
                ),
            )
        )
    if data.get("revision_of") is not None:
        parent_id = data["revision_of"]
        if type(parent_id) is not int or not 0 < parent_id < 2**63 or workspace_id is None:
            raise ValueError("无效原稿")
        parent = db.get_task(parent_id)
        if not parent or parent["workspace_id"] != workspace_id or parent["status"] != "completed":
            raise ValueError("原稿不可用")
        spec = spec_for(json.loads(db.get_batch(parent["batch_id"])["config_json"]), parent)
        prior = spec.get("studio") or {}
        if (
            len(jobs) != 1
            or kinds[0] not in WEB
            or prior.get("type") != kinds[0]
            or prior.get("description") != text
            or prior.get("scene") != jobs[0]["scene"]
        ):
            raise ValueError("原稿与当前要求不同，请按新要求重新创作")
        jobs[0]["revision_of"] = parent_id
    art = images.provider(db)
    cfg = llm.resolve_ai_cfg() or {}
    provider = images.provider_id(art) if VISUAL.intersection(kinds) else ""
    identity = [jobs, cfg.get("base_url"), cap["model"], provider, str(data.get("project_id") or "")]
    digest = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {
        "jobs": jobs,
        "description": text,
        "brand": brand.strip(),
        "palette": palette,
        "colors": look,
        "auto": not data.get("types"),
        "fingerprint": digest,
        "model": cap["model"],
        "image_model": cap["image_model"],
        "images": len(VISUAL.intersection(kinds)),
    }


def batch_spec(project, db):
    art = images.provider(db)
    specs = {}
    items = []
    for job in project["jobs"]:
        key = job["type"]
        target = "html_css" if key in WEB else "image" if key == "image" else "studio"
        prefix = {"html_css": "description", "image": "image", "studio": "studio"}[target]
        name = (project["brand"] or project["description"].split("。")[0])[:26]
        label = (job["scene"] or job["label"]) + " · " + name
        url = f"uir:generate:{prefix}:{key}:{name}"
        spec = {
            "target": target,
            "kind": "description",
            "description": job["prompt"],
            "studio": {**job, **{k: project[k] for k in ("brand", "colors", "palette", "description")}},
            "time_budget": 1800
            if job.get("renderer") == "fal"
            else 600
            if job.get("renderer") == "sound"
            else 420
            if key in WEB
            else 300,
            "max_rounds": 3,
            "route": {"output": key, "reason": "智能判断" if project["auto"] else "手动选择"},
        }
        if key in VISUAL:
            spec.update(
                image_model=art["model"],
                provider_id=images.provider_id(art),
                output="image",
                quality="auto",
                size="auto",
                background="transparent" if job["scene"] == "透明贴纸" else "auto",
            )
        specs[url] = spec
        items.append((url, label))
    return items, {"mode": "generate", "studio_version": 4, "studio_specs": specs}


def spec_for(cfg, task):
    if cfg.get("studio_version") == 4:
        return cfg["studio_specs"][task["target_url"]]
    return cfg.get("gen") or {}
