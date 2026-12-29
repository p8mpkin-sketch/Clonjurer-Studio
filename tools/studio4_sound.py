"""Local Sound relay. Only accept originals returned by Sound for the exact pending request."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from core.studio4.professional import private_dir, _save


def register(task, args, wav, dat, receipt):
    work = private_dir("sound", task)
    path = work / "request.json"
    if not path.exists() or json.loads(path.read_text()) != json.loads(args.read_text()):
        raise ValueError("回执与生成请求不一致")
    if not re.fullmatch(r"audiogen_[a-zA-Z0-9_-]{1,100}", receipt):
        raise ValueError("无效 Sound 回执")
    result = work / "result.json"
    if result.exists():
        raise ValueError("已导入此任务，禁止覆盖")
    if wav.stem != dat.stem or wav.suffix != ".wav" or dat.suffix != ".dat":
        raise ValueError("请使用同一条 Sound 生成记录中的文件对")
    meta = {"task_id": receipt, "request_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    for src, name, limit in [(wav, "music.wav", 116000000), (dat, "music.dat", 10485760)]:
        if not src.is_file() or not 0 < src.stat().st_size <= limit:
            raise ValueError("Sound 文件大小异常")
        shutil.copyfile(src, work / name)
        meta[name] = hashlib.sha256((work / name).read_bytes()).hexdigest()
    _save(result, meta)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task", type=int)
    cli.add_argument("args", type=Path)
    cli.add_argument("wav", type=Path)
    cli.add_argument("dat", type=Path)
    cli.add_argument("receipt")
    register(**vars(cli.parse_args()))
