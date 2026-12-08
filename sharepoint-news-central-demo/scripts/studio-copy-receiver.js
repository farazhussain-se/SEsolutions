// DESTINATION Studio tab, on "Create post" (…/news/<channelId>/new). Fills a new article from window.__inbox.<name>.
// Usage per post:
//   eval(localStorage.SWNDEST);               // or paste this file
//   const pl = window.__inbox.p2;
//   SWNDEST.setVal(document.getElementById('editorField-title'),  pl.title);
//   SWNDEST.setVal(document.getElementById('editorField-teaser'), pl.teaser);
//   await SWNDEST.body(pl);                   // re-hosts inline images, then setContent(html)
//   await SWNDEST.hero(pl.hero, 'hero.png');  // drops the hero Blob on the dropzone
// Then switch Push and Email OFF in the Publish panel and click Publish Now.
window.SWNDEST = {
  // React-controlled inputs ignore plain .value=; use the native setter and fire input+change.
  setVal: (el, v) => { const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, v);
    el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); },
  hero: async (blob, name) => {
    const root = document.querySelector('.ds-file-upload');
    const tr = root.querySelector('[aria-label*="elete"], [class*="delete"], [class*="remove"]');
    if (tr && root.className.includes('hasImage')) { tr.click(); await new Promise(r => setTimeout(r, 1200)); }
    const root2 = document.querySelector('.ds-file-upload');
    const dt = new DataTransfer(); dt.items.add(new File([blob], name || 'hero.png', { type: blob.type || 'image/png' }));
    for (const t of ['dragenter', 'dragover', 'drop']) { root2.dispatchEvent(new DragEvent(t, { dataTransfer: dt, bubbles: true, cancelable: true })); await new Promise(r => setTimeout(r, 300)); }
    await new Promise(r => setTimeout(r, 4000));
    return document.querySelector('.ds-file-upload').className;          // expect '... ds-file-upload--hasImage'
  },
  // Inline images: the editor's images_upload_handler never returned a URL, so each image is "pasted" into an empty editor
  // (a synthetic paste event), Staffbase hosts it, and we read the hosted src back and swap it into the HTML.
  body: async pl => {
    const ed = tinymce.activeEditor, map = {}; let n = 0;
    for (const [k, b] of Object.entries(pl.images)) {
      n++; ed.setContent(''); await new Promise(r => setTimeout(r, 300));
      const dt = new DataTransfer(); dt.items.add(new File([b], 'image' + n + '.png', { type: b.type || 'image/png' }));
      ed.focus(); ed.getBody().dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
      let s = null; for (let t = 0; t < 15 && !s; t++) { await new Promise(r => setTimeout(r, 1000));
        const im = ed.getBody().querySelector('img'); if (im && im.src && !im.src.startsWith('data:') && !im.src.startsWith('blob:')) s = im.src; }
      map[k] = s;
    }
    let html = pl.html; for (const [k, v] of Object.entries(map)) if (v) html = html.split(k).join(v);
    ed.setContent(html); ed.fire('change'); await new Promise(r => setTimeout(r, 1200));
    const out = ed.getContent();
    return { mapped: Object.values(map).filter(Boolean).length, of: n, len: out.length, widgets: (out.match(/data-widget-type="[^"]+"/g) || []).join(',') };
  }
};
