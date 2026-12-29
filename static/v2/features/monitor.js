export default {
  async loadLive() {
    try {
      const r = await fetch('/api/v4/live');
      if (!r.ok) return;
      const d = await r.json();
      const before = (this.live.tasks || []).length;
      this.live = d;
      this.liveHist = this.liveHist
        .concat([{ busy: d.workers.filter((w) => w.busy).length, queue: d.pending_total }])
        .slice(-60);
      // 运行中任务的进度直接合进任务列表, 不等整表刷新
      const m = {};
      d.tasks.forEach((t) => {
        m[t.id] = t;
      });
      let touched = false;
      // 运行中的任务: 进度/阶段/状态直接合进任务列表(刚提交时列表里还是「排队中」, 这里及时变成「运行中」)
      this.tasks.forEach((t) => {
        const x = m[t.id];
        if (x && (t.progress !== x.progress || t.stage !== x.stage || t.status !== x.status)) {
          t.progress = x.progress;
          t.stage = x.stage;
          if (x.status) t.status = x.status;
          touched = true;
        }
      });
      if (before && d.tasks.length < before) this.refreshTasks();
    } catch (e) {
      /* 网络抖动: 下一拍再取 */
    }
  },
  liveTick() {
    if (document.hidden) return;
    const want =
      ['dashboard', 'tasks', 'task', 'browserpool', 'scheduler'].includes(this.view) ||
      (this.live.tasks || []).length > 0 ||
      (this.telemetry.queue && this.telemetry.queue.running > 0);
    if (want) this.loadLive();
    if (this.view === 'scheduler' && !this.schedModal.open) {
      // 运行记录跟着批次进度走: 有在跑的 4 秒一刷, 否则 20 秒
      const busy = this.schedules.some((sc) =>
        (sc.runs || []).some((r) => (r.pending || 0) + (r.running || 0) > 0),
      );
      if (!this._schedAt || Date.now() - this._schedAt > (busy ? 4000 : 20000)) {
        this._schedAt = Date.now();
        this.loadSchedules();
      }
    }
    if (
      this.view === 'ai' &&
      (this.aiJobs.some((j) => j.state === 'running') ||
        !this._aiJobsAt ||
        Date.now() - this._aiJobsAt > 10000)
    )
      this.loadAiJobs();
    if (
      (this.view === 'docker' &&
        (this.docker.list.some((c) => c.status === 'starting') ||
          !this._dockAt ||
          Date.now() - this._dockAt > 8000)) ||
      (this.view === 'task' && this.docker.list.some((c) => c.status === 'starting'))
    ) {
      this._dockAt = Date.now();
      this.loadDocker();
    }
  },
  etaText(s) {
    return s == null ? '' : s < 3 ? '即将完成' : '约剩 ' + this.fmtDur(s);
  },
  fmtDur(s) {
    if (s == null || isNaN(s)) return '—';
    s = Math.max(0, Math.round(s));
    if (s < 60) return s + ' 秒';
    const m = Math.floor(s / 60),
      r = s % 60;
    if (m < 60) return m + ' 分' + (r ? ' ' + r + ' 秒' : '');
    return Math.floor(m / 60) + ' 小时 ' + (m % 60) + ' 分';
  },
  stageGroup(stage) {
    const s = String(stage || '');
    if (/渲染/.test(s)) return 0;
    if (/CSSOM|样式/.test(s)) return 1;
    if (/下载|回补/.test(s)) return 2;
    if (/重写|修复|校准|视觉/.test(s)) return 3;
    if (/Flask|构建|打包|生成/.test(s)) return 4;
    if (/完成/.test(s)) return 5;
    return -1;
  },
  genStageGroup(stage) {
    const s = String(stage || '');
    if (/理解/.test(s)) return 0;
    if (/编写/.test(s)) return 1;
    if (/体检/.test(s)) return 2;
    if (/验收/.test(s)) return 3;
    if (/修复/.test(s)) return 4;
    if (/完成|打包|落盘/.test(s)) return 5;
    return -1;
  },
  liveSteps(lt, gen) {
    const names = gen
      ? ['理解需求', '编写页面', '浏览器体检', '对照验收', '修复']
      : ['打开页面', '提取样式', '下载资源', '校准还原', '生成工程'];
    const group = gen ? (st) => this.genStageGroup(st) : (st) => this.stageGroup(st);
    const secs = [0, 0, 0, 0, 0];
    let cur = -1;
    ((lt && lt.trail) || []).forEach((x) => {
      const g = group(x.stage);
      if (g >= 0 && g < 5) {
        secs[g] += x.secs;
        if (x.current) cur = g;
      }
    });
    if (cur < 0 && lt) cur = Math.max(0, group(lt.stage));
    return names.map((n, i) => ({
      name: n,
      secs: secs[i],
      state: i < cur ? 'done' : i === cur ? 'active' : 'todo',
    }));
  },
  taskLogs(id, n) {
    return this.logs.filter((l) => l.task_id === id).slice(-(n || 5));
  },
  async togglePause() {
    const paused = this.live.scheduler && this.live.scheduler.paused;
    try {
      const r = await fetch('/api/scheduler/' + (paused ? 'resume' : 'pause'), { method: 'POST' });
      if (!r.ok) {
        this.toast('只有平台管理员可以暂停队列');
        return;
      }
      this.toast(paused ? '队列已恢复' : '队列已暂停，正在跑的任务会跑完');
      this.loadLive();
    } catch (e) {
      this.toast('网络错误');
    }
  },
  async poolRestartNow() {
    if (!confirm('重启全部浏览器？\n正在跑的任务不受影响，各工位在下一个任务前换新浏览器。')) return;
    const { ok, data } = await this.apiJson('/api/pool/restart', { method: 'POST' });
    this.toast(ok ? '已安排重启，下个任务起生效' : data.error || '未能安排重启');
  },
  async clearCasNow() {
    if (!confirm('清空资源缓存？\n已完成的克隆不受影响，之后的克隆会重新下载公共资源。')) return;
    const { ok, data } = await this.apiJson('/api/cache/clear', { method: 'POST' });
    if (ok) {
      this.toast('缓存已清空');
      this.refreshTelemetry();
      this.loadStorage();
    } else this.toast(data.error || '缓存清理失败');
  },

  /* ---------- 定时任务 ---------- */
};
