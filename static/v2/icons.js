/* Lucide 非破坏性 shim: 官方 createIcons 会把 <i data-lucide> 整节点替换为 <svg>,
   Vue 记录的 vnode 锚点随之失效, 任务列表轮询触发 patch 时报
   "Cannot read properties of null (reading 'insertBefore')" 并中断视图更新
   (提交后无跳转/无提示的根因)。这里改为: 借隐藏宿主生成 SVG 后注入原 <i>
   内部, 节点本身保留, Vue 锚点完好。 */
(function () {
  var style = document.createElement('style');
  style.textContent =
    'i[data-lucide]{display:inline-flex;align-items:center;justify-content:center;flex:none}' +
    'i[data-lucide]>svg{width:100%;height:100%}';
  document.head.appendChild(style);
  var pending = 'data-lucide-pending';
  var done = 'data-lucide-ok';
  var origCreate = typeof lucide.createIcons === 'function' ? lucide.createIcons.bind(lucide) : null;
  lucide.__origCreateIcons = origCreate;
  window.lucide.createIcons = function (opts) {
    var targets = Array.prototype.slice
      .call(document.querySelectorAll('i[data-lucide]'))
      .filter(function (el) {
        // 名称变化(动态 :data-lucide 绑定)或首次出现时才处理
        return !el.hasAttribute(pending) && el.getAttribute(done) !== el.getAttribute('data-lucide');
      });
    if (!targets.length) return;
    var hosts = [];
    targets.forEach(function (el, idx) {
      var name = el.getAttribute('data-lucide');
      el.setAttribute(pending, name);
      el.removeAttribute('data-lucide');
      var host = document.createElement('span');
      host.style.display = 'none';
      host.setAttribute('data-lucide-host', idx);
      host.innerHTML = '<i data-lucide="' + name.replace(/"/g, '') + '"></i>';
      document.body.appendChild(host);
      hosts.push({ el: el, name: name, host: host });
    });
    try {
      if (origCreate) origCreate(opts);
    } catch (e) {
      /* ignore */
    }
    hosts.forEach(function (item) {
      var svg = item.host.querySelector('svg');
      if (svg) {
        svg.style.width = '100%';
        svg.style.height = '100%';
        item.el.innerHTML = svg.outerHTML;
      }
      item.el.setAttribute('data-lucide', item.name);
      item.el.setAttribute(done, item.name);
      item.el.removeAttribute(pending);
      item.host.remove();
    });
  };
})();
