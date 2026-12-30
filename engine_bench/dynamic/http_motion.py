"""Supplemental motion check, independent of single-frame visual scores."""

import csv
import hashlib
import sys
from pathlib import Path

from delivered_http import (
    SITES,
    local_check,
    observe,
    project,
    sync_playwright,
    warc_responses,
)


def trace(page, url, n):
    # Instrument only this diagnostic visit. The scored replays are untouched.
    page.add_init_script("""(() => {
        const read=Response.prototype.arrayBuffer;
        window.__modelReads=[];
        Response.prototype.arrayBuffer=function(...args){
            if(this.url.endsWith(".riv")){
                const size=this.url.split('/').pop().match(/[0-9]{2,5}[_-]?x[_-]?[0-9]{2,5}/i);
                window.__modelReads.push([size?size[0]:'model',performance.now()]);
            }
            return Reflect.apply(read,this,args);
        }
        const proto = CanvasRenderingContext2D.prototype, draw = proto.drawImage;
        proto.drawImage = function(...args) {
            const result = Reflect.apply(draw,this,args);
            const c=this.canvas;
            if (c.isConnected && c.width>=100 && c.height>=100) {
                const r=c.getBoundingClientRect();
                if(r.top<innerHeight && r.bottom>0 && r.left<innerWidth && r.right>0) {
                    window.__observedDraw=performance.now();
                    proto.drawImage=draw;
                }
            }
            return result;
        };
    })()""")
    page.goto(url, wait_until="domcontentloaded", timeout=20000)
    start = page.evaluate("performance.now()")
    rows = []
    for target in range(2400, 4901, 500):
        page.wait_for_timeout(
            max(0, target - (page.evaluate("performance.now()") - start))
        )
        box = page.evaluate("""()=>{
            const rects=[...document.querySelectorAll('canvas')].map(c=>c.getBoundingClientRect())
                .filter(r=>r.top>=0&&r.left>=0&&r.width>100&&r.height>100&&r.bottom<=innerHeight+1&&r.right<=innerWidth+1)
                .sort((a,b)=>b.width*b.height-a.width*a.height);
            if (!rects.length) return null;
            const {x,y,width,height}=rects[0];return {x,y,width,height};
        }""")
        elapsed = round(page.evaluate("performance.now()") - start)
        digest = ""
        if box:
            frame = page.screenshot(clip=box, timeout=4000)
            digest = hashlib.sha256(frame).hexdigest()
        rows.append(
            (n, target, elapsed, *(box or {}).values(), digest)
            if box
            else (n, target, elapsed, "", "", "", "", digest)
        )
    draw, reads = page.evaluate("""() => {
        const t=performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd;
        return [window.__observedDraw ? Math.round(window.__observedDraw-t) : "",
          window.__modelReads.map(([name,start])=>name+'@'+Math.round(start-t)).join(' ')];
    }""")
    return [(*row, draw, reads) for row in rows]


def audit(base):
    n = 17
    ref = SITES[n]["url"]
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        job = base / "new" / str(n)
        with project(job) as (url, _):
            download = local_check(browser, url, job, n, inspect_page=trace)
        archive = base / "browsertrix" / str(n)
        other = observe(
            browser, archive, n, ref, False, warc_responses(archive), inspect_page=trace
        )
        src = observe(
            browser, base / "source" / str(n), n, ref, True, inspect_page=trace
        )
    with (base / "motion.csv").open("w", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(
            [
                "tool",
                "id",
                "target_ms",
                "elapsed_ms",
                "x",
                "y",
                "width",
                "height",
                "canvas_sha256",
                "first_visible_draw_after_dcl_ms",
                "model_size_at_read_ms",
            ]
        )
        for label, rows in [
            ("source", src),
            ("download", download),
            ("browsertrix", other),
        ]:
            print(label, len({r[7] for r in rows if r[7]}), rows[0][8:], rows[0][3:7])
            w.writerows((label, *r) for r in rows)


if __name__ == "__main__":
    audit(Path(sys.argv[1]).resolve())
