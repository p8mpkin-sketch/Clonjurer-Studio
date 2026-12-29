/* ---------- 界面生成: 实时「思考 + 写代码」视图 ----------
   上: 模型每一步在做什么(取自任务日志: 理解需求 → 任务书要点 → 写页面 → 体检 → 验收 → 修复目标), 进行中的一步带细进度;
   下: 轮询 /api/tasks/<id>/live_code 拿到的真实代码流, 编辑器样式(行号、等宽、克制着色), 自动跟随最新行, 手动上滚即暂停跟随。 */
const __lcEsc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const __lcRe =
  /(<{7} SEARCH|={7}|>{7} REPLACE)|(<\!--[\s\S]*?--\>|\/\*[\s\S]*?\*\/|\/\/[^\n]*)|("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`[^`\n]*`)|(<\/?[a-zA-Z][\w-]*|\/?>)|\b(const|let|var|function|return|if|else|for|while|new|class|this|async|await|of|in|true|false|null)\b|(#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|ms|s|%|deg|rem|em|vh|vw|fr)?\b)|([a-zA-Z_:@][\w:.-]*)(?==)/g;
function __lcHighlight(src) {
  let out = '',
    last = 0,
    m;
  __lcRe.lastIndex = 0;
  while ((m = __lcRe.exec(src))) {
    if (m.index > last) out += __lcEsc(src.slice(last, m.index));
    const cls = m[1]
      ? 't-sys'
      : m[2]
        ? 't-com'
        : m[3]
          ? 't-str'
          : m[4]
            ? 't-tag'
            : m[5]
              ? 't-kw'
              : m[6]
                ? 't-num'
                : 't-attr';
    out += '<span class="' + cls + '">' + __lcEsc(m[0]) + '</span>';
    last = __lcRe.lastIndex;
    if (m[0].length === 0) __lcRe.lastIndex++;
  }
  return out + __lcEsc(src.slice(last));
}
// 日志 → 思考步骤(只取生成引擎的关键节点, 文案精简成一行)
const __lcStepRules = [
  [/^需求理解[:：]\s*/, '理解需求'],
  [/^截图理解[:：]\s*/, '读取截图'],
  [/^去掉截图外框/, '读取截图'],
  [/^提取位图素材/, '读取截图'],
  [/^创意概念[:：]\s*/, '任务书'],
  [/^亮点[:：]\s*/, '任务书'],
  [/^验收清单\s*(\d+)\s*条/, '任务书'],
  [/^第\s*\d+\s*轮写出页面/, '写页面'],
  [/^第\s*\d+\s*轮修复完成/, '修复'],
  [/^局部修改/, '修复'],
  [/^修复目标/, '修复目标'],
  [/^体检/, '体检'],
  [/^原图宽度/, '对照原图'],
  [/^第\s*\d+\s*轮(需求符合度|还原度)/, '验收'],
  [/^第\s*\d+\s*轮未提升/, '结论'],
  [/停止迭代|不再重写|保留第/, '结论'],
  [/失败/, '异常'],
];
function __lcSteps(logs) {
  const out = [];
  for (const l of logs || []) {
    const msg = String(l.message || '');
    for (const [re, k] of __lcStepRules) {
      if (re.test(msg)) {
        let v = msg.replace(/^(需求理解|截图理解|创意概念|亮点)[:：]\s*/, '');
        const m = msg.match(/^验收清单\s*(\d+)\s*条/);
        if (m) v = m[1] + ' 条验收清单';
        out.push({ k, v: v.slice(0, 160) });
        break;
      }
    }
  }
  return out.slice(-30);
}
export function registerPreview(__vueApp) {
  __vueApp.component('live-code', {
    delimiters: ['[[', ']]'],
    props: {
      taskId: { type: Number, required: true },
      stage: String,
      pct: Number,
      elapsed: String,
      compact: Boolean,
      logs: Array,
    },
    data() {
      return {
        epoch: 0,
        code: '',
        think: '',
        label: '',
        done: false,
        shown: 0,
        html: '',
        follow: true,
        gone: false,
      };
    },
    computed: {
      steps() {
        return __lcSteps(this.logs);
      },
      meta() {
        const n = this.code.length;
        return (
          (n ? (n >= 1000 ? (n / 1000).toFixed(1) + 'k' : n) + ' 字符' : '') +
          (this.elapsed ? (n ? ' · ' : '') + this.elapsed : '')
        );
      },
      writing() {
        return !this.done && !!this.code;
      },
      nowText() {
        const st = this.stage || '';
        if (this.writing) return (this.label || st) + ' · 正在写入 index.html';
        if (/读取/.test(st)) return '读截图：布局、配色、文字与图片素材，拟定验收清单';
        if (/理解/.test(st)) return '读需求，拟定任务书与验收清单';
        if (/编写|修复/.test(st)) return this.code ? '写完，等待体检' : '等待模型开始输出代码';
        if (/体检/.test(st)) return '在真实浏览器里运行：桌面 / 平板 / 手机，报错、动效、交互、重叠';
        if (/验收/.test(st)) return '看图模型逐条核对验收清单';
        return st || '准备中';
      },
    },
    template: `
  <div class="lc" :class="compact ? 'lc-compact' : 'lc-big'">
    <div class="lc-head"><span class="lc-spin"></span><b>[[ stage || '准备中' ]]</b>
      <span v-if="writing" class="lc-file">· index.html</span>
      <span class="lc-meta"><template v-if="pct != null">[[ pct ]]% · </template>[[ meta ]]</span></div>
    <ol v-if="!compact" ref="steps" class="lc-steps">
      <li v-for="(st, i) in steps" :key="i"><span class="ic">✓</span><span class="k">[[ st.k ]]</span><span class="v" :title="st.v">[[ st.v ]]</span></li>
      <li class="now"><span class="ic"><span class="lc-spin"></span></span><span class="k">进行中</span><span class="v">[[ nowText ]]</span></li>
    </ol>
    <div v-if="!compact" class="lc-bar"><i></i></div>
    <pre ref="code" class="lc-code" @scroll="onScroll"><div v-if="html" v-html="html"></div><div v-else class="lc-empty">[[ code ? '' : '模型开始写代码后，这里实时显示写入的内容' ]]</div></pre>
    <button v-if="!compact && !follow" type="button" class="lc-follow" @click="resume">跟随最新 ↓</button>
  </div>`,
    mounted() {
      this.reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      this.poll();
      this._poll = setInterval(() => this.poll(), 700);
      this._frame = () => {
        this.step();
        this._raf = requestAnimationFrame(this._frame);
      };
      this._raf = requestAnimationFrame(this._frame);
    },
    updated() {
      if (this.$refs.steps) this.$refs.steps.scrollTop = this.$refs.steps.scrollHeight;
    },
    beforeUnmount() {
      this.gone = true;
      clearInterval(this._poll);
      cancelAnimationFrame(this._raf);
    },
    methods: {
      async poll() {
        if (this.gone || document.hidden || this._busy) return;
        this._busy = true;
        try {
          const q =
            '?epoch=' + this.epoch + '&since=' + this.code.length + '&think_since=' + this.think.length;
          const r = await fetch('/api/tasks/' + this.taskId + '/live_code' + q);
          if (!r.ok) return;
          const d = await r.json();
          if (!d.active) return;
          if (d.reset) {
            const first = !this.epoch;
            this.epoch = d.epoch;
            this.code = d.code || '';
            this.think = d.think || '';
            this.shown = first || this.reduced ? Math.max(0, this.code.length - 400) : 0;
            this.follow = true;
          } else {
            this.code += d.code || '';
            this.think += d.think || '';
          }
          this.label = d.label || '';
          this.done = !!d.done;
        } catch (e) {
          /* 下一拍再取 */
        } finally {
          this._busy = false;
        }
      },
      step() {
        if (this.shown < this.code.length) {
          const left = this.code.length - this.shown;
          this.shown = this.reduced
            ? this.code.length
            : Math.min(this.code.length, this.shown + Math.max(3, Math.ceil(left / 14)));
        }
        const now = performance.now();
        if (now - (this._paintAt || 0) > 120) this.paint();
      },
      paint() {
        this._paintAt = performance.now();
        let end = this.shown;
        if (this.done) {
          const k = this.code.lastIndexOf('</html>');
          if (k > 0) end = Math.min(end, k + 7);
        }
        const key = end + ':' + this.epoch;
        if (key === this._key) return;
        this._key = key;
        if (!end) {
          this.html = '';
          return;
        }
        const text = this.code.slice(0, end);
        const all = text.split('\n');
        const keep = this.compact ? 10 : 400;
        const start = Math.max(0, all.length - keep);
        const rows = all
          .slice(start)
          .map(
            (ln, i) =>
              '<div class="ln"><span class="no">' +
              (start + i + 1) +
              '</span><span class="tx">' +
              (__lcHighlight(ln) || ' ') +
              '</span></div>',
          );
        if (!this.done)
          rows[rows.length - 1] = rows[rows.length - 1].replace(
            /<\/span><\/div>$/,
            '<span class="lc-caret"></span></span></div>',
          );
        this.html = rows.join('');
        this.$nextTick(() => {
          const el = this.$refs.code;
          if (el && (this.follow || this.compact)) {
            this._auto = true;
            el.scrollTop = el.scrollHeight;
          }
        });
      },
      onScroll() {
        const el = this.$refs.code;
        if (!el || this.compact) return;
        if (this._auto) {
          this._auto = false;
          return;
        }
        this.follow = el.scrollTop + el.clientHeight >= el.scrollHeight - 24;
      },
      resume() {
        this.follow = true;
        const el = this.$refs.code;
        if (el) {
          this._auto = true;
          el.scrollTop = el.scrollHeight;
        }
      },
    },
  });
  /* ---------- 预览按标称宽度渲染 ----------
   iframe / 截图按真实视口宽度(桌面 1440 / 平板 768 / 手机 390)排版, 容器不够宽时整体等比缩小(transform), 不裁切、不挤压;
   fill: 内容高度填满容器(iframe 用); 否则按内容自然高度缩放后占位(截图、卷帘叠层用)。缩放比通过 scale 事件告诉父组件。 */
  __vueApp.component('pv-scale', {
    delimiters: ['[[', ']]'],
    props: { width: { type: Number, required: true }, fill: Boolean },
    emits: ['scale'],
    data() {
      return { boxW: 0, boxH: 0, innerH: 0 };
    },
    computed: {
      scale() {
        return this.boxW ? Math.min(1, this.boxW / this.width) : 1;
      },
      left() {
        return Math.max(0, (this.boxW - this.width * this.scale) / 2);
      },
    },
    template: `
  <div ref="box" class="pv-box" :class="fill ? 'pv-fill' : ''" :style="fill ? {} : { height: (innerH * scale) + 'px' }">
    <div ref="inner" class="pv-inner" :style="{ width: width + 'px', height: fill ? (boxH / scale) + 'px' : 'auto', transform: 'scale(' + scale + ')', left: left + 'px' }"><slot></slot></div>
  </div>`,
    watch: {
      scale: {
        handler(v) {
          this.$emit('scale', v);
        },
        immediate: true,
      },
    },
    mounted() {
      const measure = () => {
        const b = this.$refs.box,
          i = this.$refs.inner;
        if (!b) return;
        this.boxW = b.clientWidth;
        this.boxH = b.clientHeight;
        if (!this.fill && i) this.innerH = i.offsetHeight;
      };
      measure();
      if (window.ResizeObserver) {
        this._ro = new ResizeObserver(measure);
        this._ro.observe(this.$refs.box);
        if (!this.fill && this.$refs.inner) this._ro.observe(this.$refs.inner);
      }
    },
    beforeUnmount() {
      if (this._ro) this._ro.disconnect();
    },
  });
}
export { __lcHighlight as highlightCode };
