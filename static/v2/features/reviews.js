export default {
  async loadAiJobs() {
    this._aiJobsAt = Date.now();
    try {
      const r = await fetch('/api/v4/ai/jobs');
      if (!r.ok) return;
      const before = this.aiJobs.filter((j) => j.state === 'running').map((j) => j.task_id);
      this.aiJobs = (await r.json()).jobs || [];
      const finished = before.filter((id) => (this.aiJobById[id] || {}).state !== 'running');
      if (finished.length) {
        this.refreshTasks();
        finished.forEach((id) => {
          const j = this.aiJobById[id];
          if (j) this.toast((j.domain || '#' + id) + (j.state === 'done' ? ' 修复完成' : ' 修复失败'));
        });
      }
    } catch (e) {
      /* 下次再取 */
    }
  },
  aiPick(t) {
    this.previewTaskId = t.id;
    this.aiPrompt = '';
    this.loadAiReportData();
    this.$nextTick(() => this.iconRefresh());
  },
  aiToggle(t) {
    const s = new Set(this.aiSel);
    if (s.has(t.id)) s.delete(t.id);
    else s.add(t.id);
    this.aiSel = s;
    this.iconRefresh();
  },
  aiNeedModel() {
    // 没配模型时按钮不再静默禁用: 点了给出原因, 管理员直接带去设置页
    if (this.aiKeyConfigured) return false;
    if (this.isPlatformAdmin()) {
      this.toast('视觉修复还没配置模型（和界面生成的模型分开配置），已带你到设置页', 'bad');
      this.navigate('settings');
    } else {
      this.toast('视觉修复还没配置模型，请联系管理员在设置里配置', 'bad');
    }
    return true;
  },
  async aiRepair(id, prompt, batch = false) {
    if (this.aiNeedModel()) return false;
    if (!batch && !confirm('将原图和克隆截图发送给已配置的模型进行修复，可能产生费用。继续吗？'))
      return false;
    const { ok, data } = await this.apiJson('/api/v4/ai/playground-repair', {
      method: 'POST',
      body: JSON.stringify({ task_id: id, prompt: prompt || '' }),
    });
    if (!ok) {
      this.toast(data.error || '启动失败');
      return false;
    }
    this.loadAiJobs();
    return true;
  },
  async aiRepairSelected() {
    if (this.aiNeedModel()) return;
    const ids = [...this.aiSel];
    if (!ids.length) return;
    let n = 0;
    if (!confirm('确认向已配置的模型发送 ' + ids.length + ' 个工程的截图进行修复？可能产生费用。')) return;
    for (const id of ids) {
      if (await this.aiRepair(id, '', true)) n++;
    }
    this.toast('已开始修复 ' + n + ' 个');
    this.aiSel = new Set();
  },

  /* ---------- 任务编辑 / 删除(视觉修复、任务列表、任务详情共用) ---------- */
};
