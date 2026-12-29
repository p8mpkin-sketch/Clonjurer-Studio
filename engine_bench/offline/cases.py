"""Owned, reproducible pages. Each dynamic task has two observable transitions."""

import shutil
import threading
from contextlib import contextmanager, suppress
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[1] / "static/studio/examples"
STATIC = ["forma", "matcha", "pulse", "ridge"]
# (heading, controls, extra content, behavior, expected status after each click)
DYNAMIC = {
    "cart": (
        "Basket",
        ["Add one", "Remove one"],
        "",
        """let count = 0;
        bind(() => show((++count) + " in basket"), () => show((--count) + " in basket"));
        show("Empty");""",
        ["1 in basket", "0 in basket"],
    ),
    "tabs": (
        "Field notes",
        ["Travel", "Design"],
        '<img src="ridge.webp" alt="Landscape">',
        """bind(() => show('Kyoto walks'), () => show('Studio visit'));
        show('All notes');""",
        ["Kyoto walks", "Studio visit"],
    ),
    "canvas": (
        "Monthly report",
        ["April", "May"],
        '<canvas width="600" height="240"></canvas>',
        """const ctx = document.querySelector("canvas").getContext("2d");
        function chart(n) {
          ctx.fillStyle = "#173632"; ctx.fillRect(0,0,600,240);
          ctx.fillStyle = "#cef387";
          for(let i=0; i<6; i++) ctx.fillRect(16+i*100,240-n*(i+1),70,n*(i+1));
          show(n*6 + " orders");
        }
        chart(24); bind(() => chart(16), () => chart(32));""",
        ["96 orders", "192 orders"],
    ),
    "gallery": (
        "Photo index",
        ["Next", "Previous"],
        '<img id="photo" alt="Selected work">',
        """function image(name) {
           const img = document.querySelector('#photo');
           img.onload = () => show('Viewing ' + name);
           img.src = name + '.webp';
        }
        image('pulse'); bind(() => image('forma'), () => image('pulse'));""",
        ["Viewing forma", "Viewing pulse"],
    ),
    "catalog": (
        "Tea shop",
        ["Green tea", "All teas"],
        "<ul></ul>",
        """const teas = ['Sencha','Gyokuro','Keemun','Assam'];
        function list(items) {
          document.querySelector('ul').innerHTML = items.map(t => '<li>'+t+'</li>').join('');
          show(items.length + ' teas');
        }
        list(teas); bind(() => list(teas.slice(0,2)), () => list(teas));""",
        ["2 teas", "4 teas"],
    ),
    "feed": (
        "Live schedule",
        ["Tomorrow", "Today"],
        "<section></section>",
        """setTimeout(async () => {
          const days = await (await fetch('./days.json')).json();
          function day(i) {
            document.querySelector('section').textContent = days[i].title;
            show(days[i].time);
          }
          day(0); bind(() => day(1), () => day(0));
        }, 100);""",
        ["10 am", "3 pm"],
    ),
}
CASES = [*STATIC, *DYNAMIC]
STYLE = """
*{box-sizing:border-box}body{margin:0;background:#eef4e9;color:#173632;font:20px Arial,sans-serif}
main{max-width:940px;margin:auto;padding:6vh 5vw}h1{font-size:clamp(36px,6vw,76px);margin:1rem 0}
button{padding:12px;font:16px Arial;background:#173632;color:white;border:0;border-radius:8px}
output{display:block;font-weight:bold;margin:24px 0}
img,canvas,section,li{display:block;width:100%;border-radius:12px}
section:not(:empty),li{padding:24px;background:#cef387;margin:8px 0}ul{padding:0}
"""
COMMON = """
const show = (s) => document.querySelector('output').textContent = s;
const bind = (a,b) => {
  document.querySelector('#first').onclick = a;
  document.querySelector('#second').onclick = b;
};
"""


def build(root, name):
    root.mkdir(parents=True)
    if name in STATIC:
        shutil.copy(EXAMPLES / (name + ".html"), root / "index.html")
        shutil.copy(EXAMPLES / (name + ".webp"), root)
        return
    title, buttons, body, script, _ = DYNAMIC[name]
    for image in {"gallery": ["pulse", "forma"], "tabs": ["ridge"]}.get(name, []):
        shutil.copy(EXAMPLES / (image + ".webp"), root)
    if name == "feed":
        (root / "days.json").write_text(
            '[{"title":"Sketching class","time":"3 pm"},{"title":"Design review","time":"10 am"}]'
        )
    (root / "styles.css").write_text(STYLE)
    (root / "app.js").write_text("(() => {" + COMMON + script + "})();")
    (
        root / "index.html"
    ).write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<link rel="stylesheet" href="styles.css"></head><body><main>STUDIO / DEMO
<h1>{title}</h1><button id="first">{buttons[0]}</button> <button id="second">{buttons[1]}</button>
<output>Loading</output>{body}</main><script src="app.js"></script></body></html>""")


class Quiet(SimpleHTTPRequestHandler):
    def handle(self):
        # A script may replace an image while its previous request is in flight.
        with suppress(BrokenPipeError, ConnectionResetError):
            super().handle()

    def log_message(self, *args):
        pass


@contextmanager
def serve(path, app=None):
    if path.suffix == ".zip":
        from core.prototype import app_for
        from werkzeug.serving import WSGIRequestHandler, make_server

        class Silent(WSGIRequestHandler):
            def log_request(self, *args, **kwargs):
                pass

        server = make_server(
            "127.0.0.1",
            0,
            app if app is not None else app_for(path),
            threaded=True,
            request_handler=Silent,
        )
    else:
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(Quiet, directory=str(path))
        )
    with server:
        thread = threading.Thread(
            target=server.serve_forever, args=(0.05,), daemon=True
        )
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()
