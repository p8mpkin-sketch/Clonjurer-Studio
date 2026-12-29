"""Local, deterministic output choice, shared by the composer and the job API."""

import re
import unicodedata

# A website can feature a poster, or a poster can depict a website.
_SITE = (
    r"网站|网页|官网|落地页|详情页|着陆页|首页|主页|页面|后台|仪表盘|控制台|管理系统|"
    r"编辑器|生成器|模拟器|播放器|计时器|计算器|工具站|展示站|相册应用|在线工具|"
    r"小程序|应用程序|交互原型|表单|前端|界面|商城|\b(?:website|web\s*(?:site|page|app)|"
    r"landing page|dashboard|html5?|react|vue|flutter|app)\b"
)
_ART = (
    r"标志|标识|徽标|商标|图标|头像|吉祥物|插画|插图|海报|壁纸|封面|照片|摄影|"
    r"漫画|水彩|油画|素描|线稿|贴纸|图像|图片|配图|主视觉|宣传画|效果图|设计稿|概念图|"
    r"横幅|绘画|文生图|生图|logo|banner|肖像|风景画|版画|渲染图|商品图|包装设计|"
    r"产品图|静物照|主图|首图|场景图|视觉稿|宣传图|长图|招贴|明信片|绘本|剪贴簿|拼贴画|字标|"
    r"电影感|景深|特写|逆光|广角|微距|水墨|厚涂|像素画|画风|画布|镜头下|\b(?:illustration|icon|poster|portrait|image|"
    r"wallpaper|photo(?:graph)?|artwork|painting|drawing|sticker|cover art|mascot)s?\b"
)
_BEHAVIOR = r"可交互|可点击|能点击|在线预约|购物车|增删改查|登录注册|数据保存|响应式|在线.{1,8}(?:工具|编辑器|生成器)|\binteractive\b"
_DRAW = r"画(?:一[幅张个只]|出|个|幅|张)|绘制|绘一|手绘|拍摄|渲染一|(?:画|生成|做|创作|设计)一[张幅枚]|\b(?:draw|paint|illustrate)\b"
_NEG = r"(?:不要|不需要|不含|无需|禁止|避免|无(?=商标|标志|水印|边框|图标|logo)|\bno |\bwithout )[^，。；,;\n]{0,80}"


def _positive(description: str) -> str:
    s = unicodedata.normalize("NFKC", description).lower().strip()
    return re.sub(_NEG, " ", re.split(r"负面(?:关键词|提示词)|negative prompt", s, maxsplit=1)[0])


def decide(description: str, mode: str = "auto") -> dict:
    if mode not in ("web", "image", "auto"):
        raise ValueError("输出方式仅支持 auto、image 或 web")
    if mode != "auto":
        return {"output": mode, "reason": "手动选择"}
    s = _positive(description)
    # Examples: 为网站设计一张海报, website banner, a mockup of a landing page.
    asset = re.search(
        r"(?:为|给|用于|放在).{0,18}(?:" + _SITE + r").{0,12}(?:绘制|设计|做|生成|画|制作).{0,8}(?:" + _ART + r")"
        r"|(?:" + _SITE + r")(?:的|用的|用|\s)*(?:" + _ART + r")"
        r"|(?:一张|一幅|一枚|a |an )(?:" + _ART + r").{0,16}(?:for|of|用于|放在)"
        r"|(?:页面|网页|网站|界面|ui)(?:的)?(?:截图|设计图|视觉稿|样机)"
        r"|(?:一张|一幅|一枚).{0,14}(?:官网|首页|网页|网站|商城).{0,10}(?:" + _ART + r")",
        s,
    )
    if (
        re.search(_BEHAVIOR, s)
        or re.search(r"(?:可运行|编写|实现|搭建|开发).{0,24}(?:" + _SITE + r")", s)
        or re.search(
            r"(?:build|code|create|make) (?:an? )?(?:website|web ?app|webpage|landing page)\b(?! (?:banner|logo|image|icon|mockup))",
            s,
        )
    ):
        return {"output": "web", "reason": "包含功能或交互要求"}
    if asset and not re.search(r"(?:展示|包含|带有|带|放有).{0,20}(?:" + _ART + r").{0,6}(?:" + _SITE + r")", s):
        return {"output": "image", "reason": "识别为独立视觉素材"}
    if re.search(_SITE, s):
        return {"output": "web", "reason": "识别到网页或应用需求"}
    if re.search(_ART, s) or re.search(_DRAW, s):
        return {"output": "image", "reason": "识别到绘画或视觉设计需求"}
    return {"output": "web", "reason": "未明确要求图片，默认生成网页"}


def background(description: str) -> str:
    """Keep an explicitly described surface in the image, even for logo requests."""
    positive = re.split(r"负面(?:关键词|提示词)|negative prompt", description.lower(), maxsplit=1)[0]
    if re.search(r"不透明|不要透明|非透明|opaque|no transparent background", positive):
        return "opaque"
    if re.search(
        r"透明(?:背?景|底|画布)|去背|无背景|transparent background|transparent png|alpha channel", positive
    ):
        return "transparent"
    if re.search(r"纸上|纸面|纹纸|纸张|纸纹|背景|底色|白底|黑底|on paper|paper texture|background", positive):
        return "opaque"
    return "auto"


def image_plan(description: str, size: str = "auto") -> dict:
    """One plan for preview and execution. Manual canvas choice always wins."""
    s = _positive(description)
    bg = background(description)
    if size == "auto":
        for pattern, value in (
            (r"正方形|方形构图|方图|\bsquare\b|(?<!\d)1\s*[:∶/]\s*1(?!\d)", "1024x1024"),
            (r"竖版|竖构图|竖幅|竖屏|纵向|直幅|portrait format|vertical|(?<!\d)2\s*[:∶/]\s*3(?!\d)", "1024x1536"),
            (r"横版|横构图|横幅|横屏|横向|宽幅|landscape format|horizontal|(?<!\d)3\s*[:∶/]\s*2(?!\d)", "1536x1024"),
        ):
            if re.search(pattern, s):
                size = value
                break
    guides = {}
    if re.search(r"海报|招贴|封面|poster|book cover", s):
        guides["版式"] = "用一个清晰的视觉焦点统领版面，图区与信息区有呼吸感，主次在缩略图中也能分辨。"
    elif re.search(r"标志|标识|徽标|logo|商标|字标|图标|贴纸|sticker|icon\b", s):
        guides["轮廓"] = "确保小尺寸下能读清轮廓，完整保留外缘，避免无意裁切。持物动作自然，物件结构连贯。"
    if re.search(r"剪贴簿|拼贴|scrapbook|collage", s):
        guides["层次"] = "主视觉保持清晰，拼贴元素按前中后景错落排列，装饰避开脸部、关键细节与指定文案。"
    if re.search(r"商品图|产品图|静物|产品摄影|商品摄影|product (photo|shot)|still life", s):
        guides["材质"] = "保持商品比例与结构可信，接触阴影、反射和光源方向一致，材质之间有清楚的细节差异。"
    if re.search(r"留白|预留|negative space|copy space", s):
        guides["留白"] = "让指定的留白区域保持干净，主体、文字和装饰都不侵入，便于后续排版。"
    positive = re.split(r"负面(?:关键词|提示词)|negative prompt", description.lower(), maxsplit=1)[0]
    if (re.search(r"无字|无文[字案]|不要(?:任何|添加)?(?:文字|文案)|\bno text\b|text[ -]free", positive)
            and not re.search(r"(?:标题|竖排|横排|写上|印有|写着|字标|主标).{0,10}[“「『\"]", s)):
        guides["无字"] = "画面不添加文字、数字或伪字形。"
    elif re.search(r"文字|字形|字标|竖排|横排|标题|汉字|日文|写上|印有|写着|主标|lettering|typography", s):
        guides["文字"] = "逐字核对指定文案，遵循字序、方向和位置。保留文字周围的净空，不印出说明文字或引号。"
    if bg == "opaque":
        guides["背景"] = "背景覆盖画面四边，保留指定底色与材质，成图完全不透明。"
    elif bg == "transparent":
        guides["透明底"] = "主体外使用真实透明通道，不绘制棋盘格或底板。"
    extra = "直接输出一张成品。以用户原始要求为准，不添加未要求的文案、签名或样机。"
    prompt = description + "\n\n" + extra + "".join(guides.values())
    return {"size": size, "background": bg, "guides": guides, "prompt": prompt}


def image_prompt(description: str) -> str:
    return image_plan(description)["prompt"]
