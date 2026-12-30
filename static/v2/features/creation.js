import { parseLines } from '../../studio/shared.js';
export default {
  formPayload() {
    return {
      mode: this.form.mode,
      max_pages: this.form.mode === 'crawler' ? this.form.maxPages : 1,
      viewport: this.form.viewport,
      render_timeout: this.form.renderTimeout || 0,
      cssom: this.form.cssom,
      mock_api: this.form.mockApi,
      proxy_fallback: this.form.proxy,
      disable_hydration: this.form.disableHydration,
      offline_demo: this.form.offlineDemo && this.form.mode === 'single' &&
        !this.form.package && !this.form.disableHydration && !this.form.proxy,
      archive_first: Boolean(this.form.archiveFirst && this.form.offlineDemo && this.form.similarity &&
        !this.form.aiRepair && this.form.mode === 'single' && !this.form.package &&
        !this.form.disableHydration && !this.form.proxy),
      similarity: this.form.similarity,
      ai_vision_repair: this.form.aiRepair,
      interaction_sim: false,
      ...(this.form.aiRepair
        ? { ai_api_key: this.form.aiKey, ai_model: this.form.aiModel, ai_base_url: this.form.aiBaseUrl }
        : {}),
      package: this.form.package,
    };
  },
  async submit(only) {
    if (this.submitting || !this.canWrite) return false;
    const source = this.urlsText;
    const { urls, error } = Array.isArray(only) ? parseLines(only.join('\n')) : this.cloneInput;
    if (error) {
      this.submitError = error;
      return false;
    }
    const timeout = this.form.renderTimeout;
    if (timeout !== '' && (!Number.isInteger(timeout) || timeout < 5 || timeout > 120)) {
      this.submitError = '渲染时限请填 5 至 120 秒的整数，留空为自动。';
      return false;
    }
    if (this.form.aiRepair && !(this.aiKeyConfigured || this.form.aiKey.trim())) {
      this.submitError = '视觉修复尚未配置模型，请先配置或关闭自动修复。';
      return false;
    }
    this.submitting = true;
    this.submitError = '';
    try {
      const r = await fetch('/api/batches', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          urls,
          config: this.formPayload(),
          project_id:
            this.currentProjectId !== '' && this.currentProjectId !== null
              ? Number(this.currentProjectId)
              : null,
        }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.submitError = data.error || '提交失败';
        this.toast('❌ ' + (data.error || '提交失败'));
        return false;
      }
      this.form.aiKey = '';
      const rejected = data.rejected || [];
      const unchanged = !Array.isArray(only) && source === this.urlsText;
      if (unchanged) this.urlsText = rejected.map((x) => x.url).join('\n');
      this.refreshTelemetry();
      this.statusFilter = this.searchQ = '';
      this.groupByDomain = false;
      this.taskSort = 'recent';
      this.currentBatchId = data.batch_id;
      if (rejected.length) {
        this.submitError =
          '已提交 ' + data.accepted + ' 个任务，另有 ' + rejected.length + ' 个未提交。' + rejected[0].reason;
        return true;
      }
      this.toast(
        '已提交 ' + data.accepted + ' 个任务' + (this.telemetry.scheduler?.paused ? '，队列暂停中' : ''),
      );
      if (data.task_ids?.length === 1) {
        this.highlightTaskId = data.task_ids[0];
        if (await this.openTaskById(this.highlightTaskId)) return true;
      }
      this.goModule('tasks');
      return true;
    } catch (e) {
      this.submitError = '网络错误: ' + e;
      return false;
    } finally {
      this.submitting = false;
    }
  },
  handleGenFile(ev) {
    const file = ev.target.files && ev.target.files[0];
    this.setGenImage(file || null);
    ev.target.value = '';
  },
  onGenDrop(ev) {
    this.gen.drag = false;
    const f = Array.from((ev.dataTransfer && ev.dataTransfer.files) || []).find((x) =>
      /^image\//.test(x.type),
    );
    if (f) this.setGenImage(f);
    else this.toast('请拖入图片文件');
  },
  clearGenFile() {
    this.setGenImage(null);
  },
  // 预览用 ObjectURL(不把几 MB 的 data URL 放进响应式状态); 文件对象不做响应式代理
  setGenImage(file) {
    if (this._genUrl) {
      URL.revokeObjectURL(this._genUrl);
      this._genUrl = '';
    }
    this.gen.file = file ? Vue.markRaw(file) : null;
    this.gen.preview = '';
    this.gen.fileInfo = '';
    if (!file) return;
    this.gen.error = '';
    if (!file.type.startsWith('image/')) {
      this.gen.file = null;
      this.gen.error = '请选择截图文件。';
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      this.gen.file = null;
      this.gen.error = '截图超过 12 MB，请压缩后重试。';
      return;
    }
    this._genUrl = URL.createObjectURL(file);
    this.gen.preview = this._genUrl;
    this.gen.kind = 'screenshot';
    const img = new Image();
    img.onload = () => {
      this.gen.fileInfo =
        img.naturalWidth + ' × ' + img.naturalHeight + ' 像素 · ' + (file.size / 1048576).toFixed(1) + ' MB';
    };
    img.src = this._genUrl;
  },
  // 全局粘贴: 在「界面生成」页任意位置粘贴图片即作为截图输入; 文字描述页里已经写了文字的, 文字转为截图的补充要求
  onGlobalPaste(ev) {
    if (
      !this.canWrite ||
      !['home', 'generate'].includes(this.view) ||
      document.querySelector('dialog[open],.mt-modal')
    )
      return;
    const items = Array.from((ev.clipboardData && ev.clipboardData.items) || []);
    const it = items.find((x) => x.kind === 'file' && /^image\//.test(x.type));
    if (!it) return;
    const f = it.getAsFile();
    if (!f) return;
    ev.preventDefault();
    if (this.gen.kind === 'description' && this.gen.description.trim() && !this.gen.hint.trim())
      this.gen.hint = this.gen.description.trim();
    const named = new File(
      [f],
      'pasted-' + Date.now() + '.' + (f.type.split('/')[1] || 'png').replace('jpeg', 'jpg'),
      { type: f.type },
    );
    if (this.view === 'home') this.changeMode('screenshot');
    this.setGenImage(named);
    this.toast('已粘贴截图');
  },
  // 上传前压缩: 尺寸不变(倍率换算要用原始像素宽), 超过 2.5MB 的 PNG 转成高质量 JPEG, 上传量通常降到 1/4~1/6
  async genUploadBlob(file) {
    if (
      !file ||
      file.size <= 2.5 * 1024 * 1024 ||
      !/png|bmp|tiff/i.test(file.type) ||
      !window.createImageBitmap
    )
      return file;
    try {
      const bmp = await createImageBitmap(file);
      const cv = document.createElement('canvas');
      cv.width = bmp.width;
      cv.height = bmp.height;
      const ctx = cv.getContext('2d');
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, cv.width, cv.height);
      ctx.drawImage(bmp, 0, 0);
      const blob = await new Promise((r) => cv.toBlob(r, 'image/jpeg', 0.92));
      return blob && blob.size < file.size
        ? new File([blob], 'screenshot.jpg', { type: 'image/jpeg' })
        : file;
    } catch (e) {
      return file;
    }
  },
  editGeneration(project) {
    this.currentProjectId = project || '';
    this.gen.kind = this.studioMode;
    this.genAdv = true;
    this.navigate('generate');
  },
  runQuick(project) {
    this.gen.kind = this.studioMode;
    this.currentProjectId = project || '';
    return this.submitGenerate();
  },
  async submitGenerate() {
    if (!this.canWrite || this.gen.submitting || this.detecting || !this.outputReady) return;
    const { targetScore, maxRounds, timeBudget } = this.gen;
    if (!this.imageMode &&
      !(
        targetScore >= 1 &&
        targetScore <= 100 &&
        Number.isInteger(maxRounds) &&
        maxRounds >= 1 &&
        maxRounds <= 12 &&
        Number.isInteger(timeBudget) &&
        timeBudget >= 10 &&
        timeBudget <= 3600
      )
    ) {
      this.gen.error = '请检查高级设置，目标分数为 1 至 100，最多 12 轮，时间预算为 10 至 3600 秒。';
      return;
    }
    this.gen.error = '';
    if (this.gen.kind === 'description' && !this.gen.description.trim()) {
      this.gen.error = '请输入创作要求';
      return;
    }
    if (this.gen.kind === 'screenshot' && !this.gen.file) {
      this.gen.error = '请粘贴、拖入或选择界面截图';
      return;
    }
    this.gen.submitting = true;
    try {
      const fd = new FormData();
      fd.append('kind', this.gen.kind);
      if (this.gen.kind === 'screenshot') {
        const useModel = this.genReady && this.gen.useModel;
        fd.append('screenshot_mode', useModel ? 'model' : 'local');
        if (useModel) fd.append('description', this.gen.hint.trim());
      } else fd.append('description', this.gen.description);
      if (this.gen.kind === 'description') {
        fd.append('output', this.gen.output);
        fd.append('expected_output', this.imageMode ? 'image' : 'web');
      }
      if (this.imageMode) {
        fd.append('size', this.gen.size);
        fd.append('quality', this.gen.quality);
      } else {
        fd.append('viewport', this.gen.viewport);
        fd.append('target', this.gen.target);
        // 交付形态: Flutter 原生界面直接构建 APK; HTML/CSS 产物与克隆任务一样装进应用壳
        if (this.gen.package === 'apk' && this.gen.target === 'flutter') fd.append('build', 'apk');
        else if (this.gen.package) fd.append('package', this.gen.package);
        fd.append('target_score', this.gen.targetScore);
        fd.append('max_rounds', this.gen.maxRounds);
        fd.append('time_budget', this.gen.timeBudget);
      }
      if (this.gen.kind === 'screenshot' && this.gen.file)
        fd.append('image', await this.genUploadBlob(this.gen.file));
      if (this.currentProjectId !== '' && this.currentProjectId !== null)
        fd.append('project_id', this.currentProjectId);
      const r = await fetch('/api/v4/generate', { method: 'POST', body: fd });
      const data = await r.json();
      if (!r.ok) {
        this.gen.error = data.error || '提交失败';
        this.toast('❌ ' + this.gen.error);
        return;
      }
      // 立即反馈: 先提示并切到任务列表, 列表与统计在后台刷新, 不让界面等两次全量请求
      // 提交即反馈并直接打开新任务详情(能看到代码实时写入); 返回任务中心时新任务置顶高亮, 不套批次筛选
      this.toast('已开始生成');
      this.currentBatchId = '';
      this.statusFilter = '';
      this.searchQ = '';
      this.taskSort = 'recent';
      this.highlightTaskId = data.task_id;
      if (!(await this.openTaskById(data.task_id))) {
        this.currentBatchId = data.batch_id;
        this.goModule('tasks');
      }
      this.refreshTelemetry();
    } catch (e) {
      this.gen.error = '网络错误: ' + e;
    } finally {
      this.gen.submitting = false;
    }
  },
  handleImportFile(ev) {
    const file = ev.target.files && ev.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const lines = String(reader.result || '')
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter((s) => s && !s.startsWith('#'));
      const cur = this.urlsText.trim();
      this.urlsText = cur ? cur + '\n' + lines.join('\n') : lines.join('\n');
      this.toast('已导入 ' + lines.length + ' 行 URL');
    };
    reader.readAsText(file);
    ev.target.value = '';
  },
  toggleSelect(id) {
    const s = new Set(this.selectedIds);
    if (s.has(id)) s.delete(id);
    else s.add(id);
    this.selectedIds = s;
  },
  selectAllVisible() {
    const s = new Set(this.selectedIds);
    this.tasks.forEach((t) => s.add(t.id));
    this.selectedIds = s;
  },
  async batchRebuild() {
    if (this.batchBusy) return;
    const ids = this.selTasks
      .filter((t) => !t.active && ['completed', 'failed'].includes(t.status))
      .map((t) => t.id);
    if (!ids.length) return this.toast('所选任务正在排队或运行，请等结束后再重建。');
    if (!confirm('批量重建 ' + ids.length + ' 个任务?\n工作区将清空并重新克隆，运行中的任务会被跳过。'))
      return;
    this.batchBusy = true;
    try {
      const r = await fetch('/api/tasks/batch/rebuild', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_ids: ids }),
      });
      const data = await r.json();
      if (!r.ok) {
        this.toast(data.error || '批量重建失败');
        return;
      }
      this.toast(
        '已重新开始 ' +
          data.accepted.length +
          ' 个任务' +
          (data.skipped.length ? ', ' + data.skipped.length + ' 个任务未重建' : ''),
      );
      this.selectedIds = new Set();
      await this.refreshTasks();
    } catch (e) {
      this.toast('网络错误: ' + e);
    } finally {
      this.batchBusy = false;
    }
  },
  async rebuild(task) {
    if (task.active || ['pending', 'running'].includes(task.status))
      return this.toast('任务正在排队或运行。');
    if (
      task.status === 'completed' &&
      !confirm('重建会替换当前工程和评分。确认重建「' + this.taskTitle(task) + '」？')
    )
      return;
    try {
      const r = await fetch('/api/tasks/' + task.id + '/rebuild', { method: 'POST' });
      if (r.ok) {
        this.toast('已重新开始: ' + this.taskTitle(task));
        this.refreshTasks();
      } else {
        const d = await r.json();
        this.toast(d.error || '重建失败');
      }
    } catch (e) {
      this.toast('网络错误');
    }
  },
  exportAll() {
    window.open('/api/export_all', '_blank');
  },
  downloadZip(task) {
    window.open('/api/download/' + task.id, '_blank');
  },
  taskBuild(task) {
    const st = (task && task.stats) || {};
    if (st.package && st.package.artifacts && st.package.artifacts.length) return st.package;
    return (st.generate && st.generate.build) || st.package || null;
  },
  genArtifacts(task) {
    const b = this.taskBuild(task);
    return (b && b.artifacts) || [];
  },
  genBuildGap(task) {
    const b = this.taskBuild(task);
    return (b && !b.ok && b.gap) || '';
  },
  openNewWindow(path) {
    // 克隆预览在独立端口(不同源)上提供, 平台页面拿到的 path 是相对路径, 这里补上预览源
    if (path.startsWith('/preview/') && this.auth.previewBase) path = this.auth.previewBase + path;
    window.open(path, '_blank', 'noopener');
  },
  previewSrc(id) {
    return (this.auth.previewBase || '') + '/preview/' + id + '/';
  },

  /* ---------- Tab 切换入口 ---------- */
};
