// SharePoint page helpers. Paste into a signed-in tab of the target site (JS console or a browser-automation JS tool).
// Set SITE_REL first, e.g. '/sites/YourSite'. Everything runs with the user's own session: no tokens, no passwords.
// Tip: save this text in localStorage.SWsrc and run eval(localStorage.SWsrc) in later calls.
const SITE_REL = '/sites/YourSite';
window.SW = { base: location.origin + SITE_REL, rel: SITE_REL };

// Request digest needed by every write.
SW.digest = async () => (await fetch(SW.base + '/_api/contextinfo', { method: 'POST', headers: { accept: 'application/json;odata=nometadata' } }).then(r => r.json())).FormDigestValue;
SW.guid = () => crypto.randomUUID();

// Generic POST to /_api/<path>. `extra` carries X-HTTP-Method / IF-Match for MERGE calls.
SW.api = async (path, body, extra = {}) => {
  const d = await SW.digest();
  const r = await fetch(SW.base + '/_api/' + path, {
    method: 'POST',
    headers: { accept: 'application/json;odata=verbose', 'content-type': 'application/json;odata=verbose', 'X-RequestDigest': d, ...extra },
    body: body == null ? undefined : JSON.stringify(body)
  });
  const t = await r.text(); let j; try { j = JSON.parse(t) } catch (e) { j = t }
  return { ok: r.ok, status: r.status, j };
};

// Move a Site Pages item to the Recycle bin (clean-up of test pages).
SW.recycle = async id => SW.api("web/lists/getbytitle('Site Pages')/items(" + id + ")/recycle");

// Upload a Blob to SiteAssets; returns the server-relative URL (use it as BannerImageUrl / <img src>).
SW.upload = async (name, blob) => {
  const d = await SW.digest();
  const r = await fetch(SW.base + "/_api/web/GetFolderByServerRelativeUrl('" + SW.rel + "/SiteAssets')/Files/add(url='" + name + "',overwrite=true)",
    { method: 'POST', headers: { accept: 'application/json;odata=nometadata', 'X-RequestDigest': d }, body: blob });
  const j = await r.json(); return r.ok ? j.ServerRelativeUrl : ('ERR ' + r.status);
};

// Build CanvasContent1 from zones: [{emph, cols:[{f:<sectionFactor 12|8|6|4>, items:[html,...]}]}].
// emph: null = plain, 2 = light grey band, 3 = dark blue band. 4 did NOT render on this tenant.
SW.canvas = zones => {
  const out = [];
  zones.forEach((zn, zi) => zn.cols.forEach((col, ci) => col.items.forEach((html, ki) => {
    const o = { position: { controlIndex: ki + 1, sectionIndex: ci + 1, zoneIndex: zi + 1, sectionFactor: col.f, layoutIndex: 1 },
      controlType: 4, id: SW.guid(), innerHTML: html, editorType: 'CKEditor', addedFromPersistedData: true };
    if (zn.emph != null) o.emphasis = { zoneEmphasis: zn.emph };
    out.push(o);
  })));
  out.push({ pageSettingsSlice: { isDefaultDescription: false, isDefaultThumbnail: false, isSpellCheckEnabled: true, globalRichTextStylingVersion: 1, rtePageSettings: { contentVersion: 4 }, isEmailReady: false } });
  return JSON.stringify(out);
};

// Hero band (this tenant shows no separate title area, so title/byline/banner live inside the canvas).
SW.hero = o => ({ emph: 3, cols: [{ f: 12, items: [
  '<p><strong>' + o.topic.toUpperCase() + '</strong>&nbsp;&nbsp;|&nbsp;&nbsp;' + o.date + '&nbsp;&nbsp;|&nbsp;&nbsp;' + o.byline + '</p>',
  '<h1>' + o.title + '</h1>',
  '<p><span style="font-size:20px">' + o.sub + '</span></p>'] }] });
SW.imgz = (url, alt) => ({ emph: null, cols: [{ f: 12, items: ['<p><img src="' + url + '" alt="' + alt + '" style="width:100%;max-height:420px;object-fit:cover"/></p>'] }] });

// Create -> save -> promote to news -> publish. o = {title, file:'Name.aspx', desc, img, alt?, topic, date, byline, sub, zones:[...]}
SW.post = async o => {
  const zones = [SW.hero(o), SW.imgz(o.img, o.alt || o.title), ...o.zones];
  const c = await SW.api('sitepages/pages', { __metadata: { type: 'SP.Publishing.SitePage' }, PageLayoutType: 'Article', Title: o.title, Name: o.file });
  if (!c.ok) return { step: 'create', status: c.status, e: JSON.stringify(c.j).slice(0, 200) };
  const id = c.j.d.Id;
  const s = await SW.api('sitepages/pages(' + id + ')/savepage',
    { __metadata: { type: 'SP.Publishing.SitePage' }, Title: o.title, Description: o.desc, BannerImageUrl: o.img, CanvasContent1: SW.canvas(zones) },
    { 'X-HTTP-Method': 'MERGE', 'IF-Match': '*' });
  if (!s.ok) return { step: 'save', id, status: s.status };
  const p = await SW.api('sitepages/pages(' + id + ')/promotetonews'); if (!p.ok) return { step: 'promote', id, status: p.status };
  const u = await SW.api('sitepages/pages(' + id + ')/publish'); return { step: 'done', id, ok: u.ok, status: u.status };
};

// Canvas-drawn banner (1600x900 skyline/crane illustration, no text). c1/c2 = gradient, accent = highlight colour.
SW.banner = (c1, c2, accent, motif) => new Promise(res => {
  const W = 1600, H = 900, cv = document.createElement('canvas'); cv.width = W; cv.height = H; const g = cv.getContext('2d');
  let gr = g.createLinearGradient(0, 0, W, H); gr.addColorStop(0, c1); gr.addColorStop(1, c2); g.fillStyle = gr; g.fillRect(0, 0, W, H);
  g.strokeStyle = 'rgba(255,255,255,0.07)'; g.lineWidth = 1;
  for (let x = 0; x < W; x += 60) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
  for (let y = 0; y < H; y += 60) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
  let rg = g.createRadialGradient(1250, 260, 10, 1250, 260, 600); rg.addColorStop(0, accent + '88'); rg.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = rg; g.fillRect(0, 0, W, H);
  const bld = [[80,520,140,380],[240,430,170,470],[430,590,120,310],[570,360,200,540],[800,500,150,400],[970,300,210,600],[1200,470,160,430],[1380,390,170,510]];
  bld.forEach(([x, y, w, h], i) => { g.fillStyle = 'rgba(8,20,36,0.62)'; g.fillRect(x, y, w, h); g.strokeStyle = 'rgba(255,255,255,0.18)'; g.lineWidth = 2; g.strokeRect(x, y, w, h);
    for (let yy = y + 30; yy < y + h - 20; yy += 46) for (let xx = x + 18; xx < x + w - 28; xx += 38) { g.fillStyle = (i * 7 + yy + xx) % 5 == 0 ? accent + 'cc' : 'rgba(255,255,255,0.12)'; g.fillRect(xx, yy, 18, 24); } });
  g.strokeStyle = accent; g.lineWidth = 7; g.beginPath(); g.moveTo(1070, 300); g.lineTo(1070, 40); g.stroke();      // crane mast
  g.lineWidth = 6; g.beginPath(); g.moveTo(880, 70); g.lineTo(1400, 70); g.stroke();                              // jib
  g.fillStyle = 'rgba(8,20,36,0.85)'; g.fillRect(0, 860, W, 40); g.fillStyle = accent; g.fillRect(0, 856, W, 6);
  if (motif) { g.strokeStyle = accent + 'aa'; g.lineWidth = 10; g.beginPath(); g.arc(260, 230, 120, 0, 7); g.stroke();
    g.fillStyle = '#fff'; g.font = 'bold 110px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(motif, 260, 238); }
  cv.toBlob(b => res(b), 'image/png');
});

// Staffbase News Central web part control. Properties MUST sit under webPartData (a flat control gives "Sorry, something went wrong").
// Easiest: add the web part once in the UI so SharePoint writes the real webPartId/properties, then re-save through this wrapper.
SW.newsCentral = (zoneIndex, props = {}) => {
  const iid = SW.guid(), wid = 'bf6f4729-6a96-495b-ac54-985e1043d541'; // News Central id as seen on this tenant; verify against the UI-added control
  return { position: { controlIndex: 1, sectionIndex: 1, zoneIndex, sectionFactor: 12, layoutIndex: 1 }, controlType: 3, id: iid, webPartId: wid, addedFromPersistedData: true,
    webPartData: { id: wid, instanceId: iid, title: 'News Central', description: 'Shows a list of Staffbase news.', audiences: [],
      serverProcessedContent: { htmlStrings: {}, searchablePlainTexts: {}, imageSources: {}, links: {} }, dataVersion: '1.0',
      properties: { backendType: 'german', newsType: 'channel', layoutType: 'list', enableAutoplay: true, showNavigationDots: true, showChannelName: true,
        showHeadline: true, showTeaserText: true, showLikesAndComments: true, numberOfPosts: 5, showTitle: true, ...props } } };
};
// Re-save an existing page after checkout (edits to a published page need checkoutpage first):
//   await SW.api('sitepages/pages(ID)/checkoutpage');
//   await SW.api('sitepages/pages(ID)/savepage', {__metadata:{type:'SP.Publishing.SitePage'}, CanvasContent1: JSON.stringify(arr)}, {'X-HTTP-Method':'MERGE','IF-Match':'*'});
