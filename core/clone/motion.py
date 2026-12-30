"""Reproduce the first Rive artboard's resource timing without changing the animation clock."""

import json
import re
from urllib.parse import urlsplit

# The origin's file and runtime start in parallel. Preserve their joint
# readiness relative to document startup, never an absolute wall clock.
OBSERVE = """() => {
 const nav=performance.getEntriesByType('navigation')[0];
 if(!nav?.domContentLoadedEventEnd)return null;
 const visible=[...document.querySelectorAll('canvas')].filter(c=>{
   const r=c.getBoundingClientRect();
   return r.width>=100&&r.height>=100&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth;
 });
 if(visible.length!==1)return null;
 const resources=performance.getEntriesByType('resource').filter(r=>r.name.startsWith(location.origin+'/')&&r.responseEnd>0);
 const models=resources.filter(r=>r.name.endsWith('.riv') && ['fetch','link'].includes(r.initiatorType));
 // Preloaded resources are attributed to the link even when fetch consumes
 // them. Never assume the first fetch belongs to the visible canvas.
 const c=visible[0], rect=c.getBoundingClientRect();
 // Canvas backing stores are resized for device scale and fractional CSS pixels.
 const matched=models.filter(r=>{
    const size=r.name.split('/').pop().match(/(?:^|[^0-9])([0-9]{2,5})[_-]?x[_-]?([0-9]{2,5})(?:[^0-9]|$)/i);
    if(!size)return false;
    return [c,rect].some(b=>Math.abs(b.width/Number(size[1])-1)<0.03 &&
                             Math.abs(b.height/Number(size[2])-1)<0.03);
 });
 const file=models.length===1 ? models[0] : matched.length===1 ? matched[0] : null;
 const wasm=resources.find(r=>r.name.endsWith('.wasm')&&r.name.split('/').pop().toLowerCase().includes('rive'));
 if(!file||!wasm||Math.abs(file.startTime-wasm.startTime)>600)return null;
 const ready=Math.max(file.responseEnd,wasm.responseEnd),base=nav.domContentLoadedEventEnd;
 // Screen-external artboards may otherwise monopolize the main thread
 // while the first scene is waiting. Keep their original completion order.
 const rest=models.filter(r=>r.name!==file.name && r.initiatorType==='fetch' &&
     r.startTime>=ready-30 && r.startTime<=ready+250 && r.responseEnd>=ready+30)
     .sort((a,b)=>a.responseEnd-b.responseEnd).slice(0,4)
     .map(r=>[r.name,Math.round(r.responseEnd-base)]);
 return [file.name,wasm.name,Math.round(ready-base),rest];
}"""

# Start every transfer immediately. Bound the hand-off to the Rive decoder
# for a single boot only. Input releases all pending responses at once.
GATE = """<script data-offline-motion="rive">((path,offset,rest=[])=>{
 const native=window.fetch;
 if(typeof native!=='function')return;
 const schedule=new Map([[path,offset],...rest]), held=new Set();
 let done=false;
 function clear(){
   done=true;
   if(window.fetch===read)window.fetch=native;
   for(const event of events)removeEventListener(event,clear,true);
   clearTimeout(expiry);
   for(const release of held)release();
 }
 function read(input,init){
   const result=Reflect.apply(native,this,arguments);
   if(done||window.fetch!==read)return result;
   let url;
   try{url=new URL(input instanceof Request?input.url:input,document.baseURI)}catch{return result}
   if(url.origin!==location.origin||url.search||!schedule.has(url.pathname)||
      (init?.method||input?.method||'GET')!=='GET')return result;
   const due=schedule.get(url.pathname);
   schedule.delete(url.pathname);
   if(!schedule.size)window.fetch=native;
   return result.then(response=>{
     const dcl=performance.getEntriesByType('navigation')[0]?.domContentLoadedEventEnd;
     const left=dcl+due-performance.now();
     if(done||!response.ok||!dcl||!(left>0))return response;
     return new Promise(resolve=>{
       const release=()=>{clearTimeout(timer);held.delete(release);resolve(response)};
       const timer=setTimeout(release,Math.min(left,500));
       held.add(release);
     });
   });
 }
 const expiry=setTimeout(clear,1400);
 const events=['pointerdown','keydown','wheel','touchstart'];
 for(const event of events)addEventListener(event,clear,{capture:true,passive:true});
 window.fetch=read;
})(ARGS)</script>"""


def _asset(url, completed):
    if not isinstance(url, str) or not url.endswith(".riv") or url not in completed:
        return None
    path = urlsplit(url).path
    if not re.fullmatch(r"/[\w./-]{1,350}\.riv", path, re.ASCII) or ".." in path:
        return None
    return path


def capture(page, completed):
    if not any(url.endswith(".riv") for url in completed):
        return None
    sample = page.evaluate(OBSERVE)
    if not isinstance(sample, list) or len(sample) not in (3, 4):
        return None
    model, runtime, delay = sample[:3]
    path = _asset(model, completed)
    if not (
        path
        and isinstance(runtime, str)
        and runtime.endswith(".wasm")
        and runtime in completed
        and type(delay) is int
        and 0 < delay <= 1400
    ):
        return None
    extra = {}
    if len(sample) == 4 and isinstance(sample[3], list):
        for item in sample[3][:4]:
            if not isinstance(item, list) or len(item) != 2:
                continue
            url, due = item
            asset = _asset(url, completed)
            if (
                asset
                and asset != path
                and urlsplit(url).netloc == urlsplit(model).netloc
                and type(due) is int
                and delay + 30 <= due <= 1400
            ):
                extra.setdefault(asset, min(due, 650))
    if extra:
        return path, min(delay, 500), list(extra.items())
    return path, min(delay, 500)


def apply(doc, sample):
    if not sample:
        return doc
    head = re.search(r"<head\b[^>]*>", doc, re.IGNORECASE)
    if not head:
        return doc
    args = json.dumps(sample, separators=(",", ":"))[1:-1]
    return doc[: head.end()] + GATE.replace("ARGS", args) + doc[head.end() :]


def wait_preview(page):
    # Sample after the same entrance transition on origin and download.
    page.evaluate("""() => {
      const end=performance.getEntriesByType('navigation')[0]?.domContentLoadedEventEnd;
      const ms=end+2400-performance.now();
      if(end && ms>0)return new Promise(resolve=>setTimeout(resolve,Math.min(2400,ms)));
    }""")
