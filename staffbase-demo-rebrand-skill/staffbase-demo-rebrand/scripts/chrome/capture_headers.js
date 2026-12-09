// 2) File Manager (media library) writes also need the `staffbase-app` header, which is not in cookies or storage.
//    Install this FIRST, then do ONE library action in the UI (e.g. open "Add to Collections"), then read window.__sb.
(() => {
  window.__sb = window.__sb || {};
  const keep = (k, v) => { const n = String(k).toLowerCase(); if (n === 'staffbase-app' || n === 'x-csrf-token') window.__sb[n] = v; };
  const of = window.fetch;
  window.fetch = function (input, init) {
    try { const h = (init && init.headers) || (input && input.headers); if (h) { if (h.forEach) h.forEach((v, k) => keep(k, v)); else Object.keys(h).forEach(k => keep(k, h[k])); } } catch (e) {}
    return of.apply(this, arguments);
  };
  const os = XMLHttpRequest.prototype.setRequestHeader;
  XMLHttpRequest.prototype.setRequestHeader = function (k, v) { keep(k, v); return os.apply(this, arguments); };
  return 'hooks installed';
})();
// afterwards: Object.keys(window.__sb)  -> expect ['staffbase-app', 'x-csrf-token']
