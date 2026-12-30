"""Retain a dismissible welcome panel when the portable origin doesn't render it.

Capture only a single visible, form-free introduction with an explicit close
control. No account UI, arbitrary HTML, external targets or site event handlers.
"""

import json

OBSERVE = r"""() => {
 const visible = n=> n.getClientRects().length && getComputedStyle(n).visibility!=='hidden';
 const dialogs=[...document.querySelectorAll('dialog[open],[role=dialog][aria-modal=true]')].filter(visible);
 if (dialogs.length!==1) return null;
 const d=dialogs[0];
 if(d.parentElement!==document.body || d.querySelector('input,textarea,form,select,[contenteditable],iframe,object,video,audio') ||
    d.querySelectorAll('*').length>100 || d.innerText.length>2000 ||
    /password|log ?in|sign ?in|cookies?|accept|consent|verif(y|ication)|billing|登录|密码|验证|付款|授权/i.test(d.innerText)) return null;
 const close=/^(close|dismiss|skip|continue offline|stay (?:here|in .+)|not now|关闭|取消|暂不|跳过|×|✕)$/i;
 if(![...d.querySelectorAll('button')].some(b=>visible(b)&&close.test(b.innerText.trim()||b.getAttribute('aria-label'))))return null;
 const encode=n=>{
   if(n.nodeType===3)return n.nodeValue;
   if(n.nodeType!==1)return null;
   const attrs={};
   for(const {name,value} of n.attributes) {
      if(/^(class|role|aria-(?:hidden|label|labelledby|modal)|data-state|alt|width|height|viewBox|d|stroke|fill|stroke-width|stroke-linecap|stroke-linejoin|x1|y1|x2|y2|cx|cy|r)$/.test(name)
        && !/url\s*\(|javascript:|https?:/i.test(value)) attrs[name]=value;
   }
   if(n.localName==='img' && n.src.startsWith(location.origin+'/') && !new URL(n.src).search)attrs.src=new URL(n.src).pathname;
   if(n.localName==='button' && close.test(n.innerText.trim()||n.getAttribute('aria-label'))) attrs['data-dismiss']='';
   return [n.localName,attrs,[...n.childNodes].map(encode).filter(a=>a!==null)];
 };
 const overlay=d.previousElementSibling;
 return [overlay?.matches('[data-dialog-overlay],[data-overlay]') ? encode(overlay) : null,encode(d)];
}"""

DISPLAY = r"""((snapshot)=>{
 let active=false, native=false;
 const seen=()=>document.querySelector('dialog[open],[role=dialog][aria-modal=true]');
 const interacted=()=>{active=true};
 for(const type of ['pointerdown','keydown'])addEventListener(type,interacted,{once:true,capture:true});
 function unpack(node,depth=0) {
   if(typeof node==='string')return document.createTextNode(node);
   if(!Array.isArray(node)||depth>20)return null;
   const [name,attrs,children]=node;
   const svg=/^(svg|g|path|circle|line|rect|polyline)$/.test(name);
   if(!svg&&!/^(div|span|dialog|p|strong|small|em|h[1-6]|a|button|img|section|header|footer|br|ul|li)$/.test(name))return null;
   const el=svg?document.createElementNS('http://www.w3.org/2000/svg',name):document.createElement(name);
   for(const [k,v] of Object.entries(attrs)){
     if(/^(class|role|aria-(?:hidden|label|labelledby|modal)|data-state|data-dismiss|alt|width|height|viewBox|d|stroke|fill|stroke-width|stroke-linecap|stroke-linejoin|x1|y1|x2|y2|cx|cy|r)$/.test(k) && !/url\s*\(|javascript:|https?:/i.test(v))el.setAttribute(k,v);
     if(name==='img'&&k==='src'&&/^\/(?!\/)[a-zA-Z0-9._%/@+~-]+$/.test(v))el.src=v;
   }
   if(name==='button')el.type='button';
   if((name==='button'||name==='a')&&!el.hasAttribute('data-dismiss')){
     el.setAttribute('aria-disabled','true'); el.title='离线演示 · 外部功能不可用';
   }
   for(const child of children){const part=unpack(child,depth+1); if(part)el.append(part)}
   return el;
 }
 addEventListener('DOMContentLoaded',()=>{
   const observer=new MutationObserver(()=>{if(seen())native=true});
   observer.observe(document.body,{childList:true});
   setTimeout(()=>{
     observer.disconnect();
     for(const type of ['pointerdown','keydown'])removeEventListener(type,interacted,true);
     if(active||native||seen())return;
     const panel=unpack(snapshot[1]);
     const first=panel?.querySelector('[data-dismiss]');
     if(!first)return;
     const focus=document.activeElement;
     const dim=unpack(snapshot[0])||document.createElement('div');
     if(!snapshot[0])dim.style.cssText='position:fixed;inset:0;background:rgb(0 0 0 / .6);z-index:49';
     panel.setAttribute('aria-label','离线演示 · 介绍');
     panel.removeAttribute('aria-labelledby');
     panel.dataset.offlineIntro='';
     let later,closed=false;
     const dismiss=()=>{
       if(closed)return;
       closed=true;
       later?.disconnect();
       removeEventListener('keydown',key,true);
       if(panel.localName==='dialog')panel.close();
       dim.remove();panel.remove();focus?.focus?.({preventScroll:true});
     };
     function key(e){
       if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();dismiss()}
       if(e.key==='Tab'){
         e.preventDefault();
         const controls=[...panel.querySelectorAll('[data-dismiss]')].filter(el=>el.getClientRects().length);
         const i=controls.indexOf(document.activeElement);
         controls[(i+(e.shiftKey?-1:1)+controls.length)%controls.length]?.focus({preventScroll:true});
       }
     }
     addEventListener('keydown',key,true);
     dim.onclick=dismiss;
     panel.addEventListener('click',e=>{e.preventDefault();if(e.target.closest('[data-dismiss]'))dismiss()});
     document.body.append(dim,panel);
     if(panel.localName==='dialog')panel.showModal();
     first.focus({preventScroll:true});
     // Native implementations can arrive later. Never retain two dialogs.
     later=new MutationObserver(()=>{
       if(!panel.isConnected || document.querySelector('dialog[open]:not([data-offline-intro]),[role=dialog][aria-modal=true]:not([data-offline-intro])')){later.disconnect();dismiss()}
     });
     later.observe(document.body,{childList:true});
   },850);
 },{once:true});
})(PAYLOAD);"""


def script(snapshot):
    if not isinstance(snapshot, list) or len(snapshot) != 2:
        return ""
    payload = json.dumps(snapshot, ensure_ascii=True, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    return DISPLAY.replace("PAYLOAD", payload) if len(payload) <= 48000 else ""
