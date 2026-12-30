// The header, command list, tab sets, old links and browser history share these routes.
const sections = [
  [
    '工作空间',
    [
      ['home', '工作台', 'House', '粘贴网址，创建一次克隆'],
      ['studio', 'AI 创作', 'Sparkles', 'Studio V4 · 从创意生成一组作品'],
      ['library', '任务库', 'Layers', '查看进度、结果和下载'],
      ['versions', '历史库', 'History', '按日期查找、回放与导出网站原型'],
      ['dashboard', '项目空间', 'Folders', '整理项目，导入与导出存档'],
      ['schedule', '定时任务', 'CalendarClock', '管理自动运行计划'],
    ],
  ],
  [
    '创作工具',
    [
      ['generate', '界面生成', 'WandSparkles', '从文字或截图生成网页'],
      ['ai', '视觉修复', 'ScanEye', '对照原图，检查还原度'],
      ['mockgen', '模拟数据', 'Database', '为离线工程编辑测试数据'],
    ],
  ],
  [
    '发布中心',
    [
      ['docker', '本地部署', 'Container', '管理本机运行的网站'],
      ['remote', '远程发布', 'CloudUpload', '发布工程，查看运行日志'],
      ['links', '短链管理', 'Link', '管理分享链接和访问统计'],
    ],
  ],
  [
    '团队管理',
    [
      ['users', '成员管理', 'Users', '添加成员，管理角色'],
      ['audit', '日志审计', 'ScrollText', '筛选团队操作记录'],
      ['llmcost', '模型消耗', 'Coins', '模型账单与预算提醒'],
      ['admin', '工作区设置', 'Settings2', '工作区名称、套餐与用量'],
    ],
  ],
  [
    '引擎管理',
    [
      ['browserpool', '浏览器池', 'Gauge', '队列、工位和缓存'],
      ['settings', '平台设置', 'SlidersHorizontal', '配置模型和运行参数'],
    ],
  ],
  [
    '更多操作',
    [
      ['create', '克隆配置', 'SlidersHorizontal', '导入地址与自定义采集设置'],
      ['tasks', '批量管理', 'ListChecks', '分组、移动或导出任务'],
      ['scheduler', '通知与运行历史', 'History', '计划详情与每次运行结果'],
      ['task', '工程检查器', 'PanelsTopLeft', '响应式预览、文件和部署'],
    ],
  ],
];
export const routes = Object.fromEntries(
  sections.flatMap(([group, entries], i) =>
    entries.map(([id, label, icon, hint]) => [id, { id, label, icon, hint, group, section: i }]),
  ),
);
const aliases = { hub: 'home', projects: 'dashboard', workspace: 'admin', engine: 'browserpool' };
const studios = new Set(['home', 'schedule', 'library', 'versions']);
const navKey = { task: 'library', tasks: 'library', create: 'home', scheduler: 'schedule' };
const listViews = new Set([
  'dashboard',
  'tasks',
  'task',
  'docker',
  'remote',
  'ai',
  'mockgen',
  'links',
  'scheduler',
  'generate',
]);
const getPath = () => location.pathname + location.search + location.hash;
function readLocation() {
  const params = new URLSearchParams(location.search);
  const [id = 'home', number] = location.hash.slice(1).split('/');
  if ((location.pathname === '/console' || (location.pathname === '/' && !location.hash)) && /^[1-9][0-9]*$/.test(params.get('task')||'')) return ['task', Number(params.get('task'))];
  const page = params.get('module') || id || 'home';
  return [Object.hasOwn(aliases, page) ? aliases[page] : page, Number(number)];
}
export const navigation = {
  data: () => ({
    commandKey: /Mac|iPad|iPhone/.test(navigator.platform) ? '⌘' : 'Ctrl',
    sessionReady: false,
    connectionFailed: false,
    studioMode: 'url',
    raisedHeader: false,
    panel: '',
    health: {},
    query: '',
    choice: 0,
    launcherOpen: false,
    initializing: true,
  }),
  computed: {
    sessionInfo() {
      return {
        user: this.auth.user,
        capabilities: this.auth.capabilities,
        required: this.auth.required,
        open_mode: this.auth.openMode,
        workspace: this.workspace,
        preview_base: this.auth.previewBase,
      };
    },
    inStudio() {
      return studios.has(this.view);
    },
    needsTaskList() {
      return listViews.has(this.view);
    },
    currentRoute() {
      return this.view === 'admin' && this.adminTab === 'settings' ? 'settings' : this.view;
    },
    currentPage() {
      return routes[this.currentRoute] || routes.home;
    },
    groupTitle() {
      return navKey[this.currentRoute] ? routes[navKey[this.currentRoute]].label : this.currentPage.group;
    },
    available() {
      return Object.values(routes).filter((item) => {
        if (item.group === '团队管理' && !this.isAdmin()) return false;
        if (item.id === 'settings' && !this.isPlatformAdmin()) return false;
        return !['create', 'generate', 'studio', 'mockgen'].includes(item.id) || this.canWrite;
      });
    },
    siblings() {
      if (!['创作工具', '发布中心', '团队管理', '引擎管理'].includes(this.groupTitle)) return [];
      return this.available.filter((x) => x.group === this.groupTitle);
    },
    primaryPages() {
      return this.available
        .filter((x) => x.section === 0)
        .map((x) => ({
          ...x,
          active: (navKey[this.currentRoute] || this.currentRoute) === x.id,
        }));
    },
    toolGroups() {
      return sections
        .slice(0, 5)
        .map(([name], index) => ({
          name,
          index,
          items: this.available.filter((item) => item.section === index),
        }))
        .filter((group) => group.items.length);
    },
    commands() {
      const q = this.query.trim().toLowerCase();
      if (/^#[1-9][0-9]{0,14}$/.test(q) && this.available.some(x => x.id === 'task')) {
        return [{ ...routes.task, number: Number(q.slice(1)), label: '打开任务 ' + q, hint: '在工程检查器中查看' }];
      }
      return this.available.filter(
        (x) => x.id !== 'task' && [x.label, x.group, x.hint, x.id].join(' ').toLowerCase().includes(q),
      );
    },
    activeCount() {
      const q = this.inStudio ? this.health : this.telemetry.queue;
      return (q?.running || 0) + (q?.pending || 0);
    },
    engineStatus() {
      if (this.inStudio) {
        const h = this.health;
        return h.offline
          ? '连接中断'
          : h.diskLow
            ? '磁盘不足'
            : h.paused
              ? '队列暂停'
              : h.running
                ? '运行中 · ' + h.running
                : h.pending
                  ? '排队中 · ' + h.pending
                  : '引擎就绪';
      }
      if (this.telemetryFailed) return '连接中断';
      if (this.telemetry.scheduler?.disk_low) return '磁盘不足';
      if (this.telemetry.scheduler?.paused) return '队列暂停';
      const { running, pending } = this.telemetry.queue || {};
      return running ? '运行中 · ' + running : pending ? '排队中 · ' + pending : '引擎就绪';
    },
  },
  watch: {
    currentRoute(page) {
      this.panel = '';
      this.headMore = false;
      this.runMenu = false;
      this.projectMenu = null;
      if (!this.initializing) this.storeLocation();
      this.matrixLoading = page === 'tasks';
      this.selectedIds = new Set();
      if (this.needsTaskList) {
        this.refreshTasks().then(() => {
          if (this.view === 'ai' && !this.aiCur && this.aiList.length) this.aiPick(this.aiList[0]);
        });
      }
      if (page === 'dashboard' || page === 'tasks' || page === 'create') this.loadProjects();
      if (page === 'tasks') {
        this.activeTab = 'matrix';
        this.loadMatrixBatches();
        this.loadDocker();
      }
      if (!this.inStudio) this.refreshTelemetry();
      this.updateTitle();
      this.$nextTick(() => {
        this.iconRefresh();
        if (!location.hash && page === 'home' && document.activeElement === document.body) return;
        this.focusContent();
      });
    },
    selectedTaskId() {
      if (!this.initializing && this.view === 'task') this.storeLocation();
    },
    panel() {
      this.iconRefresh();
    },
    query() {
      this.choice = 0;
    },
  },
  methods: {
    updateTitle() {
      document.title = this.currentPage.label + ' · Clonjurer';
    },
    startRouter() {
      if (!this._router) {
        this._router = () => this.restoreLocation();
        window.addEventListener('popstate', this._router);
      }
      this.restoreLocation();
    },
    async restoreLocation() {
      const [page, id] = readLocation();
      this.initializing = true;
      await this.navigate(page, id);
      await this.$nextTick();
      this.initializing = false;
      this.storeLocation(true);
      this.updateTitle();
      this.$refs.bench?.syncRoute();
      if (this.needsTaskList && !this.tasksLoaded) this.refreshTasks();
    },
    storeLocation(replace = false) {
      if (this.invite.token) return;
      let path = this.currentRoute === 'home' ? '/' : '/#' + this.currentRoute;
      if (this.view === 'task') path += '/' + this.selectedTaskId;
      const id = Number(new URLSearchParams(location.search).get('task'));
      if (replace && this.inStudio && id > 0) path = path.replace('/', '/?task=' + id);
      if (getPath() !== path) history[replace ? 'replaceState' : 'pushState'](null, '', path);
    },
    async navigate(page, id) {
      this.panel = '';
      this.closeLauncher();
      if (!this.available.some((item) => item.id === page)) page = 'home';
      if (page === 'home' && this.view === 'generate' && id !== 'url') this.studioMode = this.gen.kind;
      if (page === 'task') {
        if (Number.isSafeInteger(id) && id > 0 && (await this.openTaskById(id))) return;
        page = 'library';
      }
      if (page === 'settings' || page === 'admin') {
        this.adminTab = page === 'settings' ? 'settings' : 'workspace';
        this.goModule('admin');
      } else {
        if (page === 'create') this.advOpen = true;
        if (page === 'tasks' && this.inStudio) {
          this.groupByDomain = false;
          this.taskSort = 'recent';
          this.currentProjectId = this.$refs.bench?.filter.project || '';
          this.currentBatchId = this.$refs.bench?.filter.batch || '';
          this.statusFilter = this.$refs.bench?.filter.status || '';
          this.searchQ = this.$refs.bench?.filter.q || '';
        }
        this.goModule(page);
      }
    },
    advancedClone({ source, project, config }) {
      this.urlsText = source;
      this.currentProjectId = project || '';
      Object.assign(this.form, {
        mode: config.mode,
        viewport: config.viewport,
        package: config.package,
        maxPages: config.max_pages,
        renderTimeout: config.render_timeout || '',
        proxy: config.proxy_fallback,
        mockApi: config.mock_api,
        cssom: config.cssom,
        disableHydration: config.disable_hydration,
        offlineDemo: Boolean(config.offline_demo),
        archiveFirst: Boolean(config.archive_first),
        similarity: config.similarity,
      });
      this.advOpen = true;
      this.navigate('create');
    },
    changeMode(mode) {
      if (!this.canWrite) return;
      this.studioMode = mode;
      this.gen.error = '';
      if (mode !== 'url') this.gen.kind = mode;
      this.$nextTick(() => this.$refs.bench?.focusSource());
    },
    async cloneNew() {
      this.studioMode = 'url';
      await this.navigate('home', 'url');
      await this.$nextTick();
      this.$refs.bench?.input?.focus();
    },
    showBench(name) {
      this.panel = '';
      const bench = this.$refs.bench;
      if (bench) bench.modal = name;
    },
    focusContent() {
      document.getElementById('workspace-main')?.focus({ preventScroll: true });
    },
    chooseCommand(item) {
      if (item) this.navigate(item.id, item.number);
    },
    togglePanel(name) {
      if (this.panel === name) {
        this.panel = '';
        return;
      }
      this._opener = document.activeElement;
      this.panel = name;
      this.$nextTick(() => {
        if (this.panel !== name) return;
        const pop = document.querySelector(name === 'tools' ? '.tool-map' : '.v-pop');
        pop?.querySelector('button:not(:disabled)')?.focus({ preventScroll: true });
      });
    },
    openLauncher() {
      this.panel = '';
      this.query = '';
      this.choice = 0;
      this.launcherOpen = true;
      this.$nextTick(() => {
        this.$refs.launcher.showModal();
        this.$refs.quickFind.focus();
      });
    },
    closeLauncher() {
      this.$refs.launcher?.close();
      this.launcherOpen = false;
    },
    stepCommand(delta) {
      const n = this.commands.length;
      if (!n) return;
      this.choice = (this.choice + delta + n) % n;
      this.$nextTick(() =>
        this.$refs.launcher.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' }),
      );
    },
    shortcutsV2(e) {
      if (e.isComposing) return;
      if (e.key === 'Escape') {
        if (this.panel) this._opener?.focus({ preventScroll: true });
        this.panel = '';
        if (this.launcherOpen) this.closeLauncher();
        return;
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (
          !document.querySelector('dialog[open]') &&
          this.sessionReady &&
          (!this.auth.required || this.auth.user)
        )
          this.openLauncher();
      }
    },
  },
  mounted() {
    this._keyHandler = (e) => this.shortcutsV2(e);
    window.addEventListener('keydown', this._keyHandler);
    this._scheme = matchMedia('(prefers-color-scheme: dark)');
    this._onScheme = () => {
      if (this.themeMode === 'system')
        document.documentElement.dataset.theme = this._scheme.matches ? 'dark' : 'light';
    };
    this._scheme.addEventListener('change', this._onScheme);
  },
  beforeUnmount() {
    window.removeEventListener('keydown', this._keyHandler);
    window.removeEventListener('popstate', this._router);
    this._scheme.removeEventListener('change', this._onScheme);
  },
};
