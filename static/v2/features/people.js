export default {
  async loadUsers() {
    if (!this.isAdmin() || !this.auth.required) {
      this.iam.loaded = true;
      return;
    }
    try {
      const r = await fetch('/api/v4/users');
      if (!r.ok) return;
      const d = await r.json();
      this.users = d.users || [];
      this.invites = d.invites || [];
      if (d.summary) this.iam.summary = d.summary;
      if (d.me) this.iam.me = d.me;
      if (d.policy) this.iam.policy = d.policy;
      const ids = new Set(this.users.map((u) => u.id));
      this.iam.sel = this.iam.sel.filter((id) => ids.has(id));
    } catch (e) {
      return;
    } finally {
      this.iam.loaded = true;
      this.iconRefresh();
    }
    this.loadUsersLlm();
    if (!this.usage.plan) this.loadUsage();
  },
  isMe(u) {
    return !!(this.auth.user && u && u.id === this.auth.user.id);
  },
  iamStatusText(s) {
    return { active: '正常', locked: '登录锁定中', disabled: '已停用' }[s] || '—';
  },
  iamStateClass(s) {
    return { active: 'running', locked: 'partial', disabled: 'iam-off' }[s] || '';
  },
  iamToggle(id) {
    const i = this.iam.sel.indexOf(id);
    if (i >= 0) this.iam.sel.splice(i, 1);
    else this.iam.sel.push(id);
  },
  iamToggleAll(on) {
    this.iam.sel = on ? this.iamUsers.filter((u) => !this.isMe(u)).map((u) => u.id) : [];
  },
  async iamBulk(op, role) {
    const n = this.iam.sel.length;
    if (!n) return;
    const label = {
      role: '改为「' + this.roleText(role) + '」',
      remove: '移出工作区',
      disable: '停用账号',
      enable: '启用账号',
      unlock: '解除登录锁定',
      logout: '强制下线',
    }[op];
    const warn =
      {
        remove: '\n账号本身会保留，可以重新邀请。',
        disable: '\n停用后对方在所有工作区都无法登录。',
        logout: '\n对方所有设备都要重新登录。',
      }[op] || '';
    if (!confirm('对选中的 ' + n + ' 人' + label + '？' + warn)) return;
    const { ok, data } = await this.apiJson('/api/v4/users/bulk', {
      method: 'POST',
      body: JSON.stringify({ ids: this.iam.sel, op, role }),
    });
    if (!ok && !data.results) {
      this.toast('❌ ' + (data.error || '操作失败'));
      return;
    }
    const bad = (data.results || []).filter((x) => !x.ok);
    if (bad.length)
      this.toast(
        '已处理 ' +
          data.done +
          ' 人；' +
          bad.length +
          ' 人未执行：' +
          bad
            .slice(0, 2)
            .map((x) => (x.username || '#' + x.id) + '（' + x.error + '）')
            .join('、'),
      );
    else this.toast(label + '：已处理 ' + data.done + ' 人');
    this.iam.sel = [];
    await this.loadUsers();
  },
  async iamAction(u, op) {
    const tip = {
      logout: '强制 ' + u.username + ' 在所有设备下线？',
      disable: '停用 ' + u.username + ' 的账号？停用后对方在所有工作区都无法登录。',
    }[op];
    if (tip && !confirm(tip)) return;
    const { ok, data } = await this.apiJson('/api/v4/users/' + u.id + '/' + op, { method: 'POST' });
    if (!ok) {
      this.toast('❌ ' + (data.error || '操作失败'));
      return;
    }
    this.toast({ unlock: '已解锁', logout: '已强制下线', disable: '账号已停用', enable: '账号已启用' }[op]);
    await this.loadUsers();
    if (this.iam.detail && this.iam.detail.user.id === u.id) this.openIamDetail(u);
  },
  async openIamDetail(u) {
    const { ok, data } = await this.apiJson('/api/v4/users/' + u.id);
    if (!ok) {
      this.toast('❌ ' + (data.error || '读取失败'));
      return;
    }
    this.iam.detail = data;
    this.iam.detailLlm = null;
    this.iconRefresh();
    const r = await this.apiJson(
      '/api/v4/users/llm-usage?days=30&username=' + encodeURIComponent(u.username),
    );
    if (r.ok && this.iam.detail && this.iam.detail.user.username === u.username) this.iam.detailLlm = r.data;
  },
  openIamEdit(u) {
    this.iam.edit = {
      id: u.id,
      username: u.username,
      role: u.role,
      role0: u.role,
      display_name: u.display_name || '',
      display_name0: u.display_name || '',
      password: '',
      busy: false,
      error: '',
    };
    this.iconRefresh();
  },
  async saveIamEdit() {
    const e = this.iam.edit;
    const body = {};
    if (e.role !== e.role0) body.role = e.role;
    if ((this.iam.me.platform_admin || this.isMe(e)) && e.display_name.trim() !== e.display_name0)
      body.display_name = e.display_name.trim();
    if (e.password) {
      if (e.password.length < 8) {
        e.error = '密码至少 8 位';
        return;
      }
      body.password = e.password;
    }
    if (!Object.keys(body).length) {
      this.iam.edit = null;
      return;
    }
    e.busy = true;
    e.error = '';
    const { ok, data } = await this.apiJson('/api/v4/users/' + e.id, {
      method: 'PATCH',
      body: JSON.stringify(body),
    });
    e.busy = false;
    if (!ok) {
      e.error = (data.error || '保存失败') + ((data.applied || []).length ? '（其余修改已保存）' : '');
      this.loadUsers();
      return;
    }
    this.iam.edit = null;
    this.toast('已保存');
    await this.loadUsers();
    if (this.isMe(e)) this.loadAuth();
    if (this.iam.detail && this.iam.detail.user.id === e.id) this.openIamDetail(e);
  },
  openUserModal() {
    this.userModal = {
      open: true,
      username: '',
      display_name: '',
      password: '',
      role: 'viewer',
      busy: false,
      error: '',
    };
    this.iconRefresh();
  },
  async saveUser() {
    const m = this.userModal;
    m.busy = true;
    m.error = '';
    try {
      const r = await fetch('/api/v4/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: m.username.trim(),
          display_name: m.display_name,
          password: m.password,
          role: m.role,
        }),
      });
      const data = await r.json();
      if (!r.ok) {
        m.error = data.error || '创建失败';
        return;
      }
      m.open = false;
      await this.loadUsers();
      this.toast('账号 @' + m.username.trim() + ' 已创建');
    } catch (e) {
      m.error = '网络错误: ' + e;
    } finally {
      m.busy = false;
    }
  },
  async deleteUser(u) {
    if (
      !confirm(
        '把 ' +
          (u.display_name || u.username) +
          ' 移出「' +
          this.workspace.name +
          '」？账号本身会保留，之后可以重新邀请。',
      )
    )
      return;
    try {
      const r = await fetch('/api/v4/users/' + u.id, { method: 'DELETE' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '移出失败');
        return;
      }
      if (this.iam.detail && this.iam.detail.user.id === u.id) this.iam.detail = null;
      await this.loadUsers();
      this.toast('已移出工作区');
    } catch (e) {
      this.toast('网络错误');
    }
  },

  /* ---------- 日志审计 ---------- */
};
