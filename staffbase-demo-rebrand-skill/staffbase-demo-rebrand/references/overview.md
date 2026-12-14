# staffbase-demo-rebrand: overview

*Shown when the skill is called with no task. Nothing has been touched yet: no instance, no file.*

## 1. What it is

A skill that turns **a prospect's prep brief + a Staffbase demo instance that still shows another customer** into an instance that reads as the prospect everywhere a buyer will click: brand and theme, news, pages, people and audiences, emails, Launchpad, Navigator, and an honest list of what is left.

How it works, in one line: **snapshot first, API wherever an endpoint exists, Chrome only for Studio-only screens, stage and ask before anything goes live, audit last.** Everything it writes stays private in `~/demo-mocks/<slug>/`. It was built from real rebuilds on two instances (1-11 Dec 2026); instances differ, so it starts with a preflight and tells you what it could not verify.

## 2. What it can do (the parts)

You can run all of it as one rebuild, or take any single part on its own.

| # | Part | What it does | Scripts | Touches the instance? |
|---|---|---|---|---|
| 0 | **Check and back up** | token, instance name, admin access, tools; read-only backup of the old state | `preflight.py`, `snapshot.py` | read-only |
| 1 | **Brand kit** | colours, fonts, logo candidates from the public site; logo PNG set, square icon, Launchpad tiles | `brand_extract.py`, `make_assets.py` | no (public web and local files) |
| 2 | **Theme** | palette, buttons, logo, Navigator icon, fonts, CSS | `theme_transform.py` | dry run, then `--go` |
| 3 | **News posts** | rewrite every post in every channel (editorial, not word swaps), validate, apply, vet and swap photos | `validate_posts.py`, `apply_posts.py`, `contact_sheet.py`, `apply_images.py` | dry run, then `--go` |
| 4 | **Channel and space titles** | rename in every language | `apply_structure.py` | dry run, then `--go` |
| 5 | **People** | audience groups, users moved to the new sites, two contrasting personas, per-post targeting | `apply_groups.py`, `apply_users.py`, `apply_targeting.py` | dry run, then `--go` |
| 6 | **Pages** | scrub intranet pages; staged for your review first | `apply_pages.py` | staged; live only with `--go --confirmed` after your yes |
| 7 | **Emails and newsletters** | scrub, logo swap, colours, titles, templates, newsletter blocks; backups are restorable | `apply_emails.py`, `restore_emails.py`, `email_blocks.py` | dry run, then `--go` (drafts only, no sender or audience) |
| 8 | **New content** | new posts in a channel, idempotent; unpublished push drafts for a live push demo | `create_posts.py` | dry run, then `--go`; never publishes or sends |
| 9 | **Studio-only screens** | Launchpad, learning journeys, Navigator (Identity, Helpers, Glossary, Organization Voice), Branding, Autopilot, Forms, Tasks, MCP connectors, File Manager | recipes in `references/ui-recipes.md`, snippets in `scripts/chrome/` | yes, through Chrome |
| 10 | **Audit** | sweep for old-brand text and garbled rewrites; who sees which language | `audit_leftovers.py`, `audit_locales.py` | read-only |
| 11 | **Hand over** | `DEMO-GUIDE.md` (run of show in the buyer's question order, personas, what is live and what is not), leftovers and unverified list | (written with you) | no |
| - | **Self-test** | a full simulated rebrand against a mock | `tests/run_tests.py` | no instance |

Shared helpers (not run on their own): `sbapi.py` (API client), `scrub.py` (rule-based text scrubber), `lib_resolve.py` (find users, groups, channels). `fm_assets_example.py` is a customer-specific File Manager asset example to copy and edit.

Separate skills, if installed: `demo-mcp-builder` (mock MCP connectors for Navigator) and `demo-video-builder` (a narrated film of the finished demo).

## 3. How to use it

### The two ways to call a part
1. **Ask in plain words.** Name the part and the instance, for example:
   - "Rebrand `sbd-dm-xxx` for `<prospect>`, here is the prep brief."
   - "Run a preflight on `sbd-dm-xxx`." / "Snapshot the instance before we change anything."
   - "Pull a brand kit from `<prospect website>`."
   - "Who is a French user, and which channels have French posts?"
   - "Audit the instance for old-brand leftovers."
   - "Create two unpublished push drafts for the demo."
   - "Give me a newsletter draft in the email designer."
2. **Run a script yourself.** Every script is plain Python and takes its settings from environment variables. The ones that write are a **dry run until you add `--go`**; the rest are read-only.

### One-time setup per instance
```bash
S=<the folder this skill loaded from, normally ~/.claude/skills/staffbase-demo-rebrand>
export SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken SB_EXPECT=<slug or part of the branch name> REBRAND_RULES=~/demo-mocks/<slug>/rules.json
python3 $S/scripts/preflight.py        # read the instance name it prints before anything else
```
You need: an **admin API token** for the instance in a `chmod 600` file (the token, not `SB_HOST`, decides which instance you hit; `SB_EXPECT` makes a mismatch fail), the prep brief (or Gong notes), and the customer's logo. `rules.json` holds the rewrite rules (start from `templates/rules.example.json`).

### The full rebuild, in order
Preflight → snapshot → brand kit → theme → posts → titles → groups, then users, then targeting → pages (staged, you say yes) → emails → new content → Studio-only screens → audit → hand over. Detail for each step: `SKILL.md` ("Workflow").

### Each part on its own
```bash
python3 $S/scripts/preflight.py                                              # 0 check (read-only)
python3 $S/scripts/snapshot.py --out ~/demo-mocks/<old-slug>/_snapshot-$(date +%F)   # 0 back up (read-only)
python3 $S/scripts/brand_extract.py https://<prospect-site> --out ~/demo-mocks/<slug>/_assets/brand   # 1
python3 $S/scripts/make_assets.py --logo <logo.svg|png> --primary '#rrggbb' --out <dir> [--tiles tiles.json] [--lockup "Line one|Line two"]   # 1
python3 $S/scripts/theme_transform.py --theme-id <id> --config theme.json [--go]                    # 2
python3 $S/scripts/validate_posts.py --bad '<old-brand regex>' [--words MIN MAX] out_S1.json ...      # 3 check rewrites
python3 $S/scripts/apply_posts.py --posts <posts.json> --out <dir> [--only ids] [--shift-days N] [--drop-locales de_DE,es_MX] [--go]   # 3
python3 $S/scripts/contact_sheet.py --posts <posts.json> --out <dir>                                  # 3 vet photos by eye
python3 $S/scripts/apply_images.py image_plan.json [--go]                                              # 3 swap photos
python3 $S/scripts/apply_structure.py structure.json [--go]                                            # 4
python3 $S/scripts/apply_groups.py groups.json [--go]      # 5: groups FIRST ...
python3 $S/scripts/apply_users.py users.json [--go]        # 5: ... then users
python3 $S/scripts/apply_targeting.py targeting.json [--go]                                            # 5
python3 $S/scripts/apply_pages.py [--stage-dir D] [--kind html|designer|both] [--only ids]             # 6 stage and diff only
python3 $S/scripts/apply_pages.py --go --confirmed        # 6 publishes LIVE: only after the user said yes in chat
python3 $S/scripts/apply_emails.py [--kinds draft,sent,templates] [--logo-media id] [--show-leftovers] [--go]   # 7
python3 $S/scripts/restore_emails.py --backup-dir email_backups [--only ids] [--go]                   # 7 undo
python3 $S/scripts/create_posts.py posts.json [--go]       # 8 ("draft": true = unpublished push draft)
python3 $S/scripts/audit_leftovers.py --terms '<old-brand regex>' [--show 3] [--skip-emails] [--skip-media]   # 10
python3 $S/scripts/audit_locales.py [--locale fr_FR] [--names]                                         # 10
python3 -B $S/tests/run_tests.py                                                                       # self-test, no instance
```
File formats: each `templates/*.example.json` matches one script (`posts`, `users`, `groups`, `structure`, `targeting`, `theme`, `tiles`, `rules`). Endpoints, bodies and traps: `references/api-cheatsheet.md`.

### Rules that always hold
- **Nothing goes live without a yes in chat:** pages need `--go --confirmed`, emails stay drafts, new posts send no push or email, push drafts are published only by you.
- **Deletes need a yes.** Default is leave it and list it.
- Never print or commit the token. System groups (`__Admins: ...`) are never touched.
- It says plainly what it could not verify (connectors not run as the personas, Studio-only screens only opened).
- Sharing this skill (git, plugin, message) means anonymising it first: `SKILL.md`, last trap.

### Read next, only when needed
`SKILL.md` full workflow and traps | `references/api-cheatsheet.md` | `references/ui-recipes.md` | `references/content-playbook.md` | `references/leftovers-checklist.md` | `references/run-from-code.md` (CI, `claude -p`, Agent SDK) | `scripts/chrome/README.md`.
