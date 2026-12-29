export default {
  auditQuery(page) {
    const f = this.audit.f,
      p = new URLSearchParams();
    ['q', 'category', 'action', 'username', 'ip', 'result', 'range'].forEach((k) => {
      if (f[k]) p.set(k, typeof f[k] === 'string' ? f[k].trim() : f[k]);
    });
    if (f.sensitive) p.set('sensitive', '1');
    if (page) {
      p.set('page', page);
      p.set('size', this.audit.size);
    }
    return p.toString();
  },
  async loadAudit(page) {
    if (!this.isAdmin()) return;
    const a = this.audit;
    a.loading = true;
    try {
      const r = await fetch('/api/v4/audit?' + this.auditQuery(page || a.page || 1));
      if (!r.ok) return;
      const d = await r.json();
      a.entries = d.entries || [];
      a.total = d.total || 0;
      a.page = d.page || 1;
      a.pages = d.pages || 1;
      a.actions = d.actions || [];
      if (d.catalog) a.catalog = d.catalog;
      a.usernames = d.usernames || [];
      a.retention = d.retention_days;
    } catch (e) {
      return;
    } finally {
      a.loading = false;
      this.iconRefresh();
    }
  },
  async loadAuditStats() {
    const days = { '24h': 1, '30d': 30, '90d': 90 }[this.audit.f.range] || 7;
    const { ok, data } = await this.apiJson('/api/v4/audit/stats?days=' + days);
    if (ok) this.audit.stats = data;
  },
  auditThrottled() {
    clearTimeout(this._auditTimer);
    this._auditTimer = setTimeout(() => this.loadAudit(1), 350);
  },
  auditReset() {
    this.audit.f = {
      q: '',
      category: '',
      action: '',
      username: '',
      ip: '',
      result: '',
      sensitive: false,
      range: this.audit.f.range,
    };
    this.loadAudit(1);
  },
  auditPreset(p) {
    this.audit.f = Object.assign(
      {
        q: '',
        category: '',
        action: '',
        username: '',
        ip: '',
        result: '',
        sensitive: false,
        range: this.audit.f.range,
      },
      p,
    );
    if (this.view !== 'audit') this.goModule('audit');
    else this.loadAudit(1);
  },
  auditForUser(name) {
    this.iam.detail = null;
    this.auditPreset({ username: name, range: '' });
  },
  async openAuditEntry(e) {
    this.audit.entry = e;
    this.audit.context = [];
    this.iconRefresh();
    const { ok, data } = await this.apiJson('/api/v4/audit/' + e.id);
    if (ok && this.audit.entry && this.audit.entry.id === e.id) {
      this.audit.entry = data.entry;
      this.audit.context = data.context || [];
    }
  },
  auditTone(e) {
    return e.failed ? 'bad' : e.sensitive ? 'warn' : '';
  },
  localTime(ts) {
    if (!ts) return '—';
    const d = new Date(String(ts).replace(' ', 'T') + (/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? '' : 'Z'));
    if (isNaN(d.getTime())) return String(ts);
    const p = (n) => String(n).padStart(2, '0');
    const same = d.getFullYear() === new Date().getFullYear();
    return (
      (same ? '' : d.getFullYear() + '-') +
      p(d.getMonth() + 1) +
      '-' +
      p(d.getDate()) +
      ' ' +
      p(d.getHours()) +
      ':' +
      p(d.getMinutes()) +
      ':' +
      p(d.getSeconds())
    );
  },
};
