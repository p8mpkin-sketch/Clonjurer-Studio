const empty = () => ({
  description: '', brand: '', palette: 'auto', types: [], scenes: {}, web_quality:'standard', renderers:{video:'auto',model:'auto',audio:'auto'}, project_id: '',
});
export const studioFour = {
  data() {
    return {
      s4: empty(), s4Catalog: null, s4Plan: null, s4Pending:false, s4Error:'', s4Search:'',
      s4Multi:false, s4Style:false, s4Busy:false, s4Focus:'', s4Samples:{},
      s4Tones: {auto:'自动选色',mint:'松林',ocean:'深海',sunset:'落日',iris:'鸢尾'},
    };
  },
  computed:{
    s4List(){return this.s4Catalog?.types || []},
    s4Type(){return this.s4List.find(t=>t.id===this.s4Focus)},
    s4HasWeb(){
      const kinds=this.s4.types.length?this.s4.types:(this.s4Plan?.jobs||[]).map(j=>j.type);
      return kinds.some(t=>['site','prototype','app','chart','live','game'].includes(t));
    },
    s4Providers(){
      const selected=this.s4.types.length?this.s4.types:(this.s4Plan?.jobs||[]).map(j=>j.type);
      return [
        {id:'video',title:'视频',local:'本地动态图形',key:'fal',name:'fal · Veo 3.1 Fast'},
        {id:'model',title:'三维',local:'参数化几何体',key:'fal',name:'fal · Hunyuan 3D Pro'},
        {id:'audio',title:'音频',local:'系统旁白',key:'sound',name:'Sound · 原创器乐'}
      ].filter(r=>selected.includes(r.id));
    },
    s4Spec(){return JSON.stringify(this.s4)},
    s4Ready(){return this.s4Plan && !this.s4Plan.jobs.some(j=>j.missing.length) && !this.s4Pending},
    s4Gallery(){
      const q=this.s4Search.trim().toLowerCase();
      if (q || this.s4Focus) return this.s4List.filter(t=>!this.s4Focus||this.s4Focus===t.id)
        .flatMap(t=>t.scenes.filter(s=>(s+t.label+t.format).toLowerCase().includes(q))
          .map(scene=>({t,scene})));
      return ['image','video','site','slides','webgl','game','brand','app','audio','document','chart','live','model','prototype']
        .map(k=>this.s4List.find(t=>t.id===k)).filter(Boolean)
        .map(t=>({t,scene:this.s4Samples[t.id]?.[0]}));
    },
    s4FileTask(){return this.view==='task' && this.selectedTask?.target_url?.startsWith('uir:generate:studio:')},
    s4Report(){return this.s4FileTask ? this.selectedTask?.stats?.generate : null},
    s4Preview(){
      const item=this.s4Report;
      const id=this.selectedTask?.id;
      if(!id||!item)return '';
      if(['audio','video'].includes(item.target))
        return this.s4FileLink(item.files.findIndex(f=>/\.(wav|mp4)$/.test(f.name)),true);
      return (this.auth.previewBase||'')+'/preview/'+id+'/delivery/index.html';
    },
  },
  watch:{
    view(page){
      if(page==='studio')this.s4Load();
      else this.$refs.s4Review?.close();
    },
    'workspace.id'(id,old){
      if(old && id!==old){this.s4=empty();this.s4Plan=null;this.s4Focus='';this.s4Multi=false;}
    },
    s4Spec(){
      if(this.s4.revision_of){
        const prev=this._s4Parent;
        if(!prev || this.s4.description!==prev.description || this.s4.types.length!==1 ||
          this.s4.types[0]!==prev.type || (this.s4.scenes[prev.type]||'')!==prev.scene){
          delete this.s4.revision_of;
        }
      }
      clearTimeout(this._s4Timer);
      this._s4Abort?.abort();
      this.s4Error=''; this.s4Plan=null;
      this.s4Pending=!!this.s4.description.trim();
      if(this.s4Pending)this._s4Timer=setTimeout(()=>this.s4PreviewPlan(false),320);
    },
  },
  beforeUnmount(){clearTimeout(this._s4Timer);this._s4Abort?.abort()},
  methods:{
    s4Open(){
      if(!this.s4.description.trim() && this.gen.kind==='description'){
        this.s4.description=this.gen.description.trim();
      }
      this.navigate('studio');
    },
    s4Clear(){
      this.s4=empty();this.s4Plan=null;this.s4Multi=false;this.s4Style=false;
      this._s4Example='';this.s4Focus='';this.s4Search='';this.$refs.s4Input?.focus();
    },
    async s4Load(){
      this.s4Error='';
      try{
        const [r,examples]=await Promise.all([fetch('/api/v4/studio/catalog'),fetch('/static/studio4/examples.json')]);
        if(!r.ok) throw Error();
        this.s4Catalog=await r.json();
        if(examples.ok) this.s4Samples=await examples.json();
        this.loadProjects();
      }catch{this.s4Error='无法加载创作目录，请检查连接后重试。'}
    },
    s4Pick(k){
      if(this._s4Example===this.s4.description&&!this.s4Multi)this.s4.description='';
      this.s4Search='';
      if(!k){this.s4.types=[];this.s4.scenes={};this.s4Focus='';return;}
      const active=this.s4.types.includes(k);
      if(this.s4Multi) {
        if(active){ this.s4.types=this.s4.types.filter(v=>v!==k);delete this.s4.scenes[k]; }
        else this.s4.types.push(k);
      }else{
        this.s4.types=active?[]:[k];this.s4.scenes={};
      }
      this.s4Focus=this.s4.types.at(-1)||'';
    },
    s4Choose(t,scene){
      if(!this.s4.types.includes(t.id))this.s4Pick(t.id);
      this.s4Focus=t.id;
      this.s4.scenes[t.id]=scene;
      const sample=this.s4Samples[t.id];
      if(!this.s4.description.trim() || this._s4Example===this.s4.description){
        this._s4Example=sample?.[0]===scene ? sample[1] : '创作'+scene+'，'+t.directions[scene]+'。';
        this.s4.description=this._s4Example;
      }
      this.$nextTick(()=>{this.$refs.s4Input?.focus();this.$refs.s4Page?.scrollTo({top:0})});
    },
    s4ToggleMulti(){
      this.s4Multi=!this.s4Multi;
      if(!this.s4Multi && this.s4.types.length>1){
        const k=this.s4Focus;
        this.s4.types=[k];this.s4.scenes=this.s4.scenes[k]?{[k]:this.s4.scenes[k]}:{};
      }
      if(this.s4Multi)this.s4Style=true;
    },
    async s4PreviewPlan(open){
      clearTimeout(this._s4Timer);
      this._s4Abort?.abort();
      if(!this.s4.description.trim()){this.$refs.s4Input?.focus();return;}
      const request=this.s4Spec, controller=this._s4Abort=new AbortController();
      this.s4Pending=true;this.s4Error='';
      try{
        const r=await fetch('/api/v4/studio/plan',{method:'POST',body:request,headers:{'Content-Type':'application/json'},signal:controller.signal});
        const result=await r.json();
        if(request!==this.s4Spec || controller.signal.aborted)return;
        if(!r.ok)throw Error(result.error||'生成计划不可用');
        this.s4Plan=result;
        if(open){await this.$nextTick();this.$refs.s4Review?.showModal();}
      }catch(e){if(!controller.signal.aborted)this.s4Error=e.message||'计划暂不可用';}
      finally{if(!controller.signal.aborted)this.s4Pending=false;}
    },
    async s4Submit(){
      if(this.s4Busy||!this.s4Ready)return;
      this.s4Busy=true;this.s4Error='';
      try{
        const r=await fetch('/api/v4/studio/create',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...this.s4,submission_id:this.s4Plan.submission_id,fingerprint:this.s4Plan.fingerprint})});
        const result=await r.json();
        if(!r.ok){this.s4Error=result.error||'提交失败';return;}
        this.$refs.s4Review?.close();
        this.toast('已创建 '+result.tasks.length+' 项作品');
        if(this.view==='studio')await this.openTaskById(result.tasks[0].id);
      }catch{this.s4Error='未收到确认，请先在任务库核对，避免重复提交。';}
      finally{this.s4Busy=false;}
    },
    s4FileLink(i,inline=false){return '/api/v4/studio/'+this.selectedTask.id+'/files/'+i+(inline?'?inline=1':'')},
    s4Reuse(revise=false){
      const j=this.selectedTask.studio;
      if(!j)return;
      this.s4={...empty(),description:j.description,brand:j.brand,palette:j.palette,types:[j.type],
        scenes:j.scene?{[j.type]:j.scene}:{},project_id:this.selectedTask.project_id||''};
      if(revise===true){
        this.s4.revision_of=this.selectedTask.id;
        this._s4Parent={description:j.description,type:j.type,scene:j.scene||''};
      }
      if(j.writer&&j.writer===this.s4Catalog?.refine_model)this.s4.web_quality='refine';
      if(j.renderer==='sound'&&j.options?.duration)this.s4.sound_seconds=j.options.duration;
      if(j.type in this.s4.renderers)this.s4.renderers[j.type]=j.renderer||'local';
      this.s4Focus=j.type;this.s4Multi=false;this.s4Search='';this.s4Style=!!j.brand||j.palette!=='auto';
      this.navigate('studio');
    },
  },
};
