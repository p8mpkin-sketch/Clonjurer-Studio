export default {
  async deleteMock(list, i, taskId) {
    const m = list && list[i];
    if (!m || !taskId) return;
    if (
      !confirm(
        '删除接口 ' +
          m.method +
          ' ' +
          m.path +
          ' 的模拟数据？\n克隆站里这个接口不再返回它，下载包会同步更新。',
      )
    )
      return;
    const idx = m.index != null ? m.index : i;
    const q =
      '?path=' + encodeURIComponent(m.path || '') + '&method=' + encodeURIComponent(m.method || 'GET');
    const { ok, data } = await this.apiJson('/api/tasks/' + taskId + '/mock/' + idx + q, {
      method: 'DELETE',
    });
    if (!ok) {
      this.toast(data.error || '删除失败');
      return;
    }
    this.toast('已删除 ' + m.method + ' ' + m.path);
    if (String(taskId) === String(this.mockGen.taskId)) this.loadMockGenList();
    if (String(taskId) === String(this.selectedTaskId)) this.loadMock();
    this.refreshTasks();
  },
  async loadMockGenList() {
    if (!this.mockGen.taskId) {
      this.mockGen.list = [];
      return;
    }
    try {
      const r = await fetch('/api/tasks/' + this.mockGen.taskId + '/mock');
      if (!r.ok) {
        this.mockGen.list = [];
        return;
      }
      this.mockGen.list = (await r.json()).entries || [];
    } catch (e) {
      this.mockGen.list = [];
    }
    this.iconRefresh();
  },
  async mockGenToInspector() {
    if (!this.mockGen.taskId) return;
    if (await this.openTaskById(Number(this.mockGen.taskId))) this.activeTab = 'inspector';
  },
  async generateMock() {
    this.mockGen.busy = true;
    try {
      const r = await fetch('/api/v4/ai/mock-generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scene: this.mockGen.scene,
          count: this.mockGen.count,
          path: this.mockGen.form.path,
          method: this.mockGen.form.method,
        }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast('❌ ' + (data.error || '生成失败'));
        return;
      }
      this.mockGen.entry = data.entry;
      this.mockGen.previewBody = data.entry.response_body;
      this.toast('已生成 ' + JSON.parse(data.entry.response_body).total + ' 条场景数据');
    } catch (e) {
      this.toast('网络错误: ' + e);
    } finally {
      this.mockGen.busy = false;
    }
  },
  async injectMockGen() {
    const e = this.mockGen.entry;
    if (!e || !this.mockGen.taskId) {
      this.toast('请先选择目标任务并生成响应');
      return;
    }
    this.mockGen.busy = true;
    try {
      const r = await fetch('/api/tasks/' + this.mockGen.taskId + '/mock', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          index: -1,
          path: e.path,
          method: e.method,
          status: e.status,
          response_body: e.response_body,
        }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast('❌ ' + (data.error || '注入失败'));
        return;
      }
      this.toast('已加入克隆站: ' + e.method + ' ' + e.path);
      this.loadMockGenList();
    } catch (err) {
      this.toast('网络错误: ' + err);
    } finally {
      this.mockGen.busy = false;
    }
  },
  async copyMockJson() {
    try {
      await navigator.clipboard.writeText(this.mockGenPretty);
      this.toast('JSON 已复制到剪贴板');
    } catch (e) {
      this.toast('复制失败: ' + e);
    }
  },
  exportMockJson() {
    if (!this.mockGen.entry) return;
    const blob = new Blob([this.mockGenPretty], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download =
      'mock_' + (this.mockGen.form.path.replace(/^\/+/, '').replace(/\//g, '_') || 'data') + '.json';
    a.click();
    URL.revokeObjectURL(a.href);
    this.toast('已导出 .json');
  },
  // 首页快速克隆: 只提交首页输入框里的网址(不再把「新建克隆」页里残留的网址一并带上)
};
