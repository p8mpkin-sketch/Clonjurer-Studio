// Source of the offline GLB viewer. Rebuild with tools/studio4_viewer.sh.
import * as T from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';

const {doc, binary, live}=window.studioModel;
const canvas=document.querySelector('canvas');
const renderer=new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true});
renderer.setPixelRatio(Math.min(window.devicePixelRatio,2));
renderer.shadowMap.enabled=true;
renderer.shadowMap.type=T.PCFSoftShadowMap;
const scene=new T.Scene();
scene.background=new T.Color(live?doc.colors[0]:doc.colors[3]);
const camera=new T.PerspectiveCamera(34,1,.02,750);
const controls=new OrbitControls(camera,canvas);
controls.enableDamping=true;
controls.enablePan=false;
const key=new T.DirectionalLight(0xfff0db,2.45);
key.position.set(4,9,7); key.castShadow=true; key.shadow.mapSize.set(1024,1024);
scene.add(key,new T.HemisphereLight(0xf0f7ff,0xfff5ee,1.9));
const back=new T.DirectionalLight(0xc8e9ff,1.45);
back.position.set(-3,4,-5);scene.add(back);
let radius=0,playing=live,rotation=0,updateField=()=>{};
const galaxy=live&&doc.particles==='galaxy',wave=live&&doc.particles==='wave';
const gallery=live&&doc.scene==='交互展厅';
function resize(){
  renderer.setSize(innerWidth,innerHeight,false);
  camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();
  if(radius){
    camera.position.set(gallery ? .12:.32,galaxy?1.05:gallery ? .86:wave ? .42:.22,1).normalize()
      .multiplyScalar(radius*(gallery?5.3:galaxy||wave?4:4.6)/Math.min(1,camera.aspect));
    controls.update();
  }
}
window.addEventListener('resize',resize);
const data=Uint8Array.from(atob(binary),c=>c.charCodeAt(0));
new GLTFLoader().parse(data.buffer,'',gltf=>{
 const root=gltf.scene;
 const box=new T.Box3().setFromObject(root), center=box.getCenter(new T.Vector3());
 const dim=box.getSize(new T.Vector3());
 radius=Math.max(dim.x,dim.y,dim.z)/2;
 if(!radius||!Number.isFinite(radius))throw Error('Invalid geometry');
 const pivot=new T.Group();
 scene.add(pivot);
 if(!live){
   root.position.sub(center);pivot.add(root);
   const floor=new T.Mesh(new T.PlaneGeometry(200,200),new T.ShadowMaterial({opacity:.1}));
   floor.rotation.x=-Math.PI/2;floor.position.y=-dim.y/2-.01;floor.receiveShadow=true;scene.add(floor);
 }else{
   const anchor=new T.Group();anchor.position.sub(center);pivot.add(anchor);anchor.add(root);
   const moving=[];
   root.traverse(o=>{
     const m=o.name.match(/^part_(\d+)/);
     if(m && doc.parts[+m[1]]?.orbit)moving.push([o,doc.parts[+m[1]].orbit]);
   });
   moving.forEach(([o,speed])=>{
     const g=new T.Group();root.add(g);g.attach(o);g.userData.speed=speed;
   });
   if(galaxy || wave || doc.particles==='stars'){
     const geo=new T.BufferGeometry(), pts=[],rgb=[];
     const inner=new T.Color(doc.colors[1]), outer=new T.Color(doc.colors[2]);
     let seed=173;
     const noise=()=>((seed=seed*16807%2147483647)/2147483647);
     const count=galaxy?32000:wave?200*96:4200;
     for(let i=0;i<count;i++){
       const t=noise();
       if(galaxy){
         const r=Math.pow(t,1.25),a=i%4*Math.PI/2+5.8*r+(noise()-.5)*(.3+r*.7);
         const w=radius*(.045+Math.pow(noise(),3)*.21);
         pts.push(Math.cos(a)*r*1.45*radius+w*(noise()-.5),w*(noise()-.5),Math.sin(a)*r*1.45*radius+w*(noise()-.5));
         const c=inner.clone().lerp(outer,Math.min(1,r*1.8)).lerp(new T.Color(0xffffff),noise()*.5);
         rgb.push(c.r,c.g,c.b);
       }else if(wave){
         const x=i%200/199*2-1,z=Math.floor(i/200)/95*2-1;
         pts.push(x*radius*1.35,0,z*radius*.84);
         const c=outer.clone().lerp(inner,Math.pow(Math.abs(x),3));
         rgb.push(c.r,c.g,c.b);
       }else{
         const a=noise()*2*Math.PI,r=(.2+t*2)*radius;
         pts.push(Math.cos(a)*r,(noise()-.5)*radius*3,Math.sin(a)*r);
         rgb.push(outer.r,outer.g,outer.b);
       }
     }
     geo.setAttribute('position',new T.Float32BufferAttribute(pts,3));
     geo.setAttribute('color',new T.Float32BufferAttribute(rgb,3));
     const field=new T.Points(geo,new T.PointsMaterial({size:radius*(wave ? .019:galaxy ? .014:.009),vertexColors:true,transparent:true,opacity:wave ? .75:.83,depthWrite:false,blending:T.AdditiveBlending}));
     field.userData.speed=galaxy ? .06:0;
     if(galaxy)anchor.scale.setScalar(.34);
     if(wave){
       const pos=geo.getAttribute('position');
       updateField=t=>{
         for(let i=0;i<count;i++){
           const x=pts[3*i]/radius,z=pts[3*i+2]/radius;
           pos.setY(i,radius*(.14*Math.sin(x*6+z*3-t*1.6)+.09*Math.cos(z*7-t+x*2)+.06*Math.sin(t+x*4)));
         }
         pos.needsUpdate=true;
       };
       updateField(0);
     }
     pivot.add(field);
   }
 }
 root.traverse(o=>{if(o.isMesh){
   o.castShadow=!live;o.receiveShadow=!live;
   // Vertex colors represent the requested paint, not unlit metal.
   if(!doc.professional){o.material.metalness=.04;o.material.roughness=.68;}
 }});
 controls.minDistance=radius*1.18;controls.maxDistance=radius*15;camera.far=radius*80;resize();
 const motion=document.querySelector('#motion');
 function label(){motion.textContent=playing?'暂停':'播放';}
 label();motion.onclick=()=>{playing=!playing;label()};
 document.querySelector('#reset').onclick=()=>{controls.target.set(0,0,0);pivot.traverse(o=>{if(o.userData.speed)o.rotation.y=0});rotation=0;updateField(0);pivot.rotation.y=0;resize()};
 let prev=performance.now();
 function draw(now){
   const dt=Math.min(.05,(now-prev)/1000);prev=now;
   if(playing){
      rotation+=dt;updateField(rotation);pivot.rotation.y+=dt*(gallery ? .05:.14);
      pivot.traverse(o=>{if(o.userData.speed)o.rotation.y+=dt*o.userData.speed});
   }
   controls.update();renderer.render(scene,camera);
   window.studioReady=renderer.info.render.triangles;
   requestAnimationFrame(draw);
 }
 draw(prev);
},e=>{document.querySelector('h1').textContent='模型加载失败';console.error(e)});
