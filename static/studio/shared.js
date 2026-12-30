const { h } = Vue;
const symbols = {
  X: [['path', { d: 'm6 6 12 12M18 6 6 18' }]],
  Help: [
    ['circle', { cx: 12, cy: 12, r: 9.5 }],
    ['path', { d: 'M9.3 9a2.75 2.75 0 1 1 4.4 2.2c-1.3.9-1.7 1.2-1.7 2.3M12 17h.01' }],
  ],
  Book: [['path', { d: 'M12 6c-2-1.7-5-2.3-10-1v14c4-1.3 7-1 10 1 3-2 6-2.3 10-1V5c-5-1.3-8-.7-10 1v14' }]],
};
export const Ico = {
  props: { name: String, size: { type: Number, default: 18 } },
  render() {
    const content = symbols[this.name] || lucide.icons[this.name]?.[2] || symbols.Help;
    return h(
      'svg',
      {
        width: this.size,
        height: this.size,
        viewBox: '0 0 24 24',
        stroke: 'currentColor',
        class: ['icon', this.name === 'Loader2' ? 'spin' : ''],
        fill: 'none',
        'stroke-width': 1.8,
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
        'aria-hidden': 'true',
      },
      content.map(([tag, attrs]) => h(tag, attrs)),
    );
  },
};
export const Sheet = {
  compilerOptions: { delimiters: ['[[', ']]'] },
  props: { title: String, large: Boolean },
  emits: ['close'],
  mounted() {
    this.$el.showModal();
  },
  beforeUnmount() {
    this.$el.close();
  },
  template:
    '<dialog :aria-label="title" :class="{large}" @cancel.prevent="$emit(\'close\')" @click.self="$emit(\'close\')"><div class="sheet"><header><h2>[[ title ]]</h2><button class="iconbtn" aria-label="关闭" @click="$emit(\'close\')"><ico name="X" :size="20"/></button></header><slot/></div></dialog>',
};

export async function api(url, method = 'GET', body) {
  const r = await fetch(url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(45000),
  });
  if (r.status === 401) location.reload();
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.rejected?.[0]?.reason || data.error || '请求未完成，请稍后重试');
  return data;
}

export const defaults = () => ({
  mode: 'single',
  viewport: 'desktop',
  package: '',
  max_pages: 5,
  cssom: true,
  mock_api: true,
  disable_hydration: false,
  offline_demo: false,
  archive_first: false,
  proxy_fallback: false,
  similarity: true,
  interaction_sim: false,
  render_timeout: 0,
});

export const choices = [
  {
    key: 'mode',
    name: '克隆范围',
    icons: { single: 'AppWindow', crawler: 'Folders' },
    labels: { single: '单页克隆', crawler: '多页克隆' },
  },
  {
    key: 'viewport',
    name: '设备',
    icons: { desktop: 'Monitor', laptop: 'Laptop', mobile: 'Smartphone' },
    labels: { desktop: '桌面端', laptop: '笔记本', mobile: '手机端' },
  },
  {
    key: 'package',
    name: '交付类型',
    icons: { '': 'Package', desktop: 'Monitor', apk: 'Smartphone' },
    labels: { '': '网站工程', desktop: '桌面应用', apk: 'Android 应用' },
  },
];
export const examples = [
  { id: 'ridge', name: 'Ridge', kind: '户外旅行' },
  { id: 'forma', name: 'Forma Studio', kind: '设计工作室' },
  { id: 'pulse', name: 'Pulse Audio', kind: '数码产品' },
  { id: 'matcha', name: 'Mori Matcha', kind: '茶饮品牌' },
];
export function exampleURL(item) {
  const url = new URL('/static/studio/examples/' + item.id + '.html', location.origin);
  if (url.hostname === 'localhost') url.hostname = '127.0.0.1';
  return url.href;
}

export function parseLines(text) {
  const urls = [],
    invalid = [],
    seen = new Set();
  let duplicates = 0;
  text.split(/\r?\n/).forEach((raw, i) => {
    const value = raw.trim();
    if (!value || value.startsWith('#')) return;
    try {
      const u = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : 'https://' + value);
      if (
        !/^https?:$/.test(u.protocol) ||
        !u.hostname.includes('.') ||
        /\s/.test(value) ||
        u.port === '0' ||
        u.username ||
        u.password
      )
        throw Error();
      if (seen.has(u.href)) {
        duplicates++;
        return;
      }
      seen.add(u.href);
      urls.push(u.href);
    } catch {
      invalid.push(i + 1);
    }
  });
  let error = '';
  if (invalid.length) error = '请检查第 ' + invalid.slice(0, 6).join('、') + ' 行网址，支持 HTTP 或 HTTPS。';
  else if (!urls.length) error = '请输入网站地址，或选择下方示例。';
  else if (urls.length > 50) error = '每批最多 50 个网址，请分批提交。';
  return { urls, error, duplicates };
}

export const title = (t) => t.title || t.alias || t.domain || '任务 #' + t.id;
export const isGeneration = (t) => t.target_url.startsWith('uir:');
export const busy = (t) => t.active || ['running', 'pending'].includes(t.status);
export function scoreName(t) {
  const scoring = t?.stats?.scoring || t?.scoring || '';
  if (scoring.startsWith('req-fit')) return '需求符合度';
  return t && isGeneration(t) && scoring !== 'v3-segmented' ? '生成评分' : '还原度';
}
export function stage(t) {
  if (t.status === 'failed') return isGeneration(t) ? '生成未完成' : '克隆未完成';
  if (t.status === 'pending') return '等待引擎接手';
  if (t.status === 'completed' && !t.active) return '已完成';
  const label =
    {
      DOM渲染: '渲染网页',
      CSSOM提取: '提取样式',
      CAS并发下载: '下载资源',
      活体回补: '补全资源',
      Flask构建打包: '打包工程',
      交互检查: '检查交互',
      完成: '整理结果',
    }[t.stage] ||
    t.stage ||
    '正在处理';
  return label + (t.status === 'running' ? ' · ' + t.progress + '%' : '');
}
export const tone = (t) => (t.status === 'failed' ? 'bad' : busy(t) ? 'working' : t.warning ? 'warn' : 'ok');
export const stateLabel = (t) =>
  t.active && t.status === 'completed'
    ? '可预览 · ' + stage(t)
    : t.warning
      ? '需核对'
      : { pending: '排队中', running: '进行中', completed: '已完成', failed: '需处理' }[t.status];
export const shot = (t, type, kind = 'screenshots') =>
  '/api/tasks/' + t.id + '/' + kind + '/' + type + '?v=' + encodeURIComponent(t.updated_at) +
    (t.target_url?.startsWith('uir:generate:image:') ? '&art=1' : '');
const dateOf = (ts) => new Date(ts.replace(' ', 'T') + 'Z');
export const localDate = (ts) =>
  dateOf(ts).toLocaleString('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
export function relative(ts) {
  if (!ts) return '';
  const delta = (Date.now() - dateOf(ts)) / 60000;
  if (delta < 1) return '刚刚';
  if (delta < 60) return Math.floor(delta) + ' 分钟前';
  if (delta < 1440) return Math.floor(delta / 60) + ' 小时前';
  return localDate(ts);
}
