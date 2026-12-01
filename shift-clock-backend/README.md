# Shift Clock backend

Backend for [`shift-clock-group-widget.html`](../shift-clock-group-widget.html), a shift-tracker widget for
Staffbase where **clock in joins a group and clock out leaves it**. Anything in the instance whose audience is
that group appears and disappears with the shift.

```
Staffbase app ──iframe──▶ shift-clock-group-widget.html ──fetch──▶ server.py ──PATCH /groups/{id}/members──▶ Staffbase
                          (buttons, timer)                         (holds the token,                          (the group)
                                                                    allow-list, shift log)
```

The browser never sees the API token. The widget is one HTML file with no dependencies. This backend is one
Python file with no dependencies (3.10+).

## Run it

```bash
python3 server.py --mode sim      # nothing live is touched, group changes stay in memory
python3 server.py --check         # live diagnostics: reads + empty-list PATCHes, changes nothing
python3 server.py --mode live     # real group changes
python3 -m unittest discover -s tests    # tests against a mock of the Groups API
```

Open `http://127.0.0.1:8787/`. The server serves the widget from `../shift-clock-group-widget.html` (or a
`widget.html` placed next to `server.py`).

### Live setup

1. `cp .env.example .env` and fill it in. `.env` is git-ignored.
2. Put the instance API token in a file only you can read and point `SB_TOKEN_FILE` at it
   (`chmod 600`). The token needs group-management rights.
3. `python3 server.py --check`, then `python3 server.py --mode live`.

Live mode refuses to start without a token and a non-empty `ALLOWED_USERS`.

### Put it in the app

The page must be reachable over **HTTPS**, so expose the local server with a tunnel:

```bash
cloudflared tunnel --url http://127.0.0.1:8787      # prints https://<random>.trycloudflare.com
```

Then add an **Embedded content / iFrame** block in Studio. Two options, same widget:

**A. Served by the backend** (one URL, no CORS):

```
https://<tunnel-host>/?user=<staffbase-user-id>&brand=0C2E6E
```

**B. The single file hosted on GitHub Pages**, pointed at the backend with `?api=`:

```
https://farazhussain-se.github.io/SEsolutions/shift-clock-group-widget.html?api=https://<tunnel-host>&user=<staffbase-user-id>
```

For B the backend must allow the page's origin: `ALLOWED_ORIGINS=https://farazhussain-se.github.io`.

`user` picks who the buttons act on; only ids in `ALLOWED_USERS` are accepted. `brand` is the accent colour.
A quick-tunnel URL changes every run (use a named Cloudflare tunnel for a stable one), and the machine running
the server must stay up during the demo.

With no `?api` the hosted file runs a **built-in demo** (state in the browser only, labelled "simulated"), so it
is safe to open from anywhere. `?demo=1` forces demo mode.

## How the group join/leave works

The call that does the work (`StaffbaseClient.set_member`):

```
PATCH /api/groups/{id}/members        {"userIds": ["<user id>"]}
  Content-Type: application/vnd.staffbase.accessors.group.members-add.v1+json      join
  Content-Type: application/vnd.staffbase.accessors.group.members-remove.v1+json   leave
```

- **The Content-Type is the verb.** `application/json` answers 415, which is the usual first mistake
  (sending `{"add": [...]}` as plain JSON).
- 204 on success, idempotent, and **asynchronous**: the change shows up ~1-2 s later. So every write is followed by
  a read-back (`GET .../members/search`, falling back to the legacy `.../users` list) and the widget shows
  "verified in 1.2s". If it has not appeared within 8 s the widget says "still syncing" instead of pretending, and
  a stale read cannot flip the state back.
- Only manual (internal / `enumeration`) groups work. Conditional groups answer 400, and the widget explains that.
- Clock-out **fails closed**: if removal fails, the shift stays open and the user stays in the group, with an error
  and a retry. Breaks never touch the group.
- The group is looked up **by name** (`ON_CLOCK_GROUP_NAME`) and looked up again if its id ever 404s. Deleting and
  recreating a group changes its id; a hard-coded id would silently break.
- The group is the source of truth. If someone adds or removes the person in Studio, the widget picks it up within
  15 s (adds start a shift "picked up from the group"; removals close it).

## Safety model

A tunnel exposes an endpoint that edits group membership with an admin token, so it is narrow by design:

- Acts on **one group** and **only the users in `ALLOWED_USERS`** (403 for anyone else; Staffbase is never called).
- `Origin` must be the same host or listed in `ALLOWED_ORIGINS`. Writes are throttled per user.
- Not authentication: anyone with the URL and an allow-listed id can toggle that person. Fine for a demo, not for
  production. A real deployment should take identity from a signed Staffbase SSO token, or run as a Custom Widget
  using `widgetApi.getUserInformation()`.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| Widget says "Can't reach the clock service" but the tunnel is up | The page's origin is not in `ALLOWED_ORIGINS`; browsers hide a blocked cross-origin reply as a network error |
| "Staffbase rejected the request content type" | Something sent `application/json` to `/members`; see the contract above |
| "...conditional group..." | The group is rule-based; use a manual group |
| "No group named ... exists" / "N groups are named ..." | Fix `ON_CLOCK_GROUP_NAME`, or set `ON_CLOCK_GROUP_ID` when two groups share a name |
| "Staffbase rejected the API token" | The token lacks group-management rights |
| Status shows "syncing" for a while | Staffbase is slow to reflect the change; it settles on its own |

## Files

| File | |
| --- | --- |
| `server.py` | Backend: Staffbase client, shift log, API, `--check` |
| `tests/` | Mock of the Groups API plus tests (MIME per action, async lag, failures, recreated group, break maths, CORS, hardening) |
| `.env.example` | Configuration template |
| `state.json` | Created at runtime: shift log per user (git-ignored). Delete to reset. Past shifts are seeded sample data |

API: `GET /api/config`, `GET /api/status?user=`, `POST /api/clock-in|clock-out|break` with `{"user": "<id>"}`.

## Known gaps

- **Not connected to a timekeeping system.** The shift log is local. `ShiftStore` is the seam to swap for a
  Personio/UKG/Workday time API; the group logic is independent of it.
- **Identity is a URL parameter**, not the logged-in Staffbase user (a static iframe cannot read it).
- Whether content actually disappears after clock-out depends on how each page, space or search audience is keyed to
  the group and on app-side caching. Verify with a real non-admin session.
