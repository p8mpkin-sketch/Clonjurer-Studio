"""Studio generation policy and independent, instrumented browser checks.

The example gallery is never read here. The judge receives the real brief and
browser evidence; the art direction is for writing and repairing only.
"""

from pathlib import Path
import json
import re
import time
import config

from core.uir import codegen
from core.studio4 import flows, composition
from core.studio4.directions import directions

VERSION = "studio-web-4.2"
PLAN_GUIDE = """创作约束与用户原话分开。逐项保留原始内容、数字、颜色、图形和行为，验收动作要具体且可复现，指明输入和可见结果。
给出版式尺寸和栅格。先按 320px 的可用宽度算出最小控件、长标签与留白，再给出 1440px 的构图，切换状态后也要成立。
两个亮点均须深化已有核心体验。禁止添加无关表单、付费、分享、统计、说明页或要求用户未指定的特定实现方法。把关键状态转场和异常恢复设计为真实用户动作。"""
CRAFT = {
    "餐厅菜单": "题图下缘自然衔接第一行菜名，移动端用完整构图的独立 viewBox。店名、菜数、分类各出现一次。菜单详情保留所点菜名、价格和清晰的口味描述，关闭后保持原列表的滚动位置。",
    "预约流程": "不要用容器裁掉主插图。手机为图形保留独立且完整的构图。操作组等高，已选项带缩略图，凭证可读，点击重新选择回到可用首步。选中态即时反馈，在核对页可返回修改。",
    "单位换算器": "在工具收起和软键盘弹出时保持数值、结果与关键图形的空间关联。避免桌面面板上下错位或高度悬殊。单位与数值同一基线，负号和小数位预留空间，宽度优先分给读数。",
    "任务管理": "桌面展开到可舒适阅读的行长，空状态不要制造大量空白。新增行、统计和筛选数即时联动，删除时保留焦点，状态提示只显示一次且不挤走底部操作。输入和任务拥有相同的基线节奏。",
    "分类柱状图": "图标题、总计与图表共用左右边界。让每个数据标签随对应柱体移动，排序过程不隐藏标签。留出最大值上方净空。以实际分类数和容器宽度求每组的中心及可用宽度。轴线收在数据组边界。",
    "记忆翻牌": "仔细核对用户要求的媒介与线条。正面图案彼此可辨，背面纹样不泄露配对。焦点环不被裁切。翻牌正反面不可闪烁或镜像，成功弹层背景完全退出交互。画面边缘图案在断点处整组重排。",
}
ART = """先为具体内容确定一个有辨识度的视觉母题和留白逻辑。让主体承担功能，信息、控件和插画共用栅格。删除无意义的英文小标题、序号和装饰。文字分主次，以实用数据和动作作主角。
按 1440×900、390×844、320×700 三套空间规划。桌面不放大手机壳，采用主次双区或横向展开，多余空间给内容或有意义的图形。手机先放结果和主操作，主按钮可见，控制区不遮挡内容。用 dvh、clamp、minmax(0,1fr)，窄屏重排而非整体缩小。
检查文字真实像素和对比度，正文至少14px，刻度与辅助说明至少12px，点击面至少 40px。完成态与次要信息也应可读。留足长中文、放大数字和多行错误提示的空间。SVG 各零件共享局部坐标，接触面要贴合，文字、刻度不与路径相交。信息图形使用低反光的哑光材质，尊重用户的留白与平涂要求。
ResizeObserver 的观测对象不可由子 SVG 自然高度撑大。容器设置确认过的显式高度与 min-height:0，图形绝对定位 inset:0，按父级内容盒绘制，避免 viewBox 反复改变布局。操作使用原生可聚焦控件，有清晰焦点、按下、选中、完成状态。状态改变有短促反馈，键盘与触控行为一致。只有可操作内容才呈现按钮。请用 data-studio="primary" 标记最主要的可操作控件。"""
RULES = {
    "site": "首屏采用编辑式构图，品牌、核心插图和首个可操作项目同时出现。图形真实连接，主标题、插图、说明分区，避免假照片。分类切换保留位置，详情可返回并恢复焦点。",
    "app": "信息用同一份数据渲染，统计与筛选同步。处理空输入、连续添加、删除、刷新和存储异常。删除、完成、空状态文字须清晰。内容少时通过自然高度、版式细节维持平衡。",
    "live": "建立唯一数值映射，量程只限制图形，不截断实际计算结果。临时非法输入提示并允许下一次恢复。窄屏时仪表与输入、读数和快捷键并排或紧凑重排，图形与刻度不应等比缩小到看不清。",
    "chart": "数据精确，按真实单位和合计关系检查。直接标值，重排时标签与图形同步移动。按容器宽度计算绘图区和轴距，移动端单独计算字体与高度。克制高光，无塑料质感；触摸、悬停、键盘都能读数。",
    "prototype": "桌面把流程和选择区分栏展开，窄屏单列全宽。选择后显示明确选中色、边框与文字，用户确认才进入下一步，不用定时跳转。核对、返回、凭证和重选有明确状态，操作靠近内容。",
    "game": "按宽高共同约束棋盘与牌面，让得分、开始按钮和全部操作区在桌面与手机首屏内。精绘各图形的轮廓和内纹。处理快速连击、锁定、错配、胜利和重开，重开时取消上一轮定时器。",
}
# Stable hooks let the same acceptance harness exercise many generated layouts.
HOOKS = {
    "餐厅菜单": "分类按钮（首项全部）category，菜单中的菜名按钮 dish，详情容器 detail，详情关闭 close。",
    "单位换算器": "输入框 input，纯结果数字 result，按题目顺序的快捷按钮 preset，液柱或示意条 gauge。",
    "任务管理": "输入 input，添加 add，每条行 item，勾选 toggle，删除 delete，筛选 all、todo、done。完成行 aria-checked=true 或含 checked 的复选框。",
    "分类柱状图": "图形中的每根柱 bar (data-value 为原始数值)，排序按钮 sort，恢复 original，若同一个切换按钮则都用 sort。",
    "预约流程": "每个服务 course，每个时段 slot，继续 next，确认 confirm，凭证 receipt，重新开始 reset。选择后由用户点继续，不跳步。",
    "记忆翻牌": "开始 start，卡片 card，匹配成功的卡片加 matched 类，卡片 data-pair 是配对唯一标识，步数 moves，通关面板 finish，再来一局 replay。",
}


COMPOSITION = {
    "餐厅菜单": "卷首水墨插图若含舟、人物和芦苇，全部按一套坐标绘制，人物重心在船舷内，苇叶从茎节点长出。粗细浓淡分层，笔画最细处在手机也有1px。页头控制在窄屏高度的三分之一内。分类实际过滤，菜单一行包含菜名与价格，整行可点。",
    "任务管理": "活页纸用精确对齐的浅色横线、少量真实孔眼与纸边层次。正文和输入基线对齐。完成态深灰字和等宽细划线，删除按钮始终可见。任务不预填假数据，空状态有手绘文具细节和自然的引导语。",
    "单位换算器": "单位紧邻数值，长结果与负值不截断。根据物理量选择图形和合法范围，允许输入临时的负号和小数点。示意图与读数对齐，SVG 显式设置高度，手机刻度字号至少12px，量程外的计算值正常显示。",
    "分类柱状图": "精致报刊数据版式。画布高度与容器协调，删除多余指标与底部留白。背景上直接构图，标签之间有净空，最高值有醒目标注。柱体从基线用关键帧生长550ms，数值始终可见。排序后重新布局，标签绑定每根柱；不以 DOM 顺序代替真实坐标。",
    "预约流程": "选择页、核对页和完成页共享课程与时间的摘要。保留返回修改入口，回到上一页保留选项。凭证用细腻的凹口、虚线与手绘印章，不能遮挡文字。精绘小型工艺插图，选中态显色且有勾。窄屏与桌面均保持操作与内容紧邻。",
    "记忆翻牌": "有明确风格的收藏卡设计。窄屏沿纵向排列标题、紧凑计分区和两列四行或四列两行棋盘，正常文档流，间距12px，不设占位空行或justify-content:space-between。每张牌正面为至少48px的精绘图案，背面有独立纹样。方向键移动焦点，Enter翻牌，R重开。",
}


WORKFLOW_NOTES = {
    "配方计算器": "保留一份不可变的基准配方。份量改变从基准重算，显示时再舍入，表格、合计、图例同源。区分重量和体积。",
    "日历规划器": "把日期、月份和表单开关放在一个状态源里。点日期后应能直接填写内容和时间；新增与编辑共用冲突判断，相邻时段不冲突。月末跨月不跳过月份。",
    "模拟实验": "首帧直接绘制起始模型和参考坐标，复位后也能立即看见实体。按实际容器尺寸与像素比设置画布。改变一个变量时读数和曲线同步更新，避免空图。",
    "客户管理": "窄屏客户列表占满整行，详情单独一屏呈现并可返回。跟进记录按日期排序，下一提醒与客户状态来自同一数据源。",
    "物理弹跳": "开局就画出球、发射方向与目标，标明最短操作。固定物理时间步长，碰撞后校正穿透。点击与空格都可发射，重开清除残留动画。",
    "项目甘特图": "日期轴与任务共用列宽。根据可用宽度减少刻度密度并为标签留出间距，过宽时只允许图表内部滚动。手机上任务名独占一行，不与时间轴抢宽度。",
    "独立博客": "将日期、序号、标题和标签分配独立的实际网格单元，不将正文或元信息绝对定位在图片或标题上。窄屏标签单行放不下时自然换行。",
    "旅行清单": "新增表单使用正常文档流，不覆盖列表或最后一个操作。在选择的分类中新增，完成计数、筛选与状态即时一致。",
    "学习卡片": "卡片正反面在翻转结束时只保留当前一面可见可聚焦，非活动面用 hidden 隐藏。标签和长答案占用独立空间。",
    "结算原型": "小屏选择项和底部金额分组依次排列。确认前展示费用明细，提交有防连点、明确的完成态和返回入口。",
    "内容发布": "保留一条最短的撰写、预览、确认到发布列表路径。用户可以明确看到新增结果并撤回，草稿和已发布内容不能混淆。",
    "招聘站": "岗位列表展开按钮使用 aria-expanded 和 aria-controls 关联有实际内容的区域。点击岗位名或箭头都能看到工作职责、要求和下一步。",
    "SaaS官网": "窄屏让产品实景与预约表单分段，提交按钮紧邻字段。必填、错误、成功三个状态明确，离线演示不得承诺真实发信。",
}


def art_direction(job, alt=False):
    scene = job.get("scene", "")
    parts = [ART, RULES[job["type"]]]
    if scene:
        parts.append(directions()[scene])
    if scene in WORKFLOW_NOTES:
        parts.append("保持原始要求优先，核对以下适用细节。" + WORKFLOW_NOTES[scene])
    if scene in HOOKS:
        parts.append("在符合实际需求的前提下采用这些版式建议：" + COMPOSITION[scene])
        parts.append(CRAFT[scene])
        if scene == "分类柱状图":
            parts.append("用独立 SVG 或 HTML 柱体且每柱标记。排序时柱、标签和数字整组原子换位，用短促的色彩变化提示新序，禁止各组互相穿过或遮住文字。")
        elif scene == "单位换算器" and re.search(
            r"温度计|温度尺|液柱|thermometer", job.get("description", ""), re.I
        ):
            parts.append(
                "温度计的 gauge 放在随读数变化的液柱上。球泡与液柱相切，刻度原点和跨度由实际量程决定。窄屏快捷键文字保持单行。"
            )
        elif scene == "记忆翻牌":
            parts.append(
                "重开直接进入可玩的新局、计步归零。错配时锁定两张牌后自动复位，状态变化用短促翻转和清晰的静态标记反馈。"
            )
        parts.append(
            "在对应的真实可操作元素或读数上使用以下 data-studio 属性值，优先于 primary，仅标注需求已有的功能，不显示属性名。"
            + HOOKS[scene]
        )
    parts.append(
        "构图方向：以精绘标志性图形和大胆的比例建立层次。"
        if alt
        else "构图方向：以字体、材质细节与清晰的操作秩序建立层次。"
    )
    return "\n".join(parts)


def inspect_layout(page):
    return page.evaluate("""() => {
      const seen=e=>{let r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>1&&r.height>1&&s.visibility!=='hidden'&&s.opacity!=='0'};
      const buttons=[...document.querySelectorAll('button,input:not([type=hidden]),select,[role=button]')].filter(seen);
      const clipped=[...document.querySelectorAll('h1,h2,p,label,button,output,li')].filter(e=>seen(e)&&
        e.scrollWidth>e.clientWidth+3&&e.clientWidth&&getComputedStyle(e).overflowX==='hidden').slice(0,4).map(e=>e.innerText.slice(0,30));
      const text=[...document.querySelectorAll('label,button,output,svg text,small')].filter(seen);
      const tiny=text.filter(e=>parseFloat(getComputedStyle(e).fontSize)*(e.getScreenCTM?Math.hypot(e.getScreenCTM()?.a,e.getScreenCTM()?.b):1)<11.8);
      const cramped=[...document.querySelectorAll('h1,h2,h3,p,label,button,td,li')].filter(e=>{
        const s=getComputedStyle(e),r=e.getBoundingClientRect(),em=parseFloat(s.fontSize);
        return seen(e)&&s.writingMode==='horizontal-tb'&&e.innerText.trim().length>=6&&
          r.width<em*3.1&&r.height>em*4;
      }).slice(0,4).map(e=>{
        const p=e.closest('section,article,main,aside,form')||e.parentElement;
        return {text:e.innerText.trim().slice(0,36),width:Math.floor(e.getBoundingClientRect().width),
                container:(p.tagName+'#'+p.id+'.'+p.className).slice(0,100)};
      });
      return {width:innerWidth, overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),clipped,cramped,
        smallLabels:tiny.slice(0,4).map(e=>e.textContent.trim().slice(0,22)),
        smallButtons:buttons.filter(e=>Math.min(e.getBoundingClientRect().width,e.getBoundingClientRect().height)<32).length,
        controls:buttons.length, onScreen:buttons.filter(e=>e.getBoundingClientRect().bottom<=innerHeight).length};
    }""")


def exercise(page, scene, snapshot):
    """Capture visible state changes in a fresh browser, never synthesize evidence."""

    def nodes(tag):
        match = page.locator('[data-studio="' + tag + '"]:visible')
        if tag == "input" and not match.count():
            only = page.locator('input:is([type=text],[type=number],:not([type])):visible:not(:disabled)')
            if only.count() == 1:
                return only
        return match

    def click(tag, index=0):
        nodes(tag).nth(index).click(timeout=1250)
        page.wait_for_timeout(350)

    if scene == "餐厅菜单":
        if nodes("category").count() > 1:
            click("category", 1)
        snapshot("切换分类后")
        click("dish")
        snapshot("分类后查看详情")
        click("close")
        snapshot("关闭详情后")
        click("dish")
        page.keyboard.press("Escape")
        page.wait_for_timeout(360)
        snapshot("重新打开并按 Escape 后")
    elif scene == "单位换算器":
        field = nodes("input").first
        numeric = field.get_attribute("type") == "number"
        for v in ["-40", "25", "100", "120", "200", "" if numeric else "abc"]:
            field.fill(v)
            page.wait_for_timeout(540)
            snapshot("输入 " + v if v else "清空输入")
        for i in range(min(2, nodes("preset").count())):
            click("preset", i)
            page.wait_for_timeout(240)
            snapshot("选择预设 " + str(i+1))
        field.press("ArrowUp")
        page.wait_for_timeout(540)
        snapshot("按方向键 ↑ 后")
    elif scene == "任务管理":
        nodes("input").first.fill("   ")
        nodes("input").first.press("Enter")
        snapshot("空格回车后")
        nodes("input").first.fill("整理资料")
        click("add")
        snapshot("新增记录后")
        click("toggle")
        page.reload(wait_until="domcontentloaded", timeout=3000)
        page.wait_for_timeout(380)
        snapshot("完成后刷新")
        click("done")
        snapshot("筛选完成记录")
        click("delete")
        snapshot("删除后")
        undo = page.get_by_role("button", name=re.compile("撤销|恢复删除"))
        if undo.count():
            undo.first.click()
            page.wait_for_timeout(330)
            snapshot("撤销删除后")
            if nodes("delete").count():
                click("delete")
        page.reload(wait_until="domcontentloaded", timeout=3000)
        page.wait_for_timeout(380)
        snapshot("删除后刷新")
    elif scene == "分类柱状图":
        if nodes("bar").count():
            nodes("bar").first.click()
            page.wait_for_timeout(420)
            snapshot("点选第一项查看读数")
        nodes("sort").first.click()
        page.wait_for_timeout(110)
        snapshot("开始排序后约 110 毫秒")
        page.wait_for_timeout(840)
        snapshot("排序后")
        click("original" if nodes("original").count() else "sort")
        page.wait_for_timeout(580)
        snapshot("再次切换顺序后")
    elif scene == "预约流程":
        for tag in ["course", "slot"]:
            click(tag, -1)
            snapshot("选择服务后" if tag == "course" else "选择时段后")
            if nodes("next").count() and not (tag == "course" and nodes("slot").count()):
                click("next")
        snapshot("核对确认页面")
        click("confirm")
        page.wait_for_timeout(530)
        snapshot("点击确认后")
        if nodes("receipt").count() and page.locator('body[data-composition="booking"]').count():
            page.reload(wait_until="domcontentloaded", timeout=3000)
            page.wait_for_timeout(420)
            snapshot("凭证页刷新后")
            if not nodes("reset").count():
                return
        click("reset")
        snapshot("重新开始后")
    elif scene == "记忆翻牌":
        click("start")
        cards = nodes("card")
        groups = {}
        for i, pair in enumerate(cards.evaluate_all("els=>els.map(e=>e.dataset.pair)")):
            groups.setdefault(pair, []).append(i)
        if not 2 <= len(groups) <= 12 or not all(len(g) == 2 for g in groups.values()):
            return
        first, second = list(groups.values())[:2]
        cards.nth(first[0]).click()
        page.wait_for_timeout(370)
        cards.nth(second[0]).click()
        page.wait_for_timeout(365)
        snapshot("选择两个不同图案后")
        page.wait_for_timeout(915)
        snapshot("等待错配复位后")
        for n, (a, b) in enumerate(groups.values()):
            cards.nth(a).press("Enter")
            page.wait_for_timeout(340)
            if not n:
                snapshot("键盘翻开首张牌")
            cards.nth(b).click()
            page.wait_for_timeout(650)
            if n == 1:
                snapshot("连续配对后")
        snapshot("末组操作后")
        click("replay")
        snapshot("重开后")


class StudioProfile(codegen.Profile):
    polish = True

    def __init__(self, job, planner=None):
        self.job = job
        self.planner = planner
        self.parent = None
        # A compatible component writes its data in a short model call. Avoid
        # waiting for a second full-document draft in the standard mode.
        if job.get("web_quality") == "standard" and composition.choose(job):
            self.drafts = 1
        if job.get("revision_of"):
            self.parent = config.WORKSPACE_ROOT / str(int(job["revision_of"]))
            if not (self.parent / "similarity_detail.json").is_file():
                raise ValueError("精修原稿已不可用")
            self.drafts = 1

    def plan(self, ai_cfg, desc, deadline, usage):
        raw = self.job.get("description") or desc
        if self.parent:
            # Revisions have already been checked against the parent prompt, type,
            # scene and workspace. Don't regenerate a conflicting spec midway.
            try:
                report = json.loads((self.parent / "generate_report.json").read_text())
                call = report["calls"][0]
                if call.get("step") == "plan" and not call.get("error"):
                    return codegen.normalize_plan(report["brief"], raw)
            except (OSError, LookupError, TypeError, ValueError):
                pass
        creative = desc.removeprefix(raw).strip() if desc.startswith(raw) else desc
        if self.job.get("type") == "chart":
            creative += (
                "\n用户在原话中列出的数据就是该图表的数据来源。忠实保留其标签、次序、单位与数值。"
                "只有用户明确要求模拟，或需要你补充虚构数据时才标注示例。"
                "窄屏验收要检查数值是否可读、交互是否可用，按可用宽度自行确定排布。"
            )
        component = composition.choose(self.job)
        if component:
            creative += "\n可用的交互设计方案（用户原话优先，若冲突则另行设计）：" + composition.CAPABILITIES[component]
            creative += (
                "\n验收清单应覆盖用户所有明确要求。已有组件的能力就是本方案的亮点范围。"
                "不要把未选用的可选创意、外观细节或动效写成额外的业务要求。"
                "\n所有用户要求均须独立验收。创意亮点从方案的实用细节中挑选。"
                "用可验证的用户动作与结果描述验收条件。除非原文指定，不要杜撰精确像素、毫秒、日期、"
                "弹层方向、具体文案或只在特定实现中存在的图形。"
                "点击、键盘、输入、排序或翻牌触发的变化属于 interaction，不能归入空闲循环 motion。"
            )
        task = f"用户原话：\n{raw}\n\n制作要求：\n{creative}\n{codegen.quantity_check(raw)}"
        return codegen._json_call(
            self.planner or ai_cfg,
            codegen.PLAN_SYSTEM + "\n" + PLAN_GUIDE,
            task,
            deadline,
            lambda obj: codegen.normalize_plan(obj, raw),
            usage,
            temperature=0.3,
        )

    def improve(self, ai_cfg, desc, brief, deadline, on_delta):
        src = self.parent
        html = (src / "index.html").read_text()
        detail = json.loads((src / "similarity_detail.json").read_text())
        probe = json.loads((src / "gen_probe.json").read_text())
        problems = self.problems(self.defects(probe), detail, probe)
        for device, pairs in (probe.get("overlap") or {}).items():
            if pairs:
                problems.insert(
                    0,
                    f"{device} 检出真实文字碰撞，逐对定位选择器，留足行高与图文间距并在窄屏改为文档流：{str(pairs[:5])[:240]}",
                )
        problems.append(
            "把上一版无法证明的交互与真正的错误区分处理。先读实际事件绑定、校验和状态渲染。对非空有效输入提供可见结果与继续入口，"
            "保留输入为空、冲突和极值的校验。只修正实际缺陷，不要制造预填成功状态。"
        )
        if "ResizeObserver" in html:
            problems.insert(
                0,
                "检查并消除 ResizeObserver 反馈循环：内联图形放入有明确响应式高度的容器，尺寸不允许反向影响父级。重写尺寸变更时避免再次触发自身。",
            )
        problems.insert(
            0,
            "这是对导出作品的精修。先定位评审每一条意见在 DOM 中的具体成因。保留完成度高的图形与交互，解决桌面与手机视口实际发生的问题。按视口计算几何、留白、字号与点击区域，避免只改文案、换配色或使用粗暴缩放。",
        )
        problems.append(
            "图文层级用字距、字号、布局表现。校对长文字、不同状态的净空和可见边界，按钮组等高。行动反馈自然、有方向，按下、焦点、错误、空态、完成态都细致。"
        )
        try:
            return codegen.repair_page(
                ai_cfg, desc, brief, html, problems, deadline, shot=src / "gen_f0.png", on_delta=on_delta
            )
        except codegen.BrokenEdit:
            if deadline - time.monotonic() < codegen.settings.CODE_MIN_REPAIR_LEFT:
                raise
            return codegen.repair_page(
                ai_cfg, desc, brief, html, problems, deadline, shot=src / "gen_f0.png",
                stalled=True, on_delta=on_delta
            )

    def write(self, ai_cfg, desc, brief, deadline, note="", on_delta=None, temperature_bump=0.0):
        if self.parent:
            return self.improve(ai_cfg, desc, brief, deadline, on_delta)
        if not temperature_bump and not note and composition.choose(self.job):
            try:
                return composition.generate(self.job, ai_cfg, deadline, on_delta)
            except (ValueError, TypeError, KeyError):
                # Incompatible content still gets a full, custom implementation.
                pass
        note = note + "\n" + art_direction(self.job, bool(temperature_bump))
        return super().write(ai_cfg, desc, brief, deadline, note, on_delta, temperature_bump)

    def after_probe(self, pool, ws, rep, rdir, log, entry=None):
        html = Path(entry).read_text(encoding="utf8")
        scene = self.job.get("scene", "")
        rep["studio_layout"] = []
        steps = []
        with pool.context(viewport={"width": 320, "height": 700}) as ctx:

            def route(r):
                if r.request.url == "https://studio.invalid/" and r.request.is_navigation_request():
                    r.fulfill(body=html, content_type="text/html; charset=utf-8")
                else:
                    r.abort()

            ctx.route("**/*", route)
            if hasattr(ctx, "route_web_socket"):
                ctx.route_web_socket("**/*", lambda ws: ws.close())
            page = ctx.new_page()
            page.on("pageerror", lambda exc: rep.setdefault("errors", []).append(str(exc)[:240]))
            page.set_default_timeout(1500)
            page.goto("https://studio.invalid/", wait_until="domcontentloaded", timeout=5000)
            for w, h in [(320, 700), (1280, 800), (390, 844)]:
                page.set_viewport_size(dict(width=w, height=h))
                page.wait_for_timeout(220)
                rep["studio_layout"].append(inspect_layout(page))
            if "ResizeObserver" in html:
                heights = []
                for _ in range(4):
                    heights.append(page.evaluate("document.documentElement.scrollHeight"))
                    page.wait_for_timeout(230)
                if all(b > a for a, b in zip(heights, heights[1:])) and heights[-1] - heights[0] > 24:
                    rep["unstable_height"] = heights
            rep["studio_trace"] = []

            def snap(label):
                key = "flow" + str(len(steps))
                trace = page.evaluate("""() => {
                  const visible=e=>e.getClientRects().length&&e.checkVisibility({opacityProperty:true,visibilityProperty:true});
                  const fields=Array.from(document.querySelectorAll('[data-studio]')).filter(visible);
                  const results=fields.filter(e=>['result','receipt','moves','detail','finish','item'].includes(e.dataset.studio));
                  const bars=fields.filter(e=>e.dataset.studio==='bar').sort((a,b)=>a.getBoundingClientRect().left-b.getBoundingClientRect().left);
                    const gauge=fields.find(e=>e.dataset.studio==='gauge');
                    const input=fields.find(e=>e.matches('input:not([type=password])'));
                    const cards=fields.filter(e=>e.dataset.studio==='card');
                    const status=document.querySelector('[role=status]');
                    return {visible:[...new Set(fields.map(e=>e.dataset.studio))].slice(0,20),
                    focus:document.activeElement?.dataset?.studio,
                    focusCard:cards.length?cards.indexOf(document.activeElement)+1:undefined,
                    revealed:cards.map((e,i)=>e.classList.contains('up')?i+1:0).filter(Boolean),
                    status:status&&visible(status)?status.innerText.slice(0,68):undefined,
                    activeAnimations:document.getAnimations().filter(a=>a.playState==='running').length,
                    readout:document.querySelector('output')?.innerText.slice(0,72),
                    input:input?.value?.slice(0,40),gaugeHeight:gauge?Math.round(gauge.getBoundingClientRect().height*10)/10:undefined,
                    results:results.map(e=>(e.innerText||e.textContent).trim().slice(0,60)).slice(0,6),
                    bars:bars.map(e=>e.dataset.value).slice(0,25),
                    barX:bars.map(e=>Math.round(e.getBoundingClientRect().x)).slice(0,25),
                    documentHeight:document.documentElement.scrollHeight,
                    matched:document.querySelectorAll('[data-studio="card"].matched').length,
                    arcOffsets:Array.from(document.querySelectorAll('svg [stroke-dashoffset]')).filter(visible).slice(0,6).map(e=>getComputedStyle(e).strokeDashoffset)};
                }""")
                rep["studio_trace"].append({"action": label, **{
                    k: v for k, v in trace.items() if v not in ([], None, "")
                }})
                path = rdir / (key + ".png")
                page.screenshot(path=str(path), timeout=2400)
                rep["shots"][key] = str(path)
                steps.append(dict(key=key, label=label))

            if scene in flows.SCENES or (scene in HOOKS and "data-studio" in html):
                try:
                    if scene in flows.SCENES:
                        flows.sample(page, scene, snap)
                    else:
                        exercise(page, scene, snap)
                except Exception as exc:
                    rep["flow_incomplete"] = str(exc).splitlines()[0][:120]
                    log("PROBE", "生成页操作复测中断 " + rep["flow_incomplete"])
            if steps:
                if len(steps) > 4:
                    steps = [steps[0], steps[len(steps) // 2], steps[-2], steps[-1]]
                rep["steps"] = (steps + rep.get("steps", []))[:4]

    def defects(self, rep):
        defects = super().defects(rep)
        for device in rep.get("studio_layout", []):
            if device.get("cramped"):
                defects.append(
                    f'{device["width"]}px 下横排文字被挤成竖列。将对应分栏改成单列，'
                    f'逐项核对 {str(device["cramped"])[:360]}'
                )
        if rep.get("unstable_height"):
            defects.append(
                "手机页面空闲时高度持续增长 "
                + str(rep["unstable_height"])
                + "。修复 ResizeObserver 布局循环，在固定尺寸容器绝对定位 SVG。"
            )
        return defects + [
            f"{x['width']}px 视口横向溢出 {x['overflow']}px"
            for x in rep.get("studio_layout", [])
            if x["overflow"] > 2
        ]

    def problems(self, defects, detail, rep):
        notes = super().problems(defects, detail, rep)
        for x in rep.get("studio_layout", []):
            issues = []
            if x["clipped"]:
                issues.append("文字裁切 " + str(x["clipped"]))
            if x["smallLabels"]:
                issues.append("小字 " + str(x["smallLabels"]))
            if x["smallButtons"]:
                issues.append("小于32px的触控目标 " + str(x["smallButtons"]))
            if x["controls"] and not x["onScreen"]:
                issues.append("主操作全部在首屏之外")
            if issues:
                notes.append(str(x["width"]) + "px 实测 " + "，".join(issues))
        if detail.get("design_comment"):
            notes.append("保留已获肯定的视觉细节，逐项落实评审中指出的欠缺：" + detail["design_comment"])
        if rep.get("flow_incomplete"):
            notes.append("交互复现中断，核对状态变化和控件可见性 " + rep["flow_incomplete"])
        if rep.get("studio_trace"):
            notes.append(
                "实测交互轨迹，逐项排查失效或溢出的状态："
                + codegen._trace_digest(rep["studio_trace"], 2200)
            )
        return notes + [art_direction(self.job), "保留可访问名称和 data-studio 交互标记。"]
