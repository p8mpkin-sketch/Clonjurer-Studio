import * as utils from './shared.js';
import { api, parseLines, defaults, exampleURL, choices } from './shared.js';
import { useResult } from './result.js';
import { useVersions } from './versions.js';
import { usePlans } from './plans.js';
const { reactive, ref, toRefs, computed, nextTick, watch, onMounted } = Vue;
const pages = { home: '工作台', library: '任务库', schedule: '定时任务', versions: '历史库' };
const statuses = { '': '全部', running: '进行中', pending: '排队中', completed: '已完成', failed: '失败' };
const guide = [
  [
    '粘贴或输入网址',
    '直接输入域名即可。单行按 Enter 开始，Shift + Enter 换行。多行按 ⌘ 或 Ctrl + Enter 提交，最多 50 个网址，自动去重。',
  ],
  ['选择范围与设备', '默认克隆单页。需要连同站内页面一起保存时，选择多页克隆，在高级设置里调整页数。'],
  [
    '检查交付结果',
    '打开任务查看原图、克隆和差异热图。交互检查结束后评分会更新。ZIP 内附工程文件，服务端业务数据不会随网站复制。',
  ],
];
const cleanFilter = () => ({ q: '', status: '', project: '', batch: '' });
const titles = {
  advanced: '高级设置',
  help: '使用指南',
  settings: '工作台设置',
  engine: '引擎状态',
  edit: '编辑任务',
};
const fromStorage = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
};
const rememberValue = (key, value) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {}
};
export const Workbench = {
  props: ['route', 'profile', 'mode'],
  emits: ['navigate', 'health', 'configure', 'mode', 'elevate', 'telemetry'],
  template: '#workspace-template',
  compilerOptions: { delimiters: ['[[', ']]'] },
  setup(props, { emit }) {
    const scrollHost = ref(null);
    const navigate = (route, id) => {
      s.modal = '';
      if (result.taskId.value) result.closeTask();
      emit('navigate', route, id);
    };
    const configure = () => {
      s.modal = '';
      emit('configure', { source: s.source, project: s.project, config: { ...s.config } });
    };
    const s = reactive({
      page: Object.hasOwn(pages, props.route) ? props.route : 'home',
      ready: false,
      loading: true,
      offline: false,
      menu: '',
      modal: '',
      message: '',
      auth: props.profile,
      projects: [],
      project: null,
      defaultProject: null,
      remember: false,
      reduce: false,
      config: defaults(),
      source: '',
      submitting: false,
      formError: '',
      tasks: [],
      counts: {},
      queue: {},
      paused: false,
      diskLow: false,
      filter: cleanFilter(),
      num: 1,
      layout: fromStorage('studio-view', 'LayoutGrid'),
      schedules: [],
      zone: '',
      showExamples: false,
      sample: null,
      sampleMobile: false,
      selected: null,
      draft: {},
      saving: false,
      dialogError: '',
      confirmText: '',
      confirmAction: '',
    });
    const modes = [
      { id: 'url', name: '网站克隆', icon: 'Link2' },
      { id: 'screenshot', name: '截图生成', icon: 'Image' },
      { id: 'description', name: '文字生成', icon: 'WandSparkles' },
    ];
    const spotlight = computed(() => s.tasks.find((t) => t.id === s.selected) || s.tasks[0]);
    const sampleHost = ref(null);
    const sampleScale = ref(1);
    watch(
      [sampleHost, () => s.sampleMobile],
      ([host, mobile], old, cleanup) => {
        if (!host) return;
        const observer = new ResizeObserver(([entry]) => {
          const { width, height } = entry.contentRect;
          sampleScale.value = Math.min(1, width / (mobile ? 390 : 1440), height / (mobile ? 844 : 900));
        });
        observer.observe(host);
        cleanup(() => observer.disconnect());
      },
      { flush: 'post' },
    );
    const input = ref(null);
    function focusSource() {
      const field = scrollHost.value?.querySelector('.launch-box textarea, .pick-shot');
      field?.focus({ preventScroll: true });
      field?.scrollIntoView({ block: 'nearest' });
    }
    const admin = computed(() => !!props.profile.capabilities?.manage_workspace);
    const platformAdmin = computed(() => !!props.profile.capabilities?.manage_platform);
    const canWrite = computed(() => !!props.profile.capabilities?.write);
    const running = computed(() => s.queue.running || 0);
    const total = computed(() => Object.values(s.counts).reduce((a, b) => a + b, 0));
    const filtered = computed(() => Object.values(s.filter).some(Boolean));
    const pageSize = 12;
    const pagesCount = computed(() =>
      Math.ceil((s.filter.status ? s.counts[s.filter.status] || 0 : total.value) / pageSize),
    );
    const parsed = computed(() => parseLines(s.source));
    const multiline = computed(() => s.source.includes('\n'));
    const dialogTitle = computed(
      () =>
        titles[s.modal] ||
        (s.modal === 'confirm'
          ? '确认' + s.confirmAction
          : (s.draft.id ? '编辑' : '新建') + (s.modal === 'project' ? '项目' : '定时任务')),
    );
    const workspaceKey = () => 'studio-' + s.auth.workspace?.id + '-' + (s.auth.user?.id || 'local');
    let toastTimer,
      onConfirm,
      timer,
      sequence = 0,
      debounce;
    function notify(message) {
      clearTimeout(toastTimer);
      s.message = message;
      toastTimer = setTimeout(() => (s.message = ''), 3600);
    }
    function confirm(action, question, fn) {
      s.confirmText = question;
      s.confirmAction = action;
      onConfirm = fn;
      s.modal = 'confirm';
    }
    async function save(fn) {
      if (s.saving) return;
      s.saving = true;
      s.dialogError = '';
      try {
        await fn();
        s.modal = '';
      } catch (e) {
        if (s.modal) s.dialogError = e.message;
        else notify(e.message);
      } finally {
        s.saving = false;
      }
    }
    const result = useResult(s, refresh, notify, confirm);
    const versions = useVersions(s, go, confirm, notify);
    const plans = usePlans(s, save, confirm, go, notify);

    async function loadProjects() {
      const data = await api('/api/v4/projects');
      s.projects = data.projects;
      if (!s.projects.some((p) => p.id === s.defaultProject)) s.defaultProject = data.default_project_id;
      if (!s.projects.some((p) => p.id === s.project)) s.project = s.defaultProject;
    }
    function readSettings() {
      const prefs = fromStorage(workspaceKey(), {});
      s.remember = !!prefs.remember;
      s.reduce = !!prefs.reduce;
      s.defaultProject = prefs.project;
      s.project = s.defaultProject;
      document.documentElement.classList.toggle('reduced', s.reduce);
      if (s.remember)
        for (const c of choices) {
          if (Object.hasOwn(c.labels, prefs[c.key])) s.config[c.key] = prefs[c.key];
        }
    }
    function storeSettings() {
      const settings = { project: s.defaultProject, remember: s.remember, reduce: s.reduce };
      if (s.remember) for (const c of choices) settings[c.key] = s.config[c.key];
      rememberValue(workspaceKey(), settings);
    }
    function saveSettings() {
      storeSettings();
      readSettings();
      s.modal = '';
      notify('已保存到当前浏览器');
    }
    watch(
      () => s.modal,
      (value, old) => {
        s.dialogError = '';
        if (value === 'engine') readEngine();
        if (old === 'settings' && value !== 'settings') readSettings();
      },
    );
    function restore() {
      s.config = defaults();
      s.project = s.defaultProject;
    }
    async function connect() {
      try {
        s.auth = props.profile;
        if (s.auth.required && !s.auth.user) {
          location.reload();
          return;
        }
        if (!s.ready) readSettings();
        await loadProjects();
        s.ready = true;
        const id = Number(new URLSearchParams(location.search).get('task'));
        if (Object.hasOwn(pages, props.route) && id > 0 && !result.taskId.value) result.openTask(id, false);
        await refresh();
      } catch {
        s.offline = true;
        timer = setTimeout(connect, 5000);
      }
    }
    async function refresh() {
      if (!s.ready || !Object.hasOwn(pages, props.route)) return;
      clearTimeout(timer);
      clearTimeout(debounce);
      const current = ++sequence;
      const query = new URLSearchParams(
        s.page === 'library'
          ? { ...s.filter, page: s.num, size: pageSize }
          : { size: s.page === 'home' ? 4 : 1, recent: 1 },
      );
      try {
        const [d] = await Promise.all([
          api('/api/studio/tasks?' + query),
          s.page === 'schedule' ? plans.loadPlans() : null,
          result.monitoring() ? result.updateDetail() : null,
        ]);
        if (current !== sequence) return;
        const changes = d.tasks.filter((t) => {
          const before = s.tasks.find((item) => item.id === t.id);
          return before && utils.busy(before) && !utils.busy(t);
        });
        if (changes.length && !result.taskId.value)
          notify(
            changes.length === 1
              ? utils.title(changes[0]) + ' · ' + utils.stateLabel(changes[0])
              : changes.length + ' 个任务已结束',
          );
        if (s.page === 'versions' && changes.length) versions.loadVersions();
        s.tasks = d.tasks;
        s.counts = d.counts;
        s.paused = d.paused;
        s.diskLow = d.disk_low;
        s.queue = d.queue;
        s.offline = false;
        if (s.page === 'library' && s.num > Math.max(1, pagesCount.value)) {
          s.num = Math.max(1, pagesCount.value);
          refresh();
        }
      } catch {
        if (current === sequence) s.offline = true;
      } finally {
        if (current === sequence) {
          emit('health', {
            diskLow: s.diskLow,
            offline: s.offline,
            paused: s.paused,
            running: running.value,
            pending: s.queue.pending,
          });
          s.loading = false;
          const working =
            running.value || s.queue.pending || s.tasks.some((t) => t.active) || result.monitoring();
          timer = setTimeout(refresh, document.hidden ? 30000 : s.offline ? 5000 : working ? 1500 : 15000);
        }
      }
    }
    function turn(delta) {
      s.num += delta;
      refresh();
      scrollHost.value?.scrollTo(0, 0);
    }
    function reset() {
      s.filter = cleanFilter();
      s.num = 1;
    }
    watch(
      () => s.filter,
      () => {
        s.num = 1;
        clearTimeout(debounce);
        debounce = setTimeout(refresh, 180);
      },
      { deep: true, flush: 'sync' },
    );
    function go(page, filter = {}, write = true) {
      if (result.taskId.value) result.closeTask(false);
      s.menu = s.modal = '';
      s.page = page;
      reset();
      Object.assign(s.filter, filter);
      if (write) emit('navigate', page);
      s.loading = true;
      scrollHost.value?.scrollTo(0, 0);
      refresh();
    }
    function newClone() {
      const project = s.filter.project;
      emit('mode', 'url');
      go('home');
      s.project = project || s.defaultProject;
      nextTick(() => input.value?.focus());
    }
    async function reuse(t) {
      if (s.submitting) return;
      if (t.status === 'failed') {
        emit('mode', 'url');
        go('home');
        s.source = t.target_url;
        s.project = t.project_id;
        s.formError = '';
        s.config = { ...defaults(), ...t.clone_options };
        nextTick(() => {
          input.value?.focus();
          input.value?.select();
        });
        return;
      }
      s.submitting = true;
      try {
        const original = t.clone_options ? t : (await api('/api/tasks/' + t.id)).task;
        const data = await api('/api/batches', 'POST', {
          urls: [t.target_url],
          project_id: t.project_id,
          config: { ...defaults(), ...original.clone_options },
        });
        if (s.page === 'library') go('library', { batch: data.batch_id });
        else {
          if (result.taskId.value) result.closeTask();
          s.showExamples = false;
          s.selected = null;
          await refresh();
        }
        notify('已新建克隆，原任务保留在任务库');
      } catch (e) {
        if (result.taskId.value) result.detailError.value = e.message;
        else notify(e.message);
      } finally {
        s.submitting = false;
      }
    }
    function clearInput() {
      s.formError = s.source = '';
      input.value?.focus();
    }
    function enterUrl(e) {
      if (e.isComposing || e.shiftKey || (multiline.value && !e.metaKey && !e.ctrlKey)) return;
      e.preventDefault();
      submit();
    }
    async function submit(example, viewport = 'laptop') {
      if (s.submitting || !canWrite.value || !s.ready) return;
      if (!example && parsed.value.error) {
        s.formError = parsed.value.error;
        input.value?.focus();
        return;
      }
      const submitted = s.source;
      const urls = example ? [exampleURL(example)] : parsed.value.urls;
      const config = example ? { ...defaults(), viewport } : { ...s.config };
      if (config.mode === 'single') config.max_pages = 1;
      s.submitting = true;
      s.formError = '';
      try {
        const data = await api('/api/batches', 'POST', { urls, config, project_id: s.project });
        s.sample = null;
        s.selected = null;
        s.showExamples = false;
        if (!example && submitted === s.source) {
          s.source = data.rejected.map((item) => item.url).join('\n');
          if (data.rejected.length)
            s.formError = '未提交 ' + data.rejected.length + ' 个网址，' + data.rejected[0].reason;
          if (s.remember) storeSettings();
        }
        if (data.accepted > 3 && !data.rejected.length) go('library', { batch: data.batch_id });
        else await refresh();
        notify('已提交 ' + data.accepted + ' 个任务' + (s.paused ? '，队列暂停中' : ''));
      } catch (e) {
        s.formError = e.message;
        input.value?.focus();
      } finally {
        s.submitting = false;
      }
    }
    async function scheduleFromResult() {
      const task = result.detail.value;
      if (!task || !canWrite.value || utils.isGeneration(task)) return;
      try {
        await plans.loadPlans();
      } catch {
        result.detailError.value = '未能读取引擎时区，请稍后再试。';
        return;
      }
      if (result.taskId.value !== task.id) return;
      result.closeTask();
      plans.editSchedule({
        name: utils.title(task).slice(0, 60),
        urls: [task.target_url],
        project_id: task.project_id,
        copyOptions: task.clone_options,
      });
    }
    function editTask() {
      const t = result.detail.value;
      s.draft = { id: t.id, name: t.alias || utils.title(t), project_id: t.project_id };
      s.modal = 'edit';
    }
    function editProject(item) {
      s.draft = item ? { ...item } : { name: '', description: '' };
      s.modal = 'project';
    }
    function saveMeta() {
      save(async () => {
        const { id, name, description, project_id } = s.draft;
        if (s.modal === 'edit') {
          await api('/api/tasks/' + id, 'PATCH', { alias: name, project_id });
          await result.updateDetail();
        } else {
          const data = await api('/api/v4/projects' + (id ? '/' + id : ''), id ? 'PATCH' : 'POST', {
            name,
            description,
          });
          await loadProjects();
          if (!id) {
            s.filter.project = data.project.id;
            s.project = data.project.id;
          }
        }
        await refresh();
        notify('已保存');
      });
    }
    function removeTask() {
      const t = result.detail.value;
      confirm(
        '删除',
        '将删除「' + utils.title(t) + '」的任务和工程文件，并停止关联的本地部署。此操作无法撤销。',
        async () => {
          await api('/api/tasks/' + t.id, 'DELETE');
          result.closeTask();
          await refresh();
          notify('任务已删除');
        },
      );
    }
    async function readEngine() {
      try {
        const d = await api('/api/telemetry');
        s.paused = d.scheduler.paused;
        s.diskLow = d.scheduler.disk_low;
        s.queue = d.queue;
        s.offline = false;
      } catch {
        s.offline = true;
        s.dialogError = '未能读取引擎状态，请重新打开。';
      }
    }
    async function schedulerAction() {
      try {
        await api('/api/scheduler/' + (s.paused ? 'resume' : 'pause'), 'POST');
        await readEngine();
        emit('health', { ...s.queue, paused: s.paused, diskLow: s.diskLow, offline: s.offline });
        if (!Object.hasOwn(pages, props.route)) emit('telemetry');
      } catch (e) {
        s.dialogError = e.message;
      }
    }
    function shortcuts(e) {
      if (!Object.hasOwn(pages, props.route) || document.querySelector('dialog[open]')) return;
      if (
        e.isComposing ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        s.modal ||
        result.taskId.value ||
        /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)
      )
        return;
      if (e.key === '/') {
        e.preventDefault();
        if (s.page === 'library') document.querySelector('.search input')?.focus();
        else if (s.page === 'home') focusSource();
        else if (canWrite.value) newClone();
      }
      if (e.key === '?') {
        e.preventDefault();
        s.modal = 'help';
      }
    }
    function syncRoute() {
      s.sample = null;
      const page = props.route;
      s.modal = '';
      if (result.taskId.value) result.closeTask(false);
      if (!Object.hasOwn(pages, page)) {
        clearTimeout(timer);
        sequence++;
        return;
      }
      if (s.page !== page) go(page, {}, false);
      else refresh();
      if (s.ready)
        loadProjects().catch(() => {
          s.offline = true;
        });
      const id = Number(new URLSearchParams(location.search).get('task'));
      if (id > 0) result.openTask(id, false);
    }
    watch(() => props.route, syncRoute);
    const visible = () => {
      if (!document.hidden) refresh();
    };
    onMounted(() => {
      connect();
      document.addEventListener('visibilitychange', visible);
      window.addEventListener('keydown', shortcuts);
    });
    Vue.onBeforeUnmount(() => {
      ++sequence;
      clearTimeout(debounce);
      clearTimeout(timer);
      clearTimeout(toastTimer);
      document.removeEventListener('visibilitychange', visible);
      window.removeEventListener('keydown', shortcuts);
    });
    return {
      ...utils,
      ...toRefs(s),
      ...result,
      ...plans,
      ...versions,
      pages,
      sampleHost,
      sampleScale,
      modes,
      spotlight,
      focusSource,
      statuses,
      scrollHost,
      navigate,
      configure,
      syncRoute,
      guide,
      input,
      canWrite,
      admin,
      platformAdmin,
      running,
      total,
      filtered,
      pagesCount,
      parsed,
      multiline,
      dialogTitle,
      connect,
      go,
      newClone,
      reuse,
      clearInput,
      enterUrl,
      submit,
      turn,
      reset,
      restore,
      saveSettings,
      scheduleFromResult,
      editTask,
      editProject,
      saveMeta,
      removeTask,
      schedulerAction,
      toggleMenu: (key) => (s.menu = s.menu === key ? '' : key),
      confirmed: () => save(onConfirm),
      setLayout: (name) => {
        s.layout = name;
        rememberValue('studio-view', name);
      },
    };
  },
};
