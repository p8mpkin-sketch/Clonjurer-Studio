export default {
  ringColor(task) {
    const s = task.similarity_score;
    if (s == null) return '#475569';
    if (s >= 95) return '#34d399';
    if (s >= 85) return '#818cf8';
    return '#fbbf24';
  },
  ringDash(task) {
    const c = 119.4;
    const s = task.similarity_score == null ? 0 : task.similarity_score;
    return ((Math.max(0, Math.min(100, s)) / 100) * c).toFixed(1) + ' ' + c;
  },
  stageIdx(stage) {
    const map = {
      排队调度: 0,
      DOM渲染: 0,
      CSSOM提取: 1,
      CAS并发下载: 2,
      资源重写: 2.6,
      视觉比对: 3,
      Flask构建打包: 4,
      完成: 5,
    };
    return map[stage] !== undefined ? map[stage] : 0;
  },
  stepperDot(task, i) {
    if (task.status === 'completed') return 'bg-emerald-400 border-emerald-300';
    if (task.status === 'failed')
      return i <= this.stageIdx(task.stage) ? 'bg-rose-500 border-rose-400' : 'bg-slate-800 border-slate-700';
    const idx = this.stageIdx(task.stage);
    if (idx > i) return 'bg-emerald-400 border-emerald-300';
    if (Math.abs(idx - i) < 0.5) return 'bg-amber-400 border-amber-300 ';
    return 'bg-slate-800 border-slate-700';
  },
  stepperGlow(task, i) {
    if (task.status === 'completed') return 'box-shadow:0 0 8px rgba(52,211,153,.6)';
    const idx = this.stageIdx(task.stage);
    if (idx > i) return 'box-shadow:0 0 8px rgba(52,211,153,.5)';
    if (Math.abs(idx - i) < 0.5) return 'box-shadow:0 0 10px rgba(251,191,36,.7)';
    return '';
  },
  stepperLabel(task, i) {
    if (task.status === 'completed') return 'text-emerald-300/90';
    const idx = this.stageIdx(task.stage);
    if (idx > i) return 'text-emerald-300/70';
    if (Math.abs(idx - i) < 0.5) return 'text-amber-300';
    return 'text-slate-600';
  },
  stepperLine(task, i) {
    const idx = task.status === 'completed' ? 5 : this.stageIdx(task.stage);
    return idx > i + 0.5 ? 'bg-emerald-400/50' : 'bg-slate-800';
  },

  /* ---------- 结构化终端 ---------- */
  stagePill(stage) {
    const map = {
      RENDER: 'bg-sky-500/15 text-sky-300 border border-sky-500/30',
      CSSOM: 'bg-violet-500/15 text-violet-300 border border-violet-500/30',
      'CAS-HIT': 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30',
      'CAS-MISS': 'bg-emerald-500/10 text-emerald-300/80 border border-emerald-500/20',
      CAS: 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30',
      'MOCK-API': 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30',
      CRAWL: 'bg-amber-500/15 text-amber-300 border border-amber-500/30',
      SIMILARITY: 'bg-fuchsia-500/15 text-fuchsia-300 border border-fuchsia-500/30',
      BUILD: 'bg-indigo-500/15 text-indigo-300 border border-indigo-500/30',
      SCHED: 'bg-slate-500/15 text-slate-400 border border-slate-500/30',
      PATCH: 'bg-amber-500/15 text-amber-300 border border-amber-500/30',
      INFO: 'bg-slate-500/15 text-slate-400 border border-slate-500/30',
      WARN: 'bg-amber-500/15 text-amber-300 border border-amber-500/30',
      ERROR: 'bg-rose-500/15 text-rose-300 border border-rose-500/30',
    };
    return map[stage] || 'bg-slate-500/15 text-slate-400 border border-slate-500/30';
  },
  toggleConsole() {
    if (this.consoleState === 0) this.consoleState = this.lastConsoleState || 1;
    else {
      this.lastConsoleState = this.consoleState;
      this.consoleState = 0;
    }
  },
  cycleConsoleHeight() {
    this.consoleState = this.consoleState === 1 ? 2 : 1;
  },

  /* ---------- 数据拉取 ---------- */
  async loadMatrixBatches() {
    const { ok, data } = await this.apiJson('/api/batches?summary=1');
    if (ok) this.matrixBatches = data.batches;
    else this.toast(data.error || '批次列表加载失败');
  },
  requestMatrix() {
    clearTimeout(this._matrixTimer);
    this.matrixLoading = true;
    this.matrixError = '';
    this._matrixTimer = setTimeout(() => this.refreshTasks(), 180);
  },
  turnMatrix(step) {
    if (this.matrixLoading) return;
    this.pg.page = Math.min(this.pgPages, Math.max(1, this.pg.page + step));
    this.selectedIds = new Set();
    this.matrixLoading = true;
    this.refreshTasks();
    this.$refs.matrixTop?.scrollIntoView({ block: 'start' });
  },
  selectProject(id) {
    this.currentProjectId = id;
    this.currentBatchId = '';
  },
  clearMatrixFilters() {
    this.selectProject('');
    this.searchQ = this.statusFilter = '';
    this.taskSort = 'recent';
    this.groupByDomain = false;
  },
  async refreshTasks() {
    clearTimeout(this._matrixTimer);
    const request = Symbol();
    this._tasksRequest = request;
    this._taskFetching = true;
    const matrix = this.view === 'tasks';
    const inspected = this.view === 'task' ? this.selectedTaskId : null;
    const filters = this.matrixFilters;
    const query = matrix ? '?' + filters + '&page=' + this.pg.page + '&size=' + this.pg.size : '';
    const current = () =>
      this._tasksRequest === request &&
      matrix === (this.view === 'tasks') &&
      inspected === (this.view === 'task' ? this.selectedTaskId : null) &&
      (!matrix || filters === this.matrixFilters);
    try {
      const r = await fetch(inspected ? '/api/tasks/' + inspected + '?summary=1' : '/api/tasks' + query, {
        signal: AbortSignal.timeout(20000),
      });
      if (!current()) return;
      if (r.status === 401) {
        this.handleAuthExpired();
        return;
      }
      if (inspected && r.status === 404) {
        this.toast('任务已移除或当前工作区无法访问');
        this.navigate(this.taskReturn);
        return;
      }
      const data = await r.json();
      if (!current()) return;
      if (inspected) {
        if (r.ok && data.task?.id === inspected) {
          const previous = this.selectedTask?.status;
          this.tasks = [data.task];
          if (data.task.usage) this.taskTokens = { id: inspected, ...data.task.usage };
          else if (previous !== data.task.status && ['completed','failed'].includes(data.task.status)) {
            this.loadTaskTokens(inspected);
          }
          this.tasksLoaded = true;
        }
        return;
      }
      if (!r.ok || !Array.isArray(data.tasks)) throw new Error(data.error || '任务列表加载失败');
      this.tasks = data.tasks;
      if (matrix) {
        const { page, size, total, scored, average } = data;
        this.pg = { page, size, total, scored, average };
        this.matrixError = '';
        if (this.selectedIds.size) this.selectedIds = new Set(this.selTasks.map((t) => t.id));
      }
      if (this.view === 'mockgen')
        this.mockGenTasks = this.tasks.filter(
          (t) => t.status === 'completed' && this.taskKind(t) === 'clone',
        );
      this.tasksLoaded = true;
    } catch (e) {
      if (current() && matrix) this.matrixError = '暂时无法读取任务，请检查连接后重试。';
    } finally {
      if (this._tasksRequest === request) this._taskFetching = false;
      if (current()) this.matrixLoading = false;
    }
  },
  async refreshTelemetry() {
    const request = (this._telemetryRequest = (this._telemetryRequest || 0) + 1);
    const workspace = this.workspace.id;
    try {
      const r = await fetch('/api/telemetry', { signal: AbortSignal.timeout(10000) });
      if (r.status === 401) {
        this.handleAuthExpired();
        return;
      }
      if (!r.ok) throw new Error();
      const data = await r.json();
      if (request !== this._telemetryRequest || workspace !== this.workspace.id) return;
      this.telemetry = data;
      this.batches = data.batches || [];
      this.telemetryFailed = false;
    } catch {
      if (request === this._telemetryRequest && workspace === this.workspace.id) this.telemetryFailed = true;
      return;
    }
    if (Date.now() - this.storageAt > 60000) this.loadStorage();
  },
  async loadStorage() {
    if (!this.isPlatformAdmin()) return;
    this.storageAt = Date.now();
    try {
      const r = await fetch('/api/v4/admin/storage');
      if (r.ok) this.storage = await r.json();
    } catch (e) {
      /* 存储占用只是参考信息 */
    }
  },
  async pruneExports() {
    if (this.pruning) return;
    if (
      !confirm(
        '删除可再生的导出包?\n只删工作空间仍在的已完成任务的 ZIP，下载时会自动重建；克隆工作空间不动。',
      )
    )
      return;
    this.pruning = true;
    try {
      const r = await fetch('/api/v4/admin/storage/prune_exports', { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.toast('❌ ' + (data.error || '清理失败'));
        return;
      }
      this.toast(`✅ 已清理 ${data.deleted} 个导出包, 释放 ${this.fmtBytes(data.freed_bytes)}`);
      await this.loadStorage();
    } catch (e) {
      this.toast('网络错误: ' + e);
    } finally {
      this.pruning = false;
    }
  },
  /* ---------- 基础 ---------- */
  fmtNum(n) {
    return Number(n || 0).toLocaleString();
  },
  fmtBytes(b) {
    b = Number(b || 0);
    if (b < 1024) return b + ' B';
    if (b < 1048576) return (b / 1024).toFixed(1) + ' KB';
    if (b < 1073741824) return (b / 1048576).toFixed(1) + ' MB';
    return (b / 1073741824).toFixed(1) + ' GB';
  },
  domainOf(url) {
    try {
      return new URL(url).hostname;
    } catch (e) {
      return (url || '').replace(/^https?:\/\//, '').split('/')[0];
    }
  },
  favBadge(task) {
    const domain = task.domain || this.domainOf(task.target_url) || '?';
    const letter = (domain.replace(/^www\./, '')[0] || '?').toUpperCase();
    let hash = 0;
    for (let i = 0; i < domain.length; i++) hash = (hash * 31 + domain.charCodeAt(i)) >>> 0;
    const palette = [
      ['#6366F1', '#8B5CF6'],
      ['#0EA5E9', '#22D3EE'],
      ['#F59E0B', '#F97316'],
      ['#10B981', '#34D399'],
      ['#EC4899', '#F472B6'],
      ['#8B5CF6', '#D946EF'],
    ];
    const [c1, c2] = palette[hash % palette.length];
    return (
      '<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 64 64">' +
      '<defs><linearGradient id="g' +
      hash +
      '" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="' +
      c1 +
      '"/><stop offset="1" stop-color="' +
      c2 +
      '"/>' +
      '</linearGradient></defs><rect width="64" height="64" rx="12" fill="url(#g' +
      hash +
      ')"/>' +
      '<text x="32" y="42" font-family="Inter,sans-serif" font-size="30" font-weight="700" ' +
      'fill="white" text-anchor="middle">' +
      letter +
      '</text></svg>'
    );
  },
  thumbErrsHas(id) {
    return this.thumbErrs.has(id);
  },
  thumbFail(id) {
    this.thumbErrs = new Set([...this.thumbErrs, id]);
  },
  setProjView(v) {
    this.projView = v;
    try {
      localStorage.setItem('cloner-proj-view', v);
    } catch (e) {}
    this.$nextTick(() => this.iconRefresh && this.iconRefresh());
  },
  projPeople(p) {
    const out = [];
    if (p.owner_name) out.push(p.owner_name);
    for (const n of p.contributors || []) if (n && !out.includes(n)) out.push(n);
    return out;
  },
  isMine(p) {
    const u = this.auth.user;
    if (!u) return false;
    const me = u.display_name || u.username;
    return p.created_by === u.username || (p.contributors || []).includes(me);
  },
  avTone(name) {
    let h = 0;
    for (const c of String(name || '')) h = (h * 31 + c.codePointAt(0)) >>> 0;
    return 'av-' + (h % 6);
  },
  async loadWorkspace() {
    try {
      const d = await fetch('/api/auth/state').then((r) => r.json());
      if (d.workspace) this.workspace = d.workspace;
    } catch (e) {}
  },
  dashTaskProject(t) {
    const pid = t.project_id;
    const p = this.projects.find((x) => x.id === pid);
    return p ? p.name : '未分组';
  },
  relTime(ts) {
    if (!ts) return '—';
    const t = new Date(String(ts).replace(' ', 'T') + (/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? '' : 'Z')).getTime();
    if (isNaN(t)) return String(ts).slice(5, 10);
    const s = (Date.now() - t) / 1000;
    if (s < 60) return '刚刚';
    if (s < 3600) return Math.floor(s / 60) + ' 分钟前';
    if (s < 86400) return Math.floor(s / 3600) + ' 小时前';
    if (s < 86400 * 7) return Math.floor(s / 86400) + ' 天前';
    const d = new Date(t);
    return d.getMonth() + 1 + ' 月 ' + d.getDate() + ' 日';
  },
  expiresIn(ts) {
    const t = new Date(String(ts).replace(' ', 'T') + (/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? '' : 'Z')).getTime();
    const s = (t - Date.now()) / 1000;
    if (isNaN(s)) return '—';
    if (s <= 0) return '已过期';
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + ' 分钟后过期';
    if (s < 86400) return Math.round(s / 3600) + ' 小时后过期';
    return Math.round(s / 86400) + ' 天后过期';
  },
  projThumbs(p) {
    return this.dashDone.filter((t) => t.project_id === p.id && !this.thumbErrs.has(t.id)).slice(0, 3);
  },
  thumbUrl(task) {
    return '/api/tasks/' + task.id + '/thumb/cloned?v=' + encodeURIComponent(task.updated_at || '') +
      (this.taskKind(task) === 'image' ? '&art=1' : '');
  },
  toast(msg) {
    // 文案里的 ✅/❌/⚠️ 前缀转成状态色点, 不在界面上显示 emoji
    let t = String(msg == null ? '' : msg),
      kind = 'info';
    const m = t.match(/^\s*(✅|❌|⚠️?|⏸|▶|📦)\uFE0F?\s*/u);
    if (m) {
      kind = { '✅': 'ok', '❌': 'bad', '⚠': 'warn', '⚠️': 'warn' }[m[1]] || 'info';
      t = t.slice(m[0].length);
    } else if (/^(已|正在)/.test(t)) kind = 'ok';
    this.toastKind = kind;
    this.toastMsg = t;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(
      () => {
        this.toastMsg = '';
      },
      kind === 'bad' ? 4000 : 2400,
    );
  },
  iconRefresh() {
    this.$nextTick(() => {
      if (window.lucide) window.lucide.createIcons();
    });
  },
  statusText(s) {
    return (
      {
        pending: '排队中',
        running: '运行中',
        completed: '已完成',
        partial: '部分完成',
        failed: '失败',
        cancelled: '已取消',
      }[s] || s
    );
  },
  statusBadge(s) {
    return (
      {
        pending: 'bg-slate-500/10 text-slate-400 border-transparent',
        running: 'bg-amber-500/10 text-amber-300 border-transparent',
        completed: 'bg-emerald-500/10 text-emerald-300 border-transparent',
        failed: 'bg-rose-500/10 text-rose-300 border-transparent',
      }[s] || 'bg-slate-500/10 text-slate-400 border-transparent'
    );
  },

  /* ---------- M3 Docker 一键部署 ---------- */
  /* ---------- 短链管理 ---------- */
};
