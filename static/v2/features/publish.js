export default {
  remoteStatusText(s) {
    return (
      { idle: '未发布', deploying: '发布中', running: '运行中', stopped: '已停止', failed: '失败' }[s] || s
    );
  },
  remoteStateClass(s) {
    return { running: 'running', deploying: 'starting', failed: 'failed' }[s] || '';
  },
  loadRemoteSoon() {
    clearTimeout(this._remoteSearch);
    this._remoteSearch = setTimeout(() => this.loadRemote(), 250);
  },
  async loadRemote() {
    clearTimeout(this._remoteTimer);
    try {
      const params = new URLSearchParams();
      if (this.remote.q.trim()) params.set('q', this.remote.q.trim());
      const r = await fetch('/api/v4/remote/deploys?' + params.toString());
      if (r.status === 401) {
        this.handleAuthExpired();
        return;
      }
      if (!r.ok) return;
      this.remote.list = (await r.json()).deploys || [];
    } catch (e) {
      return;
    }
    this.iconRefresh();
    // 有发布中的档案: 2 秒后再拉一次, 进度条与阶段文案随之推进
    if (this.view === 'remote' && this.remote.list.some((d) => d.status === 'deploying')) {
      this._remoteTimer = setTimeout(() => this.loadRemote(), 2000);
    }
  },
  remoteBlankForm() {
    return {
      name: '',
      host: '',
      ssh_port: 22,
      username: 'root',
      auth_type: 'password',
      password: '',
      clone_task_id: '',
      remote_port: 8000,
      note: '',
      deploy_now: true,
      has_secret: false,
      orig_auth_type: '',
      host_fingerprint: '',
      reset_host_key: false,
    };
  },
  openRemoteCreate() {
    if (!this.tasks.length) this.refreshTasks();
    this.remote.editing = null;
    this.remote.error = '';
    this.remote.form = this.remoteBlankForm();
    this.remote.test = { busy: false, ok: null, msg: '' };
    this.remote.modal = true;
    this.iconRefresh();
  },
  async editRemote(d) {
    if (!this.tasks.length) this.refreshTasks();
    // 列表接口不带凭据信息(has_secret 恒为 false), 取详情才知道是否已存凭据
    let rec = d;
    try {
      const r = await fetch('/api/v4/remote/deploys/' + d.id);
      if (r.ok) rec = (await r.json()).deploy || d;
    } catch (e) {
      /* 取不到就按列表数据打开, 保存时后端仍会校验 */
    }
    const auth = rec.auth_type || 'password';
    this.remote.editing = d.id;
    this.remote.error = '';
    this.remote.form = Object.assign(this.remoteBlankForm(), {
      name: rec.name,
      host: rec.host,
      ssh_port: rec.ssh_port,
      username: rec.username,
      auth_type: auth,
      clone_task_id: rec.clone_task_id || '',
      remote_port: rec.remote_port,
      note: rec.note || '',
      deploy_now: false,
      has_secret: !!rec.has_secret,
      orig_auth_type: auth,
      host_fingerprint: rec.host_fingerprint || '',
    });
    this.remote.test = { busy: false, ok: null, msg: '' };
    this.remote.modal = true;
    this.iconRefresh();
  },
  async saveRemote() {
    const f = this.remote.form;
    const editing = this.remote.editing;
    this.remote.error = '';
    if (!f.password && !this.remoteKeepSecret) {
      this.remote.error =
        (editing && f.has_secret ? '换了认证方式，' : '') +
        (f.auth_type === 'key' ? '请粘贴私钥' : '请填写口令');
      return;
    }
    const payload = {
      name: f.name.trim(),
      host: f.host.trim(),
      ssh_port: f.ssh_port || 22,
      username: (f.username || 'root').trim(),
      auth_type: f.auth_type,
      clone_task_id: f.clone_task_id === '' ? null : Number(f.clone_task_id),
      remote_port: f.remote_port || 8000,
      note: f.note || '',
    };
    if (f.password) payload.password = f.password;
    if (editing && f.reset_host_key) payload.reset_host_key = true;
    if (!editing) payload.deploy_now = !!f.deploy_now;
    this.remote.busy = true;
    try {
      const r = await fetch(editing ? '/api/v4/remote/deploys/' + editing : '/api/v4/remote/deploys', {
        method: editing ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await r.json();
      if (!r.ok) {
        this.remote.error = data.error || '保存失败';
        return;
      }
      f.password = '';
      this.remote.modal = false;
      this.toast(editing ? '档案已保存' : data.started ? '档案已保存，开始发布' : '档案已保存');
      await this.loadRemote();
    } catch (e) {
      this.remote.error = '网络错误';
    } finally {
      this.remote.busy = false;
    }
  },
  async testRemoteConn() {
    const f = this.remote.form;
    if (!f.password && !this.remoteKeepSecret) {
      this.remote.test = {
        busy: false,
        ok: false,
        msg: f.auth_type === 'key' ? '请先粘贴私钥' : '请先填写口令',
      };
      return;
    }
    this.remote.test = { busy: true, ok: null, msg: '' };
    this.iconRefresh();
    try {
      const body = {
        host: f.host,
        ssh_port: f.ssh_port,
        username: f.username,
        auth_type: f.auth_type,
        password: f.password || '',
      };
      if (this.remote.editing) body.id = this.remote.editing;
      const r = await fetch('/api/v4/remote/test-connection', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const d = await r.json();
      this.remote.test = {
        busy: false,
        ok: !!d.ok,
        msg: d.ok
          ? '登录成功 · ' + (d.latency_ms || 0) + 'ms' + (d.fingerprint ? ' · 指纹 ' + d.fingerprint : '')
          : d.error || '连接失败',
      };
    } catch (e) {
      this.remote.test = { busy: false, ok: false, msg: '网络错误' };
    }
    this.iconRefresh();
  },
  async deployRemote(d) {
    if (
      !confirm(
        '发布「' +
          d.name +
          '」到 ' +
          d.host +
          '？\n\n会上传工程、安装依赖并重启服务器上的这个服务，首次可能需要几分钟。',
      )
    )
      return;
    try {
      const r = await fetch('/api/v4/remote/deploys/' + d.id + '/deploy', { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '发布失败');
        return;
      }
      this.toast('开始发布');
      await this.loadRemote();
      if (this.remote.log && this.remote.log.id === d.id) this.refreshRemoteLog();
    } catch (e) {
      this.toast('网络错误');
    }
  },
  async remoteAction(d, kind) {
    if (
      kind === 'stop' &&
      !confirm('停止「' + d.name + '」在 ' + d.host + ' 上的服务？\n\n停止后外部将无法访问，之后可以再启动。')
    )
      return;
    this.toast(kind === 'stop' ? '正在停止…' : '正在启动…');
    try {
      const r = await fetch('/api/v4/remote/deploys/' + d.id + '/' + kind, { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '操作失败');
      } else if (kind === 'start') this.toast(data.ok ? '已启动' : '启动后健康检查未通过，请看运行日志');
      else this.toast('已停止');
      await this.loadRemote();
    } catch (e) {
      this.toast('网络错误');
    }
  },
  async openRemoteLog(d) {
    this.remote.log = Object.assign({}, d);
    this.remote.logKind = 'deploy';
    this.remote.runtimeLogs = '';
    await this.refreshRemoteLog();
    this.iconRefresh();
  },
  async refreshRemoteLog() {
    clearInterval(this._remoteLogTimer);
    const id = this.remote.log && this.remote.log.id;
    if (!id) return;
    if (this.remote.logKind === 'runtime') {
      await this.loadRemoteRuntimeLogs();
      return;
    }
    const pull = async () => {
      if (!this.remote.log || this.remote.log.id !== id) {
        clearInterval(this._remoteLogTimer);
        return;
      }
      try {
        const r = await fetch('/api/v4/remote/deploys/' + id + '?tail=400');
        if (!r.ok) return;
        const dep = (await r.json()).deploy;
        const was = this.remote.log.status;
        this.remote.log = dep;
        const i = this.remote.list.findIndex((x) => x.id === id);
        if (i >= 0) this.remote.list[i] = Object.assign({}, this.remote.list[i], dep);
        if (dep.status !== 'deploying') {
          clearInterval(this._remoteLogTimer);
          if (was === 'deploying')
            this.toast(dep.status === 'running' ? '发布完成' : '发布失败，请看部署日志');
        }
        this.$nextTick(() => {
          const el = this.$refs.remoteLogBody;
          if (el) el.scrollTop = el.scrollHeight;
        });
      } catch (e) {}
    };
    await pull();
    if (this.remote.log && this.remote.log.status === 'deploying')
      this._remoteLogTimer = setInterval(pull, 2000);
  },
  closeRemoteLog() {
    clearInterval(this._remoteLogTimer);
    this.remote.log = null;
  },
  async loadRemoteRuntimeLogs() {
    const id = this.remote.log && this.remote.log.id;
    if (!id) return;
    this.remote.runtimeLogs = '连接服务器读取中…';
    try {
      const r = await fetch('/api/v4/remote/deploys/' + id + '/logs?kind=runtime&tail=300');
      const data = await r.json();
      this.remote.runtimeLogs = data.error ? '读取失败: ' + data.error : data.logs || '（还没有运行日志）';
      this.$nextTick(() => {
        const el = this.$refs.remoteLogBody;
        if (el) el.scrollTop = el.scrollHeight;
      });
    } catch (e) {
      this.remote.runtimeLogs = '（读取失败）';
    }
  },
  openRemoteDelete(d) {
    this.remote.del = d;
    this.remote.delPurge = false;
    this.remote.delErr = '';
    this.remote.delCanForce = false;
  },
  async deleteRemote(force) {
    const d = this.remote.del;
    if (!d) return;
    this.remote.busy = true;
    this.remote.delErr = '';
    try {
      const qs = new URLSearchParams();
      if (this.remote.delPurge && !force) qs.set('purge', '1');
      if (force) qs.set('force', '1');
      const r = await fetch('/api/v4/remote/deploys/' + d.id + '?' + qs.toString(), { method: 'DELETE' });
      const data = await r.json();
      if (!r.ok) {
        this.remote.delErr = data.error || '删除失败';
        this.remote.delCanForce = !!data.can_force;
        return;
      }
      this.remote.del = null;
      if (this.remote.log && this.remote.log.id === d.id) this.closeRemoteLog();
      this.toast(data.purged ? '已删除，服务器上的工程目录也已清理' : '已删除');
      await this.loadRemote();
    } catch (e) {
      this.remote.delErr = '网络错误';
    } finally {
      this.remote.busy = false;
    }
  },
  remoteLogLines(text) {
    return String(text || '')
      .split('\n')
      .map((ln) => {
        let cls = '';
        if (/^\[\d{4}-\d{2}-\d{2}/.test(ln)) cls = 'ln-ts ';
        if (/WARNING/i.test(ln)) cls += 'ln-warn';
        else if (/ERROR|失败|Traceback/i.test(ln)) cls += 'ln-err';
        else if (/部署完成|健康检查通过|登录成功|访问 .* 正常|Serving/i.test(ln)) cls += 'ln-ok';
        return { t: ln, cls };
      });
  },
};
