"""Replay the standalone Flask template for our own single-page fixtures.

Only the repository's trusted template runs. A different export format or
different server source fails closed, instead of loading Python from a ZIP.
"""

import importlib.util
import re
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZipFile

from cases import serve


def template_for(archive):
    import config
    from core.flask_generator import GENERATED_APP_PY, _api_match_src

    actual = archive.read("clone_site_1/app.py").decode()
    origin = re.search(
        r'^UPSTREAM_ORIGIN = "(http://127[.]0[.]0[.]1:[0-9]{1,5})"',
        actual,
        re.MULTILINE,
    )
    if not origin:
        raise ValueError("Expected loopback fixture")
    trusted = (
        GENERATED_APP_PY.replace("__API_MATCH_SRC__", _api_match_src())
        .replace("# __LOCAL_READER__", "")
        .replace("@@PAGES_JSON@@", '{"/": "index.html"}')
        .replace("@@UPSTREAM_ORIGIN@@", origin[1])
        .replace("@@PROXY_ENABLED@@", "False")
        .replace("@@TASK_ID@@", "1")
        .replace("@@PROXY_CACHE_MAX@@", str(config.PROXY_CACHE_MAX_BYTES))
        .replace(
            "@@PROXY_CONNECT_TIMEOUT@@", str(config.PROXY_FALLBACK_CONNECT_TIMEOUT)
        )
        .replace("@@PROXY_READ_TIMEOUT@@", str(config.PROXY_FALLBACK_READ_TIMEOUT))
    )
    if trusted != actual:
        raise ValueError("Export does not match the repository template")
    return trusted


@contextmanager
def delivery(target):
    if target.suffix != ".zip":
        with serve(target) as url:
            yield url
        return
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        script = root / "app.py"
        with ZipFile(target) as archive:
            script.write_text(template_for(archive))
            for item in archive.infolist():
                relative = item.filename.removeprefix("clone_site_1/")
                if item.is_dir() or not re.fullmatch(
                    r"([a-zA-Z0-9_-]+[.](?:webp|png|avif|gif|jpe?g)|mock_data[.]json|known_dead[.]json|templates/index[.]html|static/(?:[\w-]+/)*[\w.-]+[.](?:css|js|webp|json))",
                    relative,
                ):
                    continue
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(item))
        key = "offline_fixture_" + root.name
        spec = importlib.util.spec_from_file_location(key, script)
        module = importlib.util.module_from_spec(spec)
        sys.modules[key] = module
        try:
            spec.loader.exec_module(module)
            with serve(target, app=module.app) as url:
                yield url
        finally:
            sys.modules.pop(key, None)
