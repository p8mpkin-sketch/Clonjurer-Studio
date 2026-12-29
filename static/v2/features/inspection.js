export default {
  openPreview(task) {
    this.openTaskDetail(task);
  },
  openInspector(task) {
    this.openTaskDetail(task);
    this.activeTab = 'inspector';
  },
  async openCompare(task) {
    try {
      const r = await fetch('/api/tasks/' + task.id);
      const data = await r.json();
      if (!r.ok || !data.task.has_original_preview || !data.task.has_cloned_preview) {
        this.toast('该任务暂无对比快照');
        return;
      }
      this.previewTaskId = task.id;
      this.compareData = {
        original: '/api/tasks/' + task.id + '/screenshots/original',
        cloned: '/api/tasks/' + task.id + '/screenshots/cloned',
        diff: data.task.has_diff_preview ? '/api/tasks/' + task.id + '/screenshots/diff' : '',
        rightMode: 'cloned',
        score: data.task.similarity_score,
      };
      this.compareModal = true;
    } catch (e) {
      this.toast('加载对比数据失败');
    }
  },

  /* ---------- AI 视觉闭环 ---------- */
  async openRepairHistory() {
    this.repairHistory.open = true;
    try {
      const r = await fetch('/api/v4/ai/repairs');
      this.repairHistory.items = (await r.json()).repairs || [];
    } catch (e) {
      this.repairHistory.items = [];
    }
    this.iconRefresh();
  },
  viewRepairReport(taskId) {
    this.selectedTaskId = taskId;
    this.previewTaskId = taskId;
    this.repairHistory.open = false;
    this.openAiReport();
  },
  async openAiReport() {
    if (!this.previewTaskId) {
      this.toast('请先在任务矩阵选择沙盒预览任务');
      return;
    }
    this.aiReport.open = true;
    this.aiReport.loading = true;
    this.aiReport.data = null;
    try {
      const r = await fetch('/api/tasks/' + this.previewTaskId + '/ai_report');
      const data = await r.json();
      this.aiReport.data = data.exists ? data.report : null;
    } catch (e) {
      this.aiReport.data = null;
    } finally {
      this.aiReport.loading = false;
    }
    this.iconRefresh();
  },
  async triggerAiRepair() {
    if (!this.previewTaskId || this.aiReport.busy) return;
    if (!this.canWrite || this.aiNeedModel()) return;
    if (!confirm('将原图和克隆截图发送给已配置的模型进行修复，可能产生费用。继续吗？')) return;
    const payload = {};
    this.aiReport.busy = true;
    try {
      const r = await fetch('/api/tasks/' + this.previewTaskId + '/ai_repair', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '触发失败');
        return;
      }
      this.toast('AI 视觉修复已在后台执行，片刻后刷新报告查看结果');
    } catch (e) {
      this.toast('网络错误: ' + e);
    } finally {
      this.aiReport.busy = false;
    }
  },

  /* ---------- 样式热补丁 ---------- */
  async openHotpatch() {
    this.hotpatch.open = true;
    this.hotpatch.css = '';
    if (!this.previewTaskId) return;
    try {
      const r = await fetch('/api/tasks/' + this.previewTaskId + '/patch');
      const data = await r.json();
      if (r.ok) this.hotpatch.css = data.css || '';
    } catch (e) {
      this.hotpatch.css = '';
    }
    this.iconRefresh();
  },
  applyPreset(preset) {
    this.hotpatch.css = (this.hotpatch.css ? this.hotpatch.css.trimEnd() + '\n\n' : '') + preset.css + '\n';
  },
  liveApplyHotpatch() {
    const frames = document.querySelectorAll('iframe.sandbox-frame, iframe.w-full');
    let applied = 0;
    frames.forEach((frame) => {
      if (!String(frame.getAttribute('src') || '').includes('/preview/')) return;
      try {
        const doc = frame.contentDocument; // 同源预览(未启用独立端口时)直接改 DOM
        if (doc && doc.head) {
          let style = doc.getElementById('live-hotpatch');
          if (!style) {
            style = doc.createElement('style');
            style.id = 'live-hotpatch';
            doc.head.appendChild(style);
          }
          style.textContent = this.hotpatch.css || '';
          applied++;
          return;
        }
      } catch (e) {
        /* 跨源: 走 postMessage */
      }
      try {
        // 预览在独立端口: 由预览页里的桥脚本接收并注入
        frame.contentWindow.postMessage(
          { type: 'clonjurer:hotpatch', css: this.hotpatch.css || '' },
          this.auth.previewBase || '*',
        );
        applied++;
      } catch (e) {
        return;
      }
    });
    this.toast(applied ? '已实时注入 ' + applied + ' 个预览窗口' : '未找到可注入的预览 iframe');
  },
  async saveHotpatch() {
    if (!this.previewTaskId) return;
    this.hotpatch.saving = true;
    try {
      const r = await fetch('/api/tasks/' + this.previewTaskId + '/patch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ css: this.hotpatch.css }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '保存失败');
      } else {
        this.toast('热补丁已写入并重建 Flask 工程 ZIP');
        this.hotpatch.open = false;
        this.refreshTasks();
      }
    } catch (e) {
      this.toast('网络错误');
    } finally {
      this.hotpatch.saving = false;
    }
  },

  /* ---------- Mock 编辑 ---------- */
};
