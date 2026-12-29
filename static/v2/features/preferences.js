export default {
  async loadPlans() {
    const q = this.quota;
    if (!this.isPlatformAdmin() || q.loading || q.saving) return;
    q.error = '';
    q.loading = true;
    const { ok, data } = await this.apiJson('/api/v4/admin/workspaces');
    q.loading = false;
    if (!ok) {
      q.error = data.error || '配额读取失败，请重试。';
      return;
    }
    q.spaces = data.workspaces.map((ws) => ({ ...ws, next: ws.plan }));
    q.plans = data.plans;
  },
  async changePlan(ws) {
    const q = this.quota;
    if (ws.next === ws.plan || q.saving || !q.plans[ws.next]) return;
    if (
      !confirm(
        '将「' +
          ws.name +
          '」从「' +
          q.plans[ws.plan].label +
          '」改为「' +
          q.plans[ws.next].label +
          '」？新的使用上限将立即生效。',
      )
    )
      return;
    q.saving = ws.id;
    q.error = '';
    const { ok, data } = await this.apiJson('/api/v4/admin/workspaces/' + ws.id, {
      method: 'PATCH',
      body: JSON.stringify({ plan: ws.next }),
    });
    q.saving = null;
    if (!ok) {
      q.error = data.error || '配额更新失败';
      return;
    }
    ws.plan = ws.next = data.workspace.plan;
    if (ws.id === this.workspace.id) this.workspace.plan = ws.plan;
    this.toast(ws.name + ' 已更新为' + q.plans[ws.plan].label);
  },
  async purgeOldAudit() {
    const days = this.cfgLimits.audit_retention_days;
    if (!days || this.purging) return;
    if (!confirm('永久删除所有工作区 ' + days + ' 天前的审计记录？此操作无法撤销，请先导出需要保留的记录。'))
      return;
    this.purging = true;
    const { ok, data } = await this.apiJson('/api/v4/admin/audit/purge', {
      method: 'POST',
      body: JSON.stringify({ days }),
    });
    this.purging = false;
    this.toast(ok ? '已清理 ' + data.purged + ' 条过期审计记录' : data.error || '清理失败');
  },
  cfgLimitName(k) {
    return (
      {
        max_concurrent_contexts: '浏览器并发上限',
        max_urls_per_batch: '每批网址上限',
        max_pages_limit: '每站页面上限',
        render_repair_rounds: '渲染修复轮数',
        download_workers: '下载并发线程',
        ai_repair_max_rounds: 'AI 修复轮数上限',
        audit_retention_days: '审计保留（天）',
        pageload_timeout_ms: '页面加载超时(ms)',
        network_idle_timeout_ms: 'networkidle 等待(ms)',
        session_hours: '会话有效期(h)',
      }[k] || k
    );
  },
  cfgAnchor(id) {
    this.cfgActive = id;
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  },
  async toggleRevealKey() {
    if (this.settings.revealed) {
      this.settings.revealed = false;
      return;
    }
    try {
      const r = await fetch('/api/v4/admin/settings/reveal-key');
      if (!r.ok) {
        this.toast('❌ 仅管理员可查看');
        return;
      }
      this.settings.revealedKey = (await r.json()).key || '';
      this.settings.revealed = true;
      setTimeout(() => {
        this.settings.revealed = false;
      }, 8000);
    } catch (e) {
      this.toast('网络错误');
    }
  },
  async resetSettingsDefault() {
    if (!confirm('重置全部 AI 设置为内置默认?\n当前保存的 Base URL / 模型 / API Key 覆盖将被清除。')) return;
    this.settings.resetBusy = true;
    try {
      const r = await fetch('/api/v4/admin/settings/reset', { method: 'POST' });
      const data = await r.json();
      if (!r.ok) {
        this.toast('❌ 重置失败');
        return;
      }
      this.settings.base_url = data.ai.base_url || '';
      this.settings.model = data.ai.model || '';
      this.settings.api_key = '';
      this.settings.trigger_score = data.ai.trigger_score;
      this.settings.target_score = data.ai.target_score;
      this.settings.max_rounds = data.ai.max_rounds;
      this.settings.configured = !!data.ai.key_configured;
      this.settings.masked = data.ai.key_masked || '';
      await this.loadAiConfig();
      this.toast('已重置为内置默认（立即生效）');
    } catch (e) {
      this.toast('网络错误: ' + e);
    } finally {
      this.settings.resetBusy = false;
    }
  },
  clearCacheDone() {
    return this.clearCasNow();
  },
  async loadCfgLimits() {
    if (!this.isPlatformAdmin()) return;
    try {
      const r = await fetch('/api/v4/admin/config-limits');
      if (!r.ok) return;
      this.cfgLimits = (await r.json()).limits || {};
    } catch (e) {}
  },
  async loadSettings() {
    if (!this.isPlatformAdmin()) return;
    try {
      await this.loadImageProvider();
      const r = await fetch('/api/v4/admin/settings');
      if (!r.ok) return;
      const ai = (await r.json()).ai || {};
      this.settings.base_url = ai.base_url || '';
      this.settings.model = ai.model || '';
      this.settings.api_key = '';
      this.settings.trigger_score = ai.trigger_score;
      this.settings.target_score = ai.target_score;
      this.settings.max_rounds = ai.max_rounds;
      this.settings.configured = !!ai.key_configured;
      this.settings.masked = ai.key_masked || '';
    } catch (e) {
      return;
    }
    try {
      const pr = await fetch('/api/v4/ai/providers');
      if (pr.ok) this.settings.providers = (await pr.json()).providers || [];
    } catch (e) {
      return;
    }
  },
  pickProvider(p) {
    this.settings.providerNote = p.note || '';
    if (p.base_url) this.settings.base_url = p.base_url;
    if (p.models && p.models.length && !p.models.includes(this.settings.model)) {
      this.settings.modelOptions = p.models;
      this.settings.model = p.models[0];
    }
  },
  async fetchAiModels() {
    const s = this.settings;
    s.fetchingModels = true;
    s.modelsMsg = '';
    try {
      const params = new URLSearchParams({ base_url: s.base_url });
      if (s.api_key) params.set('api_key', s.api_key);
      const r = await fetch('/api/v4/ai/models?' + params.toString());
      const data = await r.json();
      if (data.models && data.models.length) {
        s.modelOptions = data.models;
        s.modelsOk = true;
        s.modelsMsg = '已拉取 ' + data.models.length + ' 个模型，输入框可下拉选择';
      } else {
        s.modelsOk = false;
        s.modelsMsg = data.error || '上游未返回模型列表（可手输模型名）';
      }
    } catch (e) {
      s.modelsOk = false;
      s.modelsMsg = '网络错误: ' + e;
    } finally {
      s.fetchingModels = false;
    }
  },
  async saveSettings() {
    const s = this.settings;
    s.busy = true;
    s.testMsg = '';
    try {
      const body = {
        ai: {
          base_url: s.base_url,
          model: s.model,
          trigger_score: s.trigger_score,
          target_score: s.target_score,
          max_rounds: s.max_rounds,
        },
      };
      if (s.api_key) body.ai.api_key = s.api_key;
      const r = await fetch('/api/v4/admin/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '保存失败');
        return;
      }
      s.api_key = '';
      await this.loadSettings();
      await this.loadAiConfig();
      this.toast('系统设置已保存并即时生效');
    } catch (e) {
      this.toast('网络错误');
    } finally {
      s.busy = false;
    }
  },
  async testAI() {
    const s = this.settings;
    s.testing = true;
    s.testMsg = '';
    s.testDone = false;
    s.latencyMs = null;
    s.chatOk = false;
    s.visionOk = false;
    try {
      const body = { base_url: s.base_url, model: s.model };
      if (s.api_key) body.api_key = s.api_key;
      const r = await fetch('/api/v4/ai/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      s.testOk = !!data.ok;
      s.testDone = true;
      if (data.ok) {
        s.latencyMs = data.latency_ms;
        s.chatOk = !!data.chat_ok;
        s.visionOk = !!data.vision_ok;
      }
      s.testMsg = data.ok
        ? data.message || '测试通过'
        : '测试失败[' + (data.stage || 'conn') + ']: ' + (data.error || data.message || '未知错误');
    } catch (e) {
      s.testOk = false;
      s.testDone = true;
      s.testMsg = '网络错误: ' + e;
    } finally {
      s.testing = false;
    }
  },

  /* ---------- 环形仪表盘 & Stepper ---------- */
};
