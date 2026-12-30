"""Archive public, deferred UI resources without live third-party embeds."""

import base64
import json
import re
from contextlib import suppress
from urllib.parse import urlsplit

from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as BrowserTimeout

from core.clone.demo import FACETS


def warm_catalog(page, sources, completed):
    """Only use the two public vocabulary URLs declared together by a local search client."""
    if not any(all(path.encode() in data for path in FACETS) for data in sources):
        return
    remaining = FACETS - {urlsplit(u).path for u in completed}
    if not remaining:
        return
    page.evaluate(
        """async paths => {
      if (!document.querySelector('input[type=search],input[role=searchbox]')) return;
      await Promise.allSettled(paths.map(async path=>{
        const r=await fetch(new URL(path,location.origin),{credentials:'omit',redirect:'error',
                 referrerPolicy:'no-referrer',signal:AbortSignal.timeout(2200)});
        if (r.ok && r.headers.get('content-type')?.startsWith('application/json') &&
            Number(r.headers.get('content-length'))<=1000000) await r.arrayBuffer();
      }));
    }""",
        sorted(remaining),
    )


def settle_card(page):
    """Wait only on a visible, already initiated embed. Do not load a new one."""
    if page.evaluate("""() => {
      const slot=document.querySelector('script#_carbonads_js');
      if(!slot)return false;
      const rect=slot.parentElement.getBoundingClientRect();
      return rect.top<innerHeight&&rect.bottom>=0&&!document.querySelector('#carbonads .carbon-img img')?.naturalWidth;
    }"""):
        with suppress(BrowserTimeout):
            page.wait_for_function(
                """()=>{
                const img=document.querySelector('#carbonads .carbon-img img');
                return img?.complete && img.naturalWidth>0;
            }""",
                timeout=1700,
                polling=80,
            )


# Only the non-interactive card is kept. No tracking pixels, embed scripts,
# destinations, event attributes, DOM fragments or account data are serialized.
BOX_PROPERTIES = """['display','box-sizing','flex-direction','align-items','justify-content','gap','order',
     'margin','padding','border','border-radius','background-color','font-size','line-height',
     'font-weight','font-style','letter-spacing','text-transform','text-align','color','opacity','overflow',
     'white-space','overflow-wrap','word-break','text-decoration-line','vertical-align',
     'flex-wrap','flex','max-width','min-width','row-gap','column-gap','align-self','object-fit']"""

CARD = """() => {
 const slot=document.getElementById('_carbonads_js'), card=document.getElementById('carbonads');
 if (!slot || !card || slot.parentElement!==card.parentElement || slot.tagName!=='SCRIPT') return null;
 const image=card.querySelector('.carbon-img img'), text=card.querySelector('.carbon-text');
 if(!image || !text || !card.getClientRects().length) return null;
 const container=card.querySelector('.carbon-responsive--narrow');
 const wrap=container?.querySelector('.carbon-responsive-wrap');
 const label=container?.querySelector('.carbon-poweredby');
 const desc=container?.querySelector('.carbon-description');
 const heading=desc?.previousElementSibling;
 const title=heading?.localName==='span' && heading.getClientRects().length?heading:null;
 // Only the measured box/text rules. Discard remote stylesheets, selectors,
 // URLs, metadata and hidden pixels even in a responsive placement.
 const layout=container&&wrap&&label&&desc?
 [container,wrap,image.parentElement,image,text,desc,label,...(title?[title]:[])].map(el=>{
   const s=getComputedStyle(el);
   return BOX_PROPS
     .map(k=>s.getPropertyValue(k)).map(v=>/^[ a-zA-Z0-9.,%()_-]{1,75}$/.test(v)&&!v.includes('url')?v:'');
 }):null;
 // A white foreground may depend on a CSS gradient. Accept only computed
 // linear gradients with numeric colour stops, never arbitrary background URLs.
 const bg=wrap && getComputedStyle(wrap).backgroundImage;
 const gradient=bg && /^linear-gradient[(][ a-z0-9.,%()_-]{1,360}[)]$/i.test(bg)
    && !/(?:url|image|var|attr|element)/i.test(bg) ? bg : null;
 // External CSS can paint a backdrop via a pseudo element or an image.
 // Do not export its URL. Preserve a solid backdrop or ensure readable text.
 const rgb=v=>v?.match(/^rgb[(]([0-9]+), ([0-9]+), ([0-9]+)[)]$/)?.slice(1).map(Number);
 const light=v=>v && (v[0]*.213+v[1]*.715+v[2]*.072)>200;
 let backdrop=null,contrast=false;
 if(layout&&!gradient&&light(rgb(getComputedStyle(desc).color))&&light(rgb(getComputedStyle(wrap).backgroundColor))){
    for(const pseudo of ['::before','::after']){
      const layer=getComputedStyle(wrap,pseudo),color=layer.backgroundColor;
      if(layer.content!=='none'&&rgb(color)&&!light(rgb(color))){backdrop=color;break}
    }
    contrast=!backdrop;
 }
 return {layout,gradient,backdrop,contrast,url:image.currentSrc||image.src,title:title?.innerText?.trim().slice(0,120),
         text:(title?desc:text).innerText.trim().slice(0,300),
         w:image.width,h:image.height, label:card.querySelector('.carbon-poweredby')?.innerText.slice(0,48)};
}""".replace("BOX_PROPS", BOX_PROPERTIES)

INSERT = """<script>(data=>{
 function mount(){
   const slot=document.getElementById('_carbonads_js');
   if (!slot || slot.tagName!=='SCRIPT' || document.getElementById('carbonads'))return;
   const add=(p,t,c,s)=>{const el=document.createElement(t);if(c)el.className=c;
       if(s)el.textContent=s;p.append(el);return el};
   const card=document.createElement('div');card.id='carbonads';card.inert=true;
   card.title='离线存档 · 静态赞助信息';
   const compact=!!data.layout;
   const root=compact?add(card,'div','carbon-responsive--narrow'):add(card,'span');
   const wrap=compact?add(root,'div','carbon-responsive-wrap'):add(root,'span','carbon-wrap');
   const holder=add(wrap,'a','carbon-img'), img=add(holder,'img');
   img.width=data.w;if(data.h||!data.image)img.height=data.h;img.alt=data.label||'';
   if(data.image)img.src=data.image;else img.style.visibility='hidden';
   const text=add(wrap,'a','carbon-text');
   const title=compact&&data.title?add(text,'span','carbon-title',data.title):null;
   const desc=compact?add(text,'span','carbon-description'):text;
   desc.textContent=data.text;
   const by=add(root,'a','carbon-poweredby',data.label);
   if(compact){
     [root,wrap,holder,img,text,desc,by,...(title?[title]:[])].forEach((el,i)=>{
       BOX_PROPS
         .forEach((name,j)=>{const v=data.layout[i][j];if(v)el.style.setProperty(name,v)});
     });
     if(data.gradient)wrap.style.backgroundImage=data.gradient;
     if(data.backdrop)wrap.style.backgroundColor=data.backdrop;
     if(data.contrast)for(const el of [text,desc,title])if(el)el.style.color='#30343a';
     img.style.maxWidth='100%';
     if(!data.image)img.style.visibility='hidden';
   }
   slot.after(card);
   // An unavailable network widget can hide its own slot. Preserve only
   // the inert public card, and respect the surrounding panel's close control.
   const box=slot.parentElement;
   if(box.classList.contains('VPCarbonAds')){
     const restore=()=>{
       if(!card.isConnected)return;
       if(box.style.display==='none' && !box.nextElementSibling?.getClientRects().length){
         box.style.removeProperty('display');
       }
     };
     restore();
     const observer=new MutationObserver(restore);
     observer.observe(box,{attributes:true,attributeFilter:['style']});
     setTimeout(()=>observer.disconnect(),6000);
   }
 }
 const watch=new MutationObserver(mount);watch.observe(document.documentElement,{subtree:true,childList:true});
 mount();setTimeout(()=>watch.disconnect(),4500);
})(PAYLOAD)</script>""".replace("BOX_PROPS", BOX_PROPERTIES)


def card_asset(req):
    u = urlsplit(req.url)
    return (
        req.resource_type == "image"
        and req.method == "GET"
        and u.scheme == "https"
        and u.netloc in {"srv.carbonads.net", "cdn.carbonads.net", "cdn.carbonads.com"}
        and u.path.startswith("/static/")
    )


def embedded_bitmap(url, images):
    if len(url) <= 220000 and re.fullmatch(
        r"data:image/(?:jpeg|png|webp|avif|gif);base64,[A-Za-z0-9+/]+=*", url
    ):
        return url
    request = images.get(url)
    if request is None:
        return None
    with suppress(Error, ValueError):
        res = request.response()
        if (
            not res
            or res.status != 200
            or int(res.headers.get("content-length") or 0) > 160000
        ):
            return None
        mime = res.headers.get("content-type", "").split(";")[0].lower().strip()
        if mime not in {
            "image/jpeg",
            "image/jpg",
            "image/png",
            "image/webp",
            "image/avif",
            "image/gif",
        }:
            return None
        data = res.body()
        if 0 < len(data) <= 160000:
            return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
    return None


def preserve_card(page, doc, images):
    if not re.search(r"</body\s*>", doc, re.IGNORECASE):
        return doc
    with suppress(Error, ValueError):
        card = page.evaluate(CARD)
        if not card or not 8 <= card["w"] <= 520 or not 0 <= card["h"] <= 520:
            return doc
        url = card.pop("url")
        # A missing optional bitmap should not remove the text or collapse
        # the measured box. Never refetch a lost resource or use an outbound URL.
        card["image"] = embedded_bitmap(url, images)
        # The load event can arrive just ahead of requestfinished. Drain
        # that event without a refetch, only when this exact image is missing.
        if not card["image"] and url.startswith("https://") and url not in images:
            page.wait_for_timeout(90)
            card["image"] = embedded_bitmap(url, images)
        payload = json.dumps(card).replace("<", r"\u003c")
        return re.sub(
            r"</body\s*>",
            lambda m: INSERT.replace("PAYLOAD", payload) + m[0],
            doc,
            count=1,
            flags=re.IGNORECASE,
        )
    return doc
