"""静态比对本项目 Flask 接口和 Vue 调用点。只读代码，不访问服务或工作区。"""
import ast
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs/UI-CONTRACT.md"
VERBS = ('get', 'post', 'put', 'patch', 'delete')


def routes():
    result = {}
    modules = [ROOT / "app.py", ROOT / "core/history.py"]
    for func in (n for f in modules for n in ast.walk(ast.parse(f.read_text(encoding="utf8")))):
        if not isinstance(func, ast.FunctionDef):
            continue
        for dec in func.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                continue
            if dec.func.attr not in VERBS or not dec.args or not isinstance(dec.args[0], ast.Constant):
                continue
            path = dec.args[0].value
            if isinstance(path, str) and path.startswith('/api/'):
                result[dec.func.attr.upper(), path] = func.name
    return result


def paths(expression):
    """解析本项目的字符串拼接、路径参数及同一条件控制的两个地址分支。"""
    expr = ' '.join(expression.split())
    if ' ? ' in expr:
        common = expr.split('(', 1)[0] if '(' in expr.split(' ? ')[0] else ''
        for branch in expr.split(' ? ', 1)[1].rstrip(')').split(' : '):
            yield from paths(common + branch)
        return
    path = ''
    for part in re.split(r'\s*\+\s*', expr):
        if part.startswith("'"):
            literal = part.split("'")[1]
            path += literal.partition('?')[0]
            if '?' in literal:
                break
        elif path.endswith('/'):
            path += '{}'
    if path.startswith('/api/'):
        yield path


def requests_in(file):
    text = file.read_text(encoding="utf8")
    if file.name == 'plans.js':
        path = re.search(r"const path = ('[^']+')", text)[1]
        text = re.sub(r'\bpath\b', path, text)
    # 所有请求参数的首项均为 URL 或条件 URL。使用调用点的方法，不用服务端声明推断。
    for call in re.finditer(r"\b(fetch|apiJson|api)\(\s*((?:[^,;()]|\([^()]*\))+?)(?:,|\))", text):
        kind, expression = call.groups()
        if '/api/' not in expression:
            continue
        opts = text[call.end():].lstrip() if call[0].endswith(',') else ''
        if kind != 'api':
            method = re.match(r'\{\s*method:\s*([^,}]+)', opts)
            opts = method[1] if method else ''
        else:
            opts = opts.split(',', 1)[0].split(')', 1)[0]
        verbs = re.findall(r"'(GET|POST|PATCH|PUT|DELETE)'", opts) or ['GET']
        urls = list(paths(expression))
        if len(verbs) == 1:
            verbs *= len(urls)
        if not urls or len(urls) != len(verbs):
            raise ValueError(f"{file.name} 无法解析 {expression!r}")
        yield from zip(verbs, urls)
    for match in re.finditer(r"""(?:href=|src=)"([^"]*/api/[^"]*)"|(?:\.href = |window\.open\()('/api/[^,;]+)""", text):
        expr = match[1] or match[2]
        if expr.startswith('/api/'):
            expr = repr(expr)
        for path in paths(expr):
            yield 'GET', path
    for path in re.findall(r"\.open\('POST', '(/api/[^']+)'\)", text):
        yield 'POST', path
    # 通过变量构造的流和两类图片地址。
    if file.name == 'studio4.js':
        for route in re.findall(r"s4FileLink\(i,[^{}]+\{return (.+?)\+\(inline", text):
            for path in paths(route):
                yield 'GET', path
    if file.name == 'logs.js':
        yield 'GET', re.search(r"const url = '(/api/[^']+)'", text)[1]
    if file.name == 'shared.js' and "'/api/tasks/' + t.id + '/' + kind" in text:
        for name in ('screenshots', 'thumb'):
            yield 'GET', '/api/tasks/{}/' + name + '/{}'


def matches_path(route, url):
    # 静态段逐字比较，数字参数只接受数字或动态表达式。
    parts = re.split(r"(<[^>]+>)", route)
    pattern = "".join(r"(?:[0-9]+|\{\})" if part.startswith("<int:") else
                      "[^/]+" if part.startswith("<") else re.escape(part) for part in parts)
    return re.fullmatch(pattern, url) is not None


def bindings():
    backend = routes()
    clients = defaultdict(set)
    for directory, ext in [('static/studio', '*.js'), ('static/v2', '*.js'), ('templates', '*.html')]:
        for file in sorted((ROOT / directory).rglob(ext)):
            for method, url in requests_in(file):
                matches = [(verb, path) for verb, path in backend
                           if verb == method and matches_path(path, url)]
                if not matches:
                    raise ValueError(f"{file.name} 无对应接口 {method} {url}")
                # 字面路径优先于动态参数，例如 /users/export 与 /users/<int:user_id>。
                chosen = min(matches, key=lambda item: item[1].count('<'))
                clients[chosen].add(file.relative_to(ROOT).as_posix())
    return backend, clients


# 只有明确说明用途的兼容路由允许没有页面调用点。新增接口须接入页面或注明原因。
INDIRECT = {
    "GET /api/v4/archive": "同步存档兼容接口。工作区使用可跟踪进度的 archive/jobs。",
    "GET /api/v4/docker": "旧容器列表。部署中心使用 docker/summary 和 docker/stats。",
    "GET /api/v4/generate/<int:task_id>/artifact/<int:idx>": "安装包下载别名，与任务结果的 artifact 共用处理函数。",
    "GET /api/v4/links": "旧版扁平列表。短链页按 link-tasks 分组读取。",
    "GET /api/v4/projects/search": "项目页在已加载的项目列表中即时过滤名称和说明。",
    "GET /api/v4/remote/deploys/<int:dep_id>/status": "按需检查远端状态的独立接口。发布页读取部署记录和日志。",
    "GET /api/v4/workspaces": "工作区菜单直接使用 auth/state 返回的空间列表。",
    "POST /api/tasks/<int:task_id>/share": "单独的免登录分享接口，V2 工作台仅提供常规预览。",
    "POST /api/v4/admin/settings/test_ai": "旧版连通测试。模型设置页使用 v4/ai/test。",
    "POST /api/v4/ai/batch_repair": "旧版修复队列。多选修复逐个提交到 playground-repair 并跟踪 jobs。",
    "POST /api/v4/links": "旧版直接生成。短链页使用 link-tasks 创建及重试。",
}


def document():
    backend, clients = bindings()
    exceptions = set(" ".join(key) for key in backend.keys() - clients.keys())
    if exceptions != INDIRECT.keys():
        raise ValueError(f"需要核对未直接接入的接口 {sorted(exceptions ^ INDIRECT.keys())}")
    out = ["# V2 页面与接口对照表", "",
           f"共 {len(backend)} 个 API 方法与路径组合。前端代码直接引用 {len(clients)} 个，其余 {len(exceptions)} 个逐项列在下方。",
           "这是静态调用表，包含模板下载、图片、日志流和后台轮询。请求体与实际响应由回归测试单独检查。",
           "页面入口见 [V2 功能地图](STUDIO.md#功能地图)。修改接口后运行 `python tools/ui_contract.py` 更新本表。",
           "", "## 未直接调用", "", "| 接口 | 使用方式 |", "| --- | --- |"]
    for name, reason in sorted(INDIRECT.items()):
        out.append(f"| `{name}` | {reason} |")
    out.extend(["", "## 直接调用", "", "| 请求 | 前端文件 | 后端函数 |", "| --- | --- | --- |"])
    for key in sorted(clients, key=lambda k: (k[1], k[0])):
        links = "、".join(f"[{path.split('/')[-1]}](../{path})" for path in sorted(clients[key]))
        out.append(f"| `{' '.join(key)}` | {links} | `{backend[key]}` |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    DOCUMENT.write_text(document(), encoding="utf8")
