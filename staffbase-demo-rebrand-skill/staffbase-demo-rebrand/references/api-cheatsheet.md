# Staffbase API cheatsheet for demo rebrands

Verified on sbd-dm-abc.staffbase.rocks, 30 Nov to 3 Dec 2026. Auth is `Authorization: Basic <token>` (an admin API token the user gives you; never print or store it).
Use `scripts/sbapi.py` (`call`, `paged`, `all_installations`, `list_emails`, `upload_media`). 204 or 200 means ok. A 4xx body names the problem; read it.

## Read everything first (snapshot.py does this)
| What | Call | Note |
|---|---|---|
| Branch (name, colours, customCSS, whitelabel logos) | `GET /api/branch` | write with `POST /api/branch` |
| Installations (channels, pages, forms, journeys, email folders) | `GET /api/installations?limit=100&offset=0` | **misses channels and pages that live only inside spaces** |
| Same title on several objects | `installation.pluginID` (news, page, email-folders, journeys, staffbase.forms ...) | a news channel, a page and an email folder can share one title: match on title AND plugin, or a short id |
| Space-only installations | `GET /api/spaces/<spaceId>/installations` | `sbapi.all_installations()` unions both. The 6 space-only channels (D&I, Company Values, Travelbase, Policy Update, Office News, Marketplace) were missed by the first NewHealth pass: 30 posts, 21 with old-brand text |
| Posts of a channel | `GET /api/channels/<id>/posts` | paged; may omit `data` when empty |
| Pages | `GET /api/pages` (each has `contentType`: `HTML` or `CONTENT_DOCUMENT` = Page Designer), `GET /api/pages/<id>` | rendered view of both kinds; branch/pages only for CONTENT_DOCUMENT |
| Page Designer source | `GET /api/branch/pages/<id>` | `contentDocuments` |
| Menu, spaces, groups, users, campaigns, media | `/api/menu`, `/api/spaces`, `/api/groups`, `/api/users`, `/api/campaigns`, `/api/media` | paged except menu |
| Profile fields | `GET /api/branch/profilefields` (schema) or `/api/profiles/fields` | `/api/profilefields` is 404 |
| Themes | `GET /api/theming/themes`, `/<id>` | |
| Emails | **`POST /api/email-service/emails/search {"type":"draft"|"sent","limit":100}`** | no GET list; `type` is a required discriminator; result `{data,next,totalItems}` |
| Email folders | `GET /api/email-service/folders/<folderId>` | folder ids = installations with pluginID `email-folders` |
| Email templates | `GET /api/email-service/templates?limit=50` | |

## Write (what worked, with the trap)
| Surface | Call | Trap |
|---|---|---|
| Theme | `PUT /api/theming/themes/<id>` body = desktopTheme, emailTheme, globalTheme, name, enabled | `Content-Type: application/vnd.staffbase.theming.themes.theme+json` or it is rejected. 204 |
| Media upload | `POST /api/media` multipart field `file` | result is token-owned and not shown in File Manager. URL: `/api/media/secure/external/v2/image/upload/<externalId>.png` (`/t_preview/` for small) |
| Channel title / settings | `POST /api/installations/<id>` | `PUT` is 405. `postLevelTargetingEnabled` is a top-level key. Channel audience (`typedAccessorIds`) cannot be set here. Titles per locale in `config.localization.<locale>.title`: de_DE, es_MX titles hold the old brand too |
| Remove a locale from a post | `PUT /api/posts/<id>` `{"contents": {"de_DE": null}}` | works (200): use it when old translations describe the previous customer. A locale can also be added by sending its dict (fr_FR) |
| Update post | `PUT /api/posts/<id>` `{"published":..., "contents":{"en_US":{title,teaser,content}}}` | only send changed locales. **Never move `published` into the future** (hides the post). HTML in bodies: rendering tested 9 Dec: h2/h3, p, em/u/strong, a, ul/ol, blockquote, hr, table (td only; th and figcaption are stripped), div/span/p inline styles (background, border-left, colour, size, align), img (width="100%", Cloudinary crop in the URL). Approval channel: `published` PUT = 400; republish only in Studio (Unpublish, then Publish with Push and Email switched OFF) |
| Create post | `POST /api/channels/<id>/posts` `{"published":"2026-12-02T12:40:00Z","notificationChannels":[],"contents":{"en_US":{title,teaser,content,image}}}` | `notificationChannels: []` = no push or email. `image` = object copied from an existing post's `contents.en_US.image`. Channel that requires approval: post becomes a **Draft** and `published` cannot be forced (400) |
| Per-post targeting | `PUT /api/posts/<id>` `{"typedAccessorIds":{"groupIds":[<id>],"branchAccess":false}}` | channel needs `postLevelTargetingEnabled` first |
| HTML page | `PUT /api/pages/<id>` title, description, content per locale | |
| Page Designer page | `PUT /api/branch/pages/<id>` `{"contentDocuments": ...}` | **goes live immediately**, no publish step. The permission classifier blocks the first page write until the user approves in chat. Confirm first (standing rule) |
| Space | `PUT /api/spaces/<id>` | name, description, admins |
| Group | `PUT /api/groups/<id>` name, config, conditions | 400 for groups that have an image (rename in Studio). `GET /api/groups/<id>` works for conditional groups the list hides. **Never guess ids**: the system group `__Admins: ...` was overwritten once |
| User | `PUT /api/users/<id>` location, position, department, `profile:{...}` (merged), `branchRole` | `.example` email addresses are rejected (400). Reader role = `{"branchRole":"WeBranchReaderRole"}`. Region tag `profile.grouptagregion`, `profile.workertype` drive conditional groups |
| Email contents | `PUT /api/email-service/emails/<id>/contents/pikasso` `{"contents":...,"localesToDelete":[],"personalizationFallbacks":{}}` | 204. Template body is `{"content":...}` |
| Email title / thumbnail | `PATCH /api/email-service/emails/<id>` | **sent emails return 409**: their titles and list thumbnails cannot change (only deleting fixes it, which needs the user's OK) |
| Template rename | `PATCH /api/email-service/templates/<id>` `{"name":...}` | |

## Cookie-session calls (token returns 403 or has no route)
Needs the page's session: `credentials:'include'` plus `x-csrf-token` = `csrfToken` from `GET /auth/discover` (that JSON also holds an `apitoken`: never print it). Run from a signed-in Studio or intranet tab with the browser tools.
- **Comments** `POST /api/posts/<id>/comments {"text":...}` (201). The API token gets 403.
- **Media library / File Manager** also needs the header `staffbase-app` (capture it by wrapping fetch and XHR in the page, see ui-recipes.md). Add files: `POST /api/medialibrary/collections/<id>/entries {"entries":[mediaIds]}`; remove: `POST .../entries/delete {"entries":[...]}` (204); rename: `PUT /api/medialibrary/collections/<id>` with the full object (name, accessorIds, adminIds, mediumCount, searchable). `DELETE` and `PATCH` are not allowed.
- **Tasks plugin**: see memory `staffbase-tasks-plugin` (CSRF trap).

## Swap a post's hero image with a new photo (9 Dec)
`sbapi.upload_media(path)` returns `externalId`. Take the post's existing `contents.<locale>.image` object, replace the old external id in every variant URL with the new one and update `original` (and `original_scaled`) width and height, then `PUT /api/posts/<id> {"contents": {"en_US": {...full locale with new image}}}`. Works on approval-channel posts too (contents only, `published` is untouched, no notification). Posts whose es_MX has no `image` fall back in the feed. Photos inside the body are plain `<img src=".../api/media/secure/external/v2/image/upload/c_fill,g_faces:center,h_380,w_1200/<externalId>.jpg">`: replace the id in `content`. For banner crops use faces or wide shots, a tight group photo loses the heads. Small sources (387 px) upscale soft: fine for feed thumbnails, not for heroes. Scripts in the NewCo workspace: `_work/images_refresh.py`.

## No API found (use Studio UI)
Launchpad (GET only), journey steps, Navigator Identity profile and glossary, Autopilot, email folder settings, group rule editing for some groups, Navigator connectors, branch name shown in the browser tab.

**Drafts for live notifications (verified 4 Dec 2026):** `POST /api/channels/<id>/posts` with NO `published` key and `notificationChannels: []` saves a draft (`published` and `planned` both null). Add the audience and push afterwards with `PUT /api/posts/<id> {"typedAccessorIds": {"groupIds": [...], "branchAccess": false}}` and `{"notificationChannels": ["push"]}` (values seen: `push`, `email`); the post stays a draft until someone presses Publish in Studio, which is what fires the notification. Never create the post with notifications already on, in case it publishes at once.
