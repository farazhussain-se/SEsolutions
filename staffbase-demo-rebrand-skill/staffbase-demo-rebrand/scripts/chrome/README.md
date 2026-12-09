# Chrome snippets for the cookie-session API calls

Paste into `mcp__claude-in-chrome__javascript_tool` (`action: javascript_exec`, field `text`) while a tab is signed in to the instance
(Studio for File Manager, the intranet for comments and Tasks). Top-level `await` works, async IIFEs return `{}`. The tool blocks
output that contains URLs or `key=value` pairs, so return counts and short labels only, never tokens. Keep secrets on `window.__*`.
These follow what worked on 1-2 Dec 2026; the header-capture one is a reconstruction, test it once before relying on it.
