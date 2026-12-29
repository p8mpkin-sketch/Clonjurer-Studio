"""Extra browser evidence for generated offline pages. No assumptions about verdicts."""

import re

MEASURE = {"色彩混合器", "路线估算", "模拟实验", "散点关系图"}
TIMER = {"计时器", "番茄专注"}
FORMS = {"日历规划器", "旅行清单", "SaaS官网"}
SCENES = TIMER | MEASURE | FORMS | {"搜索体验", "结算原型"}


def sample(page, scene, snapshot):
    def click(target):
        target.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        target.click(timeout=3000)

    def button(pattern):
        return page.get_by_role("button", name=re.compile(pattern)).first

    def observe(label, delay=420):
        page.wait_for_timeout(delay)
        snapshot(label)

    if scene in TIMER:
        start = button("开始|启动")
        if not start.count():
            return
        click(start)
        observe("启动后", 350)
        observe("继续运行 2.1 秒后", 2100)
        pause = button("暂停")
        if pause.count():
            click(pause)
            observe("暂停后")
    elif scene in MEASURE:
        field = page.locator(
            "input[type=range]:visible,input[inputmode=decimal]:visible,input[type=number]:visible"
        ).first
        if not field.count():
            return
        snapshot("调整前")
        if field.get_attribute("type") == "range":
            field.press(
                "ArrowLeft" if field.input_value() == (field.get_attribute("max") or "100") else "ArrowRight"
            )
        else:
            field.fill("17" if field.input_value() != "17" else "19")
            field.press("Tab")
        observe("更改一个数值后")
        reset = button("复位|重置|恢复默认")
        if reset.count():
            click(reset)
            observe("复位后")
    elif scene == "结算原型":
        for n in range(2):
            choices = page.locator(
                "[role=radio][aria-checked=false]:not([aria-disabled=true]):not(:disabled):visible, "
                "input[type=radio]:not(:checked):not(:disabled):not([aria-disabled=true]):visible"
            )
            if not choices.count():
                break
            click(choices.nth(0 if n == 0 else -1))
            observe(f"调整结算选项 {n + 1} 后")
        confirm = button("确认结算|确认订单|模拟结算")
        if confirm.count():
            click(confirm)
            observe("确认模拟结算后", 350)
            observe("等待结算完成后", 1750)
    elif scene == "搜索体验":
        field = page.locator("input[type=search]:visible,input[placeholder*=搜]:visible").first
        if not field.count():
            return
        hint = field.get_attribute("placeholder") or ""
        example = re.search(r"(?:如[：:]?|例如[：:]?|「|“)([一-龥]{2,6})", hint)
        if not example:
            return
        field.fill(example[1])
        observe("输入界面示例关键词后")
        field.press("Enter")
        observe("提交搜索后")
    elif scene in FORMS:
        submit = button(
            {"日历规划器": "添加|新增安排", "旅行清单": "加入清单|添加物品", "SaaS官网": "提交预约|预约演示"}[
                scene
            ]
        )
        send = page.locator("form button[type=submit]:visible").first
        if not send.count() and scene == "日历规划器":
            add = button("新建|添加|新增")
            if add.count():
                click(add)
                observe("展开新建表单后")
        if not send.count():
            send = submit
        if not send.count():
            return
        form = send.locator("xpath=ancestor::form[1]")
        if not form.count() or form.locator("input[type=password]").count():
            return
        fields = form.locator("input:visible:not([readonly]):not(:disabled)")
        times = iter(["09:00", "10:00"])
        filled = 0
        for field in fields.all()[:6]:
            kind = field.evaluate("e=>e.type")
            hint = field.get_attribute("placeholder") or ""
            if kind == "time" or re.search(r"\d\d[:：]\d\d", hint):
                value = next(times, "")
            elif kind == "email" or (kind == "text" and "@" in hint):
                value = "visitor@example.org"
            elif kind == "text":
                value = {"日历规划器": "参观展馆", "旅行清单": "折叠雨伞", "SaaS官网": "海岸展馆"}[scene]
            else:
                continue
            if value:
                field.fill(value)
                filled += 1
        if not filled:
            return
        for choice in form.locator("select:visible:not(:disabled)").all()[:3]:
            if not choice.input_value() and choice.locator("option").count() > 1:
                choice.select_option(index=1)
        send.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        observe("按表单提示填写虚构数据后", 280)
        click(send)
        observe("提交本地表单后", 1200)
