export default {
  dockerTtlText(c) {
    if (!c.expires_at) return '不自动下线';
    const s = c.expires_in_s;
    if (s === null || s === undefined) return c.expires_at;
    if (s <= 0) return '即将下线';
    if (s < 3540) return Math.max(1, Math.round(s / 60)) + ' 分钟后';
    if (s < 86400) return Math.round(s / 3600) + ' 小时后';
    return Math.round(s / 86400) + ' 天后';
  },
  async dockerExtend(c) {
    try {
      const r = await fetch('/api/tasks/' + c.task_id + '/docker/extend', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hours: 24 }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '操作失败');
        return;
      }
      this.toast('已延长到 24 小时后');
      await this.loadDocker();
    } catch (e) {
      this.toast('网络错误');
    }
  },
  dockerStatusMeta(s) {
    if (s === 'running')
      return {
        badge: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
        dot: 'bg-emerald-400 ',
        label: '运行中',
      };
    if (s === 'dead' || s === 'unhealthy' || s === 'failed')
      return {
        badge: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
        dot: 'bg-rose-400',
        label: '启动失败',
      };
    if (s === 'deploying' || s === 'starting')
      return {
        badge: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
        dot: 'bg-amber-400 ',
        label: '启动中',
      };
    return {
      badge: 'border-white/[0.08] bg-slate-500/10 text-slate-400',
      dot: 'bg-slate-500',
      label: s === 'stopped' || s === 'exited' ? '已停止' : s === 'missing' ? '容器已不在' : s,
    };
  },
  async dockerTaskAction(taskId, action) {
    if (
      action === 'remove' &&
      !confirm(
        '销毁这个部署？\n\n会删除：容器、独立镜像，并释放端口。\n不会删除：克隆任务和下载包，之后可以重新部署。',
      )
    )
      return;
    try {
      const r = await fetch('/api/tasks/' + taskId + '/docker/' + action, { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '操作失败');
        return;
      }
      this.toast(
        { stop: '已停止', restart: '已重启', start: '已启动', remove: '已销毁，端口已释放' }[action] ||
          '操作成功',
      );
      await this.loadDocker();
    } catch (e) {
      this.toast('网络错误');
    }
  },
  async archiveStart(body) {
    if (this.archiveJob && this.archiveJob.state === 'running') {
      this.toast('已有一个存档在打包');
      return;
    }
    try {
      const r = await fetch('/api/v4/archive/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (r.status === 401) {
        this.handleAuthExpired();
        return;
      }
      const d = await r.json();
      if (!r.ok) {
        this.toast(d.error || '打包失败');
        return;
      }
      this.archiveJob = d.job;
      this.archivePoll();
    } catch (e) {
      this.toast('网络错误');
    }
  },
  archivePoll() {
    clearTimeout(this._arcTimer);
    const tick = async () => {
      const cur = this.archiveJob;
      if (!cur || cur.state !== 'running') return;
      try {
        const d = await fetch('/api/v4/archive/jobs').then((r) => r.json());
        const j = (d.jobs || []).find((x) => x.id === cur.id);
        if (!j) {
          this.archiveJob = null;
          return;
        }
        this.archiveJob = j;
        if (j.state === 'done') {
          this.archiveSave();
          return;
        }
        if (j.state !== 'running') return;
      } catch (e) {
        /* 下一轮再试 */
      }
      this._arcTimer = setTimeout(tick, 1000);
    };
    this._arcTimer = setTimeout(tick, 400);
  },
  async archiveResume() {
    try {
      const r = await fetch('/api/v4/archive/jobs');
      if (!r.ok) return;
      const jobs = (await r.json()).jobs || [];
      const j = jobs.find((x) => x.state === 'running') || jobs.filter((x) => x.state === 'done').pop();
      if (j && !this.archiveJob) {
        this.archiveJob = j;
        if (j.state === 'running') this.archivePoll();
      }
    } catch (e) {
      /* 未登录或离线 */
    }
  },
  archiveSave() {
    const a = document.createElement('a');
    a.href = '/api/v4/archive/jobs/' + this.archiveJob.id + '/download';
    a.download = '';
    document.body.appendChild(a);
    a.click();
    a.remove();
  },
  async archiveClose() {
    const j = this.archiveJob;
    if (!j) return;
    if (j.state !== 'running') this.archiveJob = null;
    try {
      await fetch('/api/v4/archive/jobs/' + j.id, { method: 'DELETE' });
    } catch (e) {
      /* 临时包 1 小时后自动清 */
    }
  },
  archiveProject(p) {
    this.archiveStart({ project: p.id });
  },
  archiveAll() {
    this.archiveStart({ all: true });
  },
  archiveSelected() {
    const ids = [...this.selectedIds];
    if (!ids.length) return;
    const busy = this.tasks.filter(
      (t) => this.selectedIds.has(t.id) && ['pending', 'running'].includes(t.status),
    ).length;
    if (busy === ids.length) {
      this.toast('运行中的任务需等结束后再打包');
      return;
    }
    if (busy) this.toast('已跳过 ' + busy + ' 个运行中的任务');
    this.archiveStart({
      tasks: this.selTasks.filter((t) => !['pending', 'running'].includes(t.status)).map((t) => t.id),
    });
  },
  openImport() {
    const pid = this.view === 'tasks' && this.currentProjectId ? String(this.currentProjectId) : '';
    this.importModal = { open: true, file: null, project: pid, busy: false, pct: 0, result: null, error: '' };
    this.$nextTick(() => window.lucide && lucide.createIcons());
  },
  runImport() {
    const m = this.importModal;
    if (!m.file || m.busy) return;
    m.busy = true;
    m.pct = 0;
    m.error = '';
    m.result = null;
    const fd = new FormData();
    fd.append('file', m.file);
    if (m.project) fd.append('project_id', m.project);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/v4/archive/import');
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) m.pct = Math.round((e.loaded / e.total) * 100);
    };
    xhr.onload = async () => {
      m.busy = false;
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || '{}');
      } catch (e) {
        /* 非 JSON */
      }
      if (xhr.status === 401) {
        this.handleAuthExpired();
        return;
      }
      if (xhr.status !== 201) {
        m.error = data.error || '导入失败（' + xhr.status + '）';
        return;
      }
      m.result = data;
      await Promise.all([this.loadProjects(), this.refreshTasks(), this.refreshTelemetry()]);
    };
    xhr.onerror = () => {
      m.busy = false;
      m.error = '网络错误，上传中断';
    };
    xhr.send(fd);
  },
  exportProject(p) {
    this.toast('正在打包项目「' + p.name + '」全部 ZIP…');
    window.open('/api/v4/projects/' + p.id + '/export', '_blank');
  },
  handleAuthExpired() {
    if (this.auth.required && !this.auth.user) return; // 门已在
    this.auth.user = null;
    this.auth.capabilities = {};
    this.auth.required = true;
    this.stopPolling();
    this.toast('⚠️ 登录会话已过期，请重新登录');
  },
  async loadAuth() {
    try {
      const r = await fetch('/api/auth/state');
      if (!r.ok) throw new Error('连接失败');
      const data = await r.json();
      this.auth.required = !!data.required;
      this.auth.capabilities = data.capabilities;
      this.auth.openMode = !!data.open_mode;
      this.auth.user = data.user || null;
      this.auth.previewBase = data.preview_base || '';
      this.auth.setupToken = !!data.setup_token_required;
      this.auth.sessionHours = data.session_hours || 12;
      this.auth.lockPolicy = data.lock_policy || null;
      if (data.captcha_required && !this.auth.user) this.loadCaptcha();
      if (data.workspace) this.workspace = data.workspace;
    } catch (e) {
      this.connectionFailed = true;
      return;
    }
    this.connectionFailed = false;
    this.sessionReady = true;
    if (!this.invite.token) await this.checkInvite();
    if (this.auth.user && !this.workspace.id) {
      // 已登录但不属于任何工作区: 先建一个
      this.wsCreate = { open: true, name: '', busy: false, error: '' };
      return;
    }
    if (!this.auth.required || this.auth.user) this.proceed();
  },
  openAiLab(task) {
    if (this.aiBatchMode) {
      const s = new Set(this.aiBatchIds);
      if (s.has(task.id)) s.delete(task.id);
      else s.add(task.id);
      this.aiBatchIds = s;
      return;
    }
    this.previewTaskId = task.id;
    this.loadAiReportData();
  },
  async loadAiReportData() {
    try {
      const r = await fetch('/api/tasks/' + this.previewTaskId + '/ai_report');
      const d = await r.json();
      this.aiReport.data = d.exists ? d.report : null;
    } catch (e) {}
  },
  mockJsonHighlight(text) {
    const esc = String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return esc.replace(
      /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g,
      (m) => {
        let cls = 'json-num';
        if (/^"/.test(m)) cls = /:$/.test(m) ? 'json-key' : 'json-str';
        else if (/^(true|false)$/.test(m)) cls = 'json-bool';
        else if (/^null$/.test(m)) cls = 'json-null';
        return '<span class="' + cls + '">' + m + '</span>';
      },
    );
  },
  openRenameModal(p) {
    this.renameModal = {
      open: true,
      id: p.id,
      name: p.name,
      description: p.description || '',
      busy: false,
      error: '',
    };
    this.iconRefresh();
  },
};
