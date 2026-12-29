export default {
  dockerLogLines(text) {
    return String(text || '')
      .split('\n')
      .map((ln) => {
        let cls = '';
        if (/^[\[\(]?\d{4}-\d{2}-\d{2}[T ]/.test(ln)) cls = 'ln-ts ';
        if (/ERROR|FATAL|Traceback|exited|unhealthy/i.test(ln)) cls += 'ln-err';
        else if (/WARNING|WARN\b/i.test(ln)) cls += 'ln-warn';
        else if (/Listening|started|Running|Booted|200 OK/i.test(ln)) cls += 'ln-ok';
        return { t: ln, cls };
      });
  },
  async loadDocker() {
    try {
      const r = await fetch('/api/v4/docker/summary');
      if (!r.ok) return;
      const data = await r.json();
      this.docker.available = !!data.available;
      this.docker.hint = data.hint || '';
      this.docker.version = data.version || '';
      this.docker.list = data.containers || [];
      this.dockerSummary = {
        total: data.total || 0,
        running: data.running || 0,
        stopped: data.stopped || 0,
        ports: data.ports || 0,
      };
      this.dockerMeta = {
        default_mode: data.default_mode || (data.available ? 'fast' : 'process'),
        runtime: data.runtime || {},
      };
      this.$nextTick(() => this.iconRefresh());
      // 守护进程冷启动/瞬时不可达: 5s 后自愈重试(平台后端也会同步重探)
    } catch (e) {
      return;
    }
    // 资源占用(异步补齐, 不阻塞列表): CPU/内存显示在运行中的卡片上
    if (!this.docker.list.some((c) => c.status === 'running')) return;
    // 资源占用(docker stats 约 1~2 秒)后台补齐, 不阻塞列表与按钮状态
    fetch('/api/v4/docker/stats')
      .then((sr) => (sr.ok ? sr.json() : null))
      .then((j) => {
        const stats = (j && j.stats) || {};
        this.docker.list = this.docker.list.map((c) => {
          const s = stats['clone_site_' + c.task_id];
          return s ? { ...c, cpu: s.cpu, mem: s.mem, mem_pct: s.mem_pct } : c;
        });
      })
      .catch(() => {});
  },
  toggleDockerAutoRefresh() {
    clearInterval(this._dockerTimer);
    if (this.dockerAutoRefresh) {
      this._dockerTimer = setInterval(() => {
        if (this.view === 'docker') this.loadDocker();
      }, 10000);
      this.loadDocker(); // 立即刷一次
    }
  },
  dockerCount(filter) {
    if (filter === 'all') return this.docker.list.length;
    if (filter === 'running') return this.dockerSummary.running;
    return this.dockerSummary.stopped;
  },
  async openDockerDetail(c) {
    this.dockerDetail = { ...c, name: 'clone_site_' + c.task_id };
    this.iconRefresh();
    await this.loadDockerLogsTail();
  },
  async loadDockerLogsTail() {
    if (!this.dockerDetail) return;
    await this.readDeployLogs(this.dockerDetail.task_id);
  },
  async readDeployLogs(id) {
    const request = Symbol();
    this._logRequest = request;
    this.docker.logLoading = true;
    this.docker.logs = '正在读取日志…';
    const { ok, data } = await this.apiJson('/api/v4/docker/' + id + '/logs?tail=200');
    if (this._logRequest !== request) return;
    this.docker.logLoading = false;
    this.docker.logs = ok ? data.logs || '暂无日志' : data.error || '日志加载失败，请重试';
    this.$nextTick(() => {
      const el = this.$refs.dockerLogBody;
      if (el) el.scrollTop = el.scrollHeight;
    });
  },
  async batchDocker(action) {
    const names = {
      stop_all: '停止全部运行中的部署？之后可以随时再启动。',
      cleanup_stopped: '销毁全部已停止和启动失败的部署？\n会删除它们的容器和镜像，克隆任务不受影响。',
    };
    if (!confirm(names[action])) return;
    try {
      const r = await fetch('/api/v4/docker/batch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '操作失败');
        return;
      }
      this.toast('已处理 ' + data.affected + ' 个容器');
      await this.loadDocker();
    } catch (e) {
      this.toast('网络错误: ' + e);
    }
  },
  async dockerAction(action) {
    if (!this.selectedTaskId) {
      this.toast('请先在任务矩阵选择任务');
      return;
    }
    if (
      action === 'remove' &&
      !confirm(
        '销毁这个部署？\n\n会删除：容器、独立镜像，并释放端口。\n不会删除：克隆任务和下载包，之后可以重新部署。',
      )
    )
      return;
    if (action === 'start' && (!this.dockerInfo || this.dockerInfo.status === 'missing')) {
      this.docker.busy = true;
      const ok = await this.deployNow(this.selectedTaskId, {});
      this.docker.busy = false;
      if (ok) this.toast('正在部署，几秒后就能打开');
      return;
    }
    this.docker.busy = true;
    this.docker.error = '';
    try {
      const r = await fetch('/api/tasks/' + this.selectedTaskId + '/docker/' + action, { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.docker.error = data.error || '操作失败';
        this.toast(this.docker.error);
        return;
      }
      const d = data.deploy || {};
      this.toast(
        action === 'start'
          ? '已启动' +
              (data.timings ? '，用时 ' + data.timings.total + ' 秒' : '') +
              (d.url ? '：' + d.url : '')
          : { stop: '已停止', remove: '已销毁，端口已释放' }[action] || '操作成功',
      );
      await this.loadDocker();
      if (this.docker.showLogs) await this.loadDockerLogs();
    } catch (e) {
      this.docker.error = '网络错误: ' + e;
    } finally {
      this.docker.busy = false;
    }
  },
  async loadDockerLogs() {
    if (!this.selectedTaskId) return;
    this.docker.showLogs = true;
    await this.readDeployLogs(this.selectedTaskId);
  },

  /* ---------- 鉴权 / RBAC / 项目 / 管理中心 ---------- */
};
