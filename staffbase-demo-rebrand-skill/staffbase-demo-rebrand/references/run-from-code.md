# Running the skill from code (no chat)

Sourced from Anthropic's docs on 2026-12-09 by a research agent; flags and versions move fast, so test ONE run of the route you pick
before relying on it. Nothing below was executed against a real instance.

## Two different things can be "called"
1. **The scripts** (`scripts/*.py`): plain Python 3 plus `curl`, configured by environment variables (`SB_HOST`, `SB_TOKEN_FILE`, `SB_EXPECT`,
   `REBRAND_RULES`, `REBRAND_GROUP_CACHE`). They need no Claude, are dry runs until `--go`, and pages need `--go --confirmed`. This is the
   right route for repeat, deterministic work: `preflight.py`, `snapshot.py`, `audit_leftovers.py`, `audit_locales.py`, and the `apply_*`
   scripts fed with JSON a person already approved. You lose the judgement in SKILL.md (rewriting posts, writing `rules.json`, reading
   a diff before approving it).
2. **The skill itself** (SKILL.md plus a model that follows it): the routes below.

## Routes for the skill itself
| Route | Works today | How | Limits |
|---|---|---|---|
| Claude Code headless | yes | `claude -p "/staffbase-demo-rebrand <task>" --output-format json --allowedTools "Bash(python3 *),Read" --permission-mode dontAsk` (JSON has `result`, `session_id`, `total_cost_usd`; `--json-schema` adds `structured_output`) | `--bare` skips skill auto-discovery: add `--plugin-dir <plugin folder>`. Skills from MCP servers are not supported in `-p`. `--permission-prompts none` (v2.1.259+) is for unattended jobs |
| Agent SDK (Python, TypeScript) | yes | `ClaudeAgentOptions(cwd=..., setting_sources=["user","project"], skills=["staffbase-demo-rebrand"], allowed_tools=[...], permission_mode="dontAsk")`, prompt `/staffbase-demo-rebrand ...`; a plugin: `plugins=[{"type": "local", "path": "./staffbase-demo-kit"}]` and the skill is `/staffbase-demo-kit:staffbase-demo-rebrand` | `dontAsk` denies every tool not in `allowed_tools`; `bypassPermissions` approves everything: never use it with a skill that can publish |
| Claude API Skills (`container.skills` with the code execution tool) | NO for this skill | upload with `POST /v1/skills`, 30 MB cap | The container has no network access, so the scripts cannot call the Staffbase API. Only a workaround: run the scripts in your own service and hand the results to the API |
| Scheduled runs | partly | GitHub Actions `anthropics/claude-code-action@v1` with `prompt: "/staffbase-demo-rebrand ..."` after `actions/checkout`; cloud routines (research preview) run Claude Code sessions | A cloud routine only sees skills committed to the cloned repo, not `~/.claude/skills`. `/loop` and session cron die with the session and expire after 30 days |

## Rules for an unattended run
- A run that fires from a script or scheduler cannot give the "yes in chat" this skill requires. Split the work: the unattended run
  **prepares and stops** (preflight, snapshot, stage, dry-run diffs, drafts), and a person runs the step that goes live (`apply_pages.py --go
  --confirmed`, Publish in Studio, deletes, sending anything).
- Keep those out of `allowed_tools` (or deny them: `disallowed_tools`, a Bash deny rule on `--go`). Docs say a fired prompt cannot act as
  approval or consent for actions during the run.
- Tokens: the token file must exist on the machine that runs the scripts, `chmod 600`; never put the token in the prompt, the repo, a CI log
  or the JSON output. The token decides the instance, so always set `SB_EXPECT`.
- Credentials for a CI job go in the CI secret store and are written to the token file at job start.
- Source docs: code.claude.com/docs (headless, skills, agent-sdk/skills, agent-sdk/plugins, agent-sdk/permissions, routines, github-actions)
  and platform.claude.com/docs (skills-guide, agent-skills overview, code-execution-tool).
