import { api, isGeneration, busy } from './shared.js';
const { ref, computed } = Vue;

export function useResult(s, refresh, notify, confirm) {
  const taskId = ref(null),
    detail = ref(null),
    view = ref('compare'),
    split = ref(50);
  const detailError = ref(''),
    repairError = ref(''),
    comparison = ref('');
  const stats = computed(() => detail.value?.stats || {});
  const measured = computed(() => stats.value.static_detail || stats.value.similarity_detail || {});
  const warnings = computed(() => measured.value.warnings || []);
  const build = computed(() => stats.value.package || stats.value.generate?.build);
  const artifacts = computed(() => build.value?.artifacts || []);
  const canPreview = computed(
    () => !isGeneration(detail.value) || !!Object.keys(detail.value.site?.routes || {}).length,
  );
  const tracks = { static: '静态版', interactive: '交互版', fidelity: '保真快照' };
  const conclusion = computed(() => {
    const t = detail.value,
      a = stats.value;
    if (t.repair_state === 'running') return '正在进行视觉修复';
    if (t.repair_state === 'failed') return '视觉修复失败，原工程已保留';
    if (t.active)
      return t.stage === '交互检查'
        ? '工程已生成，正在检查交互'
        : t.stage.startsWith('构建')
          ? t.stage + '中'
          : '正在处理，请稍候';
    if (a.baseline_blocked) return '原站内容受限，请核对截图';
    if (build.value?.ok === false) return '安装包构建失败，工程仍可下载';
    if (isGeneration(t)) {
      const target = a.generate?.target_score;
      if (t.similarity_score != null && t.similarity_score < target) return '生成结果未达到 ' + target + ' 分的目标';
      return t.warning ? '生成完成，部分细节需要核对' : '界面生成完成';
    }
    if (a.interaction_check?.failed?.length) return a.interaction_check.failed.length + ' 个控件需要核对';
    if (t.similarity_score == null) return '工程已生成，暂无还原度评分';
    if (a.dominant_track === 'fidelity') return '保真快照得分较高，请检查交互版';
    if (t.warning) return '建议对比原站与克隆结果';
    return a.preview_track === 'static' ? '静态版还原度更高，已作为交付版本' : '网站工程已就绪';
  });
  const advice = computed(() => {
    const t = detail.value,
      a = stats.value;
    if (t.repair_state === 'failed') return '请查看修复日志，并在「引擎管理」的「平台设置」中检查模型配置。';
    if (t.active) return '可以先查看工程，结果将在处理结束后自动更新。';
    if (a.baseline_blocked) return '本次分数不能反映原站的完整还原度。';
    if (build.value?.ok === false)
      return build.value.gap || build.value.error || '请在「实时日志」查看打包错误，检查本机构建工具链。';
    if (isGeneration(t) && t.warning) {
      if (a.generate?.tier === 'deterministic' && t.has_cloned_preview && t.has_original_preview)
        return '本机解析只提取基础布局。请拖动分界线核对区块和配色，文字与交互需要另行补充。';
      return t.has_original_preview
        ? '请对照原图检查布局，下载生成报告可查看各轮评分。'
        : '请在预览中核对需求和交互，下载生成报告可查看各轮评分。';
    }
    if (a.dominant_track === 'fidelity')
      return (
        '当前预览为交互版，实测还原度 ' +
        (a.interactive_score == null ? '暂无' : a.interactive_score + '%') +
        '。'
      );
    if (warnings.value.length) return warnings.value[0];
    return (
      comparison.value ||
      a.change_since_last?.verdict ||
      (canPreview.value ? '可以打开预览或下载 ZIP。' : '可下载工程文件。')
    );
  });
  const failureTip = computed(() => {
    const error = detail.value?.error_msg || '';
    if (/disk full|磁盘空间|no space/i.test(error)) return '清理工作区所在磁盘，再重试。';
    if (/playwright install|executable doesn.t exist/i.test(error))
      return '未找到浏览器，请在项目环境中运行 python -m playwright install chromium。';
    if (/model|模型|api key/i.test(error)) return '请在管理中心检查模型设置，再重试。';
    return '检查网址及网络连接，确认页面能正常打开后再重试。';
  });
  const shotTabs = computed(() => {
    const t = detail.value,
      tabs = {};
    if (t?.has_original_preview && t.has_cloned_preview) tabs.compare = '滑动对比';
    if (t?.has_original_preview) tabs.original = '原图';
    if (t?.has_cloned_preview) tabs.cloned = isGeneration(t) ? '生成结果' : '克隆';
    if (t?.has_diff_preview) tabs.diff = '差异热图';
    return tabs;
  });
  const metrics = computed(() => {
    const a = stats.value,
      d = measured.value,
      items = {};
    for (const [name, val] of Object.entries({
      交互版: a.interactive_score,
      保真快照: a.fidelity_score,
      静态版: a.static_score,
    }))
      if (typeof val === 'number') items[name] = val + '%';
    for (const [name, val] of Object.entries({ 结构: d.structure, 边缘: d.edge, 文本: d.text }))
      if (typeof val === 'number') items[name] = Math.round(val * 1000) / 10 + '%';
    if (a.assets_total != null) items['本地资源'] = a.assets_total;
    const c = a.interaction_check;
    if (c?.checked) items['交互通过'] = c.ok + ' / ' + c.checked;
    return items;
  });
  const timings = computed(() =>
    detail.value?.live?.trail?.length
      ? detail.value.live.trail
      : Object.entries(stats.value.stage_times || {}).map(([stage, secs]) => ({ stage, secs })),
  );
  const maxTime = computed(() => Math.max(1, ...timings.value.map((x) => x.secs)));
  let version = 0,
    compared = '';
  async function updateDetail() {
    const id = taskId.value,
      seq = ++version;
    if (!id) return;
    try {
      const { task } = await api('/api/tasks/' + id);
      if (version !== seq || id !== taskId.value) return;
      detailError.value = '';
      detail.value = task;
      // 运行中原图会先于克隆图出现，此时不要提前锁定单图视图。
      if (task.status === 'completed' && !shotTabs.value[view.value])
        view.value = Object.keys(shotTabs.value)[0] || 'compare';
      if (task.status === 'completed' && shotTabs.value.compare && compared !== task.updated_at) {
        compared = task.updated_at;
        const result = await api('/api/tasks/' + id + '/diff_regions').catch(() => null);
        if (id === taskId.value && result && compared === task.updated_at)
          comparison.value = result.verdict;
      }
    } catch (e) {
      if (seq === version) detailError.value = e.message;
    }
  }
  function openTask(id, write = true) {
    taskId.value = id;
    detail.value = null;
    view.value = 'compare';
    split.value = 50;
    comparison.value = detailError.value = repairError.value = compared = '';
    if (write) history.pushState({ dialog: true }, '', '/?task=' + id + location.hash);
    updateDetail();
  }
  function closeTask(write = true) {
    version++;
    taskId.value = null;
    detail.value = null;
    if (write) history.replaceState(null, '', '/' + location.hash);
  }
  async function retry() {
    try {
      await api('/api/tasks/' + taskId.value + '/rebuild', 'POST');
      await updateDetail();
      refresh();
    } catch (e) {
      detailError.value = e.message;
    }
  }
  function repair() {
    const id = taskId.value;
    confirm(
      '修复',
      '将把原图和克隆截图发送至已配置的模型服务，可能产生费用。只保留评分提高的修改。',
      async () => {
        try {
          await api('/api/v4/ai/playground-repair', 'POST', { task_id: id });
          repairError.value = '';
          await updateDetail();
          refresh();
        } catch (e) {
          repairError.value = e.message;
        }
      },
    );
  }
  return {
    taskId,
    detail,
    view,
    split,
    detailError,
    repairError,
    conclusion,
    advice,
    artifacts,
    canPreview,
    preview: (t) => (s.auth.preview_base || '') + '/preview/' + t.id + '/',
    failureTip,
    shotTabs,
    metrics,
    tracks,
    warnings,
    timings,
    maxTime,
    openTask,
    closeTask,
    updateDetail,
    retry,
    repair,
    monitoring: () => taskId.value && (!detail.value || busy(detail.value)),
  };
}
