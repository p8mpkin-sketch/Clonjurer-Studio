"""Package only application files, optionally collapsing the JS module graph for production."""

import gzip
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


def inputs():
    roots = (
        "app.py",
        "config.py",
        "models.py",
        "requirements.txt",
        "tools/studio4_sound.py",
        "core",
        "static_vendor",
        "static",
        "templates",
    )
    for name in roots:
        root = Path(name)
        for f in sorted(root.rglob("*")) if root.is_dir() else [root]:
            if (
                f.is_symlink()
                or not f.is_file()
                or any(p.startswith(".") or p == "__pycache__" for p in f.parts)
            ):
                continue
            if f.suffix.lower() in (".pyc", ".pem", ".key", ".db", ".sqlite"):
                continue
            yield f


def add(t, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    t.addfile(info, io.BytesIO(data))


def build(out):
    dest = out / "platform.tar.gz"
    esbuild = os.getenv("ESBUILD") or shutil.which("esbuild")
    bundle = None
    if esbuild:
        bundle = subprocess.check_output(
            [
                esbuild,
                "static/v2/main.js",
                "--bundle",
                "--format=esm",
                "--minify",
                "--target=es2022",
            ]
        )
    with (
        dest.open("wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as g,
        tarfile.open(mode="w|", fileobj=g) as t,
    ):
        if bundle:
            asset = "static/v2/app-" + hashlib.sha256(bundle).hexdigest()[:16] + ".js"
            add(t, asset, bundle)
        for f in inputs():
            data = f.read_bytes()
            if bundle and f.as_posix() == "templates/index.html":
                data = data.replace(b"/static/v2/main.js", ("/" + asset).encode())
            add(t, f.as_posix(), data)
    (out / "platform.sha256").write_text(
        hashlib.sha256(dest.read_bytes()).hexdigest() + "  platform.tar.gz\n"
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
