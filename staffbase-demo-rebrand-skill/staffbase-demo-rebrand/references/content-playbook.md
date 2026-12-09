# Content, personas and targeting playbook

## 1. Write the world before any content
Fill `templates/WORLD.template.md` into `~/demo-mocks/<slug>/WORLD.md`. Every helper agent reads it. It fixes: the audience word (team members vs caregivers), sites, time zone, today's date and the next weeks' weekdays (so no stale dates), public facts only, the do-not-mention list (previous customers, vendor, "demo", "illustrative", real people), sector rules (PHI), voice, personas.
Brand extraction from the public site: read the CSS for hex colours and fonts, take the header logo SVG, convert to PNG (navy and white) and a square icon with PIL. Licensed fonts are not available: use a Google Font of similar feel and say so.

## 2. Posts: rewrite, do not scrub
Mechanical word swaps leave nonsense ("PriorCare" became "NewHealth" inside stories about Minnesota). Posts are editorial: rewrite them.
1. `snapshot.py` first. Build `in_S1..S4.json` (about 21 posts each: id, channel, title, teaser, content) from snapshot posts across ALL channels, including space-only ones (`sbapi.all_installations()`).
2. Spawn 4 helper agents in parallel (one message, 4 Agent calls), each given WORLD.md, a short BRIEF (keep topic and structure, 210-290 words, teaser 10-35 words, only p/strong/ul/li, local cities and systems, no names, keep titles close so the image still fits) and its `in_Sn.json`, writing `out_Sn.json` as `{postId: {title, teaser, content}}`.
3. `validate_posts.py --bad '<old brands|demo|illustrative>' out_S*.json`. Fix flagged posts, re-run. Short-form channels (Shorts, Social Wall, shoutouts) are legitimately 30-60 words: batch them separately and pass `--words 30 120`.
4. Spot-read five posts, then `apply_posts.py ... --go`. Non-English locales get the rule scrubber. Do not shift dates into the future.
5. Audit with `audit_leftovers.py`; the first NewHealth pass skipped 30 posts in space-only channels and left PriorCare text in 21 English posts.
Time budget seen: 85 posts rewritten and applied in about 20 minutes with 4 agents.

## 3. Everything else: rules plus targeted rewrites
- `scrub.py` (edit RULES and BAD) for pages, Page Designer docs, emails, templates, groups, spaces. Stage the result first (`pages_staged/`), produce a readable diff (`STAGED-PAGES.md`), ask once, then publish. Home tile labels got scrubbed but their links still point at old pages: decide with the user.
- Page Designer: scrub text leaves only (walk() over strings, skip URLs, ids and hex colours).
- Photos: zoom every image you reuse. Other brands hide in logos on scrubs, signs, lanyards. Swap images from other posts or neutral stock in the library.
- Emails: logo swap, text scrub, "Navigator" renamed to the customer's AI term, sent emails keep old titles (409), folder renamed and re-audienced.

## 4. People, audiences, targeting (the brief's "biggest contrast")
- Pick two personas that show the contrast the brief names (frontline mobile nurse vs desk-based analyst). Set `location`, `position`, `department`, `profile.grouptagregion`, `profile.workertype`; Reader role for the desk persona. Keep passwords out of notes.
- Groups drive audiences: conditional groups on those profile tags, e.g. `grouptagregion = york-hospital`, `workertype = frontline`. Rename and re-point existing groups with `PUT /api/groups/<id>`.
- Targeting for the demo moment: `postLevelTargetingEnabled` on the main channels, then per-post `typedAccessorIds` (frontline-only posts, corporate-only posts). Make Tasks differ per persona too. Check the feed as each persona (two browser profiles or a private window) before the demo.
- Moving users to the customer's geography: map each old site to a new site; fix location, region tag, workertype in one table (`apply_users.py` pattern: short id -> tuple).

## 5. Creating new content on request
- News into a channel: `POST /api/channels/<id>/posts` (api-cheatsheet). Back-date `published` across the last days so the feed looks alive; copy an existing post's `image` object; `notificationChannels: []`. 130-150 words is enough for a demo post. Never rerun the script (duplicates); keep the ids list.
- Channel inside a space: find it with `/api/spaces/<id>/installations`.
- Newsletter: build 15 to 20 blocks with `email_blocks.py` (logo bar, masthead, lead story with button, "three things", story tiles 35/65 columns, spotlight on the light brand colour, tool buttons, AI promo, footer), link buttons to the live posts (`/openlink/content/news/article/<id>`), write with the pikasso PUT, set the title with PATCH, leave sender and audience empty (draft). Preview in Studio; `<br>` is stripped, use separate paragraphs.

## 6. Dates
Today is a hard fact in WORLD.md. Rewritten posts may refer to "this week", "Friday, Dec 4". Shifts: +1 day on past posts is fine, but anything that ends up after now must be capped to now or the post disappears from the feed.

## 7. Never
Real executives' names, patient data, previous customers, the vendor name, "demo" or "illustrative" inside content shown to the customer. Do not claim features the instance does not have (no approval workflow was switched on; say so).

## 8. Script map (every one is a dry run until `--go`; config examples in `templates/`)
| Step | Script | Input |
|---|---|---|
| Brand kit from the public site | `brand_extract.py <url> --out` | none |
| Logo PNGs, square icon, Launchpad tiles | `make_assets.py --logo --primary --out [--tiles]` | `tiles.example.json` |
| Theme | `theme_transform.py --theme-id --config` | `theme.example.json` |
| Posts (rewrites from helper agents) | `validate_posts.py`, `apply_posts.py` (fr_FR in a rewrite, `--drop-locales`, `--only`) | `out_Sn.json` |
| Photo vetting and swaps | `contact_sheet.py`, `apply_images.py` | image plan `{target: source}` |
| Channel, page and space titles, all locales | `apply_structure.py` | `structure.example.json` |
| Users and personas | `apply_users.py` | `users.example.json` |
| Audience groups | `apply_groups.py` | `groups.example.json` |
| Per-post targeting | `apply_targeting.py` | `targeting.example.json` |
| Pages | `apply_pages.py` (`--go --confirmed`) | `rules.example.json` via `REBRAND_RULES` |
| Emails and templates | `apply_emails.py` | rules + `--logo-media`, `--hex-map` |
| New posts | `create_posts.py` | `posts.example.json` |
| Newsletter blocks | `email_blocks.py` (import) | |
A title can exist on several objects (a news channel, a page and an email folder may all be called "Diversity & Inclusion"): the matchers stop with AMBIGUOUS and list the candidates; add `"plugin": "news"` (or `page`, `email-folders`) or a `short` id.
