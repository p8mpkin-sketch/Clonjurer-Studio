import { api } from './shared.js';

const fresh = () => ({ q: '', url: '', project_id: '', source: '', start: '', end: '', schedule_id: '' });
const asDate = (day, add = 0) => {
  const d = new Date(day + 'T00:00:00');
  d.setDate(d.getDate() + add);
  return d.toISOString();
};
const displayTime = (iso) => new Date(iso).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hourCycle: 'h23',
});
const displaySize = (n) =>
  n >= 2 ** 30 ? (n / 2 ** 30).toFixed(2) + ' GiB' :
  n >= 2 ** 20 ? (n / 2 ** 20).toFixed(1) + ' MiB' : Math.ceil(n / 1024) + ' KiB';

export function useVersions(s, go, confirm, notify) {
  const { reactive, computed, watch, onBeforeUnmount } = Vue;
  const vault = reactive({
    filter: fresh(), plan: '', showFilters: false, page: 1, size: 24, items: [], total: 0, sites: 0, bytes: 0,
    selected: {}, active: null, image: 'original', loading: true, error: '',
  });
  const selectedIds = computed(() => Object.keys(vault.selected));
  const filteredVersions = computed(() => Object.values(vault.filter).some(Boolean));
  const versionPages = computed(() => Math.max(1, Math.ceil(vault.total / vault.size)));
  const allChecked = computed(() => vault.items.length && vault.items.every(r => vault.selected[r.id]));
  const query = () => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(vault.filter)) {
      if (v) params.set(k, ['start', 'end'].includes(k) ? asDate(v, k === 'end' ? 1 : 0) : v);
    }
    return params;
  };
  const exportProblem = computed(() => {
    const count = selectedIds.value.length;
    const bytes = count ? Object.values(vault.selected).reduce((a,b) => a+b,0) : vault.bytes;
    if ((count || vault.total) > 500 || bytes > 8 * 2 ** 30)
      return '单包上限为 500 版、8 GiB，请勾选部分版本或缩小日期范围。';
    return '';
  });
  const exportQuery = computed(() => selectedIds.value.length ? 'ids=' + selectedIds.value.join(',') : query().toString());
  let timer, sequence = 0;
  function selectVersion(row) {
    vault.active = row;
    vault.image = row?.originals & 1 ? 'original' : 'cloned';
  }
  function checkVersion(row, checked) {
    if (checked) vault.selected[row.id] = row.bytes;
    else delete vault.selected[row.id];
  }
  function checkPage(checked) {
    for (const row of vault.items) checkVersion(row, checked);
  }
  async function loadVersions(page = vault.page) {
    clearTimeout(timer);
    const current = ++sequence;
    vault.loading = true;
    vault.error = '';
    try {
      const {start, end} = vault.filter;
      if (start && end && end < start) throw new Error('结束日期应等于或晚于开始日期。');
      const params = query();
      params.set('size', vault.size);
      params.set('page', page);
      const d = await api('/api/studio/history?' + params);
      if (sequence !== current) return;
      if (page > 1 && !d.items.length) return loadVersions(Math.max(1, Math.ceil(d.total / vault.size)));
      Object.assign(vault, d, {page});
      const row = d.items.find(r => r.id === vault.active?.id);
      if (row) vault.active = row;
      else selectVersion(d.items[0] || null);
    } catch (e) {
      if (sequence === current) vault.error = e.message;
    } finally {
      if (sequence === current) vault.loading = false;
    }
  }
  function openVersions(plan, url = '') {
    vault.plan = plan?.name || '';
    vault.filter = {...fresh(), url, schedule_id: plan?.id || ''};
    if (s.page !== 'versions' || url) go('versions');
  }
  function deleteVersion(row) {
    confirm('删除版本', '永久删除 ' + row.domain + ' 在 ' + displayTime(row.captured) + ' 的原型和截图？其他版本、任务和定时计划均会保留。', async () => {
      await api('/api/studio/history/' + row.id, 'DELETE');
      checkVersion(row, false);
      await loadVersions();
      notify('历史版本已删除');
    });
  }
  watch(() => vault.filter, () => {
    clearTimeout(timer);
    ++sequence;
    vault.page = 1;
    vault.loading = true;
    vault.selected = {};
    if (s.page === 'versions') timer = setTimeout(() => loadVersions(1), 220);
  }, { deep: true });
  watch(() => [s.ready, s.page, s.auth.workspace?.id], () => {
    if (s.page === 'versions' && s.ready) loadVersions();
  }, { immediate: true });
  onBeforeUnmount(() => { ++sequence; clearTimeout(timer); });
  return {vault, openVersions, loadVersions, allChecked, selectVersion, deleteVersion, displayTime, displaySize,
    checkVersion, checkPage, selectedIds, filteredVersions, versionPages, exportQuery, exportProblem};
}
