"""Persist initial numeric series from public interactive Chart.js examples.

Use the chart's own API and keep the original canvas, legend and controls.
Never save arbitrary application objects, source code, options, or labels.
"""

import json
import re
from contextlib import suppress

from playwright.sync_api import Error

# Chart.js and the Vue documentation wrapper both expose a chart instance.
LOOKUP = r"""canvas=>{
    if (!canvas.$chartjs || !canvas.getClientRects().length) return;
    const chart = window.Chart?.getChart?.(canvas) ??
      canvas.closest('.chart-editor')?.__vue__?.$refs?.['chart-view']?.chart?.();
    if(chart?.canvas===canvas && typeof chart.update==='function')return chart;
}"""

OBSERVE = r"""() => {
  const getChart=LOOKUP;
  const charts=[];
  for(const [id,canvas] of [...document.querySelectorAll('canvas')].slice(0,8).entries()){
    const {top,bottom}=canvas.getBoundingClientRect();
    if(top>=innerHeight || bottom<=0) continue;
    const chart=getChart(canvas);
    if(!chart || !['line','bar','doughnut','pie','radar'].includes(chart.config.type))continue;
    const data=chart.data.datasets;
    if(!data.length||data.length>8||!data.every(d=>Array.isArray(d.data)&&
      d.data.length>0&&d.data.length<=256&&d.data.every(Number.isFinite)))continue;
    charts.push([id,chart.config.type,data.map(d=>d.data.slice())]);
  }
  return charts;
}"""

RESTORE = r"""<script>(() => {
  const getChart=LOOKUP;
  const series=PAYLOAD;
  const stopAt=performance.now()+5000;
  let stopped=false;
  const stop=()=>{stopped=true; for(const ev of ['keydown','pointerdown'])removeEventListener(ev,stop,true)};
  for(const ev of ['keydown','pointerdown'])addEventListener(ev,stop,{once:true,capture:true});
  function restore(){
    if(stopped||performance.now()>stopAt)return stop();
    const canvases=document.querySelectorAll('canvas');
    for(let i=series.length-1;i>=0;i--){
      const [id,type,rows]=series[i],canvas=canvases[id];
      if(!canvas)continue;
      const c=getChart(canvas);
      if(!c)continue;
      // Hydrated components can expose an instance before the first dataset.
      // Keep polling until the numeric shape matches, but never after input.
      const sets=c.data?.datasets;
      if(c.config?.type!==type||!Array.isArray(sets)||sets.length!==rows.length)continue;
      if(!sets.every((s,j)=>Array.isArray(s?.data)&&s.data.length===rows[j].length&&
        s.data.every(Number.isFinite)&&!Object.isSealed(s.data)))continue;
      series.splice(i,1);
      if(sets.every((s,j)=>s.data.every((v,k)=>v===rows[j][k])))continue;
      sets.forEach((s,j)=>s.data.splice(0,s.data.length,...rows[j]));
      c.update('none');
    }
    if(series.length)setTimeout(restore,60);else stop();
  }
  restore();
})()</script>"""


def preserve(page, doc):
    with suppress(Error, ValueError):
        data = page.evaluate(OBSERVE.replace("LOOKUP", LOOKUP))
        if data:
            payload = json.dumps(
                data, ensure_ascii=True, allow_nan=False, separators=(",", ":")
            ).replace("<", r"\u003c")
            if len(payload) <= 32000:
                script = RESTORE.replace("LOOKUP", LOOKUP).replace("PAYLOAD", payload)
                return re.sub(
                    r"</body\s*>",
                    lambda m: script + m[0],
                    doc,
                    count=1,
                    flags=re.IGNORECASE,
                )
    return doc
