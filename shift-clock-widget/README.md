# Shift Clock: Staffbase custom widget

Clock in joins a Staffbase group, clock out leaves it, and then **the page reloads** so anything whose audience is
that group appears or disappears. Same screens as the single-file iframe widget, rebuilt on the Custom Widget SDK.

Why an SDK widget instead of an iframe: an iframe on another origin cannot reload the page it sits in (browsers block
it). A custom widget runs **inside the Staffbase page itself**, so it can reload that page, and the SDK tells it who is
signed in (`widgetApi.getUserInformation()`), so there is no `?user=` parameter to set.

```
Staffbase page ── widget (in the page) ──fetch──▶ shift clock backend ──PATCH /groups/{id}/members──▶ Staffbase
       ▲                │                              (holds the token, allow-list)
       └── reload ◀─────┘  after the change is confirmed
```

## Build

```bash
npm install
npm run build          # dist/farazhussain.shift-clock-widget.js  (~44 KB, no React)
npm run type-check
```

`dist/` holds the exact bundle that was tested in a real Staffbase page. Rebuilding gives the same code, but webpack
numbers its modules by file path, so the raw bytes differ by build location. For byte-identical builds anywhere, run
`npm run build -- --optimization-module-ids natural`.

`src/template.ts` is generated from the single-file widget `../shift-clock-group-widget.html` (`npm run gen:template`): it rewrites the CSS and
markup so nothing relies on `:root`, `body` or `document.getElementById`, because Staffbase renders widgets inside a
Shadow DOM in the new UX.

## Install (needs a Staffbase admin)

1. Host `dist/farazhussain.shift-clock-widget.js` at an HTTPS URL. With this repo's GitHub Pages that is
   `https://farazhussain-se.github.io/SEsolutions/shift-clock-widget/dist/farazhussain.shift-clock-widget.js`.
2. In Studio, an admin installs that bundle URL as a custom widget.
3. Add **Shift Clock (group-linked)** to a page and set **Backend URL**.
4. On the backend: allow the instance origin (`ALLOWED_ORIGINS=https://<instance>.staffbase.rocks`) and put the
   people who may clock in on `ALLOWED_USERS` (their Staffbase user ids).

## Settings

| Setting (attribute) | Default | |
| --- | --- | --- |
| Backend URL (`backendurl`) | none | HTTPS address of the backend. Empty means demo mode |
| Refresh (`refresh`) | `page` | `page` reloads the page the widget is on, `app` reloads the whole app (menus and spaces too), `none` never reloads |
| Delay (`refreshdelay`) | `600` | Pause before reloading, ms |
| Demo mode (`demomode`) | off | Runs in the browser with sample data; no backend calls and never reloads |
| User ID override (`userid`) | none | Testing only. Normally the signed-in user is used |
| Accent colour (`brand`) | page brand | 6 hex digits |

## How the refresh decides when to reload

1. The backend adds/removes the user and **reads the change back** before answering.
2. In live mode the widget then waits (up to 4 s) until **Staffbase's own view** of the signed-in user
   (`getUserInformation().groupIDs`) shows the change, because that is what audience rules are evaluated against.
3. It waits `refreshdelay`, then reloads. It only ever reloads after a button press, never on load, so there is no
   reload loop. Demo mode and `refresh=none` never reload.

Note the live user object names the field **`groupIDs`** (capital D). The developer docs say `groupIds`.

## Shift schedule tabs (v1.1.0)

When the backend's `/api/config` reports `features.roster`, a tab strip appears above the clock: **Clock · My shifts ·
Open shifts · Swaps**. You can see your upcoming shifts, claim an open one (it goes straight onto your schedule and
can only be claimed once), and request a swap with a colleague, who answers after a short delay; accepting exchanges
the two shifts. Claims and swaps that would overlap another shift or leave too little rest are refused with a reason.
The screens poll while open (every 3 s while a swap is pending), and announce answers to screen readers. They are
hidden in demo mode and against an older backend that does not report the feature, so the clock works exactly as
before. The backend calls are `GET /api/roster`, `GET /api/roster/swap-options`, and `POST /api/roster/claim`,
`/swap` and `/swap/cancel`. The schedule data is a placeholder; the behaviour is real. Same widget tag, bundle URL and
attributes, so an existing install needs no change in Studio.

## Test harness

`harness/` emulates the Staffbase page contract (same `defineBlock` shape and `BaseBlock` lifecycle as the SDK dev
bootstrap) with blocks that show or hide by group membership:

```bash
# needs the sibling ../shift-clock-backend folder (or SHIFT_CLOCK_BACKEND=<folder>; SWAP_REPLY_SECONDS=6 speeds up swaps)
python3 harness/run_stack.py sim     # or: live   (real backend code path against a mock Groups API)
python3 -m http.server 8800 --bind 127.0.0.1      # then open /harness/index.html?refresh=page
```

Query options: `?shadow=1` mounts in a shadow root, `?refresh=none|app`, `?lag=<ms>` makes Staffbase's own user view
trail the backend, `?demo=1`, `?user=<id>`.

`harness/run_runtime_test.py` serves the bundle and a **simulated** backend for loading the widget into a real page
without installing anything: it holds no Staffbase credentials and never calls Staffbase.

## Known gaps

- Identity is the SDK's user id sent by the browser; the backend cannot verify it (`widgetApi.getServiceToken` is for
  Staffbase plugin installations, not custom widgets). The allow-list limits the damage. Not production authentication.
- The backend needs a stable HTTPS address and must be running during the demo.
- A real membership change through the installed widget, as a real employee, has not been run end to end.
