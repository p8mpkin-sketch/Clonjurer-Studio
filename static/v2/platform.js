import { parseLines } from '../studio/shared.js';
import monitor from './features/monitor.js';
import schedules from './features/schedules.js';
import reviews from './features/reviews.js';
import projects from './features/projects.js';
import people from './features/people.js';
import audit from './features/audit.js';
import preferences from './features/preferences.js';
import data from './features/data.js';
import links from './features/links.js';
import publish from './features/publish.js';
import deploy from './features/deploy.js';
import account from './features/account.js';
import workspace from './features/workspace.js';
import mock from './features/mock.js';
import details from './features/details.js';
import billing from './features/billing.js';
import creation from './features/creation.js';
import inspection from './features/inspection.js';
import assets from './features/assets.js';
import logs from './features/logs.js';

export const platform = {
  delimiters: ['[[', ']]'],
  data() {
    return {
      view: 'home',
      schedulerBatches: [],
      gen: {
        output: 'auto', size: 'auto', quality: 'auto',
        kind: 'description',
        useModel: false,
        description: '',
        viewport: 'laptop',
        target: 'html_css',
        package: '',
        targetScore: 80,
        maxRounds: 4,
        timeBudget: 240,
        file: null,
        preview: '',
        submitting: false,
        error: '',
        hint: '',
        drag: false,
        fileInfo: '',
      },
      taskTokens: { id: null, rows: [], tokens_in: 0, tokens_out: 0, total: 0 },
      tokenUsage: { group: 'day', rows: [], tokens_in: 0, tokens_out: 0, loaded: false },
      genAdv: (() => {
        try {
          return localStorage.getItem('cloner-gen-adv') === '1';
        } catch (e) {
          return false;
        }
      })(),
      genExamples: [
        '为海边咖啡馆设计一枚木刻标志，一只海鸥衔着咖啡枝，深绿单色油墨，米白粗纹纸',
        '做一个番茄钟，25 分钟专注 5 分钟休息，可以开始、暂停、重置，配色安静一些',
        '一家独立咖啡店的官网首页：品牌故事、招牌饮品、门店地址和营业时间',
        '个人记账本：能添加收入和支出，按分类统计本月花费，数据保存在本地',
      ],
      genShotHints: [
        '配色保持不变，右上角加一个购物车按钮',
        '整体换成深色主题',
        '商品卡片改成 3 列，手机上 1 列',
      ],
      highlightTaskId: null,
      taskSort: 'recent',
      fitDrawer: false,
      headMore: false,
      runMenu: false,
      previewCode: { id: null, text: '', loading: false },
      matrixView: 'grid',
      groupByDomain: false,
      pg: { page: 1, size: 12, total: 0, scored: 0, average: null },
      matrixBatches: [],
      matrixLoading: false,
      matrixError: '',
      telemetryFailed: false,
      thumbErrs: new Set(),
      aiAll: false,
      aiPoolSearch: '',
      aiPoolSort: 'score_asc',
      aiPoolSize: 12,
      aiPoolPage: 1,
      cron: { preset: 'daily', hour: 9, minute: 0, dow: '1' },
      live: {
        at: 0,
        workers: [],
        tasks: [],
        pending: [],
        pending_total: 0,
        queue: {},
        throughput: { completed: 0, failed: 0 },
        browser: { active: 0, max: 4 },
        procs: { count: 0, rss_mb: 0, cpu: 0 },
        host: { load_pct: 0, cpus: 0, disk: {} },
        scheduler: { paused: false },
        median_s: 0,
      },
      liveHist: [],
      schedules: [],
      schedLoaded: false,
      schedTz: '',
      schedModal: {
        open: false,
        id: null,
        name: '',
        urls: '',
        freq: 'daily',
        time: '09:00',
        minute: 0,
        weekday: 0,
        project_id: '',
        enabled: true,
        busy: false,
        error: '',
        notify: 'change',
        webhook_url: '',
        webhook_masked: '',
        webhook_clear: false,
        testing: false,
      },
      aiJobs: [],
      aiSel: new Set(),
      aiQ: '',
      aiSort: 'score_asc',
      aiView: 'cloned',
      deployModal: {
        open: false,
        q: '',
        task_id: null,
        mode: '',
        ttl_hours: 24,
        bind: '127.0.0.1',
        busy: false,
        error: '',
      },
      dockerMeta: { default_mode: 'process', runtime: {} },
      mockGen: {
        taskId: '',
        list: [],
        busy: false,
        scene: '',
        count: 8,
        entry: null,
        previewBody: '',
        form: { path: '/api/list', method: 'GET', status: 200, body: '{"ok": true}' },
      },
      mockGenTasks: [],
      dockerSummary: { total: 0, running: 0, stopped: 0, ports: 0 },
      dockerFilter: 'all',
      dockerFilters: [
        { id: 'all', label: '全部' },
        { id: 'running', label: '运行中' },
        { id: 'stopped', label: '已停止' },
      ],
      dockerDetail: null,
      dockerAutoRefresh: false,
      refreshing: false,
      cfgActive: 'cfg-api',
      quota: { spaces: [], plans: {}, error: '', loading: false, saving: null },
      purging: false,
      cfgLimits: {},
      cfgLimitNames: {},
      settingsResetBusy: false,
      remote: {
        list: [],
        q: '',
        busy: false,
        error: '',
        modal: false,
        editing: null,
        test: { busy: false, ok: null, msg: '' },
        form: {},
        log: null,
        logKind: 'deploy',
        runtimeLogs: '',
        del: null,
        delPurge: false,
        delErr: '',
        delCanForce: false,
      },
      links: {
        tasks: [],
        q: '',
        kpis: { tasks: 0, links: 0, clicks: 0 },
        providers: [],
        creating: false,
        busy: false,
        error: '',
        detail: null,
        form: { name: '', target_url: '', service: 'local', clone_task_id: '', note: '', generate: true },
      },
      themeMode: 'system',
      themeMenu: false,
      moreMenu: false,
      themeOptions: [
        { id: 'system', label: '跟随系统', icon: 'monitor' },
        { id: 'light', label: '浅色', icon: 'sun' },
        { id: 'dark', label: '深色', icon: 'moon' },
      ],
      projectQ: '',
      projectMenu: null,
      renameModal: { open: false, id: null, name: '', description: '', busy: false, error: '' },
      taskEdit: {
        open: false,
        one: true,
        ids: [],
        name: '',
        auto: '',
        project_id: '',
        cur_project: '',
        busy: false,
        error: '',
      },
      archiveJob: null,
      importModal: { open: false, file: null, project: '', busy: false, pct: 0, result: null, error: '' },
      aiPrompt: '',
      workspace: { id: 1, name: '我的团队', role: 'owner', members: [], member_count: 0, spaces: [] },
      wsMenu: false,
      auth: {
        required: false,
        openMode: true,
        user: null,
        busy: false,
        error: '',
        form: { username: '', password: '', display_name: '', captcha: '', setup_token: '' },
        captcha: null,
        captchaBusy: false,
        showPw: false,
        capsLock: false,
        setupToken: false,
        previewBase: '',
        sessionHours: 12,
        lockPolicy: null,
      },
      navViews: [
        { id: 'dashboard', label: '总览', icon: 'layout-dashboard' },
        { id: 'workspace', label: '克隆工作台', icon: 'boxes' },
        { id: 'admin', label: '管理中心', icon: 'shield' },
      ],
      projects: [],
      defaultProjectId: null,
      currentProjectId: '',
      projectModal: { open: false, name: '', description: '', color: '#6366f1', busy: false, error: '' },
      adminTab: 'workspace',
      adminTabs: [
        { id: 'workspace', label: '工作区与用量', icon: 'gauge' },
        { id: 'settings', label: '平台设置', icon: 'settings' },
      ],
      invites: [],
      inviteModal: { open: false, role: 'operator', days: 7, max_uses: 1, url: '', busy: false, error: '' },
      wsCreate: { open: false, name: '', busy: false, error: '' },
      wsForm: { name: '' },
      usage: { limits: {} },
      invite: { token: '', info: null, loginInstead: false },
      users: [],
      userModal: {
        open: false,
        username: '',
        display_name: '',
        password: '',
        role: 'viewer',
        busy: false,
        error: '',
      },
      audit: {
        entries: [],
        actions: [],
        total: 0,
        page: 1,
        pages: 1,
        size: 50,
        loading: false,
        retention: 0,
        catalog: { categories: [], actions: [] },
        usernames: [],
        entry: null,
        context: [],
        f: {
          q: '',
          category: '',
          action: '',
          username: '',
          ip: '',
          result: '',
          sensitive: false,
          range: '7d',
        },
        stats: {
          days: 7,
          total: 0,
          by_day: [],
          by_category: [],
          top_users: [],
          active_users: 0,
          ip_count: 0,
          failed_24h: 0,
          sensitive: 0,
        },
      },
      llm: {
        days: 30,
        d: null,
        error: '',
        metric: 'cost',
        hover: null,
        priceEdit: null,
        budgetEdit: null,
        proj: null,
        currency: '¥',
      },
      projLlm: { id: null, totals: null },
      iam: {
        loaded: false,
        q: '',
        role: '',
        status: '',
        sel: [],
        detail: null,
        edit: null,
        llm: {},
        detailLlm: null,
        summary: { total: 0, active: 0, locked: 0, disabled: 0, managers: 0, never_logged_in: 0 },
        me: { role: '', platform_admin: false },
        policy: {
          lock_after: 5,
          lock_window_min: 15,
          lock_minutes: 15,
          session_hours: 12,
          audit_retention_days: 90,
        },
      },
      docker: {
        available: false,
        hint: '',
        version: '',
        list: [],
        busy: false,
        error: '',
        logs: '',
        showLogs: false,
      },
      settings: {
        base_url: '',
        model: '',
        api_key: '',
        trigger_score: 85,
        target_score: 90,
        max_rounds: 2,
        configured: false,
        masked: '',
        busy: false,
        testing: false,
        testMsg: '',
        testOk: false,
        testDone: false,
        latencyMs: null,
        chatOk: false,
        visionOk: false,
        providers: [],
        modelOptions: [],
        fetchingModels: false,
        modelsMsg: '',
        modelsOk: false,
        providerNote: '',
        revealed: false,
        revealedKey: '',
        resetBusy: false,
      },
      batches: [],
      currentBatchId: '',
      tasks: [],
      telemetry: {
        browser: { active: 0, max: 4, alive: false },
        cas: { assets: 0, hit_rate: 0 },
        queue: { pending: 0, running: 0, completed: 0, failed: 0 },
        batches: [],
      },
      urlsText: '',
      form: {
        mode: 'single',
        maxPages: 5,
        viewport: 'desktop',
        renderTimeout: '',
        cssom: true,
        mockApi: true,
        proxy: false,
        disableHydration: false,
        offlineDemo: false,
        archiveFirst: false,
        similarity: true,
        aiRepair: false,
        aiKey: '',
        aiModel: '',
        aiBaseUrl: '',
        package: '',
      },
      heroUrl: '',
      advOpen: (() => {
        try {
          return localStorage.getItem('cloner-adv-open') === '1';
        } catch (e) {
          return false;
        }
      })(),
      poolRestarting: false,
      storage: null,
      storageAt: 0,
      pruning: false,
      aiDefaults: { base_url: '', model: '' },
      aiKeyConfigured: false,
      genReady: false,
      genModel: '',
      aiReport: { open: false, loading: false, busy: false, data: null },
      splitRight: 'cloned',
      repairHistory: { open: false, items: [] },
      aiBatchMode: false,
      aiBatchIds: new Set(),
      aiBatchBusy: false,
      submitting: false,
      submitError: '',
      activeTab: 'matrix',
      statusFilter: '',
      searchQ: '',
      selectedTaskId: null,
      taskReturn: 'library',
      previewTaskId: null,
      selectedIds: new Set(),
      batchBusy: false,
      previewMode: 'single',
      previewWidth: 'full',
      diffInfo: { id: null, loading: false, error: '', regions: [], area_pct: 0, imgErr: false },
      diffSel: -1,
      diffBoxEls: [],
      origView: 'shot',
      overlayPos: 50,
      overlayHeight: 1200,
      previewScale: 1,
      compareModal: false,
      compareData: { original: '', cloned: '', diff: '', rightMode: 'cloned', score: null },
      hotpatch: { open: false, css: '', saving: false },
      mockEntries: [],
      mockIndex: -1,
      mockBody: '',
      mockSaving: false,
      mockMsg: '',
      mockCreating: false,
      mockNew: { path: '', method: 'GET' },
      assetTree: [],
      assetExpanded: {},
      fileView: { path: '', content: '' },
      structureText: '',
      structureInfo: {},
      logs: [],
      logTaskFilter: '',
      logAutoScroll: true,
      logFilter: 'all',
      consoleLevel: 'all',
      consoleSearch: '',
      consoleState: 0,
      lastConsoleState: 1,
      sseOk: false,
      countUp: { projects: 0, tasks: 0, running: 0, done: 0 },
      tasksLoaded: false,
      sampleUrls: ['https://www.python.org/', 'https://www.djangoproject.com/', 'https://example.com/'],
      projView: (function () {
        try {
          return localStorage.getItem('cloner-proj-view') || 'grid';
        } catch (e) {
          return 'grid';
        }
      })(),
      projSort: 'recent',
      projFilter: 'all',
      toastMsg: '',
      toastKind: 'info',
      tabs: [
        { id: 'matrix', label: '任务列表', icon: 'layout-grid' },
        { id: 'sandbox', label: '预览', icon: 'app-window' },
        { id: 'inspector', label: '资源与接口', icon: 'search-code' },
        { id: 'deploy', label: '工程与部署', icon: 'container' },
      ],
      deliveries: [
        {
          id: '',
          label: '网站工程',
          sub: '可下载的网站源码包，可一键部署',
          icon: 'globe',
          hint: '默认：导出可独立运行的网站工程',
        },
        {
          id: 'desktop',
          label: '桌面应用',
          sub: 'macOS .app + Windows .exe',
          icon: 'monitor',
          hint: '系统 WebView 应用壳(macOS WKWebView / Windows WebView2)，体积≈站点 + 约 2.5MB；未签名',
        },
        {
          id: 'apk',
          label: 'Android 应用',
          sub: 'APK（debug 证书签名）',
          icon: 'smartphone',
          hint: '原生 Android WebView 应用壳，体积≈站点 + 约 20KB；构建数秒',
        },
      ],
      viewports: [
        { id: 'desktop', label: '大屏桌面', size: '1920×1080' },
        { id: 'laptop', label: '笔记本', size: '1440×900' },
        { id: 'mobile', label: '手机', size: '390×844' },
      ],
      toggles: [
        { key: 'cssom', label: '保留动态生成的样式', hint: 'React/Vue 等框架运行时插入的样式也一起保存' },
        { key: 'mockApi', label: '录制页面接口', hint: '把页面请求的数据存下来，克隆站离线也能显示' },
        { key: 'proxy', label: '缺失文件回源站加载', hint: '没抓到的图片、脚本等，访问时再从原站取' },
        { key: 'disableHydration', label: '转成纯静态页面', hint: '去掉框架启动脚本，避免克隆站打开后白屏' },
        { key: 'archiveFirst', label: '优先快速归档', hint: '在本机通过 HTTP 检查交付工程首屏，未通过时自动尝试完整构建。在线分享为静态快照。' },
        { key: 'offlineDemo', label: '附加本地交互演示', hint: '限已授权的公开 HTTPS 单页。断网播放，禁用登录与提交。' },
        { key: 'similarity', label: '计算还原度', hint: '完成后对比原站和克隆站截图，给出 0~100 分' },
      ],
      hotpatchPresets: [
        {
          label: '一键隐藏弹窗遮罩',
          css: '/* 隐藏常见弹窗/遮罩 */\n.modal, .overlay, .mask, .popup, [class*="modal"], [class*="overlay"], [class*="popup"], [id*="modal"], [class*="dialog"] { display: none !important; }\nbody { overflow: auto !important; }',
        },
        {
          label: '隐藏 Cookie 提示条',
          css: '/* 隐藏 Cookie / GDPR 提示条 */\n[class*="cookie"], [id*="cookie"], [class*="gdpr"], [class*="consent"] { display: none !important; }',
        },
        {
          label: '恢复页面滚动',
          css: '/* 恢复被锁定的滚动 */\nhtml, body { overflow: auto !important; height: auto !important; position: static !important; }',
        },
        {
          label: '隐藏固定悬浮栏',
          css: '/* 隐藏吸顶/吸底悬浮元素 */\n[class*="sticky"], [class*="float"], [class*="fixed-bar"] { display: none !important; }',
        },
      ],
      logFilters: [
        { id: 'all', label: '全部' },
        { id: 'error', label: '仅错误' },
        { id: 'api', label: '仅 API' },
        { id: 'build', label: '仅构建' },
        { id: 'ai', label: '仅 AI' },
      ],
      stages: ['DOM渲染', 'CSSOM提取', 'CAS并发下载', '视觉比对', 'Flask构建打包'],
      stepper: ['DOM渲染', 'CSSOM固化', 'CAS资源池', '视觉比对', 'Flask打包'],
    };
  },
  computed: {
    schedTzNote() {
      // 服务器与浏览器不在同一时区时提醒: 定时按服务器时间执行
      const m = /^([+-])(\d\d)(\d\d)$/.exec(this.schedTz || '');
      if (!m) return '';
      const srv = (m[1] === '-' ? -1 : 1) * (Number(m[2]) * 60 + Number(m[3]));
      return srv === -new Date().getTimezoneOffset()
        ? ''
        : '按服务器时间执行（UTC' + m[1] + m[2] + ':' + m[3] + '）';
    },
    liveById() {
      const m = {};
      (this.live.tasks || []).forEach((t) => {
        m[t.id] = t;
      });
      return m;
    },
    liveBusy() {
      return (this.live.workers || []).filter((w) => w.busy).length;
    },
    liveSpark() {
      const h = this.liveHist;
      if (h.length < 2) return { busy: '', queue: '' };
      const W = 120,
        H = 28,
        n = h.length,
        mx = Math.max(1, ...h.map((x) => x.queue));
      const pts = (key, top) =>
        h
          .map((x, i) => ((i * W) / (n - 1)).toFixed(1) + ',' + (H - (x[key] / top) * (H - 2) - 1).toFixed(1))
          .join(' ');
      return { busy: pts('busy', Math.max(1, this.live.browser.max || 4)), queue: pts('queue', mx) };
    },
    schedNext() {
      const xs = this.schedules
        .filter((s) => s.enabled && s.next_run_at)
        .map((s) => s.next_run_at)
        .sort();
      return xs[0] || '';
    },
    hasClones() {
      return this.tasks.some((t) => t.status === 'completed' && this.taskKind(t) === 'clone');
    },
    aiList() {
      const q = this.aiQ.trim().toLowerCase();
      // 视觉修复只针对克隆任务; 默认只列还没到 95 分的(需要修的), 勾「显示全部」看全部
      let xs = this.tasks.filter((t) => t.status === 'completed' && this.taskKind(t) === 'clone');
      if (!this.aiAll) xs = xs.filter((t) => t.similarity_score == null || t.similarity_score < 95);
      if (q)
        xs = xs.filter((t) => (this.taskTitle(t) + ' ' + t.domain + ' #' + t.id).toLowerCase().includes(q));
      const sc = (t) => (t.similarity_score == null ? 999 : t.similarity_score);
      if (this.aiSort === 'score_asc') xs = xs.slice().sort((a, b) => sc(a) - sc(b));
      else xs = xs.slice().sort((a, b) => b.id - a.id);
      return xs.slice(0, 120);
    },
    aiJobById() {
      const m = {};
      this.aiJobs.forEach((j) => {
        if (!m[j.task_id]) m[j.task_id] = j;
      });
      return m;
    },
    aiSelTasks() {
      return this.tasks.filter((t) => this.aiSel.has(t.id));
    },
    selTasks() {
      return this.tasks.filter((t) => this.selectedIds.has(t.id));
    },
    aiCur() {
      return this.aiList.find((t) => t.id === this.previewTaskId) || null;
    },
    deployCandidates() {
      const q = this.deployModal.q.trim().toLowerCase();
      const used = new Set(this.docker.list.map((c) => c.task_id));
      return this.tasks
        .filter((t) => ['completed', 'partial'].includes(t.status) && !used.has(t.id))
        .filter((t) => !q || (t.domain + ' #' + t.id).toLowerCase().includes(q))
        .slice(0, 40);
    },
    linkTargetIsIp() {
      const m = /^https?:\/\/(\[[0-9a-f:.]+\]|\d{1,3}(?:\.\d{1,3}){3})(?:[:/?#]|$)/i.exec(
        (this.links.form.target_url || '').trim(),
      );
      return !!m;
    },
    activeModule() {
      const map = { create: 'create', tasks: 'hub', task: 'hub', dashboard: 'hub', ailab: 'ai' };
      return map[this.view] || this.view;
    },
    breadcrumb() {
      const p = this.currentProject;
      if ((this.view === 'tasks' || this.view === 'task' || this.view === 'create') && p) {
        return { parent: '项目工作台', current: p.name || p.description || '项目 #' + p.id };
      }
      if (this.view === 'tasks' || this.view === 'task') {
        return { parent: '项目工作台', current: '全部任务' };
      }
      return null;
    },
    llmCur() {
      return (this.llm.d && this.llm.d.currency) || this.llm.currency || '¥';
    },
    // 占比按费用算; 一段时间里全是未定价调用(费用为 0)时退回按 token
    llmShareBase() {
      return this.llm.d && this.llm.d.totals.cost > 0 ? 'cost' : 'tokens';
    },
    llmTrend() {
      const s = (this.llm.d && this.llm.d.series) || [];
      const key = this.llm.metric === 'cost' ? 'cost' : 'tokens';
      const raw = Math.max(0, ...s.map((b) => b[key]));
      const max = this.llmNiceMax(raw);
      return {
        max,
        bars: s.map((b) =>
          Object.assign({}, b, { h: raw ? Math.max(b[key] ? 1.5 : 0, (b[key] / max) * 100) : 0 }),
        ),
      };
    },
    llmTipPos() {
      const n = this.llmTrend.bars.length,
        i = this.llm.hover;
      const x = n ? ((i + 0.5) / n) * 100 : 0;
      return x > 70
        ? { right: 100 - x + '%', transform: 'translateX(12px)' }
        : { left: x + '%', transform: 'translateX(-12px)' };
    },
    llmProjSeries() {
      const d = this.llm.proj && this.llm.proj.d;
      const s = (d && d.series) || [];
      const base = d && d.totals.cost > 0 ? 'cost' : 'tokens';
      const max = Math.max(0, ...s.map((b) => b[base])) || 1;
      const w = 100 / Math.max(1, s.length);
      return {
        base,
        bars: s.map((b, i) => {
          const h = b[base] ? Math.max(1, (b[base] / max) * 30) : 0;
          return {
            x: i * w + w * 0.15,
            w: w * 0.7,
            h,
            y: 32 - h,
            title: b.date + '：' + this.llmMoney(b.cost) + ' · ' + b.tokens.toLocaleString() + ' token',
          };
        }),
      };
    },
    iamUsers() {
      const q = this.iam.q.trim().toLowerCase();
      return this.users.filter(
        (u) =>
          (!this.iam.role || u.role === this.iam.role) &&
          (!this.iam.status ||
            (this.iam.status === 'never' ? !u.last_login_at : u.status === this.iam.status)) &&
          (!q ||
            (u.username + ' ' + (u.display_name || '') + ' ' + (u.last_login_ip || ''))
              .toLowerCase()
              .includes(q)),
      );
    },
    iamAllSelected() {
      const xs = this.iamUsers.filter((u) => !this.isMe(u));
      return xs.length > 0 && xs.every((u) => this.iam.sel.includes(u.id));
    },
    iamStatusTabs() {
      const s = this.iam.summary;
      return [
        { id: '', label: '全部成员', count: s.total },
        { id: 'active', label: '正常', count: s.active },
        { id: 'locked', label: '登录锁定中', count: s.locked, tone: s.locked ? 'iam-warn' : '' },
        { id: 'disabled', label: '已停用', count: s.disabled },
        { id: 'never', label: '从未登录', count: s.never_logged_in },
      ];
    },
    auditActionOptions() {
      const c = this.audit.f.category,
        seen = new Set(this.audit.actions);
      return (this.audit.catalog.actions || []).filter(
        (a) => (!c || a.category === c) && (seen.has(a.action) || a.action === this.audit.f.action),
      );
    },
    auditFiltered() {
      const f = this.audit.f;
      return !!(f.q || f.category || f.action || f.username || f.ip || f.result || f.sensitive);
    },
    auditBars() {
      const xs = this.audit.stats.by_day || [];
      if (!xs.length) return [];
      const mx = Math.max(1, ...xs.map((x) => x.count)),
        w = 100 / xs.length;
      return xs.map((x, i) => {
        const h = x.count ? Math.max(2, (x.count / mx) * 26) : 1;
        return { x: i * w + w * 0.15, w: w * 0.7, h, y: 28 - h };
      });
    },
    canWrite() {
      return !!this.auth.capabilities?.write;
    },
    authMode() {
      if (this.invite.info && !this.invite.loginInstead) return 'invite';
      return this.auth.openMode ? 'bootstrap' : 'login';
    },
    usageMeters() {
      const u = this.usage || {},
        l = u.limits || {};
      const row = (key, label, used, limit) => ({
        key,
        label,
        used: used || 0,
        limit: limit ?? null,
        pct: limit ? Math.min(100, Math.round(((used || 0) / limit) * 100)) : 0,
      });
      return [
        row('clones', '本月克隆（含排队）', (u.clones_month || 0) + (u.queued || 0), l.clones_month),
        row('concurrent', '同时运行', u.running, l.concurrent),
        row('members', '成员', u.members, l.members),
        row('deploys', '运行中的部署', u.deploys, l.deploys),
      ];
    },
    activeTitle() {
      const m = {
        dashboard: ['首页', '粘贴网址开始克隆，查看进行中的任务与项目'],
        create: ['新建克隆', '一次克隆一个或多个网址，可调引擎选项'],
        tasks: ['任务', '所有克隆与生成任务'],
        task: ['任务详情', '预览、对比、下载与部署'],
        browserpool: ['浏览器池', '渲染工位、排队与资源占用'],
        ai: ['视觉修复', '对照原站修细节'],
        mockgen: ['Mock 数据', '给克隆站的接口造模拟数据，离线也能显示'],
        links: ['短链管理', '生成短链接并统计点击'],
        generate: ['界面生成', '用文字生成图片或网页，也可通过截图生成网页'],
        scheduler: ['定时任务', '按时间自动重新克隆，盯住网站变化'],
        docker: ['部署', '把克隆好的网站在本机跑起来，拿到访问地址'],
        remote: ['远程发布', '把克隆好的工程发布到你自己的服务器长期运行'],
        admin: ['团队与设置', '工作区、用量与平台设置'],
        users: ['用户管理', '成员、角色、登录状态与账号安全'],
        audit: ['日志审计', '登录与操作记录，可筛选和导出'],
        llmcost: ['模型消耗', '大模型 token 与估算费用'],
      };
      const t = m[this.view] || ['Clonjurer', ''];
      return { title: t[0], sub: t[1] };
    },

    mockGenPretty() {
      if (!this.mockGen.previewBody) return '';
      try {
        return JSON.stringify(JSON.parse(this.mockGen.previewBody), null, 2);
      } catch (e) {
        return this.mockGen.previewBody;
      }
    },
    mockGenHighlighted() {
      return this.mockJsonHighlight(this.mockGenPretty);
    },
    aiPoolFiltered() {
      let list = this.tasks.filter((t) => t.status === 'completed');
      const q = (this.aiPoolSearch || '').trim().toLowerCase();
      if (q) list = list.filter((t) => ('#' + t.id + ' ' + (t.domain || '')).toLowerCase().includes(q));
      if (this.aiPoolSort === 'score_asc')
        list = [...list].sort((a, b) => (a.similarity_score ?? 999) - (b.similarity_score ?? 999));
      else if (this.aiPoolSort === 'time_desc')
        list = [...list].sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''));
      else list = [...list].sort((a, b) => b.id - a.id);
      return list;
    },
    aiPoolPaged() {
      const s = (this.aiPoolPage - 1) * this.aiPoolSize;
      return this.aiPoolFiltered.slice(s, s + this.aiPoolSize);
    },
    aiPoolPages() {
      return Math.max(1, Math.ceil(this.aiPoolFiltered.length / this.aiPoolSize));
    },
    cronExpr() {
      const m = Math.max(0, Math.min(59, this.cron.minute || 0));
      const h = Math.max(0, Math.min(23, this.cron.hour || 0));
      if (this.cron.preset === 'hourly') return `0 ${m} * * * *`.replace('0 ', `${m} `);
      if (this.cron.preset === 'weekly') return `${m} ${h} * * ${this.cron.dow}`;
      return `${m} ${h} * * *`;
    },
    cronNext() {
      const now = new Date();
      const fires = [];
      let cur = new Date(now.getTime());
      cur.setSeconds(0, 0);
      for (let guard = 0; fires.length < 3 && guard < 400; guard++) {
        cur = new Date(cur.getTime() + 60000);
        const m = cur.getMinutes(),
          h = cur.getHours(),
          dow = cur.getDay();
        const min = Math.max(0, Math.min(59, this.cron.minute || 0));
        const hr = Math.max(0, Math.min(23, this.cron.hour || 0));
        let hit = false;
        if (this.cron.preset === 'hourly') hit = m === min;
        else if (this.cron.preset === 'daily') hit = m === min && h === hr;
        else hit = m === min && h === hr && dow === Number(this.cron.dow);
        if (hit)
          fires.push(
            cur.toLocaleString('zh-CN', {
              month: '2-digit',
              day: '2-digit',
              hour: '2-digit',
              minute: '2-digit',
              weekday: 'short',
            }),
          );
      }
      return fires.length ? fires : ['（计算中）'];
    },
    lastBatchResult() {
      return (
        (this.schedulerBatches || []).find(
          (b) => b.status === 'completed' && (b.ok_cnt || 0) + (b.fail_cnt || 0) > 0,
        ) || null
      );
    },
    mockGenLineCount() {
      return (this.mockGenPretty.match(/\n/g) || []).length + 1;
    },
    completedTasks() {
      return this.tasks.filter((t) => t.status === 'completed');
    },
    remoteRunning() {
      return this.remote.list.filter((d) => d.status === 'running').length;
    },
    // 编辑档案且认证方式没变时, 凭据可留空沿用库里的; 换了认证方式(口令 <-> 私钥)必须重新填
    remoteKeepSecret() {
      const f = this.remote.form;
      return !!(this.remote.editing && f.has_secret && f.auth_type === f.orig_auth_type);
    },
    remoteLogText() {
      if (!this.remote.log) return '';
      if (this.remote.logKind === 'runtime') return this.remote.runtimeLogs || '加载中…';
      return this.remote.log.deploy_log || '（还没有部署日志）';
    },
    filteredDocker() {
      if (this.dockerFilter === 'all') return this.docker.list;
      if (this.dockerFilter === 'running') return this.docker.list.filter((c) => c.status === 'running');
      return this.docker.list.filter((c) => c.status !== 'running');
    },
    cloneInput() {
      return parseLines(this.urlsText);
    },
    urlCount() {
      return this.cloneInput.urls.length;
    },
    matrixFilters() {
      return new URLSearchParams({
        project_id: this.currentProjectId || '',
        batch_id: this.currentBatchId || '',
        status: this.statusFilter,
        sort: this.taskSort,
        group: this.groupByDomain ? 'domain' : '',
        q: this.searchQ.trim(),
      }).toString();
    },
    matrixChoices() {
      return this.matrixBatches.filter(
        (b) => !this.currentProjectId || b.project_id === Number(this.currentProjectId),
      );
    },
    pgPages() {
      return Math.max(1, Math.ceil(this.pg.total / this.pg.size));
    },
    currentProject() {
      return this.projects.find((p) => p.id === Number(this.currentProjectId)) || null;
    },
    dockerInfo() {
      return (
        this.docker.list.find((c) => c.task_id === this.selectedTaskId) ||
        (this.selectedTaskId ? { task_id: this.selectedTaskId, status: 'missing', port: 0, url: '' } : null)
      );
    },
    aiCandidates() {
      return this.tasks.filter((t) => t.status === 'completed');
    },
    filteredProjects() {
      const q = this.projectQ.trim().toLowerCase();
      if (!q) return this.projects;
      return this.projects.filter(
        (p) => p.name.toLowerCase().includes(q) || (p.description || '').toLowerCase().includes(q),
      );
    },
    projMeta() {
      const m = {};
      for (const p of this.projects) m[p.id] = { thumbs: [], last: p.created_at || '' };
      for (const t of this.tasks) {
        const pid = t.project_id;
        const e = m[pid];
        if (!e) continue;
        const u = String(t.updated_at || t.created_at || '');
        if (u > e.last) e.last = u;
        if (
          t.status === 'completed' &&
          t.similarity_score != null &&
          !this.thumbErrs.has(t.id) &&
          e.thumbs.length < 3
        )
          e.thumbs.push(t);
      }
      for (const p of this.projects) {
        const n = p.task_cnt || 0;
        m[p.id].rate = n ? Math.round(((p.ok_cnt || 0) / n) * 100) : 0;
        m[p.id].failRate = n ? Math.round(((p.fail_cnt || 0) / n) * 100) : 0;
      }
      return m;
    },
    projFilters() {
      const ps = this.projects;
      return [
        { id: 'all', label: '全部', count: ps.length },
        { id: 'running', label: '运行中', count: ps.filter((p) => p.running_cnt).length },
        { id: 'failed', label: '有失败', count: ps.filter((p) => p.fail_cnt).length },
      ].concat(
        this.auth.user
          ? [{ id: 'mine', label: '我参与的', count: ps.filter((p) => this.isMine(p)).length }]
          : [],
      );
    },
    dashProjects() {
      let ps = this.filteredProjects.slice();
      if (this.projFilter === 'running') ps = ps.filter((p) => p.running_cnt);
      if (this.projFilter === 'failed') ps = ps.filter((p) => p.fail_cnt);
      if (this.projFilter === 'mine') ps = ps.filter((p) => this.isMine(p));
      const meta = this.projMeta,
        key = this.projSort;
      const cmp = {
        recent: (a, b) => String(meta[b.id].last).localeCompare(String(meta[a.id].last)),
        score: (a, b) => (b.avg_score ?? -1) - (a.avg_score ?? -1),
        tasks: (a, b) => (b.task_cnt || 0) - (a.task_cnt || 0),
        name: (a, b) => String(a.name).localeCompare(String(b.name), 'zh'),
      }[key];
      return cmp ? ps.sort(cmp) : ps;
    },
    themeIcon() {
      return this.themeMode === 'light' ? 'sun' : this.themeMode === 'dark' ? 'moon' : 'monitor';
    },
    themeText() {
      return { light: '白天', dark: '暗黑', system: '系统' }[this.themeMode];
    },
    dashDate() {
      const d = new Date(),
        w = '日一二三四五六'[d.getDay()];
      return d.getMonth() + 1 + ' 月 ' + d.getDate() + ' 日 · 星期' + w;
    },
    dashGreeting() {
      const h = new Date().getHours();
      const g = h < 5 ? '夜深了' : h < 11 ? '早上好' : h < 13 ? '中午好' : h < 18 ? '下午好' : '晚上好';
      const u = this.auth && this.auth.user;
      return u ? g + '，' + (u.display_name || u.username) : g;
    },
    // 还原度只对克隆任务有意义(生成任务是需求符合度/对原图的还原度, 口径不同), 不混在一起平均
    dashDone() {
      return this.tasks.filter(
        (t) => t.status === 'completed' && t.similarity_score != null && this.taskKind(t) === 'clone',
      );
    },
    dashAvg() {
      const d = this.dashDone;
      if (!d.length) return '—';
      return (d.reduce((a, t) => a + Number(t.similarity_score), 0) / d.length).toFixed(1);
    },
    // 任务详情的页签: 不再有「任务列表」(返回按钮回列表); 「资源与接口」只对克隆任务有意义
    // 浏览器按需启动: 空闲时 instances=0 且 alive=false 属正常; 有实例却不在线才算异常
    sysBad() {
      const br = (this.telemetry || {}).browser || {};
      return (br.instances || 0) > 0 && !br.alive;
    },
    detailTabs() {
      const t = this.selectedTask;
      return this.tabs.filter(
        (x) =>
          x.id === 'sandbox' ||
          (x.id !== 'matrix' && t?.status === 'completed' && this.taskKind(t) === 'clone'),
      );
    },
    isFirstRun() {
      return this.tasksLoaded && !this.tasks.length && !this.live.tasks.length;
    },
    dashActivity() {
      return this.tasks
        .slice()
        .sort((a, b) =>
          String(b.updated_at || b.created_at || '').localeCompare(
            String(a.updated_at || a.created_at || ''),
          ),
        )
        .slice(0, 8);
    },
    metricCards() {
      const s = (k) => this.projects.reduce((acc, p) => acc + (p[k] || 0), 0);
      return [
        { key: 'projects', label: '项目总数', icon: 'folders', tint: '#818cf8' },
        { key: 'tasks', label: '任务总量', icon: 'list-checks', tint: '#38bdf8' },
        { key: 'running', label: '执行中', icon: 'loader', tint: '#fbbf24' },
        { key: 'done', label: '已完成', icon: 'check-circle-2', tint: '#34d399' },
      ];
    },
    selectedTask() {
      return this.tasks.find((t) => t.id === this.selectedTaskId) || null;
    },
    previewTask() {
      return this.tasks.find((t) => t.id === this.previewTaskId) || null;
    },
    diffRef() {
      return this.previewTask && this.taskKind(this.previewTask) === 'clone' ? '原站' : '原图';
    },
    diffVerdict() {
      const d = this.diffInfo;
      if (!d.regions.length && d.area_pct < 1) return '与' + this.diffRef + '几乎一致';
      if (!d.regions.length) return '整体有细微差别，约 ' + d.area_pct + '% 面积';
      return '差别集中在 ' + d.regions.length + ' 处，约占 ' + d.area_pct + '% 面积';
    },
    previewNominal() {
      return this.previewWidth === 'full' ? 1440 : this.previewWidth === 'tablet' ? 768 : 390;
    },
    previewWidthStyle() {
      return this.previewWidth === 'full' ? '100%' : this.previewWidth === 'tablet' ? '768px' : '390px';
    },
    origShotUrl() {
      return this.previewTaskId ? '/api/tasks/' + this.previewTaskId + '/screenshots/original' : '';
    },
    compareRightUrl() {
      return this.previewTaskId
        ? '/api/tasks/' + this.previewTaskId + '/screenshots/' + this.compareData.rightMode
        : '';
    },
    activeMock() {
      return this.mockIndex >= 0 ? this.mockEntries[this.mockIndex] : null;
    },
    filteredLogs() {
      let list = this.logs;
      if (this.logFilter === 'error') list = list.filter((l) => l.level === 'ERROR' || l.level === 'WARN');
      if (this.logFilter === 'api') list = list.filter((l) => l.stage === 'MOCK-API');
      if (this.logFilter === 'build')
        list = list.filter((l) => ['BUILD', 'SCHED', 'PATCH'].includes(l.stage));
      if (this.logFilter === 'ai')
        list = list.filter((l) => String(l.stage).startsWith('AI') || l.stage === 'SMART-DL');
      if (this.consoleLevel !== 'all') list = list.filter((l) => l.level === this.consoleLevel.toUpperCase());
      const q = (this.consoleSearch || '').trim().toLowerCase();
      if (q)
        list = list.filter((l) =>
          (l.message + ' ' + l.stage + ' ' + (l.task_id ?? '')).toLowerCase().includes(q),
        );
      return list;
    },
    assetRows() {
      const rows = [];
      const walk = (nodes, depth) => {
        for (const node of nodes) {
          const expanded =
            node.type === 'dir' &&
            (this.assetExpanded[node.path] !== undefined ? this.assetExpanded[node.path] : depth < 2);
          rows.push({ node, depth, expanded });
          if (node.type === 'dir' && expanded && node.children) walk(node.children, depth + 1);
        }
      };
      walk(this.assetTree, 0);
      return rows;
    },
    deployCards() {
      const id = this.selectedTaskId || 0;
      const zip = (this.structureInfo && this.structureInfo.zip_name) || id + '.zip';
      return [
        {
          title: 'Docker 部署',
          icon: 'container',
          body:
            '# 解压 ' +
            zip +
            ' 后进入 clone_site_' +
            id +
            ' 目录\ndocker build -t clone_site_' +
            id +
            ' .\ndocker run -d -p 8000:8000 --name clone_site_' +
            id +
            ' clone_site_' +
            id +
            '\n# 或使用编排：docker compose up --build -d\n# 访问 http://127.0.0.1:8000/__healthz 验证',
        },
        {
          title: 'Linux / macOS 一键启动',
          icon: 'terminal',
          body:
            'unzip ' +
            zip +
            '\ncd clone_site_' +
            id +
            '\nchmod +x run.sh\n./run.sh\n# 访问 http://127.0.0.1:5000',
        },
        {
          title: 'Windows 一键启动',
          icon: 'app-window',
          body:
            'rem 解压 ' +
            zip +
            ' 后进入 clone_site_' +
            id +
            ' 目录\ncd clone_site_' +
            id +
            '\nrun.bat\nrem 访问 http://127.0.0.1:5000',
        },
      ];
    },
  },
  watch: {
    projectMenu() {
      this.iconRefresh();
    },
    moreMenu() {
      this.iconRefresh();
    },
    selectedIds() {
      this.iconRefresh();
    },
    'importModal.open'() {
      this.iconRefresh();
    },
    tasks() {
      this.iconRefresh();
    },
    mockEntries() {
      this.iconRefresh();
    },
    logTaskFilter() {
      this.logs = [];
      this.connectSSE();
    },
    matrixFilters() {
      this.pg.page = 1;
      this.selectedIds = new Set();
      if (this.view === 'tasks') this.requestMatrix();
    },
    currentProjectId(v) {
      if (v) this.loadProjLlm(Number(v));
    },
    aiPoolSearch() {
      this.aiPoolPage = 1;
    },
    aiPoolSort() {
      this.aiPoolPage = 1;
    },
    compareModal() {
      this.iconRefresh();
    },
    'hotpatch.open'(v) {
      if (v) this.iconRefresh();
    },
    mockCreating() {
      this.iconRefresh();
    },
    logFilter() {
      this.scrollConsole();
    },
    consoleState() {
      this.scrollConsole();
    },
    activeTab(v) {
      this.iconRefresh();
      if (this.view !== 'task') return;
      if (v === 'inspector') {
        this.mockEntries = [];
        this.mockIndex = -1;
        this.mockBody = '';
        this.mockCreating = false;
        this.fileView = { path: '', content: '' };
        this.assetTree = [];
        this.loadMock();
        this.loadAssets();
      }
      if (v === 'deploy') {
        this.loadDocker();
        this.loadStructure();
      }
    },
    'remote.logKind'(v) {
      if (v === 'runtime' && this.remote.log) this.loadRemoteRuntimeLogs();
    },
    advOpen(v) {
      try {
        localStorage.setItem('cloner-adv-open', v ? '1' : '0');
      } catch (e) {
        /* 隐私模式 */
      }
    },
    previewMode(v) {
      if (v === 'diff') this.loadDiffRegions(this.previewTask);
    },
    genAdv(v) {
      try {
        localStorage.setItem('cloner-gen-adv', v ? '1' : '0');
      } catch (e) {
        /* 隐私模式 */
      }
    },
    selectedTaskId() {
      if (this.activeTab === 'deploy') this.loadDocker();
      if (this.previewMode === 'diff') this.$nextTick(() => this.loadDiffRegions(this.previewTask));
      const t = this.selectedTask;
      if (t) {
        const k = this.taskKind(t);
        if (k === 'text' && !['single', 'code'].includes(this.previewMode)) this.previewMode = 'single';
        if (k !== 'text' && this.previewMode === 'code') this.previewMode = 'single';
        if (k !== 'clone') this.origView = 'shot';
      }
    },
  },
  methods: {
    ...monitor,
    ...schedules,
    ...reviews,
    ...projects,
    ...people,
    ...audit,
    ...preferences,
    ...data,
    ...links,
    ...publish,
    ...deploy,
    ...account,
    ...workspace,
    async openTaskById(id) {
      const current = this.view;
      const task = this.tasks.find((t) => t.id === id);
      if (task) {
        this.openTaskDetail(task);
        return true;
      }
      try {
        const res = await fetch('/api/tasks/' + id);
        if (!res.ok) throw new Error();
        const { task } = await res.json();
        if (current !== this.view) return false;
        if (!this.tasks.some((t) => t.id === id)) this.tasks.unshift(task);
        this.openTaskDetail(task);
        return true;
      } catch {
        this.toast('未找到此任务，请检查工作区或任务编号');
        return false;
      }
    },
    openTaskDetail(task) {
      if (this.view !== 'task') this.taskReturn = this.view === 'studio' ? 'studio' : this.view === 'tasks' ? 'tasks' : 'library';
      this.selectedTaskId = task.id;
      this.docker.showLogs = false;
      this.docker.logs = '';
      this.fitDrawer = false;
      if (window.innerWidth < 640)
        this.previewWidth = task.clone_options?.viewport === 'mobile' ? 'mobile' : 'full';
      this.taskTokens = { id: null, rows: [], tokens_in: 0, tokens_out: 0, total: 0 };
      if (task.usage) this.taskTokens = { id: task.id, ...task.usage };
      else if (!this.isGenTask(task)) this.loadTaskTokens(task.id); // 克隆任务也可能有视觉修复 / Mock 润色的模型消耗
      this.previewTaskId = task.id;
      this.activeTab = 'sandbox';
      this.previewMode = 'single';
      this.view = 'task';
      if (this.isGenTask(task) && !task.usage) this.refreshTasks();
      this.loadDocker();
      this.iconRefresh();
    },
    async saveRename() {
      const m = this.renameModal;
      m.busy = true;
      m.error = '';
      try {
        const r = await fetch('/api/v4/projects/' + m.id, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: m.name, description: m.description }),
        });
        const data = await r.json();
        if (!r.ok) {
          m.error = data.error || '保存失败';
          return;
        }
        m.open = false;
        await this.loadProjects();
        this.toast('项目已更新');
      } catch (e) {
        m.error = '网络错误: ' + e;
      } finally {
        m.busy = false;
      }
    },
    setTheme(mode) {
      this.applyTheme(mode);
      this.themeMenu = false;
      this.iconRefresh();
    },
    stopPolling() {
      clearTimeout(this._matrixTimer);
      clearInterval(this._taskTimer);
      clearInterval(this._teleTimer);
      clearInterval(this._liveTimer);
      window.removeEventListener('focus', this._verCheck);
      clearInterval(this._verTimer);
      clearTimeout(this._linksPoll);
      clearTimeout(this._linksSearch);
      clearTimeout(this._linkDetailPoll);
      clearTimeout(this._remoteTimer);
      clearInterval(this._remoteLogTimer);
      if (this._es) {
        this._es.close();
        this._es = null;
      }
    },
    switchView(v) {
      this.view = v;
      if (v === 'dashboard') this.loadProjects();
      if (v === 'links') this.loadLinks();
      if (v === 'remote') this.loadRemote();
      if (v === 'admin') {
        if (this.adminTab === 'workspace' && this.isAdmin()) this.loadUsage();
        if (this.adminTab === 'settings' && this.isPlatformAdmin()) {
          this.loadSettings();
          this.loadCfgLimits();
          if (this.cfgActive === 'cfg-plans') this.loadPlans();
        }
      }
      this.iconRefresh();
    },
    syncCounters() {
      this.animateCount('projects', this.projects.length);
      this.animateCount(
        'tasks',
        this.projects.reduce((s, p) => s + p.task_cnt, 0),
      );
      this.animateCount(
        'running',
        this.projects.reduce((s, p) => s + p.running_cnt, 0),
      );
      this.animateCount(
        'done',
        this.projects.reduce((s, p) => s + p.ok_cnt, 0),
      );
    },
    tabClick(id) {
      if (id === 'matrix') {
        this.goModule('tasks');
        return;
      }
      if (!this.selectedTaskId) {
        this.toast('请先在任务列表选择任务');
        return;
      }
      this.view = 'task';
      this.activeTab = id;
      this.iconRefresh();
    },
    goModule(id) {
      if (id === 'admin') {
        this.switchView('admin');
        return;
      }
      this.view = id;
      if (id === 'hub') {
        this.view = this.currentProjectId ? 'tasks' : 'dashboard';
        this.activeTab = 'matrix';
        this.loadProjects();
        this.refreshTasks();
      }

      if (id === 'tasks') this.activeTab = 'matrix';
      if (id === 'docker') this.loadDocker();
      if (id === 'links') this.loadLinks();
      if (id === 'remote') this.loadRemote();
      if (id === 'users') {
        this.iam.sel = [];
        this.loadUsers();
      }
      if (id === 'audit') {
        this.loadAudit(1);
        this.loadAuditStats();
      }
      if (id === 'llmcost') this.loadLlm();
      if (id === 'browserpool' || id === 'scheduler') {
        this.loadLive();
        this.refreshTelemetry().then(() => {
          if (id === 'scheduler') this.schedulerBatches = this.batches;
        });
      }
      if (id === 'scheduler') this.loadSchedules();
      if (id === 'ai') {
        this.loadAiJobs();
        if (!this.previewTaskId && this.aiList.length) this.aiPick(this.aiList[0]);
      }

      if (id === 'mockgen' && this.mockGen.taskId) this.loadMockGenList();
      this.iconRefresh();
    },
    proceed() {
      this.stopPolling();
      this.startRouter();
      if (this.auth.user && this.canWrite) this.loadTheme();
      this.archiveResume();
      this.refreshTelemetry();
      // UI 版本哨兵: 平台模板更新后, 提醒长开窗口刷新(旧脚本收不到新功能)
      fetch('/api/ui-version', { cache: 'no-store' })
        .then((r) => r.json())
        .then((d) => {
          this._uiVer = d.version;
        })
        .catch(() => {});
      const checkVer = async () => {
        try {
          const d = await (await fetch('/api/ui-version', { cache: 'no-store' })).json();
          if (this._uiVer == null) {
            this._uiVer = d.version;
            return;
          }
          if (d.version && d.version !== this._uiVer) {
            this._uiVer = d.version;
            this.toast('📦 平台已更新，请刷新页面 (Ctrl+Shift+R)');
          }
        } catch (e) {}
      };
      this._verCheck = checkVer;
      window.addEventListener('focus', checkVer);
      this._verTimer = setInterval(checkVer, 60000);
      // SSE 是永不结束的长连接, 同步连接会让浏览器标签页一直转"加载中";
      // 推迟到页面 load 事件后建立, 加载指示器即可正常结束
      if (document.readyState === 'complete') this.connectSSE();
      else window.addEventListener('load', () => this.connectSSE(), { once: true });
      this.loadAiConfig();
      this.loadProjects();
      clearInterval(this._taskTimer);
      clearInterval(this._teleTimer);
      this._taskTimer = setInterval(() => {
        if (document.hidden || !this.needsTaskList || this.matrixLoading || this._taskFetching) return;
        if (!this.creating && Date.now() - (this._lastTasksAt || 0) < 3300) return;
        this._lastTasksAt = Date.now();
        this.refreshTasks();
      }, 1200);
      this._teleTimer = setInterval(() => {
        if (!document.hidden && !this.inStudio) this.refreshTelemetry();
      }, 6000);
      this._liveTimer = setInterval(() => this.liveTick(), 2000);
      this.loadLive();
      this.iconRefresh();
    },
    ...mock,
    ...details,
    ...billing,
    ...creation,
    ...inspection,
    ...assets,
    ...logs,
  },
  mounted() {
    this._onPaste = (e) => this.onGlobalPaste(e);
    window.addEventListener('paste', this._onPaste);
    this._onEsc = (e) => {
      if (e.key !== 'Escape' || document.querySelector('dialog[open]')) return;
      if (this.repairHistory.open) {
        this.repairHistory.open = false;
        return;
      }
      if (this.aiReport.open) {
        this.aiReport.open = false;
        return;
      }
      if (this.fitDrawer) {
        this.fitDrawer = false;
        return;
      }
      // 短链 / 远程发布的弹层: Esc 关最上面那个(忙碌中的保存/删除不打断)
      if (this.view === 'remote') {
        if (this.remote.del && !this.remote.busy) this.remote.del = null;
        else if (this.remote.modal && !this.remote.busy) this.remote.modal = false;
        else if (this.remote.log) this.closeRemoteLog();
      } else if (this.view === 'links') {
        if (this.links.creating && !this.links.busy) this.links.creating = false;
        else if (this.links.detail) this.closeLinkTask();
      }
    };
    window.addEventListener('keydown', this._onEsc);

    try {
      this.themeMode = localStorage.getItem('cloner-theme') || 'light';
    } catch (e) {}
    this.loadAuth();
  },
  beforeUnmount() {
    window.removeEventListener('paste', this._onPaste);
    window.removeEventListener('keydown', this._onEsc);
    this.stopPolling();
  },
};
