# Studio UI recipes (the parts with no API)

Cookie-session API snippets (CSRF token, header capture, media collections, comments, Tasks) are ready to paste in `scripts/chrome/`. Drive Studio with the claude-in-chrome tools in the user's signed-in Chrome. Load them first with ToolSearch (one call, several tools). Never type passwords; if Studio asks to sign in, stop and ask.

## Browser automation quirks
- The JS tool blocks any output containing URLs or `key=value` pairs ("Cookie/query string data"). Return counts, ids and short labels instead.
- An async IIFE returns `{}`. Use top-level `await` in the tool expression.
- `wait` is capped at 10 seconds; `file_upload` only reads files inside the folders the session may read (scratchpad, working directory, added directories such as the customer workspace); anything else is refused, so copy the files there first.
- A tab the user already has open (e.g. a channel in another tenant) is not in the claude-in-chrome tab group, and `mcp__Control_Chrome__*` can list tabs but fails to read or run JS ("Chrome is not running"). Create a tab with `tabs_context_mcp {createIfEmpty:true}` and `navigate` it to the same URL: it shares the user's sign-in. Close that tab at the end.
- Employee-app routes: News menu entries open `/content/news/<pageId>` (Global News). `/content/page/<pageId>` for the same id stays blank, so use the menu or the news route.
- `read_network_requests` may only show analytics (Pendo). To discover an endpoint, reload the page with tracking on, then act.
- Click coordinates come from the screenshot frame; convert CSS px with frameWidth/innerWidth. `scrollIntoView({block:'center'})` before clicking.
- Capture the `staffbase-app` header for media-library calls (pattern): before navigating inside the SPA, wrap `window.fetch` and `XMLHttpRequest.prototype.setRequestHeader` to remember any header named `staffbase-app` and `x-csrf-token`, trigger one library action in the UI, then reuse them in your own `fetch(..., {credentials:'include', headers})`.
- Posting a test comment: `fetch('/api/posts/<id>/comments',{method:'POST',credentials:'include',headers:{'Content-Type':'application/json','x-csrf-token':csrf},body:JSON.stringify({text})})` (201).

## Launchpad (UI route `/admin/launchpad`, opened from the grid icon in the header)
No write API (tried 2 Dec 2026, cookie session plus csrf): `GET /api/launchpad/apps` works and returns `{data:[{id, content:{en_US:{title,description}}, url, image,...}]}`; `POST /api/launchpad/apps`, `PUT`, `/apps/new` and `DELETE /api/launchpad/apps/<id>` all answer 405 "Allowed methods are: GET,OPTIONS", `/api/launchpad/app` is 404. Use the GET to list what exists, then the UI.
- Delete unwanted apps in the UI (kept: M365 set, ITSM, time, HR).
- "Add New App": fields App Title, Description, Target URL and an icon file input. Per app: `find` "file input for app icon" (returns a ref), `file_upload` one square PNG from the scratchpad, fill the three text fields, Save. Generate the tiles with PIL per customer system (HR/pay, expenses, policies, Citrix/Epic ...). 11 removed and 5 added took about 20 minutes: batch the actions in `browser_batch`.

## Journeys (onboarding)
Rename the journey in the list. A step editor is TinyMCE inside a same-origin iframe: `document.querySelector('iframe.border-gray-300').contentWindow.tinymce.editors[0].setContent(html)` then Save. Only the Welcome step was rewritten; later steps (Day 3/5/7/30) are generic Staffbase tips: say "show the structure, not the copy" or rewrite them too.

## Navigator (the AI assistant)
- Studio > Navigator > Identity: "Organization and Audience Profile" is free text. Edit (confirm dialog), rewrite for the customer, Save. The glossary has old terms (e.g. "new caregivers") to fix too.
- Connectors: Custom MCP > Add MCP (name + URL). A connector URL cannot be edited: **remove + re-add** when a tunnel URL changes (Edit > Remove Connector). Mock servers and prompts: see the `demo-mcp-builder` skill. Each presenter connects once per user (Connect > persona tile) and starts a NEW conversation; prompts must name the system.
- Native Workday or Microsoft agents connectors may still be active and clash with the customer's stack (Oracle instead of Workday): remove or disable them.
- The Connect popup did not open under automation: connectors were never tested as the personas. Ask the user to do one live pass.

## Autopilot (GA UI, /studio/autopilot/automations)
- Create Automation > trigger card (Comment created, or Post published; Page published is "coming soon") > Continue > Title, Instruction (plain language, 2000 chars, English or German), Monitored Areas, Notifications, Admins, On behalf of > Save automation (active at once; only content created afterwards is reviewed).
- There is no hide action in GA: every automation only flags to the inbox ("Hide for Moderation" and "Mark as reviewed" are inbox actions).
- Vague instructions catch nothing ("Discriminatory Comments" caught nothing until rewritten with explicit examples). "Women are too emotional to be nurses" is missed by every rule.
- Test fast: post comments with the fetch above on a low-profile post; findings appear in about a minute. Include a benign control comment.
- The old POC builder (/studio/autopilot-poc) had Hide actions; the GA UI replaced it and its automations disappeared. Rebuild after any Autopilot update.
- Coordinates in a 1364-wide frame: Comment card (580,280), Post card (785,283), Continue (784,382), Save (1290,77). Re-measure; they drift.
- **Start from what is already there (NewCo run, 8 Dec 2026).** The instance still held 9 automations written for the previous (healthcare) demo. Edit them in place instead of deleting: card "..." > Edit, or open `/studio/autopilot/automations/<id>` (the ids are in `a[href*="automations/"]` on the list; the JS tool blocks printing them, so click the card). Read the old text with `document.querySelector('input').value` and `document.querySelector('textarea').value` and grep it for the old industry (patient, nurse, UKG, "Security Services"). Then triple-click the title, type, click the instruction box, `cmd+a`, type, click Save Changes (top right). The list order changes after saves (most recently saved first).
- Tighten overlapping rules: a "pay stub is missing" comment tripped both the HR/pay rule and the IT outage rule until the outage rule said "do not flag missing or incorrect pay data".
- A Language Mismatch automation will flag your own bilingual greetings ("Welcome, and bienvenidos."). Fix the post text, not the rule.
- **Old inbox findings and old test comments survive a rebrand.** Findings keep their old headlines ("older nurses", "4 West") and the test comments from the last demo are still on the test post for every employee to read. Both need the user's OK to delete (inbox trash icon, comment "..." menu). Use a post whose topic fits (a security alert post) for the new test comments, and tell the user which comments are test artifacts.
- **Deleting them by API (NewCo run, 9 Dec 2026, after the user's yes).** Cookie session with `x-csrf-token` (the API token gets 403 on comments). Comments: `GET /api/posts/<id>/comments` (page it), `DELETE /api/comments/<id>` (204; the route is in each comment's `links`). Inbox: `GET /api/autopilot/inbox` (`entries`, `nextCursor`, 20 per page), `DELETE /api/autopilot/inbox/<id>` (204). List and show the user the headlines first; delete only the old-brand ones and keep the new test findings.
- **Autopilot > Activity Log is an audit trail and cannot be edited.** Every inbox delete adds an "Inbox entry deleted" line that repeats the old headline ("older nurses ..."). Tell the user not to open that tab in the demo.

## Email Designer
Full recipe in memory `staffbase-email-designer-recipe`. API route is much faster: write pikasso JSON with `scripts/email_blocks.py` (see api-cheatsheet). Fix the template logo link and alt (a gallery tile shipped with a "InsureCo" alt and link). Image picker search matches file names only: zoom every photo (an MedTechCo logo was on scrubs, a "LegacyHealth Hospital" sign on an entrance photo).

## File Manager
Library vs embedded media and the collection layout: memory `staffbase-file-manager-collections`. Generate brand assets with PIL and ffmpeg (campaign PNGs, brand-kit card, 3 mp4 loops, 3 PDFs, logo variants), upload all in one `file_upload` call (24 files), then add to collections via the cookie-session API. Move old-brand files to an Archive collection instead of deleting.
- **Generator to copy:** `scripts/fm_assets_example.py` (the NewCo version: 7 campaign graphics, brand-kit card, 4 flat illustrations, 3 loops, 3 PDFs, newsletter header, logos). Swap the palette, topics and logo path; fonts: macOS `DIN Condensed Bold` (headline stand-in) and `Avenir Next.ttc` (index 7 regular, 2 demi bold). View a contact sheet before uploading (a tagline ran off a 600 px thumbnail).
- **Cookie API without the `staffbase-app` header (8 Dec 2026):** with only `x-csrf-token` (from `/auth/discover`) these worked: `GET /api/medialibrary/collections/all?limit=100` (`entries[]`, `cursor`), `GET .../collections/<id>/entries?limit=100` (paged by `cursor`), `POST /api/medialibrary/entries/all?limit=100[&cursor=]` with body `{}` (all library files: `id, fileName, referenceCount, type`), `POST .../collections/<id>/entries {entries:[ids]}` (200), `POST .../entries/delete` (204), `PUT .../collections/<id>` with the collection object minus `createdAt/updatedAt` (rename, 200). The header-capture hook captured nothing in the SPA, so skip it and try this first. Re-fetch `/auth/discover` after every page navigation: `window` variables are lost.
- **Opening a collection:** a single click only selects the card and shows a "Remove Collection" button at the bottom, so do not click near it. Double-click the card, or navigate to `/studio/filemanager/collections/<id>`.
- **All Files is a flat list sorted by "Newest Updates".** Uploading the new set puts it first, but every old-brand file stays further down. Archive collections do not hide them: only deleting does (needs the user's OK; `referenceCount` is 0 for unused files, check it first).
- Rename collections named after the old brand ("Canva Sync | NewHealth Brand Kit") and re-purpose a collection whose theme is the old industry ("Clinical and Care Teams" became "Operations and Support Teams"); an empty collection looks sloppy and collections cannot be deleted by API.
- **Organize archived files instead of deleting them (user's call, 9 Dec 2026).** If the user wants the old-brand files kept, group them by asset type, not by customer: `POST /api/medialibrary/collections` with `{name, accessorIds, adminIds, searchable}` (200, returns the new collection; copy the access lists from the Archive collection so the new ones are restricted too), then `POST .../collections/<id>/entries {entries:[ids]}`. Collection titles are visible to every Studio user, so use "Archive | Legacy Photos", never "Archive | LegacyHealth". Add only; leave the main Archive intact.

## Forms, Tasks
Forms plugin quirks (Publish trap, option entry): memory `staffbase-forms-plugin`. Tasks (assign to the two personas, archive leftover tasks, rename lists): memory `staffbase-tasks-plugin`. Update the Flu Shot form campus list by hand (not covered by the API).
- **Tasks: rewrite in place, no deletes needed (8 Dec 2026).** With the CSRF header from the intranet/Studio page: `PATCH /api/tasks/<id>/task/<taskId>` with `{title, description, startDate, priority}` (200, assignees untouched), and rename a list with `PUT /api/tasks/<id>/lists/<listId>` with `{name, color}` (200; `PATCH` is 405, and a PUT without the right `color` changes the colour). Set `startDate` to the day before the demo so the tasks show in Today. Check the leftover lists first: the last demo's tasks were healthcare-themed and assigned to the same two persona ids.

## Studio URL map (what I actually opened, 12 Nov to 2 Dec 2026)
| Area | Path |
|---|---|
| Page Designer editor | `/studio/content/page/<id>/edit` (41 visits) |
| Email Designer | `/studio/email/<id>/editor`, `/preview`, `/summary`; lists `/studio/email/hub/drafts`, `/hub/sent`, `/studio/email/templates`, `/studio/email/folders`, `/studio/email/overview` |
| News post, journey, link, forms | `/studio/content/news/<id>`, `/studio/content/journeys/<id>` (+ `/posts/<stepId>`), `/studio/content/link/<id>`, `/studio/content/staffbase.forms` |
| Navigator | `/studio/content/navigator` (tabs Identity, Helpers, Glossary), `/studio/content/ai-assistant` (connectors) |
| Autopilot | `/studio/autopilot/inbox`, `/studio/autopilot/automations` (old POC: `/studio/autopilot-poc/agents`) |
| Users and groups | `/studio/users/groups`, `/groups/create`, `/groups/<id>` |
| Spaces | `/studio/settings/customization/spaces`, `/spaces/create` |
| Branding | `/studio/settings/branding/colors`, `/fonts`, `/email`, `/app-and-intranet` |
| AI Trust Hub | `/studio/settings/ai-trust-hub/organization-voice` |
| Files | `/studio/filemanager/files`, `/studio/files` |
| Launchpad | `/admin/launchpad` |
| Employee side (comments, persona checks) | `/openlink/content/news/article/<id>`, `/openlink/content/page/<id>`, `/content/tasks/<id>` |

## Groups and spaces in the UI (no API for these parts)
- **Group rule**: Studio > Users > Groups > the group > Settings tab > the rule's tag value picker (a profile-field condition such as region = york-hospital) > Save. Used on 2 Dec to rename the Montana group to York Hospital and re-point its rule. Manual group members: `PATCH /api/groups/<id>/members` returns 415, so use Add members in the UI.
- **New space**: Settings > Customization > Spaces > Create Space. Audience: choose "Based on conditions", "Adds an inclusion condition", open the condition field dropdown, search for the group (a conditional group is the clean audience). Admins via the member picker (focus it and wait for the list). Space deletion also works in the UI.
- Updating an existing space is `PUT /api/spaces/<id>`; only creation needs the UI.

## Page Designer in the UI (fallback only: the API route is faster)
Editor at `/studio/content/page/<id>/edit`. Pencil icon next to the page title renames; click a block once to activate it, then edit its text; a Settings tab holds page options; Elements and Actions panels hold the icon buttons; **Update publishes at once** (12 pages went live this way on 30 Nov, which is why the standing "ask first" rule exists). Use `find` to locate text blocks containing old-brand words instead of scrolling. The API route (`PUT /api/branch/pages/<id>`) replaced this for the NewHealth run.

## Chrome efficiency patterns (about 990 Chrome tool calls, 3,957 actions, 3,190 of them on the LegacyHealth build day)
- Put several actions in one `browser_batch` call (navigate, wait, click, screenshot): 691 batched calls carried most of the work. Keep a wait of 1 to 2 s after menus that animate.
- `computer` actions seen: left_click 1053, wait 879, screenshot 554, type 312, key 189, scroll 81, zoom 62. Use `zoom` on photos and tile pickers before ticking (picker tiles reorder between opens). Add an `action_summary` to clicks and types: it is readable later.
- `javascript_tool` uses `action: javascript_exec` with `text`; top-level `await` works, async IIFEs return `{}`. Verification reads (`document.body.innerText` includes-checks against an expected-strings list) beat screenshots for "is the old brand gone".
- Upload: `find` the `input[type=file]` ref, then `file_upload` (multiple files in one call: 7, 24, 28, 38 were used); one icon per call for Launchpad apps.
- Discover an endpoint: reload the page with `read_network_requests` tracking on, then act; filter by `/api/` or a draft id. This is how the email and template endpoints were found.
- Nothing in Navigator or the employee app was ever run as Maria or David (the Connect popup did not open under automation, and the comments were posted as the admin account). Plan one manual pass for that.

## Opened but not edited in the NewHealth run (check them next time)
Studio > Settings > Branding Colors, Fonts, Email and App and Intranet; AI Trust Hub > Organization Voice (the Add Guidelines menu was opened only); Navigator Helpers and Glossary tabs. `whitelabelConfig` email and Studio-login logos are still the default Staffbase "DEMO" tile.

## AI Digest (AI Podcast plugin) and draft-email swaps (NewCo run, 9 Dec)
- AI Digest: Studio > Content > the "Ai Digest" plugin (installation id from `/api/installations`; route `/studio/content/ai-podcast/<id>`; tabs Content / Episodes). Settings: voice, podcast languages, posts per episode, General AI Context, Global Content Scope, priority/excluded channels. Fresh episode: Content > `/draft`: Review Post Selection (time frame 7/30 days, this week/month: today cannot be included) > Review Scripts (per-user script preview) > Complete Generation > Publish (a confirm dialog; the Push Notification checkbox is ON by default: untick it with JS `.click()` and check `.checked` is false). The draft persists between navigations: if a name field shows the title twice, cancel, delete the unpublished draft in Episodes and start again. Episodes are personal: each employee's digest is made from the posts that employee can read, so check both personas.
- Draft emails: swap logo and photos in `contents/pikasso` JSON, not in the designer: logo `content.src` + `mediumId`, photos `content.src` (+ alt). Keep the transformation prefix in the URL (`c_limit,w_1200/`). `personalizationFallbacks` must be `{}`. Verify by curl -L with the token on stdin and by the Studio email Summary preview.
- Browser tool tip: `browser_batch` items take `computer`, `navigate`, `javascript_tool`, `find`, `get_page_text`; `wait` max 10 s per call; close the tabs you opened at the end.

## Add a YouTube video to a Shorts post (Studio, 9 Dec)
Shorts channel posts have contentType `pictures`: Studio > News > Shorts > open post (`/admin/plugin/news/<channelId>/<postId>/edit`), editor "Edit Picture" has only Gallery Image/Video and Description. Choose from > Embed from Web > paste the YouTube watch link > Save (the dialog's Save button moves down after the URL is typed, click it where it now is). Every locale tab (en_US, es_MX) needs its own video or Save says "Please enter image or video". The post then holds a `video` object {title, duration, url, format, height, width, publicId, thumbnail{url,height,width}}, and the Home Page Shorts row shows the YouTube thumbnail with the post title. A company's own videos: `https://www.youtube.com/feeds/videos.xml?channel_id=<UC...>` lists ids and titles without an API key; maxres thumbnail at `https://i.ytimg.com/vi/<id>/maxresdefault.jpg`.

## Copy posts into another tenant without a token (9 Dec)
When the target is a different Staffbase tenant that only has the user's signed-in Chrome: open its Studio channel page, get `csrfToken` from `/auth/discover`, inject `<input type=file id=...>` with JS, attach local images with the file_upload tool (paths must be in a folder the session can read, e.g. the workspace), then in page JS `POST /api/media` with FormData, build `image` from an existing post's image object of that tenant, and `POST /api/channels/<id>/posts` (no `published` key, `notificationChannels: []` = draft). Check the tenant's `availableLocales` first (copy the default locale and the channel's own locale, drop languages it lacks), rewrite image hosts and ids in the body, and strip links that point back to the source tenant. Drafts show in the channel list and render for admins in the employee view. Publish only on the user's yes, with push and email off (some channels default both on). The JS tool blocks output that contains `key=value` or URLs: return ` | ` separated words.

## Resend push for an existing post (Studio, 9 Dec)
Post editor > Publish tab > Send again > Resend Notification: Send to (not visited / all users in this channel), Send as Push and/or Email (check Email is unticked), Notification Text per language, Send Now. Re-sends without touching content or date; a way to test push on a phone without using the unpublished live-push drafts.

## Republish a post in an approval channel (Studio, 9 Dec)
Studio > Content > News > channel > open the post: right panel Publish tab shows Publication time, Send again, Unpublish. `Send again` only resends notifications (dialog "Resend Notification"), the date stays. To move a post to the top of the feed: Unpublish (confirm; it warns approval is needed again), reopen the draft, switch Push and Email OFF (both default ON; verify with `[role=switch]` aria-checked), Publish, confirm. An approver who is also the editor publishes directly. Channel approval setting: channel gear > Publishing Settings > Set Blocking Approvals (Approval Required switch, approver users or groups); read it, do not change it. Employee-app URL for a post: /openlink/content/news/article/<id> (drafts render for admins too, handy for testing HTML on a throwaway draft).
