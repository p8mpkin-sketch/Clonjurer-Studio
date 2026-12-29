// Deterministic frame renderer for both the movie and its cover.
const c=document.querySelector('canvas'),ctx=c.getContext('2d'),w=c.width,h=c.height,tau=2*Math.PI;
const [ink,accent,tint,paper]=brief.colors;
function rect(x,y,width,height,color){ctx.fillStyle=color;ctx.fillRect(x,y,width,height)}
function disk(x,y,r,color){ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,tau);ctx.fill()}
function line(text,x,y,px,color,max) {
  ctx.font='650 '+px+'px system-ui,sans-serif';
  if(ctx.measureText(text).width>max)ctx.font='650 '+Math.max(17,px*max/ctx.measureText(text).width)+'px system-ui,sans-serif';
  ctx.fillStyle=color;ctx.fillText(text,x,y,max);
}
window.seek = s=>{
  const n=brief.frames.length,at=(s%n+n)%n,i=Math.floor(at),t=at-i;
  const f=brief.frames[i],bg=i%2?ink:paper,fg=i%2?paper:ink;
  rect(0,0,w,h,bg);
  const vertical=h>=w, x=vertical?w/2:960, y=vertical?h*.36:340;
  ctx.save();ctx.translate(x,y);ctx.rotate(.16*Math.sin(s*3.1));
  if(f.shape==='波浪'){
    for(let j=0;j<25;j++){
      ctx.beginPath();ctx.strokeStyle=j%4===0?accent:fg;ctx.lineWidth=2.2;
      for(let k=0;k<=130;k++){
        const x=k*4-260;
        const y=Math.sin(k/22+s*3+j*.24)*90+j*13-155;
        k?ctx.lineTo(x,y):ctx.moveTo(x,y);
      }ctx.stroke();
    }
  }else if(f.shape==='日出'){
    disk(0,0,248,tint);disk(0,60-165*Math.sin(t*1.56),118,accent);
    for(let j=0;j<13;j++)rect(-251,50+j*16,502,8+j*.55,bg);
  }else if(f.shape==='花瓣'){
    ctx.rotate(t*.68);for(let j=0;j<12;j++){
      ctx.rotate(tau/12);ctx.beginPath();ctx.ellipse(118,0,132,36+8*Math.cos(s*3),0,0,tau);
      ctx.fillStyle=j%2?accent:tint;ctx.fill();
    }disk(0,0,68,fg);
  }else{
    for(let j=0;j<10;j++){disk(23*Math.sin(3*s+j*.31),22*Math.cos(2*s+j*.36),260-j*25,[fg,accent,tint,bg][j%4]);}
  }
  ctx.restore();
  const enter=1-Math.pow(1-Math.min(1,t*4+.15),4);
  const margin=vertical?Math.round(w*.082):78;
  const column=vertical?w-margin*2:570;
  line(brief.title,margin,vertical?102:92,vertical?31:27,fg,column);
  ctx.save();ctx.globalAlpha=enter;
  const baseline=vertical?h*.735:352;
  line(f.heading,margin,baseline+70*(1-enter),vertical?78:91,fg,column);
  line(f.lead,margin,baseline+80+80*(1-enter),30,fg,column);
  ctx.restore();
  rect(margin,h-103,w-2*margin,3,i%2?tint:ink);
  rect(margin,h-107,(w-2*margin)*at/n,11,accent);
  line(String(i+1).padStart(2,'0')+'  /  '+String(n).padStart(2,'0'),margin,h-40,20,fg,330);
};
