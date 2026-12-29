// The server decides, both here and on submission. Only a matching preview can be charged.
export const artwork = {
  data() {
    return {
      promptTab: '', creationClock: Date.now(), creationOffset: 0,
      imageConfig: { ready: false, model: '' },
      imageForm: { mode: 'environment', model: '', base_url: '', api_key: '', protocol: 'images' },
      savingImage: false, imageConfigError: '', routeError: '',
      routeResult: { prompt: '', output: 'web', reason: '' },
    };
  },
  computed: {
    creating() {
      return this.view === 'task' && this.isGenTask(this.selectedTask) &&
        ['pending', 'running'].includes(this.selectedTask.status);
    },
    creationData() {
      const task = this.selectedTask || {};
      const trace = task.stats?.creation || {};
      const report = task.stats?.generate || {};
      const plan = trace.plan || report;
      const brief = trace.brief || report.brief || {};
      const description = task.studio?.description || task.request?.description || report.description || '';
      const webPlan = [brief.summary, brief.concept, ...(Array.isArray(brief.highlights) ? brief.highlights : [])]
        .filter(Boolean).join('\n\n');
      const views = [
        ['original', '原始提示词', description],
        ['scene', '场景要求', task.studio && !plan.prompt ? task.studio.prompt : ''],
        ['guides', '构图建议', Object.values(plan.guides || {}).join('\n\n')],
        ['sent', '发送内容', plan.prompt],
        ['revised', '模型改写', plan.revised_prompt],
        ['bounds', '边界校验', brief.bounds],
        ['brief', '设计方案', webPlan],
      ].filter(v => v[2]);
      const current = views.find(v => v[0] === this.promptTab) || (this.creating ? views.at(-1) : views[0]);
      const active = this.creating && task.status === 'running';
      const elapsed = active && trace.started_ms ?
        Math.max(0, Math.floor((this.creationClock + this.creationOffset - trace.started_ms) / 1000)) :
        (trace.elapsed_s ?? report.elapsed_s);
      const events = trace.events || [];
      const rows = events.map((ev, i) => {
        const end = events[i+1]?.at ?? elapsed;
        return { ...ev, seconds: end == null ? '—' : Math.max(0, end - ev.at).toFixed(1) + ' 秒' };
      });
      const usage = task.usage || (this.taskTokens.id === task.id ? this.taskTokens : {});
      const input = usage.tokens_in ?? report.tokens?.in ?? 0;
      const output = usage.tokens_out ?? report.tokens?.out ?? 0;
      const total = input + output;
      const local = task.request?.screenshot_mode === 'local';
      const charge = total && usage.calls && !usage.unpriced && usage.cost != null ?
        this.llmMoney(usage.cost, false, false, usage.currency) : '';
      const state = task.status === 'completed' ? '已完成' : task.status === 'failed' ? '生成中断' :
        task.status === 'pending' ? '等待调度' : task.stage || '准备生成';
      return { views, current, elapsed, rows, state, local, input, output, total, usage, charge,
        pct: Math.max(0, Math.min(100, task.progress || 0)), model: trace.model || report.ai_model || '',
        guides: Object.keys(plan.guides || {}), size: this.canvasName(plan.size || task.request?.size),
        quality: { low:'草稿', medium:'标准', high:'高清' }[report.quality || task.request?.quality] || '自动画质' };
    },
    autoPrompt() {
      return this.gen.kind === 'description' && this.gen.output === 'auto' ? this.gen.description.trim() : '';
    },
    detecting() {
      return !!this.autoPrompt && this.autoPrompt !== this.routeResult.prompt;
    },
    imageMode() {
      return this.gen.kind === 'description' && (this.gen.output === 'image' ||
        (this.gen.output === 'auto' && !!this.autoPrompt && !this.detecting && this.routeResult.output === 'image'));
    },
    outputReady() {
      if (this.gen.kind === 'screenshot') return true;
      return this.imageMode ? this.imageConfig.ready : this.genReady;
    },
    selectedArtwork() {
      return this.taskKind(this.selectedTask) === 'image' ? this.selectedTask.stats?.generate : null;
    },
  },
  watch: {
    selectedTaskId() { this.promptTab = ''; },
    'selectedTask.server_ms'(value) {
      if (value) {
        this.creationClock = Date.now();
        this.creationOffset = value - this.creationClock;
      }
    },
    creating(active) {
      clearInterval(this._creationTimer);
      if (active) {
        this.creationClock = Date.now();
        this._creationTimer = setInterval(() => { this.creationClock = Date.now(); }, 1000);
      }
    },
    autoPrompt(value) {
      clearTimeout(this._intentTimer);
      this._intentController?.abort();
      this.routeError = '';
      this.gen.error = '';
      if (value && value !== this.routeResult.prompt) {
        this._intentTimer = setTimeout(() => this.detectOutput(value), 200);
      }
    },
    'gen.output'() { this.gen.error = ''; },
    'gen.kind'() { this.gen.error = ''; },
  },
  beforeUnmount() {
    clearInterval(this._creationTimer);
    clearTimeout(this._intentTimer);
    this._intentController?.abort();
  },
  methods: {
    canvasName(value) {
      return { '1024x1024':'方形 1∶1', '1536x1024':'横向 3∶2', '1024x1536':'竖向 2∶3' }[value] || '自动构图';
    },
    async detectOutput(prompt) {
      this._intentController?.abort();
      const control = new AbortController();
      this._intentController = control;
      try {
        const response = await fetch('/api/v4/generate/intent', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ description: prompt }), signal: control.signal,
        });
        if (!response.ok) throw new Error();
        const route = await response.json();
        if (this.autoPrompt === prompt) this.routeResult = { prompt, ...route };
      } catch (error) {
        if (!control.signal.aborted) this.routeError = '无法判断类型，请手动选择图片或网页。';
      }
    },
    configureImage() {
      this.cfgActive = 'cfg-image';
      this.navigate('settings');
    },
    async loadImageProvider() {
      const response = await fetch('/api/v4/admin/image-provider');
      if (response.ok) this.imageForm = { ...await response.json(), api_key: '' };
    },
    async saveImageProvider() {
      if (this.savingImage) return;
      this.savingImage = true;
      this.imageConfigError = '';
      try {
        const { mode, protocol, model, base_url, api_key } = this.imageForm;
        const response = await fetch('/api/v4/admin/image-provider', {
          method: 'PUT', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode, protocol, model, ...(mode === 'custom' ? { base_url, api_key } : {}) }),
        });
        const data = await response.json();
        if (!response.ok) { this.imageConfigError = data.error || '保存失败'; return; }
        this.imageForm = { ...data, api_key: '' };
        await this.loadAiConfig();
        this.toast(data.ready ? '生图配置已保存' : '已保存，当前没有可用的生图配置');
      } catch {
        this.imageConfigError = '未能保存生图设置，请检查连接。';
      } finally {
        this.savingImage = false;
      }
    },
    editArtwork() {
      const art = this.selectedArtwork || this.selectedTask.request;
      Object.assign(this.gen, { kind: 'description', description: this.selectedTask.studio?.description || art.description, output: 'image',
        size: art.requested_size || art.size || 'auto', quality: art.quality || 'auto', error: '' });
      this.navigate('generate');
    },
  },
};
