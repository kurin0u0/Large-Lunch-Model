// 规范 §2.5 T-3：首屏渲染前同步设置主题，避免浅色闪烁。
// 放成同源外部文件而不是内联脚本，生产 CSP 可以只写 script-src 'self'（不需要 'unsafe-inline' 或 hash）。
(function () {
  var pref = 'system';
  try {
    var raw = localStorage.getItem('llm-theme');
    if (raw === 'light' || raw === 'dark' || raw === 'system') pref = raw;
  } catch (e) {
    /* 隐私模式下读不到时跟随系统 */
  }
  var dark =
    pref === 'dark' ||
    (pref === 'system' &&
      window.matchMedia &&
      window.matchMedia('(prefers-color-scheme: dark)').matches);
  var root = document.documentElement;
  root.setAttribute('data-theme', dark ? 'dark' : 'light');
  root.style.colorScheme = dark ? 'dark' : 'light';
})();
