# Leftovers checklist: what to sweep, how, and what stays stuck

Run `scripts/audit_leftovers.py --terms '<old brands|old audience word|old cities>'` (read-only). It covers the rows marked API. Everything else needs a look in Studio. Finish with a written list of what is NOT done: the user would rather read a short honest list than find a LegacyHealth logo on stage.

| Surface | Sweep | Fix | Typical leftover |
|---|---|---|---|
| Channel and installation titles (all locales) | API | `POST /api/installations/<id>` with `config.localization.<locale>` (worked for en_US titles; not tried for de_DE or es_MX) | de_DE and es_MX titles still old ("LegacyHealth Nachrichten", "Vida en LegacyHealth") |
| Posts, every channel incl. space-only | API | rewrite (content-playbook) | 30 posts in 6 space-only channels were missed; "caregiver" in emoji-titled posts; Shorts |
| Pages (HTML + Page Designer) | API | scrub.py, stage, ask once, PUT | tile labels scrubbed, links still old |
| Installation descriptions (forms, pages, email folders) and es_MX/de_DE channel titles | audit "installation titles" | `apply_structure.py` rows with `descriptions` and extra locale `titles` | "Noticias de LegacyHealth", a form description naming the old clinic |
| Menu / navigation | API (read) | `/api/menu` answers GET and DELETE only (no PUT/POST). Desktop labels follow the installation titles (fix those with apply_structure). Menu nodes also carry a `shortTitle` (used by the mobile menu) that is NOT the installation config, has no API and is not exposed in the Studio menu editor for channel children | German and Spanish menu labels; mobile short labels with the old customer's name ("<Old> News") in 4 languages: say so, prefer desktop for menu walks |
| Profile tags (e.g. `grouptagcountry = oregon`) | audit "users" | `apply_users.py` profile merge | tag values from the old demo |
| Groups, spaces | API | `PUT /api/groups|spaces/<id>` | groups with an image: 400, rename in Studio ("Caregiver Stories") |
| Users (position, department, location, profile) | API | `PUT /api/users/<id>` | location of users not in the map |
| Emails, drafts and sent, templates | API | pikasso PUT, PATCH names | sent email titles and list thumbnails (409; delete only with the user's OK) |
| Media file names | API | move to an Archive collection (cookie API) | PriorCare_*.webp, pasthospital.png |
| Theme (colours, logo, Navigator icon, fonts) | theme_transform report | PUT theme | old Navigator icon (an MedTechCo icon), logo alt |
| Browser tab title | Studio | **No safe fix found.** Studio > Settings > Branding > App & Intranet > Main Page Title changes the tab text, but it ALSO prints the text in the desktop-app header and the navigation disappeared (tried and reverted 9 Dec 2026): leave it empty. The tab shows the branch `name` (try `POST /api/branch`, not tried) | tab shows the branch name ("SE Demo Env 2 - sbd-dm-abc"); say so in the guide |
| Launchpad | Studio | UI delete and add | non-customer apps (Workday, Slack, Jira...) |
| Journeys | Studio | step editor | Day 3/5/7/30 generic tips |
| Navigator identity, glossary, connectors | Studio | Edit, Save, remove and re-add | glossary term, native Workday connector |
| Autopilot automations | Studio | rebuild | old names, none after a GA switch |
| Forms | Studio | edit options | campus lists with old sites |
| File Manager collections and names | Studio or cookie API | rename, archive | collection named after another brand |
| Tasks | cookie API | archive, rewrite | old tasks, list names |
| Whitelabel logos (`config.whitelabelConfig.mailLogoURL`, `studioLoginLogoURL`) | `GET /api/branch` | Studio > Settings > Branding (Email, App and Intranet); write path unknown | default Staffbase "DEMO" tile in system emails and Studio sign-in |
| Studio > Settings > Branding (Colors, Fonts), AI Trust Hub > Organization Voice | Studio (opened, not edited on 2 Dec) | edit by hand | unknown old guidelines or colours: look at them |
| Navigator Helpers and Glossary tabs | Studio (opened, not edited) | edit by hand | old glossary terms ("new caregivers") |
| Shorts / video posts on Home | API (posts) + Studio | open each post: videos live in the editor, not in the text | previous customer's YouTube links and police thumbnails; the row stays empty until real clips are embedded (Studio > Embed from Web, once per locale tab) |
| AI Digest episodes (podcast plugin) | Studio | settings and context can be rewritten; old episodes can only be deleted with the user's yes | episodes titled with the old customer |
| Autopilot Activity Log | Studio | cannot be edited | lists deleted findings with their old headlines: never open it in the demo |
| Language coverage (who sees what) | `audit_locales.py` | add translations only where the demo needs them; drop old-world ones | a French or Spanish user sees English on every post without a translation |
| Analytics demo data | none | say "demo data, use the customer's numbers verbally" | |
| Autopilot inbox findings and the test comments behind them | Studio > Autopilot > Inbox; the comments on the test post | delete only with the user's OK | "older nurses", "4 West", a patient's clinical details: visible to every employee on the test post (35 comments on the Marketplace post in the NewCo run) | **After deleting, the Autopilot Activity Log still lists each deleted finding with its old headline and cannot be edited: keep it off screen.**
| File Manager "All Files" list | `POST /api/medialibrary/entries/all` (cookie) | delete only with the user's OK (archive first; check `referenceCount`) | 100+ old-brand files (NewHealth campaign graphics, a police signature SVG, hospital photos) still listed below the new uploads |
| AI Digest / AI Podcast plugin ("Ai Digest", Studio > Content > the plugin, Content and Episodes tabs) | Studio UI only; route `/studio/content/ai-podcast/<installation>` | settings editable; episodes only offer Delete (needs OK) | General AI Context text from the previous customer, podcast languages (add the demo's second language), Global Content Scope, and old PUBLISHED episodes named for earlier customers ("PastAuto Digest"), visible to every employee in the app. Fresh episode: `/draft` 3 steps (select posts, review scripts, generate), episodes are per-user from posts that user can read in the time window (today cannot be included, use 30 Days). Traps: the draft form keeps state across navigations (names double: delete your unpublished draft and redo), the Push checkbox is ON by default (untick, then verify `.checked` in JS; coordinate clicks miss). |
| Draft emails that look rebranded but are not | `GET /api/email-service/emails/<id>/contents/pikasso`, grep image URLs and `mediumId` | `PUT .../contents/pikasso` with `{"contents":..., "localesToDelete":[], "personalizationFallbacks":{}}` (null gives 400) | old wordmark as the header logo and a hospital or clinical hero photo with the NEW alt text. The list thumbnail follows the header logo. Sent emails stay (409); `PATCH` on email metadata rejected every content type. |
| Posts re-dated for a fresh feed | `PUT /api/posts/<id>` with `published` | approval channels (NewCo Today, Corporate News style) reject `published` with 400: those stay old, and API-created posts there cannot be published; post-level audiences only work on channels with post accessors enabled | after a re-date, grep body text for weekday and date strings (event dates go stale) |
| Navigator connectors | Studio > Navigator > Connectors (UI only) | deactivate/remove needs OK; removal path: Studio > Content > Navigator > Connectors > menu > Edit > Remove Connector > Remove (the menu itself only offers Edit and Deactivate) | mock tunnels (trycloudflare quick tunnels) die when the Mac sleeps or the tunnel stops; a dead one still lists with the old customer's name |
| Shorts posts (contentType `pictures`) and any post `video` object | `GET /api/posts/<id>` contents.<loc>.video and image URLs (grep youtube, ytimg, vimeo) | `PUT` contents.en_US video null + neutral `image` object; then the Shorts row is EMPTY until real clips exist | the previous customer's YouTube videos (title "POLICECO Border Enforcement") and police thumbnails sat on the Home Page Shorts row for 5 days; a text-only grep of post bodies never finds them |

## Added after the second rebrand on sbd-dm-abc (9 Dec 2026)
- **fr_FR and de_DE installation titles** held the old brand even after en_US and es_MX were fixed: audit every locale in `config.localization`, not just the demo's two languages.
- **Enumeration groups** (image groups / communities) cannot be renamed with `PUT /api/groups` (400 with images): rename in Studio > Users > Groups > group > Settings.
- **Unpublished drafts are not in `GET /api/channels/<id>/posts`**. To find a draft you forgot the id of, open the channel in Studio (Draft badge) and take the id from the URL, then `GET /api/posts/<id>` works for drafts.
- **Page images carry the previous customer's photos** even when the page text is clean (hero tiles, quote cards, a Thank-you card with the old logo baked into the picture). Open the staged page JSON, list the media hashes, view each image, regenerate the ones with a logo or uniform in them and patch the hash in the page JSON before staging.
- **Foreign-host scan for posts**: besides grepping text, list every URL in `contents.<locale>` (image, video, body `<img>`/`<iframe>`) whose host is not the instance or the customer's own CDN; it finds YouTube thumbnails and stock sites left from the last run.
- **Branding Custom CSS** (Studio > Settings > Branding > App & Intranet > Custom CSS) carried over from earlier demos (old comments such as a sector label, font imports, rules keyed to page ids). I did not audit it for old names: read it once and say so in the notes.
- **Sent-email titles stay**; **email drafts can only be renamed in the Email Designer** (the metadata `PATCH` is refused), so open each draft, rename, save.
- **Cannot be fixed without a yes:** archived Media Library files stay in All Files until deleted; old AI Digest episodes; old Autopilot inbox findings and the test comments behind them. List them in the guide's "needs your yes" section.

## Which script fixes what
`apply_structure.py` titles/spaces | `apply_posts.py` and helper-agent rewrites for posts | `apply_pages.py` pages | `apply_groups.py` and `apply_users.py` | `apply_emails.py` emails and templates (sent titles stay) | everything else by hand: `ui-recipes.md`.

## How to finish
1. Run the audit; fix everything the API can fix; re-run until only the known stuck rows remain.
2. Look at the intranet as each persona on phone width and desktop width.
3. Update `DEMO-GUIDE.md` (run of show mapped to the brief's questions, personas, what is live, what is not done, watch-outs from the brief, MCP recovery steps).
4. Save/refresh the memory note and list the exact leftovers.
5. Tell the user plainly what is not done and what was not verified (for example connectors never run as the personas).
- Top news hero images (newest 20 article posts) and Shorts videos: check the Home carousel and Global News (News menu > Global News; the /content/page/<id> URL stays blank). Source the customer's own photos (careers site CDN, YouTube channel stills), vet them on a contact sheet, never reuse another customer's stock. Older posts keep generic stock unless asked.
