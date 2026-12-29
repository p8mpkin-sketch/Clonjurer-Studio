export default {
  openTaskEdit(list) {
    const xs = (list || []).filter(Boolean);
    if (!xs.length) return;
    const one = xs.length === 1 ? xs[0] : null;
    const cur = one && one.project_id != null ? one.project_id : '';
    this.taskEdit = {
      open: true,
      one: !!one,
      ids: xs.map((t) => t.id),
      name: one ? one.alias || '' : '',
      auto: one ? (one.alias ? '' : one.title || one.domain || '') : '',
      project_id: cur,
      cur_project: cur,
      busy: false,
      error: '',
    };
    if (!this.projects.length) this.loadProjects();
    this.iconRefresh();
  },
  async saveTaskEdit() {
    const m = this.taskEdit;
    m.busy = true;
    m.error = '';
    try {
      let res;
      if (m.one) {
        const body = { alias: m.name.trim() };
        if (m.project_id !== '' && String(m.project_id) !== String(m.cur_project))
          body.project_id = m.project_id;
        res = await this.apiJson('/api/tasks/' + m.ids[0], { method: 'PATCH', body: JSON.stringify(body) });
      } else {
        res = await this.apiJson('/api/tasks/batch/move', {
          method: 'POST',
          body: JSON.stringify({ task_ids: m.ids, project_id: m.project_id }),
        });
      }
      if (!res.ok) {
        m.error = res.data.error || '保存失败';
        return;
      }
      m.open = false;
      if (m.one) this.toast('已保存');
      else {
        this.toast('已移动 ' + (res.data.moved || 0) + ' 个任务');
        this.selectedIds = new Set();
        this.aiSel = new Set();
      }
      await this.refreshTasks();
      if (this.view === 'tasks') this.loadMatrixBatches();
      this.loadProjects();
    } catch (e) {
      m.error = '网络错误: ' + e;
    } finally {
      m.busy = false;
    }
  },
  async deleteTasks(list) {
    const all = (list || []).filter(Boolean);
    const xs = all.filter(
      (t) => !t.active && t.status !== 'running' && !((this.aiJobById[t.id] || {}).state === 'running'),
    );
    const busy = all.length - xs.length;
    if (!xs.length) {
      this.toast('运行中或正在修复的任务不能删除，等它结束后再删');
      return false;
    }
    const one = xs.length === 1 ? xs[0] : null;
    const deployed = xs.filter((t) => this.docker.list.some((c) => c.task_id === t.id)).length;
    const msg =
      (one ? '删除任务「' + this.taskTitle(one) + '」？' : '删除选中的 ' + xs.length + ' 个任务？') +
      '\n克隆文件和下载包会一起删除' +
      (deployed ? '，' + deployed + ' 个本机部署会被销毁' : '') +
      '，不能恢复。' +
      (busy ? '\n另有 ' + busy + ' 个运行中的任务会跳过。' : '');
    if (!confirm(msg)) return false;
    const { ok, data } = await this.apiJson('/api/tasks/batch/delete', {
      method: 'POST',
      body: JSON.stringify({ task_ids: xs.map((t) => t.id) }),
    });
    if (!ok) {
      this.toast(data.error || '删除失败');
      return false;
    }
    const gone = new Set(data.deleted || []);
    const skipped = data.skipped || [];
    this.toast(
      '已删除 ' +
        gone.size +
        ' 个任务' +
        (skipped.length
          ? '，' + skipped.length + ' 个跳过（' + [...new Set(skipped.map((s) => s.reason))].join('、') + '）'
          : ''),
    );
    const keep = (s) => new Set([...s].filter((id) => !gone.has(id)));
    this.selectedIds = keep(this.selectedIds);
    this.aiSel = keep(this.aiSel);
    this.tasks = this.tasks.filter((t) => !gone.has(t.id));
    if (gone.has(this.previewTaskId)) this.previewTaskId = null;
    if (gone.has(this.selectedTaskId) && this.view === 'task') {
      this.activeTab = 'matrix';
      this.goModule('tasks');
    }
    this.refreshTasks();
    if (this.view === 'tasks') this.loadMatrixBatches();
    this.loadProjects();
    if (deployed) this.loadDocker();
    return true;
  },

  /* ---------- 部署 ---------- */
  openDeployModal(t) {
    this.deployModal = {
      open: true,
      q: '',
      task_id: t ? t.id : null,
      mode: '',
      ttl_hours: 24,
      bind: '127.0.0.1',
      busy: false,
      error: '',
    };
    if (!this.tasks.length) this.refreshTasks();
    this.$nextTick(() => this.iconRefresh());
  },
  async deployNow(taskId, opts) {
    const o = opts || {};
    const body = { async: true, ttl_hours: o.ttl_hours ?? 24, bind: o.bind || '127.0.0.1' };
    if (o.mode) body.mode = o.mode;
    const { ok, data } = await this.apiJson('/api/tasks/' + taskId + '/docker/deploy', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    if (!ok) {
      this.toast(data.error || '部署失败');
      return false;
    }
    this.loadDocker();
    return true;
  },
  async submitDeploy() {
    const m = this.deployModal;
    if (!m.task_id) {
      m.error = '先选一个已完成的克隆';
      return;
    }
    m.busy = true;
    m.error = '';
    const ok = await this.deployNow(m.task_id, m);
    m.busy = false;
    if (ok) {
      m.open = false;
      this.toast('正在部署，几秒后就能打开');
    }
  },
  deployStateText(c) {
    if (c.status === 'starting') return c.step || '启动中';
    return (
      { running: '运行中', stopped: '已停止', failed: '启动失败', missing: '已不存在', orphan: '未登记' }[
        c.status
      ] || c.status
    );
  },
  modeText(m) {
    return { fast: '极速启动', image: '独立镜像', process: '部署在本机' }[m] || m;
  },

  async loadProjects() {
    const request = (this._projectRequest = (this._projectRequest || 0) + 1);
    const workspace = this.workspace.id;
    try {
      const r = await fetch('/api/v4/projects');
      if (!r.ok) return;
      const data = await r.json();
      if (request !== this._projectRequest || workspace !== this.workspace.id) return;
      this.projects = data.projects || [];
      this.defaultProjectId = data.default_project_id;
      this.syncCounters();
    } catch (e) {
      return;
    }
  },
  openProjectModal() {
    this.projectModal = {
      open: true,
      name: '',
      description: '',
      color: ['#6366f1', '#ec4899', '#f59e0b', '#10b981', '#06b6d4', '#8b5cf6'][
        Math.floor(Math.random() * 6)
      ],
      busy: false,
      error: '',
    };
    this.iconRefresh();
  },
  async createProject() {
    const m = this.projectModal;
    m.busy = true;
    m.error = '';
    try {
      const r = await fetch('/api/v4/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: m.name, description: m.description, color: m.color }),
      });
      const data = await r.json();
      if (!r.ok) {
        m.error = data.error || '创建失败';
        return;
      }
      m.open = false;
      await this.loadProjects();
      this.toast('项目「' + data.project.name + '」已创建');
    } catch (e) {
      m.error = '网络错误: ' + e;
    } finally {
      m.busy = false;
    }
  },
  enterProject(p) {
    this.clearMatrixFilters();
    this.currentProjectId = p.id;
    this.selectedIds = new Set();
    this.view = 'tasks';
    this.activeTab = 'matrix';
    this.toast('已进入项目「' + p.name + '」');
    this.iconRefresh();
  },
  async deleteProject(p) {
    if (
      !confirm(
        `确认删除项目「${p.name}」?\n将级联删除其下全部任务、工作空间、导出 ZIP 与运行中的 Docker 容器, 不可恢复!`,
      )
    )
      return;
    try {
      const r = await fetch('/api/v4/projects/' + p.id, { method: 'DELETE' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '删除失败');
        return;
      }
      if (String(this.currentProjectId) === String(p.id)) this.currentProjectId = '';
      await this.loadProjects();
      await this.refreshTasks();
      await this.loadDocker();
      this.toast(`项目已级联删除(移除 ${data.removed_tasks || 0} 个任务)`);
    } catch (e) {
      this.toast('网络错误');
    }
  },
};
