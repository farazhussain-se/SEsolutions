# SharePoint news pages + Staffbase News Central: demo setup recipe

Generic recipe and helper scripts for building a designed SharePoint news demo, putting the Staffbase **News Central** web part on a landing page, and copying a Staffbase news channel between two instances. Written from a real build; "verified" means seen working, "not verified" means not.

No credentials are used anywhere. Everything runs in a signed-in browser tab with the user's own session.

## Contents
- `scripts/sp-helpers.js`: SharePoint REST helpers (create/save/promote/publish pages, upload to SiteAssets, canvas JSON, hero band, canvas-drawn banner, News Central control).
- `scripts/studio-copy-sender.js` and `scripts/studio-copy-receiver.js`: two-tab copier for Staffbase Studio posts.

## 1. SharePoint design principles that held up
- A modern page is zones with 1-3 columns (factors 12, 8+4, 4+4+4). Avoid full-width text; put a wide text column beside a narrow support column.
- Use zone backgrounds as bands: hero band, plain body, light-grey stat tiles, dark closing band.
- A news post is a Site Page promoted to news, so it appears in News web parts and the home News feed.
- Template-gallery pages carry ~20 sample web parts each; retyping them by clicking is slow. Use the pages REST API instead.

## 2. Create pages through the REST API (verified)
Run in a signed-in tab on the site (cookie plus request digest).
1. `POST /_api/contextinfo` gives `FormDigestValue` for every write.
2. Upload banners/logo with `POST /_api/web/GetFolderByServerRelativeUrl('<site>/SiteAssets')/Files/add(url='x.png',overwrite=true)`; use the returned URL for `BannerImageUrl` and `<img src>`.
3. `POST /_api/sitepages/pages` with `{__metadata:{type:'SP.Publishing.SitePage'}, PageLayoutType:'Article', Title, Name:'File.aspx'}` returns `d.Id`.
4. `POST /_api/sitepages/pages(<id>)/savepage` with headers `X-HTTP-Method: MERGE`, `IF-Match: *`, body `{Title, Description, BannerImageUrl, CanvasContent1}`.
5. News only: `POST …/promotetonews`, then `POST …/publish`. Landing pages skip `promotetonews`.
6. Editing an existing page: `…/checkoutpage`, then `savepage`, then `publish`.
7. Remove test pages: `POST /_api/web/lists/getbytitle('Site Pages')/items(<id>)/recycle` (reversible).

`CanvasContent1` is a JSON string: one object per text control (`controlType:4`, `innerHTML`, `position`), `emphasis:{zoneEmphasis:n}`, and a final `pageSettingsSlice`. `SW.canvas(zones)` builds it.

### Tenant quirks found
- No title area rendered on the API-created pages: put title, topic tag, byline and banner inside the canvas as a hero zone.
- `zoneEmphasis` 2 renders light grey, 3 renders dark blue, 4 does not render.
- The SharePoint editor strips inline `<img>` when you save from the UI; re-apply via the API afterwards.
- API-created pages have no real author/date, so feed cards can show a placeholder author line. Not fixed.
- Derive brand colours from the customer logo (sample it on a canvas), build banners with `SW.banner(c1, c2, accent)` and put the logo on a white rounded card.
- Sample content (names, figures) is invented; say so and swap in real facts before presenting as fact.

## 3. Staffbase News Central web part
Three pieces exist: News Sync (SharePoint to a Staffbase channel), the News web part (Staffbase to SharePoint), and News Central (part of Staffbase 365: install the app, add the web part, Entra ID sign-on, authoring from inside SharePoint). Staffbase's connector setup docs could not be read, so sign-on and instance linking below are **not verified**.
1. Install the app on the site: Site contents, Add an app (`/_layouts/15/addanapp.aspx`), add "Staffbase 365 News Central". Without it the web part toolbox search is empty. It is a site change: get the owner's OK.
2. Add the web part once in the UI (Edit page, +, search "News Central"; results load slowly). SharePoint then writes the real `webPartId` and properties.
3. If building the page by API, wrap the control as `SW.newsCentral()` does. **Properties must sit under `webPartData`**; a flat control shows "Sorry, something went wrong". Defaults seen: `backendType:'german'`, `newsType:'channel'`, `layoutType:'list'`, `numberOfPosts:5`.
4. Connect it: Edit, pencil on the web part, pick the Staffbase instance and channel, sign in with the Entra account. This needs the user's own credentials. Not done in the build.
5. Publish the page and add it to navigation.

## 4. Copy a Staffbase channel between instances in the browser (verified)
Why `postMessage`: curl on authenticated media was denied, Chrome allows one automatic download, a local HTTP receiver hung, and the browser-automation JS tool blocks output that contains URLs.
1. Open the destination Studio tab, then `window.open` the source article from it so the source has `window.opener`. In the destination: `window.__inbox={}; addEventListener('message',e=>{if(e.data&&e.data.swn)__inbox[e.data.name]=e.data.payload})`.
2. In the source article's `/edit` tab run `SWNSEND('p2')`: it sends title, teaser, TinyMCE HTML, hero Blob and inline image Blobs.
3. In the destination "Create post" page: `SWNDEST.setVal` for title and teaser, `await SWNDEST.body(pl)`, `await SWNDEST.hero(pl.hero)`.
4. Switch Push and Email OFF (they default ON), confirm the button reads plain "Publish Now", publish. Create oldest-first so feed order matches.

Gotchas:
- The hero is a CSS `background-image` on `.ds-file-upload__preview` (hash in the URL). The first `<img>` on the page is the author avatar.
- The TinyMCE upload handler never returns a URL; a synthetic `paste` event with a File works, then read the hosted `src` back.
- Fields are React-controlled: use the native value setter plus `input`/`change` events.
- Hero dropzone: delete the current image, then dispatch `dragenter`/`dragover`/`drop` with a `DataTransfer`.
- Each JS-tool call times out at 45 s and output with URLs or `=` pairs is blocked: return counts only. Do not re-encode output to get around the block.
- Plugin widgets (survey, form) reference installations that exist only in the source instance and break in the destination. Decide up front: remove, rebuild, or leave the post as a draft.
- Not copied by this method: author, Important / To Acknowledge flags, language tag. Check them against the originals.

## 5. Repeat for another customer
1. Confirm the SharePoint site and the Staffbase instance/channel.
2. Get a logo, derive colours, build banners, upload to SiteAssets.
3. Write five posts as zone specs (hero, banner, stat tiles, two-column body, closing band) and run `SW.post` for each.
4. Install News Central (ask first), build the landing page, add the web part, hand the sign-in step to the user.
5. Mirror a Staffbase channel with section 4 if needed.
6. Keep drafts as drafts until told to publish; Push/Email off for copies.
