# staffbase-demo-rebrand (Claude Code skill)

Reference copy of the Claude Code skill that rebrands a Staffbase demo instance (`sbd-dm-...`) from one customer to another from an AE prep brief, and keeps it clean: snapshot, brand kit and theme, posts in every channel, pages, users and audiences, targeting, emails, File Manager, Launchpad, journeys, Navigator, Autopilot, Forms, Tasks, MCP connectors, a leftover audit, plus Shorts videos, post images, push tests and copying posts to another tenant.

Built and corrected over real rebuilds on two Staffbase instances (Nov to Dec 2026). The `references/` folder holds the lessons: `api-cheatsheet.md` (what the API can and cannot do), `ui-recipes.md` (the parts that only work in Studio, with the browser-automation quirks), `leftovers-checklist.md` (where an old brand hides) and `content-playbook.md` (rewrite posts, do not word-swap).

## Install

```bash
cp -R staffbase-demo-rebrand ~/.claude/skills/
cd ~/.claude/skills/staffbase-demo-rebrand/tests && python3 run_tests.py   # 87 checks against a mock Staffbase server
```

Then in Claude Code ask for a rebrand, or run `/staffbase-demo-rebrand`. Run it with no request and it shows an overview of its parts and how to call each one on its own (`references/overview.md`). API calls need an admin API token for the instance in a file outside the repo (`SB_TOKEN_FILE`), plus `SB_HOST` and `SB_EXPECT` (the token decides the instance, not the host).

## Notes

- Customer, prospect and instance names are replaced by placeholders (NewCo, NewHealth, LegacyHealth, PriorCare, PoliceCo, BankCo and so on, instance slug `abc`) because this repo is public. The working copy on the author's machine keeps the real names.
- A few references point at Claude memory notes (for example `staffbase-email-designer-recipe`, `staffbase-file-manager-collections`). Those notes live in the author's Claude memory and are not part of this repo.
- Nothing here contains a token. Never commit one.
