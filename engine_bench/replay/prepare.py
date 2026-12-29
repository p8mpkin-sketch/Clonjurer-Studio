"""Freeze public documentation samples for a local, static, single-page comparison.
Only GET the named page and its same-origin styles, fonts and images. No scripts,
login, outgoing links or form submissions. Do not commit third-party content.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
from playwright.sync_api import sync_playwright

SITES = """
https://docs.python.org/3/
https://docs.djangoproject.com/en/stable/
https://flask.palletsprojects.com/en/stable/
https://jinja.palletsprojects.com/en/stable/
https://click.palletsprojects.com/en/stable/
https://werkzeug.palletsprojects.com/en/stable/
https://requests.readthedocs.io/en/latest/
https://packaging.python.org/en/latest/
https://docs.pytest.org/en/stable/
https://www.sphinx-doc.org/en/master/
https://docs.sqlalchemy.org/en/20/
https://docs.aiohttp.org/en/stable/
https://numpy.org/doc/stable/
https://pandas.pydata.org/docs/
https://pillow.readthedocs.io/en/stable/
https://docs.jupyter.org/en/latest/
https://www.mkdocs.org/
https://www.sqlite.org/index.html
https://www.lua.org/
https://docs.rust-lang.org/book/
https://docs.pydantic.dev/latest/
https://docs.celeryq.dev/en/stable/
https://docs.sympy.org/latest/index.html
https://www.postgresql.org/docs/current/
https://www.gnu.org/software/make/manual/html_node/index.html
https://git-scm.com/docs
https://docs.astral.sh/ruff/
https://www.w3.org/Style/CSS/
https://www.ruby-lang.org/en/documentation/
https://www.perl.org/
""".strip().split()

FREEZE = """names=>{
 const local=url=>names[url.split('#')[0]] || '';
 const styles=[...document.querySelectorAll('style, link[rel~=stylesheet]')].map(e=>
 e.tagName==='STYLE' ? {text:e.textContent} : {url:e.href,media:e.media});
 document.querySelectorAll("script, noscript,link,base,iframe,object,embed,video,audio,source,meta,style,template").forEach(e=>e.remove());
 for(const e of document.querySelectorAll('*')){
  if(e.tagName==='IMG') {
   const file=local(e.currentSrc||e.src);
   e.removeAttribute('srcset');
   if(file)e.src=file;
   else if(!e.src.startsWith('data:'))e.removeAttribute('src');
  }
  for (const a of [...e.attributes]){
    if(a.name==='href'||a.name==='xlink:href'){
       if(!a.value.startsWith('#'))e.setAttribute(a.name,'#');
    }else if(/^on|^action$|^srcdoc$|^formaction$|^ping$|^background$|^srcset$/.test(a.name)
      ||a.name==='src'&&e.tagName!=='IMG')e.removeAttribute(a.name);
  }
  if(e.matches('input,button,textarea,select'))e.disabled=true;
 }
 const meta=document.createElement('meta');meta.charset='utf-8';document.head.prepend(meta);
 for(const style of styles){
   if(style.url&&local(style.url)){
    let l=document.createElement('link');l.rel='stylesheet';l.href=local(style.url);l.media=style.media;document.head.append(l);
   }else if(style.text){let s=document.createElement('style');s.textContent=style.text;document.head.append(s)}
 }
 return '<!doctype html>'+document.documentElement.outerHTML;
}"""


def prepare(browser, url, dest):
    host = urlsplit(url).netloc
    with browser.new_context(
        java_script_enabled=False,
        service_workers="block",
        viewport={"width": 1440, "height": 900},
    ) as context:
        page = context.new_page()

        def handle(route):
            r = route.request
            u = urlsplit(r.url)
            if (
                u.scheme == "https"
                and u.netloc == host
                and r.method == "GET"
                and (
                    r.resource_type in ("image", "stylesheet", "font")
                    or r.resource_type == "document"
                    and r.frame == page.main_frame
                )
            ):
                route.continue_()
            else:
                route.abort()

        responses = []
        page.route("**/*", handle)
        page.on("response", lambda r: responses.append(r))
        main = page.goto(url, timeout=24000, wait_until="domcontentloaded")
        if not main or not main.ok or urlsplit(page.url).netloc != host:
            raise ValueError("page unavailable")
        page.evaluate(
            """()=>document.querySelectorAll("img").forEach(i=>i.loading="eager")"""
        )
        try:
            page.wait_for_load_state("load", timeout=8000)
        except Exception:
            pass
        page.wait_for_timeout(250)
        title = page.title()
        if len(page.locator("body").inner_text().strip()) < 300 or not title:
            raise ValueError("no usable document")
        assets = {}
        for resp in responses:
            if (
                not resp.ok
                or resp.request.resource_type not in ("image", "font", "stylesheet")
                or urlsplit(resp.url).netloc != host
            ):
                continue
            try:
                body = resp.body()
            except Exception:
                continue
            if not body or len(body) > 5000000:
                continue
            ext = Path(urlsplit(resp.url).path).suffix.lower()
            if resp.request.resource_type == "stylesheet":
                ext = ".css"
            if ext not in (
                ".png",
                ".webp",
                ".gif",
                ".jpg",
                ".jpeg",
                ".css",
                ".woff",
                ".woff2",
                ".ttf",
                ".avif",
                ".ico",
                ".otf",
            ):
                continue
            assets[resp.url] = (
                hashlib.sha256(resp.url.encode()).hexdigest()[:16] + ext,
                body,
            )
        names = {k: v[0] for k, v in assets.items()}
        if (
            not any(f.endswith(".css") for f in names.values())
            and not page.locator("style").count()
        ):
            raise ValueError("no styles")

        def css(text, base):
            def replace(m):
                src = m[2].strip()
                if src.startswith(("data:", "#")):
                    return m[0]
                return (
                    'url("'
                    + names.get(urldefrag(urljoin(base, src)).url, "data:,")
                    + '")'
                )

            return re.sub(
                r"""url\(\s*(['"]?)([^)'"]+)\1\s*\)""",
                replace,
                re.sub(r"""@import\s+[^;]+;""", "", text, flags=re.I),
                flags=re.I,
            )

        html = css(page.evaluate(FREEZE, names), page.url)
        data = {"index.html": html.encode()}
        for src, (f, body) in assets.items():
            data[f] = (
                css(body.decode("utf8", "replace"), src).encode()
                if f.endswith(".css")
                else body
            )
        dest.mkdir()
        for f, body in data.items():
            (dest / f).write_bytes(body)
        return dict(
            url=url,
            title=title[:100],
            directory=dest.name,
            files=len(data),
            sha256=hashlib.sha256(b"".join(data[f] for f in sorted(data))).hexdigest(),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    path = args.folder / "manifest.json"
    samples = json.loads(path.read_text()) if path.exists() else []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for url in SITES:
            if len(samples) >= 20:
                break
            if any(item["url"] == url for item in samples):
                continue
            try:
                item = prepare(browser, url, args.folder / f"site{len(samples) + 1:02}")
                samples.append(item)
                path.write_text(json.dumps(samples, indent=2, ensure_ascii=False))
                print(len(samples), url, item["title"][:44], item["files"], flush=True)
            except Exception as e:
                print("skip", url, str(e)[:100], flush=True)
        browser.close()


if __name__ == "__main__":
    main()
