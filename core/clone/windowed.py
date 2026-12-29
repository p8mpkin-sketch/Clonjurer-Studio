"""Recover rows of a windowed grid during the existing tiled screenshot pass.

Only materialize contiguous, overlapping windows, after a successful screenshot.
A per-page memory bound keeps feeds and large documents on the normal path.
"""

COLLECT_GRID_JS = r"""() => {
 const state = window.__clonjurerRows ||= {grids:new Map(), bytes:0};
 const grids=state.grids;
 if (!grids.size && scrollY<2) {
   // A tall spacer with inline height & a stack of equal rows is a candidate.
   for(const p of document.querySelectorAll('[style*="height"]')){
     if(grids.size>=6) break;
     if(p.childElementCount<8 || p.childElementCount>180 ||
        parseFloat(p.style.height)<innerHeight*2 || !p.style.height.endsWith('px'))continue;
     const first=p.firstElementChild, next=first.nextElementSibling;
     if(first.childElementCount<2 || getComputedStyle(first).display!=='grid')continue;
     const pitch=next.offsetTop-first.offsetTop;
     if(pitch<12 || pitch>innerHeight/2)continue;
     const count=Math.round(parseFloat(p.style.height)/pitch);
     if(count<=p.childElementCount || count>600)continue;
     grids.set(p,{pitch,extent:parseFloat(p.style.height),count,rows:new Map(),ids:new Map(),last:0,overlap:0,windows:[]});
   }
 }
 for (const [p,g] of grids) {
    if(!p.isConnected||g.invalid)continue;
    const margin=parseFloat(p.style.marginTop||0);
    if(margin<0 || Math.abs(parseFloat(p.style.height)+margin-g.extent)>2)continue;
    const signatures=[...p.children].map(r=>[...r.querySelectorAll('[aria-label]')].map(x=>x.getAttribute('aria-label')).join('|'));
    // Fractional row heights accumulate roundoff. Locate the overlap by identity,
    // then infer the virtualizer's pitch from its spacer, not from CSS pixels.
    const start=margin===0 ? 0 : g.ids.get(signatures[0]);
    if(start===undefined)continue;
    if(start>0) {
      const pitch=margin/start;
      if(Math.abs(g.pitch-pitch)>Math.max(2,g.pitch*.05))continue;
      g.count=Math.round(g.extent/pitch);
      if(Math.abs(g.count*pitch-g.extent)>1)continue;
    }
    if(start+p.childElementCount>g.count)continue;
    let overlap=0;
    for(const [i,r] of [...p.children].entries()){
      const sig=signatures[i];
      if(!sig || r.querySelector('form,input,textarea,button[form],script,iframe,object,embed,video,canvas,[id]')){
        g.invalid=true;break;
      }
      const old=g.rows.get(start+i);
      if(old){
        if(old.sig!==sig){g.invalid=true;break}
        overlap++; continue;
      }
      state.bytes+=r.outerHTML.length;
      if(state.bytes>6_000_000){g.invalid=true;break}
      g.ids.set(sig,start+i);
      g.rows.set(start+i,{sig, node:r.cloneNode(true)});
    }
    if(!g.invalid)g.windows.push([scrollY,start,p.childElementCount]);
    if(start>g.last && overlap)g.overlap++;
    g.last=start;
 }
}"""

MATERIALIZE_GRID_JS = r"""() => {
 const state=window.__clonjurerRows;
 delete window.__clonjurerRows;
 if(!state)return 0;
 let n=0;
 for(const [p,g] of state.grids){
   if(!p.isConnected || g.invalid || !g.overlap || g.rows.size!==g.count)continue;
   const rows=Array.from({length:g.count},(_,i)=>g.rows.get(i).node);
   if(new Set([...g.rows.values()].map(x=>x.sig)).size!==g.count)continue;
   // Replace only a verified complete set. Let the grid reflow at narrow widths.
   p.style.height=g.extent+'px';p.style.marginTop='0px';
   p.replaceChildren(...rows);
   p.dataset.cloneWindowed='grid';
   p.dataset.cloneWindows=JSON.stringify(g.windows);
   n+=g.count;
 }
 return n;
}"""

# Restrict the fallback to a single search box and identifiable collections.
# Do not intercept submission, repaint the whole document or modify input values.
COLLECTION_FILTER_JS = r"""<script data-clone-preview="collection-filter">
(()=>{
 const search='input[type="search"],input[role="searchbox"],input:not([type])[placeholder^="search" i],input[type=text][placeholder^="search" i]';
 const original=new WeakMap(), windows=new WeakMap();
 // Retain the full collection in the file. In a JS preview use the observed
 // spacer and buffer sizes so CSS rounding never accumulates over all rows.
 function attach(grid){
   const rows=[...grid.children], extent=parseFloat(grid.style.height);
   const samples=JSON.parse(grid.dataset.cloneWindows||'[]');
   if(!samples.length || samples[0][1]!==0 || !rows.length || !extent)return;
   const pitch=extent/rows.length, initial=samples[0][2];
   const width=Math.max(...samples.map(s=>s[2]));
   let offset=-1, searching=false;
   function render(){
     if(searching)return;
     const next=samples.find(s=>s[0]>=scrollY)||samples.at(-1);
     const start=Math.max(0,Math.min(rows.length-1,next[1]-Math.round((next[0]-scrollY)/pitch)));
     if(start===offset)return;
     offset=start;
     const margin=pitch*start;
     grid.style.marginTop=margin+'px';
     grid.style.height=(extent-margin)+'px';
     grid.replaceChildren(...rows.slice(start,start+(start?width:initial)));
   }
   grid.style.overflowAnchor='none';
   windows.set(grid,{rows,filter(active){
     if(active===searching)return;
     searching=active;
     if(active){
       grid.style.marginTop='0px';grid.style.height='auto';grid.replaceChildren(...rows);
     }else{offset=-1;render()}
   }});
   render();
   addEventListener('scroll',render,{passive:true});
 }
 document.addEventListener('DOMContentLoaded',()=>{
   for(const g of document.querySelectorAll('[data-clone-windowed="grid"][data-clone-windows]')){
     try{attach(g)}catch{}
   }
 },{once:true});
 function show(el,visible){
   if(!original.has(el))original.set(el,[el.style.getPropertyValue('display'),el.style.getPropertyPriority('display')]);
   if(visible)el.style.setProperty('display', ...original.get(el));
   else el.style.setProperty('display','none','important');
 }
 document.addEventListener('input',event=>{
   const box=event.target;
   if(!box.matches?.(search)||box.form||box.disabled)return;
   const scope=box.closest('main')||document.body;
   if([...scope.querySelectorAll(search)].filter(x=>x.getClientRects().length).length!==1)return;
   const q=box.value.trim().toLowerCase();
   const grids=scope.querySelectorAll('[data-clone-windowed="grid"]');
   if(grids.length===1){
     const grid=grids[0], win=windows.get(grid), rows=win?.rows||[...grid.children];
     if(!rows.every(r=>[...r.children].every(c=>c.matches('[aria-label]')||c.querySelector('[aria-label]'))))return;
     if(!original.has(grid))original.set(grid,grid.style.height);
     for(const r of rows){
       let any=false;
       for(const c of r.children){
         const label=(c.matches('[aria-label]')?c:c.querySelector('[aria-label]')).getAttribute('aria-label');
         const match=label.toLowerCase().includes(q);
         show(c,match);any ||= match;
       }
       show(r,any);
     }
     if(win)win.filter(!!q);
     else grid.style.height=q?'auto':original.get(grid);
   }else if(!grids.length && scope.tagName==='MAIN'){
     const title=':is(h2,h3,h4,h5,h6) a[href]';
     for(const list of scope.querySelectorAll('ul,ol')){
       if(list.childElementCount<5||list.closest('nav,aside,li'))continue;
       const items=[...list.children];
       if(!items.every(i=>i.tagName==='LI'&&i.querySelector(title)&&!i.querySelector('input,form,textarea')))continue;
       for(const i of items)show(i,i.querySelector(title).textContent.toLowerCase().includes(q));
     }
   }
 });
})();
</script>"""
