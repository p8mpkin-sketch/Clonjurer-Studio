const studioKind = u => {
  const match=/^uir:generate:(?:studio|description|image):([a-z]+):(.*)$/.exec(u);
  if(!match)return '';
  const label={site:'网站',image:'图像',game:'游戏',app:'应用程序',live:'实时工具',chart:'数据可视化',
    prototype:'产品原型',slides:'幻灯片',brand:'品牌设计',document:'文档',audio:'音频',video:'视频',
    model:'3D 模型',webgl:'WebGL'}[match[1]];
  return label ? label+' · '+match[2] : '';
};
export default {
  cmdLines(body) {
    return String(body || '')
      .split('\n')
      .map((ln) => {
        const t = ln.trim().toLowerCase();
        return { text: ln, cmt: t.startsWith('#') || t.startsWith('rem ') };
      });
  },
  pipeline4(task) {
    const defs = [
      { label: '浏览器池渲染', sub: 'Browser Pool', lo: 0, hi: 0.9 },
      { label: '资源智能抓取', sub: 'Smart Downloader', lo: 1, hi: 2.5 },
      { label: '路由与模板生成', sub: 'Flask Generator', lo: 2.6, hi: 3.9 },
      { label: '打包完成', sub: 'Package & Done', lo: 4, hi: 5 },
    ];
    const st = task ? task.status || '' : '';
    const si = task ? this.stageIdx(task.stage) : 0;
    return defs.map((d) => {
      let state = 'pending';
      if (st === 'completed') state = 'done';
      else if (st === 'failed') {
        if (si > d.hi) state = 'done';
        else if (si >= d.lo) state = 'failed';
        else state = 'pending';
      } else if (st === 'running') {
        if (si > d.hi) state = 'done';
        else if (si >= d.lo) state = 'active';
      }
      return { label: d.label, sub: d.sub, state };
    });
  },
  isGenTask(t) {
    return !!t && String(t.target_url || '').startsWith('uir:generate:');
  },
  // 阶段名换成人话(引擎内部阶段名不直接给用户看)
  stageText(st) {
    const m = {
      DOM渲染: '打开并渲染页面',
      CSSOM提取: '提取样式',
      CAS并发下载: '下载图片与字体',
      资源重写: '整理资源链接',
      活体回补: '补抓遗漏资源',
      Flask构建打包: '打包网站工程',
      AI视觉修复: 'AI 对照修正',
      重试渲染: '重新打开页面',
      重试排队: '等待重试',
      中断: '已中断',
      导入: '导入中',
    };
    st = String(st || '');
    return m[st] || st || '准备中';
  },
  scoreTone(v) {
    v = Number(v);
    return v >= 90 ? 'text-emerald-400' : v >= 75 ? 'text-slate-100' : 'text-amber-400';
  },
  // 失败原因翻成人话 + 建议; 原始报错只放在「技术详情」里
  humanError(t) {
    const raw = String((t && t.error_msg) || '');
    if (this.taskKind(t) === 'image') return { title: '图片未生成', advice: raw.replace(/^ImageError: /, ''), raw };
    const clone = this.taskKind(t) === 'clone';
    const rules = [
      [
        /ERR_NAME_NOT_RESOLVED|getaddrinfo|Name or service not known|nodename nor servname/i,
        '目标网站打不开：域名解析失败',
        '检查网址是否拼写正确，或本机网络是否正常，然后重试',
      ],
      [
        /ERR_CONNECTION_(REFUSED|RESET|CLOSED)|ECONNREFUSED|Connection refused/i,
        '目标网站拒绝了连接',
        '确认网站当前可以访问（可能需要内网/VPN），然后重试',
      ],
      [
        /ERR_CERT|SSL|certificate/i,
        '目标网站的证书有问题',
        '确认网址是 https 且证书有效；内部站点可改用 http 地址重试',
      ],
      [
        /\b(401|403)\b|Forbidden|Unauthorized|验证码|captcha/i,
        '目标网站拒绝访问（需要登录或有防护）',
        '先在浏览器里确认能直接打开；需要登录的页面目前无法直接克隆',
      ],
      [/\b404\b|Not Found/i, '目标网址不存在(404)', '检查网址是否正确'],
      [
        /Key|api_key|大模型|模型配置|AI 供应商/i,
        '没有可用的大模型',
        '到「设置 → AI 供应商」配置模型 Key 后重试',
      ],
      [/Deadline|墙钟|超出.*预算|time budget/i, '超出了时间预算还没完成', '在提交时把时间预算调大一些后重试'],
      [
        /Timeout|timed out|超时/i,
        clone ? '目标网站响应太慢，加载超时' : '模型响应超时',
        clone ? '稍后重试；网站很重时可在新建时选择更长的等待' : '稍后重试',
      ],
      [/截图输入缺失|截图.*(不可解析|过小)/, '截图文件有问题', '重新粘贴或上传一张清晰的截图'],
      [
        /CodegenError|没有产出可用的网页|不是 HTML|不完整/,
        '模型没有写出可用的页面',
        '把需求写得更具体一些后重试',
      ],
      [
        /Chromium 启动失败|Playwright|Executable doesn't exist/i,
        '浏览器服务没能启动',
        '稍后重试; 反复出现时请管理员在「设置 → 浏览器池」重启',
      ],
      [
        /Target (page|closed)|browser has been closed|Browser closed|crash/i,
        '浏览器在处理过程中意外退出',
        '直接重试即可',
      ],
      [/No space left|磁盘/i, '磁盘空间不足', '清理磁盘后重试'],
    ];
    for (const [re, title, advice] of rules) if (re.test(raw)) return { title, advice, raw };
    return {
      title: clone ? '这次克隆没能完成' : '这次生成没能完成',
      advice: '点「重试」再来一次；仍然失败时把技术详情发给管理员',
      raw,
    };
  },
  taskKind(t) {
    const u = String((t && t.target_url) || '');
    if (u.startsWith('uir:generate:image:')) return 'image';
    if (u.startsWith('uir:generate:screenshot')) return 'shot';
    if (u.startsWith('uir:generate:')) return 'text';
    return 'clone';
  },
  // 显示名: 生成任务用任务标题; 克隆任务用页面标题(没有时用域名)
  taskTitle(t) {
    if (!t) return '';
    return t.title || t.domain || '任务 #' + t.id;
  },
  taskKindLine(t) {
    if (!t) return '';
    const k = this.taskKind(t),
      u = String(t.target_url || '');
    if (studioKind(u)) return studioKind(u);
    if (k === 'image') return '图片生成 · ' + u.slice('uir:generate:image:'.length);
    if (k === 'text') return '文字生成 · ' + u.replace(/^uir:generate:description:/, '');
    if (k === 'shot')
      return (
        '截图生成' +
        (t.stats && t.stats.generate && t.stats.generate.brief && t.stats.generate.brief.hint
          ? ' · ' + t.stats.generate.brief.hint
          : '')
      );
    return '克隆 · ' + u;
  },
  taskSub(t) {
    const k = this.taskKind(t);
    if (k === 'text') return '文字生成';
    if (k === 'shot') return '截图生成';
    try {
      const x = new URL(t.target_url);
      return x.host + (x.pathname === '/' ? '' : x.pathname);
    } catch (e) {
      return t.domain || '';
    }
  },
  async loadPreviewCode(t) {
    if (!t || (this.previewCode.id === t.id && this.previewCode.text)) return;
    this.previewCode = { id: t.id, text: '', loading: true };
    try {
      const r = await fetch('/api/tasks/' + t.id + '/file?path=index.html');
      const d = await r.json();
      this.previewCode = { id: t.id, text: d.content || d.error || '', loading: false };
    } catch (e) {
      this.previewCode = { id: t.id, text: '读取失败', loading: false };
    }
  },
  previewCodeHtml() {
    return this.highlightCode(this.previewCode.text || '');
  },
  // 首页指标直达: 项目 → 项目列表; 任务 → 全部任务; 平均还原度 → 按分数排序的任务; 正在运行 → 只有一个时直接打开它
  dashJump(kind) {
    if (kind === 'projects') {
      const el = this.$refs.dashProjects;
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    if (kind === 'running') {
      const run = this.live.tasks || [];
      if (run.length === 1) {
        this.openRunning(run[0].id);
        return;
      }
    }
    this.currentProjectId = '';
    this.currentBatchId = '';
    this.searchQ = '';
    this.groupByDomain = false;
    this.statusFilter = kind === 'running' ? 'running' : '';
    this.taskSort = kind === 'score' ? 'score' : 'recent';
    this.activeTab = 'matrix';
    this.goModule('tasks');
  },
  async openRunning(id) {
    if (!this.tasks.some((t) => t.id === id)) await this.refreshTasks();
    this.openTaskById(id);
  },
  async loadDiffRegions(t) {
    if (!t || this.diffInfo.id === t.id) return;
    this.diffInfo = { id: t.id, loading: true, error: '', regions: [], area_pct: 0, imgErr: false };
    this.diffSel = -1;
    this.diffBoxEls = [];
    try {
      const r = await fetch('/api/tasks/' + t.id + '/diff_regions');
      const d = await r.json();
      if (this.diffInfo.id !== t.id) return;
      this.diffInfo = Object.assign(
        {
          id: t.id,
          loading: false,
          error: r.ok ? '' : d.error || '无法比较',
          regions: [],
          area_pct: 0,
          imgErr: false,
        },
        r.ok ? d : {},
      );
    } catch (e) {
      this.diffInfo = Object.assign({}, this.diffInfo, { loading: false, error: '无法比较' });
    }
  },
  diffFocus(i) {
    this.diffSel = i;
    const el = this.diffBoxEls[i],
      sc = this.$refs.diffScroll;
    if (el && sc) sc.scrollTo({ top: Math.max(0, el.offsetTop - 40), behavior: 'smooth' });
  },
};
