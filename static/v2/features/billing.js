import { scoreName } from '../../studio/shared.js';

export default {
  fmtTokens(n) {
    n = Number(n || 0);
    return n >= 1e8
      ? (n / 1e8).toFixed(2) + ' 亿'
      : n >= 1e4
        ? (n / 1e4).toFixed(1) + ' 万'
        : n.toLocaleString();
  },
  // ---- 模型消耗 ----
  llmMoney(v, big, unit, cur) {
    v = Number(v || 0);
    cur = cur || this.llmCur;
    if (unit) return cur + (v >= 100 ? v.toFixed(0) : v.toFixed(2).replace(/\.?0+$/, ''));
    if (v > 0 && v < 0.01) return '<' + cur + '0.01';
    return (
      cur +
      (big && v >= 1000
        ? Math.round(v).toLocaleString()
        : v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }))
    );
  },
  llmNiceMax(v) {
    if (!v) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v))),
      m = v / p;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
  },
  usageLabel(bar) {
    return bar.date + '，' + this.llmMoney(bar.cost) + '，' + bar.tokens.toLocaleString() + ' Token，' + bar.calls + ' 次调用';
  },
  inspectUsage(event) {
    if (event.pointerType !== 'mouse' || event.buttons) return;
    const box = event.currentTarget.getBoundingClientRect();
    const count = this.llmTrend.bars.length;
    const index = Math.floor(((event.clientX - box.left) / box.width) * count);
    this.llm.hover = Math.max(0, Math.min(index, count - 1));
  },
  llmAxis(v) {
    return this.llm.metric === 'cost'
      ? this.llmCur + (v >= 10 ? Math.round(v).toLocaleString() : +v.toFixed(2))
      : this.fmtTokens(Math.round(v)).replace(' ', '');
  },
  llmDelta(cur, prev) {
    if (!prev && !cur) return '与上一周期持平（都没有调用）';
    if (!prev) return '上一周期没有费用';
    const d = ((cur - prev) / prev) * 100;
    return (
      (Math.abs(d) < 0.5
        ? '与上一周期持平'
        : '比上一周期' + (d > 0 ? '多 ' : '少 ') + Math.abs(d).toFixed(0) + '%') +
      '（' +
      this.llmMoney(prev) +
      '）'
    );
  },
  llmPct(r) {
    const base = this.llmShareBase,
      tot = this.llm.d ? this.llm.d.totals[base] : 0;
    if (!tot) return '0%';
    const v = (r[base] / tot) * 100;
    return (v > 0 && v < 1 ? '<1' : Math.round(v)) + '%';
  },
  llmPctW(r) {
    const base = this.llmShareBase,
      tot = this.llm.d ? this.llm.d.totals[base] : 0;
    return (tot ? Math.min(100, (r[base] / tot) * 100) : 0).toFixed(2) + '%';
  },
  llmProject(r) {
    return r.key ? (this.projects || []).find((p) => p.id === r.key) : null;
  },
  async loadLlm(days) {
    const request = (this._usageRequest = (this._usageRequest || 0) + 1);
    const workspace = this.workspace.id;
    if (days) this.llm.days = days;
    this.llm.hover = null;
    const { ok, data } = await this.apiJson('/api/v4/workspace/llm-usage?days=' + this.llm.days);
    if (request !== this._usageRequest || workspace !== this.workspace.id) return;
    if (!ok) {
      this.llm.error = data.error || '读取失败';
      return;
    }
    this.llm.d = data;
    this.llm.error = '';
    this.llm.currency = data.currency;
    if (!this.projects || !this.projects.length) this.loadProjects();
    this.iconRefresh();
  },
  async openLlmPricing(focus) {
    const { ok, data } = await this.apiJson('/api/v4/llm-pricing');
    if (!ok) {
      this.toast('❌ ' + (data.error || '读取失败'));
      return;
    }
    const prices = (data.prices || []).map((p) => Object.assign({}, p));
    for (const m of focus || [])
      if (!prices.some((p) => m.toLowerCase().startsWith(p.match)))
        prices.push({ match: m.toLowerCase(), input: 0, output: 0 });
    this.llm.priceEdit = {
      currency: data.currency,
      prices,
      canEdit: !!data.can_edit,
      recompute: false,
      busy: false,
      error: '',
    };
    this.iconRefresh();
  },
  async saveLlmPricing() {
    const e = this.llm.priceEdit;
    e.busy = true;
    e.error = '';
    const { ok, data } = await this.apiJson('/api/v4/admin/llm-pricing', {
      method: 'PUT',
      body: JSON.stringify({ currency: e.currency, prices: e.prices, recompute: e.recompute }),
    });
    e.busy = false;
    if (!ok) {
      e.error = data.error || '保存失败';
      return;
    }
    this.llm.priceEdit = null;
    this.toast('单价表已保存' + (e.recompute ? '，历史费用已按新单价重算' : ''));
    this.loadLlm();
  },
  async openLlmBudget() {
    const { ok, data } = await this.apiJson('/api/v4/workspace/llm-budget');
    if (!ok) {
      this.toast('❌ ' + (data.error || '读取失败'));
      return;
    }
    this.llm.currency = data.currency;
    this.llm.budgetEdit = { monthly: data.monthly, alert_pct: data.alert_pct, busy: false, error: '' };
  },
  async saveLlmBudget() {
    const e = this.llm.budgetEdit;
    e.busy = true;
    e.error = '';
    const { ok, data } = await this.apiJson('/api/v4/workspace/llm-budget', {
      method: 'PUT',
      body: JSON.stringify({ monthly: e.monthly || 0, alert_pct: e.alert_pct || 80 }),
    });
    e.busy = false;
    if (!ok) {
      e.error = data.error || '保存失败';
      return;
    }
    this.llm.budgetEdit = null;
    this.toast(data.monthly ? '月度预算已保存' : '已取消月度预算');
    if (this.view === 'llmcost') this.loadLlm();
  },
  async loadProjLlm(id, days) {
    const { ok, data } = await this.apiJson('/api/projects/' + id + '/llm-usage?days=' + (days || 30));
    if (!ok) return null;
    this.llm.currency = data.currency;
    if (!days || days === 30) this.projLlm = { id, totals: data.totals };
    if (this.llm.proj && this.llm.proj.id === id)
      this.llm.proj = Object.assign({}, this.llm.proj, { d: data });
    this.iconRefresh();
    return data;
  },
  openProjLlm(p) {
    this.llm.proj = { id: p.id, name: p.name, d: null };
    this.loadProjLlm(p.id);
    this.iconRefresh();
  },
  async loadUsersLlm() {
    const { ok, data } = await this.apiJson('/api/v4/users/llm-usage?days=30');
    if (ok) {
      this.iam.llm = data.users || {};
      this.llm.currency = data.currency;
    }
  },
  async loadTaskTokens(id) {
    try {
      const r = await fetch('/api/tasks/' + id + '/tokens');
      if (!r.ok) return;
      const d = await r.json();
      if (this.selectedTaskId === id) this.taskTokens = Object.assign({ id }, d);
    } catch (e) {
      /* 忽略 */
    }
  },
  async loadTokenUsage(group) {
    if (group) this.tokenUsage.group = group;
    try {
      const r = await fetch('/api/usage/tokens?group=' + this.tokenUsage.group + '&days=30');
      if (!r.ok) return;
      const d = await r.json();
      this.tokenUsage = Object.assign({}, this.tokenUsage, {
        rows: d.rows || [],
        tokens_in: d.tokens_in,
        tokens_out: d.tokens_out,
        loaded: true,
      });
    } catch (e) {
      /* 忽略 */
    }
  },
  tokenBar(r) {
    const max = Math.max(1, ...this.tokenUsage.rows.map((x) => x.tokens_in + x.tokens_out));
    return Math.max(2, Math.round(((r.tokens_in + r.tokens_out) / max) * 100)) + '%';
  },
  interactionTip(t) {
    const ic = t && t.stats && t.stats.interaction_check;
    if (!ic) return '';
    const parts = ['克隆完成后自动点一遍导航、按钮与表单，与原站对比有无反应'];
    const sb = t.stats && t.stats.score_before_interaction;
    if (sb != null && t.stats.interaction_penalty)
      parts.push('扣分前还原度 ' + Number(sb).toFixed(1) + '，交互不可用扣 ' + t.stats.interaction_penalty);
    const failed = ic.failed || [];
    if (failed.length)
      parts.push(
        '点不动: ' +
          failed
            .slice(0, 6)
            .map((x) => x.text || x.selector)
            .join('、') +
          (failed.length > 6 ? ' 等' : ''),
      );
    else parts.push('检查的控件都有反应');
    return parts.join('\n');
  },
  isReqFit(t) {
    return !!t && !!t.stats && String(t.stats.scoring || '').startsWith('req-fit');
  },
  scoreLabel(t) {
    return scoreName(t);
  },
  fitDetail(t) {
    const d = t && t.stats && t.stats.similarity_detail;
    return d && Array.isArray(d.items) ? d : null;
  },
  fitGen(t) {
    const g = t && t.stats && t.stats.generate;
    return g && Array.isArray(g.rounds) ? g : null;
  },
  async loadAiConfig() {
    try {
      const r = await fetch('/api/ai/config');
      const data = await r.json();
      this.aiDefaults = { threshold: data.trigger_score, base_url: data.base_url || '', model: data.model || '' };
      this.aiKeyConfigured = !!data.key_configured;
      this.imageConfig = data.image || { ready: false, model: '' };
      this.genReady = !!data.generate_ready;
      if (!this.genReady) this.gen.useModel = false;
      this.genModel = data.generate_model || '';
    } catch (e) {
      return;
    }
  },

  /* ---------- 批量提交 ---------- */
};
