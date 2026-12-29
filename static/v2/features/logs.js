export default {
  connectSSE() {
    if (this._es) {
      this._es.close();
      this._es = null;
    }
    const url = '/api/stream_logs' + (this.logTaskFilter ? '?task_id=' + this.logTaskFilter : '');
    const es = new EventSource(url);
    this._es = es;
    const bump = () => {
      this._sseLastMsg = Date.now();
    };
    es.onopen = bump;
    // 日志按帧批量合入: 逐条 push 会让整棵根组件逐条重渲染(高负载时每秒上百次, 页面卡死)
    this._logBuf = [];
    const flush = () => {
      this._logFlush = 0;
      const buf = this._logBuf;
      this._logBuf = [];
      if (!buf.length) return;
      const merged = this.logs.concat(buf);
      this.logs = merged.length > 300 ? merged.slice(-300) : merged;
      if (this.logAutoScroll && this.consoleState > 0) this.scrollConsole();
    };
    es.onmessage = (ev) => {
      bump();
      if (!this.sseOk) this.sseOk = true;
      try {
        this._logBuf.push(JSON.parse(ev.data));
      } catch (e) {
        return;
      }
      if (!this._logFlush) this._logFlush = setTimeout(flush, 250);
    };
    es.onerror = () => {
      this.sseOk = false;
      es.close();
      this._es = null;
      setTimeout(() => this.connectSSE(), 3000);
    };
    // 空闲自动断开(无任务时无需长连接): 有新任务运行时 Telemetry 轮询会唤醒重连
    clearInterval(this._sseIdleTimer);
    this._sseIdleTimer = setInterval(() => {
      const busy = this.telemetry.queue && this.telemetry.queue.running > 0;
      if (!busy && this._sseLastMsg && Date.now() - this._sseLastMsg > 60000) {
        clearInterval(this._sseIdleTimer);
        if (this._es) {
          this._es.close();
          this._es = null;
        }
        this.sseOk = false;
      }
      if (busy && !this._es) this.connectSSE();
    }, 15000);
  },
  scrollConsole() {
    this.$nextTick(() => {
      const el = this.$refs.consoleBody;
      if (el) el.scrollTop = el.scrollHeight;
    });
  },
  clearLogs() {
    this.logs = [];
  },
  exportLogs() {
    const text = this.filteredLogs
      .map((l) => l.time + ' [' + l.stage + '] ' + (l.task_id ? '#' + l.task_id + ' ' : '') + l.message)
      .join('\n');
    const blob = new Blob([text || '（空日志）'], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'clone-console-' + Date.now() + '.log';
    a.click();
    URL.revokeObjectURL(a.href);
  },
};
