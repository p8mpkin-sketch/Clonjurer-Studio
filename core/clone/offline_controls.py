"""Local controls for component markup whose application scripts were removed.

Drive only the captured elements and existing styles. No requests, synthetic
responses, saved preferences or mutations of the original site.
"""

THEME_JS = r"""<script data-clone-preview="local-theme">
(()=>{
 function colors(){
   const root=document.documentElement;
   return [root,document.body,document.querySelector('main'),document.querySelector('h1')]
   .filter(Boolean).map(x=>{
     const s=getComputedStyle(x);return s.color+' '+s.backgroundColor;
   }).join('/');
 }
 document.addEventListener('click',event=>{
   const b=event.target.closest?.('button[aria-label],button[title]');
   if(!b || b.disabled || b.form || event.defaultPrevented)return;
   const attr=b.hasAttribute('aria-label')?'aria-label':'title', name=b.getAttribute(attr);
   if(!/^(?:use|switch to|enable) (?:dark|light) (?:mode|theme)$/i.test(name))return;
   const root=document.documentElement;
   const before=colors(), cls=root.className, mode=root.dataset.theme;
   const dark=/dark/i.test(name);
   setTimeout(()=>{
     if(cls!==root.className || mode!==root.dataset.theme || colors()!==before || !b.isConnected)return;
     if(mode==='light'||mode==='dark')root.dataset.theme=dark?'dark':'light';
     else root.classList.toggle('dark',dark);
     // No matching local styles: do not leave a purely cosmetic control state.
     setTimeout(()=>{
       if(colors()===before){
         if(mode==='light'||mode==='dark')root.dataset.theme=mode;
         else root.classList.toggle('dark',cls.split(' ').includes('dark'));
         return;
       }
       b.setAttribute(attr,name.replace(/dark|light/i,dark?'Light':'Dark'));
     },100);
   },160);
 },true);
})();
</script>"""

TABLE_JS = r"""<script data-clone-preview="local-table">
(()=>{
 const normalize=x=>x.textContent.trim().toLowerCase();
 const saved=new WeakMap();
 document.addEventListener('click',event=>{
   const b=event.target.closest?.('button[aria-pressed]');
   const g=b?.closest('[role="group"][aria-label*="filter" i],[role="group"][aria-label*="筛选"]');
   if(!g||b.form||b.disabled||event.defaultPrevented)return;
   const buttons=[...g.querySelectorAll('button[aria-pressed]')];
   const reset=buttons.filter(x=>/^(all|全部|所有)$/.test(normalize(x)));
   if(reset.length!==1||buttons.length<3||buttons.length>20)return;
   let area=g.parentElement;
   while(area && !area.querySelector('table') && area!==document.body)area=area.parentElement;
   if(!area||area===document.body||area.querySelectorAll('table').length!==1)return;
   const table=area.querySelector('table');
   if(table.tBodies.length!==1)return;
   const rows=[...table.tBodies[0].rows], labels=new Set(buttons.filter(x=>x!==reset[0]).map(normalize));
   if(rows.length<2 || rows.length>2000 || labels.size!==buttons.length-1)return;
   // Infer the unique matching column from the actual captured values.
   const matches=Array.from(rows[0].cells,(_,i)=>i).filter(i=>{
     const values=rows.map(r=>r.cells[i]&&normalize(r.cells[i]));
     return new Set(values).size>1 && values.every(v=>labels.has(v));
   });
   if(matches.length!==1)return;
   const key=normalize(b), clear=b===reset[0];
   if(!saved.has(table)){
     const note=document.createElement('small');
     note.setAttribute('role','status');note.setAttribute('data-clone-filter','');
     g.after(note);
     saved.set(table,{original:rows.map(row=>row.hidden),note});
   }
   const {original,note}=saved.get(table);
   rows.forEach((row,i)=>row.hidden=original[i]||(!clear&&normalize(row.cells[matches[0]])!==key));
   buttons.forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
   const count=rows.filter(r=>!r.hidden).length;
   note.textContent=clear?'':(document.documentElement.lang.startsWith('zh')?
     '离线筛选 · 本页显示 '+count+' / '+rows.length:
     'Offline filter · showing '+count+' of '+rows.length+' captured rows');
 });
})();
</script>"""

DECK_JS = r"""<script data-clone-preview="local-slides">
(()=>{
 // Standard horizontal slide groups with optional nested vertical sections.
 const parts=(root,selector)=>[...root.querySelectorAll(':scope > '+selector)];
 function select(nodes,index){
   nodes.forEach((s,i)=>{
     const current=i===index;
     for(const token of ['past','present','future'])s.classList.remove(token);
     s.classList.add(current?'present':i<index?'past':'future');
     s.hidden=!current;s.inert=!current;
     s.setAttribute('aria-hidden',String(!current));
     s.style.display=current?'block':'none';
   });
 }
 function move(root,dx,dy){
   const slides=root.querySelector(':scope > .slides'), ctrl=root.querySelector(':scope > .controls');
   if(!slides||!ctrl)return;
   const pages=parts(slides,'section');
   const active=pages.findIndex(p=>p.classList.contains('present'));
   const x=active+dx;
   if(active<0||x<0||x>=pages.length)return;
   const stack=parts(pages[x],'section');
   const y=Math.max(0,stack.findIndex(p=>p.classList.contains('present')))+dy;
   if(dy && (y<0||y>=stack.length))return;
   select(pages,x);
   if(stack.length)select(stack,y);
   const can={left:x>0,right:x<pages.length-1,up:y>0,down:y<stack.length-1};
   for(const [dir,enabled] of Object.entries(can)){
     const b=ctrl.querySelector('button.navigate-'+dir);
     if(b){b.disabled=!enabled;b.classList.toggle('enabled',enabled);b.classList.remove('highlight')}
   }
   const bar=root.querySelector(':scope > .progress > span');
   if(bar && pages.length>1)bar.style.transform='scaleX('+(x/(pages.length-1))+')';
 }
 document.addEventListener('click',event=>{
   const b=event.target.closest?.('.controls button');
   const root=b?.closest('[role=application]');
   if(!root || b.disabled || b.form || event.defaultPrevented)return;
   for(const [key,delta] of Object.entries({left:[-1,0],right:[1,0],up:[0,-1],down:[0,1]})){
      if(b.classList.contains('navigate-'+key)){move(root,...delta);break}
   }
 });
})();
</script>"""

# A documentation site's search bundle is often lazy or backed by a hosted API.
# Offer a scoped, real text search, never a sign-in, form or simulated server.
_FIND = r"""
((localOnly) => {
  let dialog;
  window.addEventListener('keydown',event=>{
    if(dialog?.open && event.key==='Escape'){
      event.preventDefault(); event.stopImmediatePropagation(); dialog.close();
    }
  },true);
  function search(button) {
    if (!button.isConnected || dialog?.open ||
        document.querySelector('dialog[open], [aria-modal=true], [role=dialog]:not([hidden])') ||
        document.activeElement?.matches('input,textarea,[contenteditable=true]')) return;
    const items = [...document.querySelectorAll('h1,h2,h3,h4,main p,article p,main li,nav a,header a')]
      .filter(n => n.getClientRects().length && n.innerText?.trim()).slice(0, 1500);
    if (!items.length) return;
    const zh = document.documentElement.lang.startsWith('zh');
    const d = dialog = document.createElement('dialog');
    d.setAttribute('role','dialog');
    d.setAttribute('aria-label', zh ? '离线搜索本页' : 'Search this page offline');
    d.style.cssText='position:fixed;inset:0;margin:auto;padding:18px;width:min(560px,92vw);border:1px solid #bad4c7;border-radius:14px;background:#fff;color:#16352b;box-shadow:0 10px 80px #00180e33;z-index:2147483647';
    const label = document.createElement('label'), input=document.createElement('input');
    label.textContent=d.getAttribute('aria-label');
    input.type='search'; input.autocomplete='off';
    input.style.cssText='display:block;width:100%;box-sizing:border-box;background:white;color:#16352b;border:1px solid #448263;border-radius:6px;font:16px/1.4 sans-serif;padding:10px;margin:12px 0';
    label.append(input);
    const exit=document.createElement('button'), results=document.createElement('div');
    exit.type='button'; exit.textContent=zh?'关闭':'Close';
    exit.style.cssText='float:right;color:#15563b;cursor:pointer;font-size:15px';
    results.style.cssText='max-height:46vh;overflow:auto';
    const update=()=>{
      const q=input.value.trim().toLocaleLowerCase();
      results.replaceChildren();
      for(const el of items){
        const s=el.innerText.trim().replace(/\s+/g,' ');
        if(q && !s.toLocaleLowerCase().includes(q)) continue;
        const link=document.createElement('button');
        link.type='button'; link.textContent=s.slice(0,180);
        link.style.cssText='display:block;width:100%;padding:10px 4px;text-align:left;white-space:normal;color:#16352b;border-bottom:1px solid #dce9e2;cursor:pointer;font:15px/1.4 sans-serif';
        link.onclick=()=>{ d.close(); el.scrollIntoView({block:'center'}); };
        results.append(link); if(results.childElementCount===30) break;
      }
      if(!results.childElementCount) results.textContent=zh?'本页没有匹配内容':'No matches on this page';
    };
    exit.onclick=()=>d.close(); d.onclose=()=>{d.remove();button.focus({preventScroll:true});};
    input.oninput=update; d.append(exit,label,results);document.body.append(d);
    update();d.showModal();input.focus();
  }
  window.addEventListener('click',event=>{
    const b=event.target.closest?.('button');
    if (!b || b.disabled || b.form) return;
    const name=[b.getAttribute('aria-label'),b.title,b.textContent].filter(Boolean).join(' ').trim();
    if(!/^(?:search|open search|搜索|搜尋)/i.test(name)) return;
    if(!document.querySelector('main,article,nav') || b.closest('dialog')) return;
    if(localOnly || !navigator.onLine){
      event.preventDefault(); event.stopImmediatePropagation(); search(b);
    } else {
      setTimeout(()=>search(b),360);
    }
  },true);
})"""
FIND_JS = _FIND + "(false);"
LOCAL_FIND_JS = _FIND + "(true);"

# A flyout may be completely rendered in HTML but have lost its JS state.
# Scope the fallback to navigation blocks containing actual destinations.
FLYOUT_JS = r"""<script data-clone-preview="nav-flyout">
(()=>{
  let opened;
  function close(){
    if(!opened)return;
    const {button,menu,css}=opened;
    if(css===null)menu.removeAttribute('style');else menu.setAttribute('style',css);
    button.setAttribute('aria-expanded','false'); opened=null;
  }
  function enter(e){
    const button=e.target.closest?.('button[aria-expanded=false][aria-haspopup]');
    if(!button || !button.closest('nav,header,[role=navigation]') || button.disabled)return;
    const menu=button.nextElementSibling, group=button.parentElement;
    if(!menu?.querySelector('a[href]') || !group)return;
    setTimeout(()=>{
      if(button.getAttribute('aria-expanded')!=='false' ||
         !group.matches(':hover,:focus-within') || !button.isConnected)return;
      close();
      opened={button,menu,css:menu.getAttribute('style')};
      if(getComputedStyle(menu).display==='none')menu.style.display='block';
      menu.style.visibility='visible';menu.style.opacity='1';menu.style.pointerEvents='auto';
      button.setAttribute('aria-expanded','true');
      const leave=()=>{if(opened?.button===button && !group.matches(':hover,:focus-within'))close();};
      group.addEventListener('pointerleave',leave,{once:true});
      group.addEventListener('focusout',()=>setTimeout(leave,0),{once:true});
    },180);
  }
  document.addEventListener('pointerover',enter,true);
  document.addEventListener('focusin',enter,true);
  document.addEventListener('keydown',e=>{if(e.key==='Escape')close();});
  document.addEventListener('pointerdown',e=>{
    if(opened && !opened.button.parentElement.contains(e.target))close();
  },true);
})();
</script>"""
