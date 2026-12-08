// SOURCE Studio tab (the instance you copy FROM), on the article's /edit page. Needs window.opener = the destination tab
// (the destination page opens the source with window.open so the opener link exists).
// Reads title, teaser, TinyMCE HTML, hero (from the dropzone preview hash) and inline images, then posts them to the destination origin.
// Change DEST_ORIGIN to the destination Studio origin.
const DEST_ORIGIN = 'https://your-destination.staffbase.com';
window.SWNSEND = async (name, onlyHero) => {
  const ed = tinymce.activeEditor, html = ed.getContent();
  const title = document.getElementById('editorField-title').value, teaser = document.getElementById('editorField-teaser').value;
  const pv = document.querySelector('.ds-file-upload__preview');
  const bg = pv ? getComputedStyle(pv).backgroundImage : '';
  const m = bg.match(/([0-9a-f]{20,}\.(png|jpg|jpeg))/);          // the hero is a CSS background on .ds-file-upload__preview, NOT the first <img> (that is the author avatar)
  const get = async u => (await fetch(u, { credentials: 'include' })).blob();
  const hero = m ? await get(location.origin + '/api/media/secure/external/v2/image/upload/' + m[1]) : null;
  const inl = [...new Set([...html.matchAll(/<img[^>]*src="([^"]+)"/g)].map(x => x[1]))];
  const images = {}; if (!onlyHero) for (const u of inl) images[u] = await get(u);
  window.opener.postMessage({ swn: 1, name, payload: { title, teaser, html: onlyHero ? null : html, hero, images } }, DEST_ORIGIN);
  return { title: title.length, html: html.length, inl: inl.length, hero: hero ? hero.size : 0 };
};
// Destination listener (run once in the destination tab):
//   window.__inbox = {}; addEventListener('message', e => { if (e.data && e.data.swn) window.__inbox[e.data.name] = e.data.payload; });
