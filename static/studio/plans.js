import { api, parseLines, defaults } from './shared.js';

export function usePlans(s, save, confirm, go, notify) {
  const path = '/api/v4/schedules';
  const frequencies = { hourly: '每小时', daily: '每天', weekly: '每周', weekdays: '工作日' };
  const presets = [
    { freq: 'daily', hour: 9, label: '每天', when: '每天上午 9 点', icon: 'Sun' },
    { freq: 'weekdays', hour: 18, label: '工作日', when: '周一到周五下午 6 点', icon: 'BriefcaseBusiness' },
    { freq: 'weekly', hour: 10, weekday: 0, label: '每周', when: '周一上午 10 点', icon: 'CalendarDays' },
  ];
  const pad = (n) => String(n).padStart(2, '0');
  async function loadPlans() {
    const { schedules, tz } = await api(path);
    s.schedules = [...schedules].sort(
      (a, b) => Number(b.enabled) - Number(a.enabled) || a.next_run_at.localeCompare(b.next_run_at),
    );
    s.zone = tz.slice(0, 3) + ':' + tz.slice(3);
  }
  function editSchedule(item = {}) {
    s.draft = {
      id: item.id,
      name: item.name || '',
      copyOptions: item.copyOptions,
      source: (item.urls || []).join('\n'),
      freq: item.freq || 'daily',
      time: pad(item.hour ?? 9) + ':' + pad(item.minute ?? 0),
      minute: item.minute ?? 0,
      weekday: item.weekday ?? 0,
      project_id: item.project_id || s.defaultProject,
    };
    s.modal = 'schedule';
  }
  function saveSchedule() {
    save(async () => {
      const { id, name, source, freq, time, minute, weekday, project_id } = s.draft;
      const parsed = parseLines(source);
      if (parsed.error) throw new Error(parsed.error);
      const [hh, mm] = time.split(':').map(Number);
      const body = {
        strict_urls: true,
        name,
        project_id,
        freq,
        hour: hh,
        minute: freq === 'hourly' ? minute : mm,
        weekday,
        urls: parsed.urls,
      };
      if (!id) {
        body.config = { ...defaults(), ...s.draft.copyOptions };
        if (body.config.mode === 'single') body.config.max_pages = 1;
      }
      await api(id ? path + '/' + id : path, id ? 'PATCH' : 'POST', body);
      await loadPlans();
      notify('定时任务已保存');
    });
  }
  function removeSchedule(item) {
    confirm('删除', '删除计划「' + item.name + '」？已完成的任务会保留。', async () => {
      await api(path + '/' + item.id, 'DELETE');
      await loadPlans();
    });
  }
  const togglePlan = (item) =>
    save(async () => {
      await api(path + '/' + item.id, 'PATCH', { enabled: !item.enabled });
      await loadPlans();
    });
  const runPlan = (item) =>
    save(async () => {
      const d = await api(path + '/' + item.id + '/run', 'POST');
      go('library', { batch: d.batch_id });
      notify('已提交 ' + d.accepted + ' 个任务');
    });
  return { presets, frequencies, loadPlans, editSchedule, saveSchedule, removeSchedule, togglePlan, runPlan };
}
