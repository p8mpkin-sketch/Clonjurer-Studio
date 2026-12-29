export default {
  roleText(r) {
    return { owner: '所有者', admin: '管理员', operator: '成员', viewer: '只读' }[r] || r;
  },
  roleBadge(r) {
    return (
      {
        admin: 'bg-rose-500/10 text-rose-300 border-rose-500/40',
        operator: 'bg-slate-500/10 text-slate-50 border-slate-400',
        viewer: 'bg-slate-600/30 text-slate-300 border-slate-500/40',
      }[r] || 'bg-slate-700/60 text-slate-300 border-slate-600/60'
    );
  },
  auditBadge(a) {
    if (a.startsWith('login')) return 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30';
    if (a.startsWith('user') || a.startsWith('settings') || a.startsWith('project'))
      return 'bg-amber-500/10 text-amber-300 border-amber-500/30';
    if (a.startsWith('cache')) return 'bg-rose-500/10 text-rose-300 border-rose-500/30';
    return 'bg-slate-500/10 text-slate-50 border-slate-400';
  },
  avgClass(v) {
    return v == null
      ? 'text-slate-500'
      : v >= 95
        ? 'text-emerald-300'
        : v >= 85
          ? 'text-indigo-300'
          : 'text-amber-300';
  },
  isAdmin() {
    return !!this.auth.capabilities?.manage_workspace;
  },
  isPlatformAdmin() {
    return !!this.auth.capabilities?.manage_platform;
  },
  canManageMember(u) {
    if (!this.isAdmin()) return false;
    return u.role !== 'owner' || this.workspace.role === 'owner';
  },
  async apiJson(url, opts = {}) {
    try {
      const r = await fetch(url, {
        signal: AbortSignal.timeout(60000),
        headers: { 'Content-Type': 'application/json' },
        ...opts,
      });
      if (r.status === 401 && !url.startsWith('/api/auth/')) this.handleAuthExpired();
      const data = r.status === 204 ? {} : await r.json();
      return { ok: r.ok, status: r.status, data };
    } catch {
      return { ok: false, status: 0, data: { error: '没有收到完整响应，请检查连接并刷新确认操作结果。' } };
    }
  },
  async switchWorkspace(sp) {
    if (sp.id === this.workspace.id) return;
    const { ok, data } = await this.apiJson('/api/v4/workspaces/switch', {
      method: 'POST',
      body: JSON.stringify({ id: sp.id }),
    });
    if (!ok) {
      this.toast('❌ ' + (data.error || '切换失败'));
      return;
    }
    this.enterWorkspace();
  },
  enterWorkspace() {
    try {
      localStorage.removeItem('cloner-current-project');
    } catch (e) {}
    // 工程编号和项目筛选只在原工作区内有效。
    location.replace('/');
  },
  newWorkspace() {
    this.wsCreate = { open: true, name: '', busy: false, error: '' };
    this.$nextTick(() => document.getElementById('ws-new-name')?.focus());
  },
  async createWorkspace() {
    const m = this.wsCreate;
    m.busy = true;
    m.error = '';
    const { ok, data } = await this.apiJson('/api/v4/workspaces', {
      method: 'POST',
      body: JSON.stringify({ name: m.name.trim() }),
    });
    m.busy = false;
    if (!ok) {
      m.error = data.error || '创建失败';
      return;
    }
    this.enterWorkspace();
  },
  openInviteModal() {
    this.inviteModal = {
      open: true,
      role: 'operator',
      days: 7,
      max_uses: 1,
      url: '',
      busy: false,
      error: '',
    };
    this.iconRefresh();
  },
  async createInvite() {
    const m = this.inviteModal;
    m.busy = true;
    m.error = '';
    const { ok, data } = await this.apiJson('/api/v4/invites', {
      method: 'POST',
      body: JSON.stringify({ role: m.role, days: m.days, max_uses: m.max_uses }),
    });
    m.busy = false;
    if (!ok) {
      m.error = data.error || '生成失败';
      return;
    }
    m.url = data.url;
    this.loadUsers();
  },
  async revokeInvite(i) {
    const { ok, data } = await this.apiJson('/api/v4/invites/' + i.id, { method: 'DELETE' });
    if (!ok) {
      this.toast('❌ ' + (data.error || '撤销失败'));
      return;
    }
    this.loadUsers();
  },
  copyText(t) {
    try {
      navigator.clipboard.writeText(t);
      this.toast('已复制');
    } catch (e) {
      this.toast('请手动复制');
    }
  },
  async changeMemberRole(u, role) {
    const { ok, data } = await this.apiJson('/api/v4/users/' + u.id, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    });
    if (!ok) {
      this.toast('❌ ' + (data.error || '修改失败'));
    }
    await this.loadUsers();
    if (ok && this.auth.user && u.id === this.auth.user.id) this.loadAuth();
  },
  async loadUsage() {
    this.loadTokenUsage();
    const { ok, data } = await this.apiJson('/api/v4/usage');
    if (ok) this.usage = data;
    this.wsForm.name = this.workspace.name;
  },
  async saveWorkspaceName() {
    const { ok, data } = await this.apiJson('/api/v4/workspace/settings', {
      method: 'PATCH',
      body: JSON.stringify({ name: this.wsForm.name }),
    });
    if (!ok) {
      this.toast('❌ ' + (data.error || '保存失败'));
      return;
    }
    this.workspace.name = data.workspace.name;
    this.loadWorkspace();
    this.toast('已保存');
  },
  async leaveWorkspace() {
    if (!confirm('确定离开「' + this.workspace.name + '」？')) return;
    const { ok, data } = await this.apiJson('/api/v4/workspaces/leave', { method: 'POST' });
    if (!ok) {
      this.toast('❌ ' + (data.error || '离开失败'));
      return;
    }
    location.href = '/';
  },
  async checkInvite() {
    const tok = new URLSearchParams(location.search).get('invite');
    if (!tok) return;
    this.invite.token = tok;
    const { ok, data } = await this.apiJson('/api/auth/invite/' + encodeURIComponent(tok));
    if (!ok) {
      this.invite.token = '';
      history.replaceState(null, '', '/');
      this.toast('⚠️ ' + (data.error || '邀请链接无效'));
      return;
    }
    this.invite.info = data;
    if (data.logged_in) await this.acceptInvite();
  },
  async acceptInvite(body) {
    const { ok, data } = await this.apiJson('/api/auth/invite/' + encodeURIComponent(this.invite.token), {
      method: 'POST',
      body: JSON.stringify(body || {}),
    });
    if (!ok) {
      this.auth.error = data.error || '加入失败';
      if (!body) this.toast('⚠️ ' + this.auth.error);
      return false;
    }
    history.replaceState(null, '', '/');
    location.reload();
    return true;
  },
  authSubmit() {
    if (this.authMode === 'invite') {
      this.auth.busy = true;
      this.auth.error = '';
      this.acceptInvite({
        username: this.auth.form.username,
        password: this.auth.form.password,
        display_name: this.auth.form.display_name,
      }).finally(() => {
        this.auth.busy = false;
      });
      return;
    }
    return this.authMode === 'bootstrap' ? this.doBootstrap() : this.doLogin();
  },
  animateCount(key, target) {
    const from = Number(this.countUp[key]) || 0,
      to = Number(target) || 0;
    if (from === to) {
      this.countUp[key] = to;
      return;
    }
    const t0 = performance.now(),
      dur = 600;
    const step = (now) => {
      const p = Math.min(1, (now - t0) / dur),
        ease = 1 - Math.pow(1 - p, 3);
      this.countUp[key] = Math.round(from + (to - from) * ease);
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  },
  async loadTheme() {
    const revision = this._themeRevision;
    const { ok, data } = await this.apiJson('/api/v4/theme');
    if (
      ok &&
      revision === this._themeRevision &&
      data.saved &&
      ['system', 'light', 'dark'].includes(data.theme)
    )
      this.applyTheme(data.theme, false);
  },
  applyTheme(mode, sync = true) {
    this._themeRevision = Symbol();
    this.themeMode = mode;
    const eff =
      mode === 'system'
        ? window.matchMedia('(prefers-color-scheme: light)').matches
          ? 'light'
          : 'dark'
        : mode;
    document.documentElement.setAttribute('data-theme', eff);
    try {
      localStorage.setItem('cloner-theme', mode);
    } catch (e) {}
    if (!sync || !this.canWrite || !this.auth.user) return;
    // Serialize quick successive changes so the last choice also wins on the server.
    const revision = this._themeRevision;
    this._themeSave = Promise.resolve(this._themeSave).then(async () => {
      if (revision !== this._themeRevision) return;
      const { ok } = await this.apiJson('/api/v4/theme', {
        method: 'PUT',
        body: JSON.stringify({ theme: mode }),
      });
      if (!ok && revision === this._themeRevision) this.toast('外观已应用到当前浏览器，未能同步到账户');
    });
  },

  async doBootstrap() {
    this.auth.busy = true;
    this.auth.error = '';
    try {
      const f = this.auth.form;
      const r = await fetch('/api/auth/bootstrap', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: f.username,
          password: f.password,
          display_name: f.display_name,
          setup_token: f.setup_token,
        }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.auth.error = data.error || '初始化失败';
        return;
      }
      this.auth.user = data.user;
      this.auth.required = true;
      this.auth.openMode = false;
      this.auth.form.password = '';
      await this.loadAuth();
      this.toast('管理员已创建，平台进入强制鉴权模式');
    } catch (e) {
      this.auth.error = '网络错误: ' + e;
    } finally {
      this.auth.busy = false;
    }
  },
  async doLogin() {
    this.auth.busy = true;
    this.auth.error = '';
    try {
      const r = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: this.auth.form.username,
          password: this.auth.form.password,
          captcha_id: this.auth.captcha ? this.auth.captcha.id : '',
          captcha: this.auth.form.captcha,
        }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.auth.error = data.error || '登录失败';
        // 验证码一次性: 每次提交后都换新的; 输错够次数后服务端要求验证码
        if (data.captcha_required || this.auth.captcha) {
          this.auth.form.captcha = '';
          await this.loadCaptcha();
          if (data.captcha_required && /验证码/.test(data.error || ''))
            this.$nextTick(() => this.$refs.captchaInput && this.$refs.captchaInput.focus());
        }
        return;
      }
      this.auth.form.password = '';
      this.auth.form.captcha = '';
      this.auth.captcha = null;
      if (this.invite.token) {
        await this.acceptInvite();
        return;
      }
      await this.loadAuth();
      this.toast('欢迎回来, ' + (data.user.display_name || data.user.username));
      this.iconRefresh();
    } catch (e) {
      this.auth.error = '网络错误: ' + e;
    } finally {
      this.auth.busy = false;
    }
  },
  async loadCaptcha() {
    this.auth.captchaBusy = true;
    try {
      const r = await fetch('/api/auth/captcha', { cache: 'no-store' });
      if (r.ok) this.auth.captcha = await r.json();
    } catch (e) {
      /* 网络错误时保留旧图, 提交会提示 */
    } finally {
      this.auth.captchaBusy = false;
    }
  },
  async doLogout() {
    try {
      await fetch('/api/auth/logout', { method: 'POST' });
    } catch (e) {}
    location.reload();
  },
};
