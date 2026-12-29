import { parseLines, defaults } from '../../studio/shared.js';
export default {
  async loadSchedules() {
    try {
      const r = await fetch('/api/v4/schedules');
      if (r.ok) {
        const d = await r.json();
        this.schedules = d.schedules || [];
        this.schedTz = d.tz || '';
        this.schedLoaded = true;
        this.iconRefresh();
      }
    } catch (e) {
      /* 下次再取 */
    }
  },
  openSchedModal(sc) {
    const pad = (n) => String(n).padStart(2, '0');
    this.schedModal = sc
      ? {
          open: true,
          id: sc.id,
          name: sc.name,
          urls: sc.urls.join('\n'),
          freq: sc.freq,
          time: pad(sc.hour) + ':' + pad(sc.minute),
          minute: sc.minute,
          weekday: sc.weekday,
          project_id: sc.project_id || '',
          enabled: sc.enabled,
          busy: false,
          error: '',
          notify: sc.notify || 'change',
          webhook_url: '',
          webhook_masked: sc.webhook_masked || '',
          webhook_clear: false,
          testing: false,
        }
      : {
          open: true,
          id: null,
          name: '',
          urls: '',
          freq: 'daily',
          time: '09:00',
          minute: 0,
          weekday: 0,
          project_id: this.currentProjectId || '',
          enabled: true,
          busy: false,
          error: '',
          notify: 'change',
          webhook_url: '',
          webhook_masked: '',
          webhook_clear: false,
          testing: false,
        };
    this.$nextTick(() => this.iconRefresh());
  },
  async saveSchedule() {
    const m = this.schedModal;
    if (m.busy) return;
    const parsed = parseLines(m.urls);
    if (parsed.error) {
      m.error = parsed.error;
      return;
    }
    m.busy = true;
    m.error = '';
    const [hh, mm] = String(m.time || '09:00')
      .split(':')
      .map((x) => parseInt(x, 10) || 0);
    const body = {
      name: m.name.trim(),
      urls: parsed.urls,
      strict_urls: true,
      ...(!m.id ? { config: { ...defaults(), max_pages: 1 } } : {}),
      freq: m.freq,
      hour: hh,
      minute: m.freq === 'hourly' ? parseInt(m.minute, 10) || 0 : mm,
      weekday: m.weekday,
      enabled: m.enabled,
      project_id: m.project_id || null,
      notify: m.notify,
    };
    if (m.webhook_url.trim()) body.webhook_url = m.webhook_url.trim();
    else if (m.webhook_clear) body.webhook_clear = true;
    try {
      const { ok, data } = await this.apiJson(m.id ? '/api/v4/schedules/' + m.id : '/api/v4/schedules', {
        method: m.id ? 'PATCH' : 'POST',
        body: JSON.stringify(body),
      });
      if (!ok) {
        m.error = data.error || '保存失败';
        return;
      }
      m.open = false;
      this.toast(m.id ? '已保存' : '已创建，到点会自动克隆');
      this.loadSchedules();
    } finally {
      m.busy = false;
    }
  },
  async testScheduleNotify() {
    const m = this.schedModal;
    m.testing = true;
    m.error = '';
    try {
      const { ok, data } = await this.apiJson('/api/v4/schedules/' + m.id + '/test-notify', {
        method: 'POST',
      });
      if (ok) this.toast('测试消息已发出（' + (data.message || '') + '）');
      else m.error = '测试消息发送失败：' + (data.message || data.error || '未知原因');
    } finally {
      m.testing = false;
    }
  },
  async toggleSchedule(sc) {
    const { ok, data } = await this.apiJson('/api/v4/schedules/' + sc.id, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !sc.enabled }),
    });
    if (!ok) {
      this.toast(data.error || '操作失败');
      return;
    }
    this.loadSchedules();
  },
  async runScheduleNow(sc) {
    const { ok, data } = await this.apiJson('/api/v4/schedules/' + sc.id + '/run', { method: 'POST' });
    if (!ok) {
      this.toast(data.error || '运行失败');
      return;
    }
    this.toast('已提交 ' + data.accepted + ' 个任务');
    this.loadSchedules();
    this.loadLive();
    this.showBatch(data.batch_id);
  },
  showBatch(id) {
    this.clearMatrixFilters();
    this.currentBatchId = id;
    this.goModule('tasks');
  },
  async deleteSchedule(sc) {
    if (!confirm('删除定时任务「' + sc.name + '」？已经克隆出的结果会保留。')) return;
    const { ok, data } = await this.apiJson('/api/v4/schedules/' + sc.id, { method: 'DELETE' });
    if (ok) {
      this.toast('已删除');
      this.loadSchedules();
    } else this.toast(data.error || '删除失败');
  },
  whenText(ts) {
    if (!ts) return '—';
    const t = new Date(String(ts).replace(' ', 'T') + 'Z');
    const now = new Date(),
      pad = (n) => String(n).padStart(2, '0');
    const hm = pad(t.getHours()) + ':' + pad(t.getMinutes());
    const day = Math.round(
      (new Date(t.getFullYear(), t.getMonth(), t.getDate()) -
        new Date(now.getFullYear(), now.getMonth(), now.getDate())) /
        86400000,
    );
    if (day === 0) return '今天 ' + hm;
    if (day === 1) return '明天 ' + hm;
    if (day === -1) return '昨天 ' + hm;
    return t.getMonth() + 1 + '月' + t.getDate() + '日 ' + hm;
  },
  runTone(r) {
    if (!r || !r.total) return 'todo';
    if ((r.running || 0) + (r.pending || 0) > 0) return 'run';
    if (r.failed && !r.completed) return 'bad';
    if (r.failed) return 'warn';
    return 'ok';
  },

  /* ---------- 视觉修复 ---------- */
};
