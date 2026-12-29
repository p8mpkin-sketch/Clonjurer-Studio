export default {
  async loadMock() {
    if (!this.selectedTaskId) return;
    try {
      const r = await fetch('/api/tasks/' + this.selectedTaskId + '/mock');
      const data = await r.json();
      this.mockEntries = data.entries || [];
      if (this.mockEntries.length) this.selectMock(0);
      else {
        this.mockIndex = -1;
        this.mockBody = '';
      }
    } catch (e) {
      this.mockEntries = [];
      this.mockIndex = -1;
    }
  },
  selectMock(i) {
    this.mockCreating = false;
    this.mockIndex = i;
    this.fileView = { path: '', content: '' };
    const entry = this.mockEntries[i];
    let body = (entry && entry.response_body) || '';
    try {
      body = JSON.stringify(JSON.parse(body), null, 2);
    } catch (e) {
      /* 非 JSON 保持原文 */
    }
    this.mockBody = body;
  },
  formatMockJson() {
    try {
      this.mockBody = JSON.stringify(JSON.parse(this.mockBody), null, 2);
      this.toast('已格式化');
    } catch (e) {
      this.toast('当前内容不是合法 JSON');
    }
  },
  startNewMock() {
    this.mockCreating = true;
    this.mockNew = { path: '', method: 'GET' };
    this.mockIndex = -1;
    this.fileView = { path: '', content: '' };
    this.mockBody = '{\n  "message": "custom mock response"\n}';
    this.iconRefresh();
  },
  cancelNewMock() {
    this.mockCreating = false;
    if (this.mockEntries.length) this.selectMock(0);
    else {
      this.mockIndex = -1;
      this.mockBody = '';
    }
    this.iconRefresh();
  },
  async saveMock() {
    if (this.mockIndex < 0 && !this.mockCreating) return;
    if (this.mockCreating && !this.mockNew.path.trim()) {
      this.mockMsg = '请填写 Mock 路由路径';
      return;
    }
    this.mockSaving = true;
    this.mockMsg = '';
    try {
      const payload = this.mockCreating
        ? { index: -1, path: this.mockNew.path, method: this.mockNew.method, response_body: this.mockBody }
        : { index: this.mockIndex, response_body: this.mockBody };
      const r = await fetch('/api/tasks/' + this.selectedTaskId + '/mock', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await r.json();
      if (!r.ok) {
        this.mockMsg = data.error || '保存失败';
      } else if (this.mockCreating) {
        this.mockMsg = '已创建自定义 Mock 并重建 ZIP';
        this.mockCreating = false;
        await this.loadMock();
        if (typeof data.index === 'number' && data.index >= 0) this.selectMock(data.index);
        this.refreshTasks();
        setTimeout(() => {
          this.mockMsg = '';
        }, 2200);
      } else {
        this.mockMsg = '已保存并同步至 Flask 工程 ZIP';
        const entry = this.mockEntries[this.mockIndex];
        if (entry) entry.response_body = this.mockBody;
        this.refreshTasks();
        setTimeout(() => {
          this.mockMsg = '';
        }, 2200);
      }
    } catch (e) {
      this.mockMsg = '网络错误';
    } finally {
      this.mockSaving = false;
    }
  },

  /* ---------- 资产树 ---------- */
  async loadAssets() {
    if (!this.selectedTaskId) return;
    try {
      const r = await fetch('/api/tasks/' + this.selectedTaskId + '/assets');
      const data = await r.json();
      this.assetTree = data.tree || [];
      this.assetExpanded = {};
    } catch (e) {
      this.assetTree = [];
    }
  },
  toggleAsset(row) {
    this.assetExpanded[row.node.path] = !row.expanded;
  },
  async openFile(node) {
    if (node.type !== 'file') return;
    try {
      const r = await fetch(
        '/api/tasks/' + this.selectedTaskId + '/file?path=' + encodeURIComponent(node.path),
      );
      const data = await r.json();
      if (!r.ok) {
        this.fileView = { path: node.path, content: data.error || '无法预览' };
        return;
      }
      this.mockIndex = -1;
      this.mockCreating = false;
      this.fileView = { path: node.path, content: data.content };
    } catch (e) {
      this.fileView = { path: node.path, content: '读取失败' };
    }
  },
  async loadStructure() {
    if (!this.selectedTaskId) return;
    try {
      const r = await fetch('/api/tasks/' + this.selectedTaskId + '/structure');
      const data = await r.json();
      this.structureText = data.text || '';
      this.structureInfo = data;
    } catch (e) {
      this.structureText = '';
    }
  },
  async copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      this.toast('已复制到剪贴板');
    } catch (e) {
      this.toast('复制失败，请手动选择');
    }
  },

  /* ---------- SSE 控制台 ---------- */
};
