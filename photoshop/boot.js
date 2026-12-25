// Runs in the web view before the panel. Photoshop gives a page from the plugin's own folder no localStorage, so the
// plugin keeps the settings: they arrive here first, and every change goes back.
(() => {
  const host = window.uxpHost;
  let kept = null;
  Object.defineProperty(window, 'localStorage', {
    value: {
      getItem: (k) => kept?.[k] ?? null,
      setItem(k, v) {
        kept[k] = String(v);
        host.postMessage(['keep', k, kept[k]]);
      },
      removeItem(k) {
        delete kept[k];
        host.postMessage(['keep', k, null]);
      },
    },
  });
  // a file dropped here would open in place of the panel
  for (const type of ['dragover', 'drop']) {
    window.addEventListener(type, (event) => {
      event.preventDefault();
      event.dataTransfer.dropEffect = 'none';
    });
  }
  const hello = setInterval(() => host.postMessage(['hello']), 200);
  window.addEventListener('message', function start(e) {
    if (!Array.isArray(e.data) || e.data[0] !== 'kept') return;
    clearInterval(hello);
    window.removeEventListener('message', start);
    kept = e.data[1];
    const app = document.createElement('script');
    app.src = 'assets/app.js';
    document.body.append(app);
  });
  host.postMessage(['hello']);
})();
