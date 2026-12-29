"""Trace Flask route templates on a clean disposable project. Never records URLs or request bodies."""

import argparse
import collections
import csv
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ui_contract

ROOT = Path(__file__).resolve().parents[1]
TRACE = """from flask import request_finished
@request_finished.connect_via(app)
def record_method_status(sender,response,**kw):
    rule = request.url_rule
    if rule and rule.rule.startswith("/api/"):
        data=response.get_json(silent=True) if response.is_json and not response.is_streamed else None
        rejected=isinstance(data,dict) and (data.get("ok") is False or bool(data.get("error")))
        with (Path(__file__).parent/(os.environ["VERIFY_GROUP"]+".tsv")).open("a") as record:
            print(request.method, rule.rule, response.status_code, int(rejected), sep=chr(9), file=record)
"""


def collect(base, dst):
    routes, refs = ui_contract.bindings()
    calls = collections.defaultdict(lambda: collections.defaultdict(set))
    good = set()
    for group in ("api", "browser", "localshot", "separate"):
        for line in (base / "coverage" / (group + ".tsv")).read_text().splitlines():
            method, rule, status, rejected = line.split("\t")
            calls[(method, rule)][group].add(int(status))
            if 200 <= int(status) < 300 and rejected == "0":
                good.add((method, rule))
    outside = calls.keys() - routes.keys()
    print("extra", sorted(outside))
    rows = []
    for k in sorted(routes, key=lambda r: (r[1], r[0])):
        log = calls.get(k, {})
        statuses = sorted(set().union(*log.values()))
        result = "成功响应" if k in good else "仅其他状态" if statuses else "本组未观测"
        rows.append(
            [*k, routes[k], "直接" if k in refs else "间接或兼容", result]
            + [
                ", ".join(map(str, sorted(log.get(t, set()))))
                for t in ("api", "browser", "localshot", "separate")
            ]
        )
    with (dst / "api.csv").open("w", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "方法",
                "路由模板",
                "后端函数",
                "前端引用",
                "抽样结果",
                "接口测试状态码",
                "浏览器主流程状态码",
                "截图生成流程状态码",
                "补充实测状态码",
            ]
        )
        w.writerows(rows)
    print("total", len(routes), len(refs))
    print(collections.Counter((x[3], x[4]) for x in rows))
    print("only other", [(x[0], x[1]) for x in rows if x[4] == "仅其他状态"])
    print("unique browser", sum(bool(x[6] or x[7]) for x in rows))
    print(
        "missing sample", [x[0] + " " + x[1] for x in rows if x[4] == "本组未观测"][:12]
    )
    return (
        len(routes) == 148
        and all(x[4] == "成功响应" for x in rows)
        and not outside
        and {" ".join(k) for k in routes.keys() - refs.keys()}
        == ui_contract.INDIRECT.keys()
    )


def verify(root, dst):
    app = root / "coverage"
    app.mkdir()
    for file in ("app.py", "models.py", "config.py", "mypy.ini", "requirements.txt"):
        shutil.copy2(ROOT / file, app / file)
    for name in ("core", "tests", "tools", "templates", "static", "static_vendor"):
        shutil.copytree(
            ROOT / name,
            app / name,
            ignore=shutil.ignore_patterns(".*", "__pycache__", "node_modules"),
        )
    with (app / "app.py").open("a") as module:
        module.write("\n" + TRACE)
    suites = [
        "tests." + f.stem
        for f in sorted((app / "tests").glob("test_*.py"))
        if "import app" in f.read_text() or "from app import" in f.read_text()
    ]
    groups = {
        "api": ["-m", "unittest", "-v", *suites, "tests.test_history"],
        "browser": ["tools/check_studio.py"],
        "localshot": ["tools/check_studio.py", "--local-shot"],
    }

    def run(name):
        path = root / ("trace-" + name)
        path.mkdir(exist_ok=True)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("CLONER_", "OPENAI_", "ANTHROPIC_", "DEEPSEEK_"))
        }
        env.update(
            VERIFY_GROUP=name,
            CLONER_DATA_DIR=str(path),
            CLONER_SECRET_FILE=str(path / ".secret_key"),
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            PYTHONUNBUFFERED="1",
        )
        with (path / "test.log").open("w") as log:
            result = subprocess.run(
                [sys.executable, *groups[name]],
                env=env,
                cwd=app,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
        print(name, result.returncode, flush=True)
        if result.returncode:
            print((path / "test.log").read_text()[-1300:])
        return result.returncode

    groups["separate"] = ["tools/check_release_paths.py"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, groups))
    return not any(results) and collect(root, dst)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        if not verify(Path(tmp), args.out):
            raise SystemExit("Release gate failed")
