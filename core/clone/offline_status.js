(() => {
  // Keep the offline identity in browser chrome and out of the document layout.
  const prefix = '[离线 Offline] ';
  const ensureTitle = () => {
    const title = document.title;
    if (title !== prefix.trim() && !title.startsWith(prefix)) document.title = prefix + title;
  };
  document.addEventListener('submit', e => e.preventDefault(), true);
  document.addEventListener('DOMContentLoaded', () => {
    ensureTitle();
    if (document.head) new MutationObserver(ensureTitle).observe(document.head, {
      childList:true, subtree:true, characterData:true
    });
    const status = document.createElement('span');
    status.dataset.archiveStatus = '';
    status.tabIndex = 0;
    status.role = 'status';
    status.setAttribute('aria-keyshortcuts', 'Alt+Shift+O');
    status.setAttribute('aria-label', '离线演示 · Offline，无法提交或联网。按 Escape 返回网页。');
    status.textContent = 'Offline';
    const rest = 'position:fixed;z-index:2147483647;bottom:12px;right:12px;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;pointer-events:none';
    status.style.cssText = rest;
    let previous;
    status.onfocus = () => {
      status.style.cssText = 'position:fixed;z-index:2147483647;bottom:12px;right:12px;padding:8px 12px;font:14px/20px system-ui;background:#e6faed;color:#15442f;border-radius:8px;outline:2px solid #347951';
      status.textContent = 'Offline · 离线演示，无法提交或联网 · Esc 返回';
    };
    status.onblur = () => { status.style.cssText = rest; status.textContent = 'Offline'; };
    window.addEventListener('keydown', e => {
      if (e.altKey && e.shiftKey && e.code === 'KeyO') {
        e.preventDefault();
        if (document.activeElement !== status) previous = document.activeElement;
        status.focus({preventScroll:true});
      } else if (document.activeElement === status && e.key === 'Escape') {
        e.preventDefault(); e.stopImmediatePropagation(); status.blur();
        previous?.focus?.({preventScroll:true});
      }
    },true);
    const attach = () => { if (!status.isConnected) document.body?.append(status); };
    attach();
    if (document.body) new MutationObserver(() => {
      if (!status.isConnected) requestAnimationFrame(attach);
    }).observe(document.body, {childList:true});
  }, {once:true});
})();
