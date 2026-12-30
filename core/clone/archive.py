"""Single-page offline-first capture. Keep the standard builder for other jobs."""

import json
import re
import shutil
import tempfile
import time
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from zipfile import ZipFile

from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as BrowserTimeout

from core.clone import chart_state, demo, intro, motion, public_widgets
from core.clone.support import compute_visual_similarity
from core.clone.xyz import LocalTiles


class Incomplete(Exception):
    """No useful offline page was obtained. Retry with the complete builder."""


class NavigationStall(Incomplete):
    """Only a stalled initial GET is worth repeating in a fresh context."""


def eligible(cfg, url):
    return (
        cfg.get("archive_first") is True
        and demo.permitted(cfg, url)
        and not any(
            cfg.get(x)
            for x in (
                "ai_vision_repair",
                "ai_repair",
                "interaction_sim",
                "cookie",
                "bearer",
                "user_agent",
            )
        )
        and cfg.get("device") != "phone"
        and cfg.get("similarity", True)
    )


STABLE = """async options => {
 const budget=options.budget||options, settle=options.settle||175;
 const busy=b=>[...b.querySelectorAll('[aria-busy=true],[role=progressbar]')].some(el=>{
   const r=el.getBoundingClientRect();
   return r.width>0 && r.height>0 && r.bottom>0 && r.top<innerHeight && r.right>0 &&
     r.left<innerWidth && getComputedStyle(el).visibility!=='hidden';
 });
 const begin=performance.now();
 const content=b=>b.querySelector('[data-archive-status]')?b.innerText.replace(/Offline\\s*$/,'').trim():b.innerText.trim();
 const pending=b=> /^(?:(?:please wait|loading|starting|initializing|载入中|加载中|请稍候)[. …!。]*)$/i.test(content(b));
 let previous='', since=begin;
 while(performance.now()-begin < budget) {
   const b=document.body;
   const current=[b?.innerText.length,b?.childElementCount,document.images.length,document.documentElement.scrollHeight].join('/');
   if(current!==previous){previous=current;since=performance.now()}
   if(b && !pending(b) && document.readyState==='complete' && document.fonts.status==='loaded' &&
      performance.now()-since>settle && (content(b)||b.querySelector("canvas,svg")) &&
      !busy(b)) return true;
   await new Promise(resolve=>setTimeout(resolve,60));
 }
 return false;
}"""

# The shared fallback is an inert semantic document. The interactive copy is
# only emitted through the strict local player, never shared with a visitor.
SNAPSHOT = """mapping => {
 const copy=document.documentElement.cloneNode(true);
 const attrs=['src','href','poster','data','srcset','ping','action','formaction','srcdoc','integrity','nonce','autofocus'];
 const policy=document.createElement('meta');
 policy.httpEquiv='Content-Security-Policy';
 policy.content="default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; form-action 'none'; base-uri 'none'";
 const src=document.querySelectorAll('img');
 copy.querySelectorAll('img').forEach((el,i)=>{
   let path=mapping[src[i].currentSrc||src[i].src];
   if(path)el.setAttribute('src',path);else el.removeAttribute('src');
   el.removeAttribute('srcset');
 });
 copy.querySelectorAll('script,noscript,source,iframe,frame,embed,object,base,meta[http-equiv],template,link:not([rel=stylesheet])').forEach(n=>n.remove());
 for (const el of copy.querySelectorAll('*')){
   if(el.tagName==='LINK') {
     let href=mapping[el.href];if(!href){el.remove();continue}el.setAttribute('href',href);
   }
   for(const a of el.getAttributeNames()){
     if((el.tagName==='IMG'&&a==='src')||(el.tagName==='LINK'&&a==='href'))continue;
     if(attrs.includes(a)||a.startsWith('on')||a==='xlink:href')el.removeAttribute(a);
   }
   if(el.matches('input,textarea,select,button')){el.disabled=true;el.removeAttribute("value");}
 }
 copy.querySelector("head").prepend(policy);
 return '<!doctype html>'+copy.outerHTML;
}"""


def static_files(ws, entry, recorded):
    """Only expose static styles and media to the non-interactive reader."""
    paths = {}
    css = []
    with ZipFile(ws / demo.FILE) as z:
        files = json.loads(z.read(demo.INDEX))["files"]
        for url in recorded:
            u = urlsplit(url)
            key = (
                u.path
                if u.netloc == urlsplit(entry).netloc
                else "ext:" + sha256(url.encode()).hexdigest()
            )
            if key not in files:
                continue
            digest, mime = files[key]
            if mime == "text/css":
                kind, ext = "css", "css"
            elif mime in (
                "image/png",
                "image/jpeg",
                "image/webp",
                "image/avif",
                "image/gif",
                "font/woff",
                "font/woff2",
            ):
                kind, ext = (
                    ("fonts" if mime.startswith("font/") else "img"),
                    mime.partition("/")[2],
                )
            else:
                continue
            path = Path("static") / kind / (digest + "." + ext)
            (ws / path).parent.mkdir(parents=True, exist_ok=True)
            if kind == "css":
                css.append((url, path, digest))
            else:
                (ws / path).write_bytes(z.read(digest))
            paths[url] = "/" + str(path)
        for base, path, digest in css:

            def localize(m, base=base):
                raw = m[1].strip(" '\"")
                if raw.startswith(("data:", "#")):
                    return m[0]
                local = paths.get(urljoin(base, raw))
                return 'url("' + local + '")' if local else "url(data:,)"

            styles = z.read(digest).decode("utf-8", "replace")
            (ws / path).write_text(
                re.sub(r"url\(([^)]{1,4096})\)", localize, styles, flags=re.IGNORECASE)
            )
    return paths


SCROLL = """async () => {
      const start=performance.now(), h=innerHeight, root=document.documentElement;
      const ceiling=Math.min(root.scrollHeight+2*h,48*h);
      const cards=document.querySelectorAll('main li,main article,[role=listitem]').length;
      const catalog=cards>=60 && root.scrollHeight>8*h;
      const budget=catalog ? (document.images.length>=40?82:65) : 60;
      const delay=t=>new Promise(r=>setTimeout(r,t));
      // Yield through layout and IntersectionObserver delivery. A timer also
      // bounds the wait when the tab is not painting. Use the full dwell time
      // if the viewport starts changing or images are still loading.
      const paints=()=>new Promise(resolve=>{
        const timer=setTimeout(resolve,budget);
        requestAnimationFrame(()=>requestAnimationFrame(()=>{clearTimeout(timer);resolve()}));
      });
      let dirty=false;
      const observer=new MutationObserver(()=>{dirty=true});
      observer.observe(root,{childList:true,subtree:true,attributes:true,
                             attributeFilter:['src','srcset','sizes']});
      try {
        for(let y=h;y<Math.min(ceiling,root.scrollHeight) && performance.now()-start<(catalog?5400:1450);y+=h) {
          const tick=performance.now();
          dirty=false;
          scrollTo({top:y,behavior:'instant'});
          await paints();
          const loading=dirty || Array.from(document.images).some(img=>{
            if(img.complete) return false;
            const box=img.getBoundingClientRect();
            return box.top<h && box.bottom>0;
          });
          const remaining=(loading || y===h || (catalog && document.images.length>=40) ? budget : 32)-(performance.now()-tick);
          if(remaining>0) await delay(remaining);
        }
      } finally {
        observer.disconnect();
        scrollTo({top:0,behavior:'instant'});
      }
      if (catalog) {
        // Filters can bring any previously off-screen card into the first viewport.
        // Drain existing same-origin thumbnails before snapshotting the response set.
        await delay(200);
      }
      return catalog;
    }"""


def navigate(page, target, budget_ms):
    """Reserve the longer initialization budget for pages that actually respond."""
    start = time.monotonic()
    try:
        response = page.goto(
            target,
            wait_until="commit",
            timeout=min(budget_ms, 6000 if budget_ms <= 12000 else 10000),
        )
    except BrowserTimeout as err:
        raise NavigationStall("等待入口响应超时") from err
    if response and response.ok:
        left = budget_ms - int((time.monotonic() - start) * 1000)
        if left <= 0:
            raise NavigationStall("入口初始化超时")
        try:
            page.wait_for_load_state("domcontentloaded", timeout=left)
        except BrowserTimeout as err:
            raise NavigationStall("入口初始化超时") from err
    return response


def grab(engine, ctx, ws, *, navigation_timeout=12000):
    page = ctx.new_page()
    page.set_default_timeout(8000)
    tiles = LocalTiles()

    def guard(route):
        req = route.request
        u = urlsplit(req.url)
        if u.hostname == tiles.host:
            return tiles.route(route)
        if req.method not in ("GET", "OPTIONS", "HEAD"):
            return route.abort()
        if req.is_navigation_request() and (
            req.frame != page.main_frame or u.netloc != urlsplit(engine._target).netloc
        ):
            return route.abort()
        return route.continue_()

    ctx.route("**/*", guard)
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    cap = demo.Capture(page, engine._target)
    # Hold completed, public script bodies before a duplicate prefetch can evict them.
    bodies = {}
    images = {}
    pending_images = set()
    pending_code = set()
    pending_dicts = set()
    last_module = 0.0

    def watch(req):
        if req.resource_type in ("xhr", "fetch") and req.method == "GET":
            p = urlsplit(req.url)
            if (
                len(pending_dicts) < 32
                and p.netloc == cap.host
                and not p.query
                and demo.static_dictionary(p.path)
            ):
                pending_dicts.add(req)
        if (
            req.resource_type == "image"
            and len(pending_images) < 400
            and (urlsplit(req.url).netloc == cap.host or demo.public_preview(req.url))
        ):
            pending_images.add(req)
        if (
            req.resource_type in ("script", "fetch", "other")
            and len(pending_code) < 350
            and urlsplit(req.url).netloc == cap.host
            and urlsplit(req.url).path.endswith((".js", ".mjs", ".wasm"))
        ):
            pending_code.add(req)

    def settled(req):
        nonlocal last_module
        pending_images.discard(req)
        pending_dicts.discard(req)
        if req in pending_code:
            pending_code.discard(req)
            last_module = time.monotonic()

    def settle_modules(quiet):
        # The last dynamic import can start well after DOMContentLoaded. In
        # particular an editor can show its input before the formatter has loaded.
        until = time.monotonic() + 4
        while time.monotonic() < until and (
            pending_code or pending_dicts or time.monotonic() - last_module < quiet
        ):
            # A completed import needs a quiet interval, not another polling tick.
            left = quiet - (time.monotonic() - last_module)
            page.wait_for_timeout(
                65 if pending_code or pending_dicts else max(1, min(65, left * 1000))
            )

    page.on("request", watch)
    page.on("requestfailed", settled)
    page.on("requestfinished", settled)
    used = 0

    def keep(req):
        nonlocal used
        if len(images) < 4 and public_widgets.card_asset(req):
            images[req.url] = req
        if (
            (
                req.resource_type != "script"
                and not (
                    req.resource_type == "image"
                    and (
                        urlsplit(req.url).netloc == cap.host or req.url in cap.previews
                    )
                )
            )
            or cap.finished.get(req.url) is not req
            or used > demo.LIMIT
            or len(bodies) >= 350
        ):
            return
        with suppress(Error, ValueError):
            res = req.response()
            if res:
                cap.responses[id(req)] = res
            if (
                res
                and res.status == 200
                and 0 <= int(res.headers.get("content-length") or 0) <= demo.SINGLE
            ):
                body = res.body()
                if len(body) <= demo.SINGLE:
                    bodies[id(req)] = body
                    used += len(body)

    page.on("requestfinished", keep)
    t = time.monotonic()
    try:
        res = navigate(page, engine._target, navigation_timeout)
    except Error as err:
        if any(
            reason in str(err)
            for reason in (
                "net::ERR_TIMED_OUT",
                "net::ERR_CONNECTION_CLOSED",
                "net::ERR_CONNECTION_RESET",
            )
        ):
            raise NavigationStall("入口连接中断") from err
        raise
    if not res or not res.ok or "text/html" not in res.headers.get("content-type", ""):
        raise Incomplete("无 HTML 入口")
    doc = res.text()
    if demo.PRIVATE.search(demo.remove_exports(doc)):
        raise Incomplete("不适合公开演示")
    stable = page.evaluate(STABLE, 2700)
    # Some applications load their runtime after load, with no pending DOM mutations.
    loading = r"""() => (!document.body.innerText.trim() && !document.body.querySelector("canvas,svg")) || /^(?:please wait|loading|starting|initializing|载入中|加载中|请稍候)[. …!。]*$/i.test(document.body.innerText.trim())"""
    slow_boot = page.evaluate(loading)
    if slow_boot:
        page.evaluate(STABLE, 5000)
        if page.evaluate(loading):
            raise Incomplete("应用仍在加载")
    editor = page.locator(
        "textarea:visible, [contenteditable=true]:visible, .monaco-editor:visible, .cm-editor:visible"
    ).count()
    settle_modules(0.95 if slow_boot or editor else 0.30)
    if not stable:
        page.wait_for_timeout(80)
    # Allow an above-the-fold deferred embed to fill its reserved space
    # before the reference frame. Do not start a new network request.
    if page.evaluate("""() => [...document.querySelectorAll('script[data-src]:not([src])')].some(n=>{
      const r=n.parentElement?.getBoundingClientRect(); return r?.top>=0 && r.top<innerHeight;
    })"""):
        with suppress(BrowserTimeout):
            page.wait_for_function(
                """()=>![...document.querySelectorAll('script[data-src]:not([src])')].some(n=>{
                const r=n.parentElement?.getBoundingClientRect(); return r?.top>=0 && r.top<innerHeight;
            })""",
                timeout=1400,
            )
        page.wait_for_timeout(280)
    public_widgets.settle_card(page)
    artboard = motion.capture(page, cap.finished)
    if artboard:
        motion.wait_preview(page)
        doc = motion.apply(doc, artboard)
    t = engine._phase("采集-导航", t)
    tiles.locate(page)
    initial_dialog = page.evaluate(intro.OBSERVE)
    doc = chart_state.preserve(page, doc)
    doc = public_widgets.preserve_card(page, doc, images)
    entry = page.url
    text = page.locator("body").inner_text(timeout=4000)
    if not text.strip() and not page.locator("canvas,svg").count():
        raise Incomplete("空白入口")
    (ws / "original_text.txt").write_text(text)
    page.screenshot(
        path=ws / "original_preview.png", animations="disabled", timeout=10000
    )
    engine._set(progress=44, stage="采集资源")
    public_widgets.warm_catalog(
        page,
        (
            bodies[id(r)]
            for url, r in cap.finished.items()
            if id(r) in bodies and urlsplit(url).netloc == cap.host
        ),
        cap.finished,
    )
    # A search widget can defer its public vocabulary until focus. Do not type,
    # submit a query, or activate other inputs.
    page.evaluate("""() => {
      for (const el of Array.from(document.querySelectorAll('input[type=search],input[role=searchbox]')).slice(0,3)){
        if(!el.value && !el.disabled && !el.readOnly && el.getClientRects().length) {
          el.focus({preventScroll:true}); el.blur();
        }
      }
    }""")
    catalog = page.evaluate(SCROLL)
    # Catalog scrolling already drains its queue. Short pages need only
    # the final paint, unless a request is still outstanding.
    if not catalog and (pending_images or pending_code):
        page.wait_for_timeout(180)
    # Off-DOM preloaders do not appear in document.images. Drain the actual
    # request set, not just images already attached to the rendered viewport.
    if catalog:
        deadline = time.monotonic() + 8.0
        while pending_images and time.monotonic() < deadline:
            page.wait_for_timeout(110)
        # A lazy loader can cancel queued cards as they leave the viewport.
        # Only backfill the explicit static alternatives from the same document.
        missing = [
            url
            for path in demo.gallery_paths(doc)
            if (url := "https://" + cap.host + path) not in cap.finished
        ][:144]
        if missing:
            cap.gallery.update(missing)
            page.evaluate(
                """async urls=>{
                const signal=AbortSignal.timeout(4500);
                const workers=Array.from({length:Math.min(urls.length,6)},async ()=>{
                    while(urls.length&&!signal.aborted){
                        try {
                            const r=await fetch(urls.shift(),{mode:'same-origin',credentials:'omit',
                                redirect:'error',referrerPolicy:'no-referrer',signal});
                            if(r.ok&&Number(r.headers.get('content-length'))<=1000000
                                &&r.headers.get('content-type')?.startsWith('image/'))await r.arrayBuffer();
                            else await r.body?.cancel();
                        }catch{}
                    }
                });
                await Promise.all(workers);
            }""",
                missing,
            )
    settle_modules(0.60 if slow_boot or editor else 0.20)
    if any(urlsplit(u).path in demo.FACETS for u in cap.finished):
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline and not demo.FACETS.issubset(
            {urlsplit(u).path for u in cap.finished}
        ):
            page.wait_for_timeout(90)
    t = engine._phase("采集-懒加载滚动", t)
    if urlsplit(entry).path != urlsplit(page.url).path:
        raise Incomplete("采集期间发生跳转")
    count = cap.save(
        ws,
        doc,
        entry,
        harvested=bodies,
        local_tiles=tiles,
        initial_dialog=initial_dialog or page.evaluate(intro.OBSERVE),
    )
    if not count:
        raise Incomplete("无本地脚本")
    paths = static_files(ws, entry, cap.finished)
    inert = page.evaluate(SNAPSHOT, paths)
    (ws / "index.html").write_text(inert)
    engine._phase("归档-资源封装", t)
    return entry, count, sorted(tiles.levels)


def probe(browser, ws, viewport, build=None, local=None):
    """Cold replay of the exact compiled project, including its root redirect."""
    from core.clone.demo_http import compile_local, delivered_browser

    if build is None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "templates").mkdir()
            local = compile_local(ws / demo.FILE, folder)
            (folder / "prototype.json").write_text(
                json.dumps({"local": local, "routes": {"/": "index.html"}})
            )
            return probe(browser, ws, viewport, folder, local)
    with delivered_browser(browser, build, viewport) as (isolated, url):
        page = isolated.new_page()
        page.set_default_timeout(7500)
        res = page.goto(url, wait_until="domcontentloaded", timeout=9500)
        if not res or not res.ok:
            raise Incomplete("回放入口失败")
        original_text = (ws / "original_text.txt").read_text()
        minimum = (
            min(16000, int(len(original_text) * 0.45))
            if len(original_text) > 1500
            else 0
        )
        if local.get("client_boot"):
            # An SSR root initially passes the text threshold and is then
            # replaced by the client router. Wait for the outgoing Suspense
            # boundary to disappear before checking the replacement content.
            with suppress(BrowserTimeout):
                page.wait_for_function(
                    """n=>{
                  const root=document.getElementById('root');
                  return root?.firstElementChild && root.firstChild?.nodeType!==8 &&
                      root.innerText.length>=n;
                }""",
                    arg=minimum,
                    timeout=4000,
                    polling=75,
                )
        # Replaying a local page needs no extra network quiet window.
        # Keep the full live wait for pages with late hydration or dialogs.
        page.evaluate(
            STABLE,
            {
                "budget": 2000,
                "settle": 210
                if local.get("client_boot") or local.get("has_intro")
                else 110,
            },
        )
        if minimum and page.evaluate("n=>document.body.innerText.length<n", minimum):
            with suppress(BrowserTimeout):
                page.wait_for_function(
                    "n=>document.body.innerText.length>=n",
                    arg=minimum,
                    timeout=2500,
                    polling=70,
                )
            page.evaluate(STABLE, 1200)
        if local.get("has_motion"):
            motion.wait_preview(page)
        if local.get("has_intro"):
            with suppress(BrowserTimeout):
                page.wait_for_selector(
                    "dialog[open],[role=dialog][aria-modal=true]", timeout=1250
                )
        text = page.locator("body").inner_text(timeout=3000)
        if page.locator("[data-archive-status]").count():
            text = text.rstrip().removesuffix("Offline").rstrip()
        if (
            "failed to fetch dynamically imported module:" in text.lower()
            and "failed to fetch dynamically imported module:"
            not in original_text.lower()
        ):
            raise Incomplete("缺少交互运行模块")
        (ws / "cloned_text.txt").write_text(text)
        page.screenshot(
            path=ws / "cloned_preview.png", animations="disabled", timeout=9500
        )
        if (
            len(text.strip()) < 12
            and not page.locator("canvas,svg,button,[role=button]").count()
        ):
            raise Incomplete("回放空白")
    report = compute_visual_similarity(
        ws / "original_preview.png", ws / "cloned_preview.png"
    )
    if report["score"] < 65:
        raise Incomplete("首屏未通过归档验证")
    return report


def attempt(engine, origin, viewport):
    from core.flask_generator import generate_project

    if not eligible(engine.cfg, engine._target):
        return None
    size = {k: viewport[k] for k in ("width", "height")}
    try:
        with tempfile.TemporaryDirectory(
            dir=engine.ws.parent, prefix=".archive-"
        ) as tmp:
            ws = Path(tmp)
            for retry in (False, True):
                with engine.pool.context(
                    viewport=size, service_workers="block", accept_downloads=False
                ) as ctx:
                    try:
                        entry, n, levels = (
                            grab(engine, ctx, ws, navigation_timeout=18000)
                            if retry
                            else grab(engine, ctx, ws)
                        )
                    except NavigationStall as reason:
                        if retry:
                            raise
                        engine.log("WARN", f"{reason}，释放本次浏览器上下文后重试一次")
                        continue
                    engine._set(progress=74, stage="生成独立工程")
                    routes = {
                        "/": "index.html",
                        urlsplit(entry).path or "/": "index.html",
                    }
                    report = {}

                    def validate(build, local, report=report):
                        engine._set(progress=84, stage="HTTP 断网验证")
                        report.update(probe(ctx.browser, ws, size, build, local))
                        engine._set(progress=92, stage="Flask构建打包")

                    path = generate_project(
                        engine.task_id,
                        origin,
                        ws,
                        routes,
                        [],
                        False,
                        validate_local=validate,
                    )
                    break
            for obj in ws.iterdir():
                dest = engine.ws / obj.name
                if obj.is_dir() and dest.exists():
                    shutil.copytree(obj, dest, dirs_exist_ok=True)
                else:
                    obj.replace(dest)
            engine.log("BUILD", f"归档优先路径通过，{n} 个响应；首屏 {report['score']}")
            engine._archive_probe = {
                "responses": n,
                "viewport": size,
                "tile_levels": levels,
                "metric": "http_first_viewport",
            }
            return path, routes, report
    except (Error, BrowserTimeout, Incomplete, ValueError, OSError, KeyError) as exc:
        engine.log(
            "WARN",
            f"归档优先未通过，回退完整构建 ({type(exc).__name__}: {str(exc)[:110]})",
        )
        engine._archive_fallback = True
        engine._set(progress=10, stage="DOM渲染")
        return None


def build_fallback(engine, origin, viewport, routes, mock_entries):
    """Verify a full builder's recovered project before offering local playback."""
    from core.flask_generator import generate_project

    ws = engine.ws
    size = {k: viewport[k] for k in ("width", "height")}

    def check(build, local):
        if not local:
            raise Incomplete("缺少离线入口")
        with tempfile.TemporaryDirectory(dir=ws.parent, prefix=".verify-") as tmp:
            probe_ws = Path(tmp)
            shutil.copyfile(ws / "http_source.png", probe_ws / "original_preview.png")
            shutil.copyfile(ws / "original_text.txt", probe_ws / "original_text.txt")
            with engine.pool.context(
                viewport=size, service_workers="block", accept_downloads=False
            ) as ctx:
                result = probe(ctx.browser, probe_ws, size, build, local)
            (probe_ws / "cloned_preview.png").replace(ws / "http_delivery.png")
            engine._delivery_probe = {
                "metric": "http_first_viewport",
                "viewport": size,
                "score": result["score"],
            }

    try:
        return generate_project(
            engine.task_id,
            origin,
            ws,
            routes,
            mock_entries,
            False,
            validate_local=check,
        )
    except (Error, Incomplete, ValueError, OSError, KeyError) as exc:
        # Never label a failed local demo as a verified interactive download.
        if not (ws / demo.FILE).is_file():
            raise
        engine.log(
            "WARN",
            f"独立交互工程未通过 HTTP 验证，仅交付常规工程 ({type(exc).__name__})",
        )
        engine._delivery_probe = {"metric": "http_first_viewport", "unavailable": True}
        (ws / demo.FILE).replace(ws / (demo.FILE + ".unverified"))
        return generate_project(engine.task_id, origin, ws, routes, mock_entries, False)
