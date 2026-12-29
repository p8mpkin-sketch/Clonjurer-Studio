'use strict';
const D=JSON.parse(document.getElementById('content').textContent);
const $=s=>document.querySelector(s);
const $$=s=>[...document.querySelectorAll(s)];
function node(tag,text,style,hook){
 const el=document.createElement(tag);
 if(text!=null) el.textContent=text;
 if(style) el.className=style;
 if(hook) el.dataset.studio=hook;
 return el;
}
function bind(){
 for(const el of $$('[data-copy]')){
  const field=el.dataset.copy;
  if(field==='subtitle' && D.title.trim()===D.subtitle.trim()){el.hidden=true;continue}
  el.textContent=D[field];
 }
}
function button(text,action,style,hook){
 const b=node('button',text,style,hook); b.type='button'; b.addEventListener('click',action);return b;
}
const storage={
 key:document.body.dataset.composition+'|'+D.title,
 read(){try{return JSON.parse(localStorage.getItem(this.key))}catch{return null}},
 save(v){try{localStorage.setItem(this.key,JSON.stringify(v));return true}catch{return false}}
};
