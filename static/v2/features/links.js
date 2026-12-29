export default {
  async loadLinks() {
    const request = Symbol();
    this._linksRequest = request;
    try {
      const params = new URLSearchParams();
      if (this.links.q.trim()) params.set('q', this.links.q.trim());
      const r = await fetch('/api/v4/link-tasks?' + params.toString());
      if (r.status === 401) {
        this.handleAuthExpired();
        return;
      }
      if (!r.ok) return;
      const data = await r.json();
      if (this._linksRequest !== request) return;
      this.links.tasks = data.tasks || [];
      this.links.kpis = data.kpis || { tasks: 0, links: 0, clicks: 0 };
    } catch (e) {
      return;
    }
    this.iconRefresh();
    // 列表里有正在生成的任务: 过一会儿再刷, 状态与条数自己更新
    clearTimeout(this._linksPoll);
    if (this.view === 'links' && this.links.tasks.some((t) => t.status === 'running')) {
      this._linksPoll = setTimeout(() => this.loadLinks(), 1500);
    }
  },
  loadLinksSoon() {
    clearTimeout(this._linksSearch);
    this._linksSearch = setTimeout(() => this.loadLinks(), 250);
  },
  async loadLinkProviders() {
    if (!this.links.providers.length) this.links.providers = this.linkProviderList();
    try {
      const r = await fetch('/api/v4/links/providers');
      if (r.ok) this.links.providers = (await r.json()).providers || this.links.providers;
    } catch (e) {
      return;
    }
  },
  linkProviderList() {
    return [
      { key: 'tinyurl', name: 'TinyURL', supports_ip: true },
      { key: 'clckru', name: 'clck.ru', supports_ip: true },
      { key: 'lnkua', name: 'lnk.ua', supports_ip: true },
      { key: 'urlasia', name: 'url.asia', supports_ip: false },
    ];
  },
  linkServiceName(k) {
    if (k === 'local') return '本站短码';
    if (k === 'all') return '本站 + 公共服务';
    const p = this.linkProviderList().find((x) => x.key === k);
    return p ? p.name : k || '—';
  },
  linkStatusText(s) {
    return (
      { pending: '待生成', running: '生成中', partial: '部分成功', done: '已完成', failed: '失败' }[s] || s
    );
  },
  openLinkCreate() {
    this.links.form = {
      name: '',
      target_url: '',
      service: 'local',
      clone_task_id: '',
      note: '',
      generate: true,
    };
    this.links.error = '';
    this.links.editId = null;
    this.links.creating = true;
    this.loadLinkProviders();
    this.iconRefresh();
  },
  async createLinkTask() {
    const f = this.links.form;
    this.links.error = '';
    if (!f.name.trim()) {
      this.links.error = '请填写名称';
      return;
    }
    if (!/^https?:\/\//i.test(f.target_url.trim())) {
      this.links.error = '目标地址必须以 http:// 或 https:// 开头';
      return;
    }
    this.links.busy = true;
    try {
      const payload = {
        name: f.name.trim(),
        target_url: f.target_url.trim(),
        service: f.service,
        note: f.note.trim(),
        generate: f.generate,
      };
      if (f.clone_task_id !== '') payload.clone_task_id = Number(f.clone_task_id);
      const r = await fetch('/api/v4/link-tasks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await r.json();
      if (!r.ok) {
        this.links.error = data.error || '创建失败';
        return;
      }
      this.links.creating = false;
      this.toast(
        '已创建 SL-' + String(data.task.seq).padStart(3, '0') + (f.generate ? '，正在生成短链' : ''),
      );
      await this.loadLinks();
      if (f.generate) this.openLinkTask(data.task);
    } catch (e) {
      this.links.error = '网络错误，请重试';
    } finally {
      this.links.busy = false;
    }
  },
  openLinkEdit(st) {
    this.links.form = {
      name: st.name || '',
      target_url: st.target_url || '',
      service: st.service || 'all',
      clone_task_id: st.clone_task_id != null ? st.clone_task_id : '',
      note: st.note || '',
      generate: false,
    };
    this.links.error = '';
    this.links.editId = st.id;
    this.links.creating = true;
    this.loadLinkProviders();
    this.iconRefresh();
  },
  async saveLinkEdit() {
    const f = this.links.form,
      id = this.links.editId;
    this.links.error = '';
    if (!f.name.trim()) {
      this.links.error = '请填写名称';
      return;
    }
    if (!/^https?:\/\//i.test(f.target_url.trim())) {
      this.links.error = '目标地址必须以 http:// 或 https:// 开头';
      return;
    }
    this.links.busy = true;
    try {
      const payload = {
        name: f.name.trim(),
        target_url: f.target_url.trim(),
        service: f.service,
        note: f.note.trim(),
        clone_task_id: f.clone_task_id === '' ? '' : Number(f.clone_task_id),
      };
      const { ok, data } = await this.apiJson('/api/v4/link-tasks/' + id, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      if (!ok) {
        this.links.error = data.error || '保存失败';
        return;
      }
      this.links.creating = false;
      this.links.editId = null;
      this.toast('已保存');
      await this.loadLinks();
      if (this.links.detail && this.links.detail.id === id) this.links.detail = data.task;
      this.iconRefresh();
    } catch (e) {
      this.links.error = '网络错误，请重试';
    } finally {
      this.links.busy = false;
    }
  },
  async openLinkTask(st) {
    const request = Symbol();
    this._detailRequest = request;
    try {
      const r = await fetch('/api/v4/link-tasks/' + st.id);
      if (!r.ok) {
        this.toast('这个短链任务已不存在');
        this.loadLinks();
        return;
      }
      const data = await r.json();
      if (request !== this._detailRequest || this.view !== 'links') return;
      this.links.detail = data.task || null;
    } catch (e) {
      this.toast('加载失败');
      return;
    }
    this.iconRefresh();
    clearTimeout(this._linkDetailPoll);
    if (this.links.detail && this.links.detail.status === 'running') {
      this._linkDetailPoll = setTimeout(() => {
        if (this.links.detail && this.links.detail.id === st.id) this.openLinkTask(st);
      }, 1200);
    } else {
      this.loadLinks();
    }
  },
  closeLinkTask() {
    this._detailRequest = null;
    clearTimeout(this._linkDetailPoll);
    this.links.detail = null;
    this.loadLinks();
  },
  async regenLinks() {
    const d = this.links.detail;
    try {
      const r = await fetch('/api/v4/link-tasks/' + d.id + '/generate', { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '生成失败');
        return;
      }
      this.links.detail = data.task;
    } catch (e) {
      this.toast('网络错误，请重试');
      return;
    }
    this.openLinkTask(d);
  },
  bumpLocalClick(l) {
    // 计数在服务端 /s/<短码> 跳转时完成; 稍后刷新详情把新点击数带回来
    const d = this.links.detail;
    setTimeout(() => {
      if (this.links.detail && this.links.detail.id === d.id) this.openLinkTask(d);
    }, 800);
  },
  async deleteLinkTask(st) {
    const n = st.link_count + (st.failed_count || 0);
    if (
      !confirm(
        '删除短链任务「' +
          st.name +
          '」？' +
          (n ? '\n其下 ' + n + ' 条记录会一起删除，已分享出去的计数短链将失效。' : ''),
      )
    )
      return;
    try {
      const r = await fetch('/api/v4/link-tasks/' + st.id, { method: 'DELETE' });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '删除失败');
        return;
      }
      if (this.links.detail && this.links.detail.id === st.id) this.links.detail = null;
      this.toast('已删除');
    } catch (e) {
      this.toast('网络错误，请重试');
    }
    this.loadLinks();
  },
  async deleteLinkRow(l) {
    if (
      !confirm(
        l.ok ? '删除短链 ' + l.short_url + '？计数短链 ' + l.local_url + ' 将失效。' : '删除这条失败记录？',
      )
    )
      return;
    try {
      const r = await fetch('/api/v4/links/' + l.id, { method: 'DELETE' });
      if (!r.ok) {
        this.toast('删除失败');
        return;
      }
    } catch (e) {
      this.toast('网络错误，请重试');
      return;
    }
    this.openLinkTask(this.links.detail);
  },
};
