import { WidgetApi } from "@staffbase/widget-sdk";
import {
  Shift,
  ShiftChangeRequest,
  allLocations,
  isoDateOffset,
  loadRoster,
  loadShiftChangeRequests,
  saveRoster,
  saveShiftChangeRequests,
  todayIso,
} from "./shift-data";

export interface DashboardOptions {
  container: HTMLElement;
  widgetApi: WidgetApi;
  /** Derived once from widgetApi.getBranchInformation().webUrl — not user-configured. */
  branchBase: string;
  /** The one-time-setup Staffbase Branch API token (Basic-auth key:secret, base64). */
  apiToken: string;
  /** Optional Studio override for the 1:1 chat deep link, with {userId}. */
  chatUrlPattern?: string;
  /** Studio "Demo mode" toggle. When true (default), built-in sample data is
   * blended in alongside whatever the API returns so every panel is populated
   * and every workflow is demoable; when false, only real API data shows. */
  demoMode?: boolean;
  tasksInstallationId?: string;
}

const DEFAULT_TASKS_INSTALLATION_ID = "6a57a000450b115cd8083c22";

// The real Staffbase Tasks app's content page for this branch — distinct from
// the Tasks *plugin installation* id used everywhere else in this file (that
// one drives the /tasks/{id}/... API; this one is the browsable content node
// a manager lands on in Staffbase itself). There's no documented per-task
// deep link on this API, so every "open" affordance below points here rather
// than claiming a precision it can't deliver — good enough to let a manager
// actually open and edit the real task, which is the point.
const MANAGER_TASKS_APP_URL = "https://lifetime-inc.staffbase.rocks/content/tasks/6a57a000450b115cd8083c23";

function openManagerTasksApp(): void {
  window.open(MANAGER_TASKS_APP_URL, "_blank", "noopener");
}

/** Calls the real Staffbase branch API directly from the browser — CORS is
 * open on these endpoints, and the token lives only in this widget's own
 * Studio configuration (entered once at install time), never in a separate
 * backend or tunnel. */
function staffbaseFetch(branchBase: string, apiToken: string, path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  // Trim defensively — Studio's config field (and especially copy/paste on
  // mobile) can pick up a trailing space or newline invisibly, which
  // silently breaks the Basic-auth header and makes every call 401 even
  // though the token itself is correct. Seen live: diagnostics failing
  // right after "re-pasting the same token" with no visible difference.
  headers.set("Authorization", "Basic " + apiToken.trim());
  return fetch(`${branchBase}${path}`, { ...init, headers });
}

function resolveUsers(branchBase: string, apiToken: string, ids: string[]): Promise<Record<string, any>> {
  return Promise.all(
    ids.map((id) =>
      staffbaseFetch(branchBase, apiToken, `/users/${id}`)
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null)
    )
  ).then((users) => {
    const byId: Record<string, any> = {};
    ids.forEach((id, i) => {
      byId[id] = users[i];
    });
    return byId;
  });
}

function nameOf(user: any): string {
  return user ? `${user.firstName || ""} ${user.lastName || ""}`.trim() : "Unknown";
}

function initialsOf(fullName: string): string {
  const parts = fullName.trim().split(/\s+/);
  const first = (parts[0] || "?")[0] || "?";
  const last = (parts[parts.length - 1] || "?")[0] || "?";
  return (first + last).toUpperCase();
}

function setText(container: HTMLElement, selector: string, text: string): void {
  const el = container.querySelector(selector);
  if (el) el.textContent = text;
}

/**
 * Single entry point mounted by the React wrapper in a useEffect. Everything
 * here queries within `container` (not `document`) so multiple instances on
 * one page wouldn't collide — the one known limitation carried over from the
 * original static file is that IDs are still assumed unique per instance,
 * same tradeoff made for servicenow-widget.
 */
export function initDashboard(opts: DashboardOptions): void {
  const { container, widgetApi, branchBase, apiToken } = opts;
  const tasksInstallationId = opts.tasksInstallationId || DEFAULT_TASKS_INSTALLATION_ID;
  // Default ON so the widget is never empty unless demo mode is explicitly off.
  const demoMode = opts.demoMode !== false;

  applySBBrand();
  applyDemoModeBadge(container, demoMode);
  wireTabs(container);
  wireSubTabs(container);
  wireChecklist(container);
  wireSetupLink(container);
  wireOpenTasksLinks(container);
  checkTokenStatus(container, branchBase, apiToken);
  wireDiagnosticsButton(container, branchBase, apiToken, tasksInstallationId);
  runSdkDiagnostics(container, widgetApi, tasksInstallationId);
  const { setOverdueFilterActive: setJourneyOverdueFilter } = initJourneyProgress(container, branchBase, apiToken, tasksInstallationId, demoMode);
  const { getUserId, setOverdueFilterActive: setTaskOverdueFilter } = initTeamTasksAndRoleChange(
    container,
    branchBase,
    apiToken,
    tasksInstallationId,
    demoMode
  );
  wireMetricLinks(container, setTaskOverdueFilter, setJourneyOverdueFilter);
  initPromotionLauncher(container, branchBase, apiToken, getUserId);
  initRequisitions(container, demoMode, branchBase, apiToken, widgetApi);
  initMyTasks(container, branchBase, apiToken, tasksInstallationId, widgetApi, demoMode);
  initChecklists(container, branchBase, apiToken, tasksInstallationId, demoMode, opts.chatUrlPattern || "");
  initShiftRoster(container, branchBase, apiToken, getUserId, demoMode);
  applyViewerIdentity(container, widgetApi);
}

/** Small "Demo mode" chip in the setup view so it's obvious, when demoing,
 * whether blended sample data is on. Purely informational. */
function applyDemoModeBadge(container: HTMLElement, demoMode: boolean): void {
  const el = container.querySelector<HTMLElement>("#demoModeStatus");
  if (!el) return;
  el.textContent = demoMode ? "On — sample data blended with live API data" : "Off — live API data only";
  el.className = "live-badge " + (demoMode ? "partial" : "live");
}

function applySBBrand(): void {
  try {
    const sb = getComputedStyle(document.documentElement).getPropertyValue("--sb-brand").trim();
    if (sb) {
      document.documentElement.style.setProperty("--primary", sb);
      return;
    }
    if (window.parent && window.parent !== window) {
      const pb = getComputedStyle(window.parent.document.documentElement).getPropertyValue("--sb-brand").trim();
      if (pb) document.documentElement.style.setProperty("--primary", pb);
    }
  } catch (e) {
    // cross-origin parent — nothing we can do, keep the default palette
  }
}

/** Horizontal distance (px) a touch must travel to count as a view swipe. */
const SWIPE_MIN_DISTANCE = 60;
/** How much more horizontal than vertical a swipe must be, so that scrolling
 * the page never flips the view by accident. */
const SWIPE_AXIS_RATIO = 1.6;
/** Beyond this a drag reads as a considered gesture, not a flick. */
const SWIPE_MAX_DURATION_MS = 700;
/** Travel (px) before a drag commits to an axis. Below this nothing is
 * prevented, so a vertical scroll is never stolen from the page. */
const SWIPE_AXIS_LOCK = 10;

function wireTabs(container: HTMLElement): void {
  // Only the top-level header tabs carry a data-tab. Other `.cw-tab`-styled
  // buttons (e.g. the Requisitions Open/Completed toggle) reuse the class for
  // its look but must NOT be wired here — otherwise clicking them switches to
  // a nonexistent `view-undefined` and blanks the whole dashboard.
  const tabs = Array.from(container.querySelectorAll<HTMLElement>(".cw-tab[data-tab]"));
  const views = Array.from(container.querySelectorAll<HTMLElement>(".view"));

  // Tab semantics for assistive tech (VoiceOver on iPad reads these as "tab,
  // 3 of 6, selected"). Each tab controls the view with the matching id.
  tabs[0]?.parentElement?.setAttribute("role", "tablist");
  tabs.forEach((tab) => {
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", "view-" + tab.dataset.tab);
    tab.setAttribute("aria-selected", String(tab.classList.contains("active")));
  });
  views.forEach((v) => v.setAttribute("role", "tabpanel"));

  /** Single activation path for taps and swipes. `from` is the side the new
   * view slides in from; omitted for a tap, which keeps the plain fade. */
  function activate(tab: HTMLElement, from?: "left" | "right"): void {
    const target = tab.dataset.tab;
    tabs.forEach((each) => {
      each.classList.remove("active");
      each.setAttribute("aria-selected", "false");
    });
    tab.classList.add("active");
    tab.setAttribute("aria-selected", "true");
    views.forEach((v) => {
      v.classList.remove("active", "from-left", "from-right");
      if (v.id === "view-" + target) {
        if (from) v.classList.add("from-" + from);
        v.classList.add("active");
      }
    });
    centreTabInStrip(tab);
  }

  /** On a phone the tab strip scrolls horizontally, so a tab reached by
   * swiping would otherwise stay off-screen. Scrolls the strip only — never
   * scrollIntoView, which would also move the host Staffbase page. */
  function centreTabInStrip(tab: HTMLElement): void {
    const strip = tab.parentElement;
    if (!strip || strip.scrollWidth <= strip.clientWidth) return;
    const left = tab.offsetLeft - (strip.clientWidth - tab.offsetWidth) / 2;
    const max = strip.scrollWidth - strip.clientWidth;
    const x = Math.max(0, Math.min(left, max));
    if (typeof strip.scrollTo === "function") strip.scrollTo({ left: x, behavior: "smooth" });
    else strip.scrollLeft = x;
  }

  tabs.forEach((tab) => tab.addEventListener("click", () => activate(tab)));
  wireViewSwipe(container, tabs, activate);
}

/** Lets a horizontal drag across the content area carry the current view with
 * the finger and hand over to the next/previous one on release, so the tabs
 * behave like a real carousel rather than a delayed tab switch.
 *
 * touchmove is deliberately NOT passive: once the gesture is locked to the
 * horizontal axis this calls preventDefault so the page cannot scroll
 * sideways underneath the drag. Until that lock happens nothing is
 * prevented, so vertical scrolling is never interfered with. */
function wireViewSwipe(
  container: HTMLElement,
  tabs: HTMLElement[],
  activate: (tab: HTMLElement, from?: "left" | "right") => void
): void {
  const content = container.querySelector<HTMLElement>(".cw-content");
  if (!content || typeof window === "undefined" || !("ontouchstart" in window)) return;

  let startX = 0;
  let startY = 0;
  let startedAt = 0;
  let tracking = false;
  let axis: "" | "x" | "y" = "";
  let dragged: HTMLElement | null = null;

  /** Index of the tab a drag in this direction would land on, or -1. */
  function neighbour(dx: number): number {
    const current = tabs.findIndex((t) => t.classList.contains("active"));
    if (current < 0) return -1;
    const next = current + (dx < 0 ? 1 : -1);
    return next >= 0 && next < tabs.length ? next : -1;
  }

  /** Rubber-banding: at the first/last view the content still moves, but
   * grudgingly, so the gesture is acknowledged without implying a view that
   * is not there. */
  function offsetFor(dx: number): number {
    return neighbour(dx) < 0 ? dx / 3.5 : dx;
  }

  function release(): void {
    if (dragged) {
      dragged.classList.remove("dragging");
      dragged.style.transform = "";
    }
    dragged = null;
    tracking = false;
    axis = "";
  }

  content.addEventListener(
    "touchstart",
    (e: TouchEvent) => {
      release();
      if (e.touches.length !== 1) return;
      // A drag that begins on something which scrolls or drags on its own
      // belongs to that control, not to the carousel.
      const el = e.target as HTMLElement | null;
      if (el?.closest?.(".cw-subtabs, select, input, textarea, [data-no-swipe]")) return;
      const view = container.querySelector<HTMLElement>(".view.active");
      if (!view) return;
      startX = e.touches[0].clientX;
      startY = e.touches[0].clientY;
      startedAt = Date.now();
      dragged = view;
      tracking = true;
    },
    { passive: true }
  );

  content.addEventListener(
    "touchmove",
    (e: TouchEvent) => {
      if (!tracking || !dragged || e.touches.length !== 1) return;
      const dx = e.touches[0].clientX - startX;
      const dy = e.touches[0].clientY - startY;
      if (!axis) {
        // Wait for enough travel to tell a sideways drag from a page scroll.
        if (Math.abs(dx) < SWIPE_AXIS_LOCK && Math.abs(dy) < SWIPE_AXIS_LOCK) return;
        axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
        if (axis === "y") {
          release(); // vertical: hand the gesture back to the page
          return;
        }
        dragged.classList.add("dragging");
      }
      e.preventDefault();
      dragged.style.transform = "translateX(" + offsetFor(dx) + "px)";
    },
    { passive: false }
  );

  content.addEventListener(
    "touchend",
    (e: TouchEvent) => {
      if (!tracking || !dragged) return release();
      const touch = e.changedTouches[0];
      const wasHorizontal = axis === "x";
      const dx = touch ? touch.clientX - startX : 0;
      const dy = touch ? touch.clientY - startY : 0;
      const quick = Date.now() - startedAt <= SWIPE_MAX_DURATION_MS;
      release(); // always snap back first; activate() replays the slide-in
      if (!touch || !wasHorizontal || !quick) return;
      if (Math.abs(dx) < SWIPE_MIN_DISTANCE) return;
      if (Math.abs(dx) < Math.abs(dy) * SWIPE_AXIS_RATIO) return;
      const next = neighbour(dx);
      if (next < 0) return; // no wrap-around at the ends
      activate(tabs[next], dx < 0 ? "right" : "left");
    },
    { passive: true }
  );

  content.addEventListener("touchcancel", release, { passive: true });
}


/** Generic sub-tab wiring: any `.cw-subtabs[data-subtabs=GROUP]` bar toggles
 * the `.subview[data-subgroup=GROUP][data-subview=NAME]` panels that share
 * its group. Multiple independent groups (Action Center, Team Readiness) can
 * coexist. */
function wireSubTabs(container: HTMLElement): void {
  container.querySelectorAll<HTMLElement>(".cw-subtabs").forEach((bar) => {
    const group = bar.dataset.subtabs;
    const btns = Array.from(bar.querySelectorAll<HTMLElement>(".cw-subtab"));
    const panels = Array.from(container.querySelectorAll<HTMLElement>(`.subview[data-subgroup="${group}"]`));
    btns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.subtab;
        btns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        panels.forEach((p) => p.classList.toggle("active", p.dataset.subview === target));
      });
    });
  });
}

/** Programmatically switch a sub-tab group (used when a metric card deep-links
 * into a specific Team Readiness sub-tab). */
function activateSubTab(container: HTMLElement, group: string, subtab: string): void {
  const bar = container.querySelector<HTMLElement>(`.cw-subtabs[data-subtabs="${group}"]`);
  bar?.querySelector<HTMLElement>(`.cw-subtab[data-subtab="${subtab}"]`)?.click();
}

/** "Open in Tasks" header links on My Tasks and Team Tasks — jump straight
 * to the real Staffbase Tasks app so a manager can open/edit a task for
 * real, not just view it read-only in this widget. */
function wireOpenTasksLinks(container: HTMLElement): void {
  ["#myTasksOpenLink", "#tasksOpenLink"].forEach((sel) => {
    container.querySelector<HTMLElement>(sel)?.addEventListener("click", openManagerTasksApp);
  });
}

function wireChecklist(container: HTMLElement): void {
  container.querySelectorAll(".checklist-check").forEach((box) => {
    box.addEventListener("click", () => {
      box.closest(".checklist-row")?.classList.toggle("done");
    });
  });
}

/** The two top-of-dashboard metric cards (Overdue Team Tasks / Overdue
 * Journey Steps) jump straight to the Team Readiness tab, where the actual
 * overdue lists live — and now also flip that tab's own "Overdue only"
 * filter on, so the card's number and the list it lands on always agree. */
function wireMetricLinks(container: HTMLElement, onTasksOverdue?: () => void, onJourneysOverdue?: () => void): void {
  const open = (subtab: string, trigger?: () => void) => {
    container.querySelector<HTMLElement>('.cw-tab[data-tab="progress"]')?.click();
    activateSubTab(container, "progress", subtab);
    trigger?.();
  };
  // Overdue Team Tasks → Team Tasks sub-tab; Overdue Journey Steps → Journeys.
  const targets: Array<[string, string, (() => void) | undefined]> = [
    ["#metricOverdueTasksCard", "tasks", onTasksOverdue],
    ["#metricOverdueCard", "journeys", onJourneysOverdue],
  ];
  targets.forEach(([sel, subtab, trigger]) => {
    const card = container.querySelector<HTMLElement>(sel);
    if (!card) return;
    card.addEventListener("click", () => open(subtab, trigger));
    card.addEventListener("keydown", (e) => {
      const key = (e as KeyboardEvent).key;
      if (key === "Enter" || key === " ") {
        e.preventDefault();
        open(subtab, trigger);
      }
    });
  });
}

/** Setup no longer has a top-level tab — a small gear in the status bar
 * reveals the Setup view directly (and clears the active top tab, since none
 * corresponds to it). Any subsequent top-tab click restores normal nav. */
function wireSetupLink(container: HTMLElement): void {
  const gear = container.querySelector<HTMLElement>("#statusSetupLink");
  gear?.addEventListener("click", (e) => {
    e.preventDefault();
    container.querySelectorAll<HTMLElement>(".cw-tab").forEach((t) => {
      t.classList.remove("active");
      if (t.hasAttribute("aria-selected")) t.setAttribute("aria-selected", "false");
    });
    container.querySelectorAll<HTMLElement>(".view").forEach((v) => v.classList.toggle("active", v.id === "view-setup"));
  });
}

/** Real logged-in manager's identity via the widget SDK — no manual login. */
/** Fills the header identity from the signed-in user, or hides it. There is
 * no fallback persona: showing an invented name and job title next to real
 * team data reads as a real colleague, so when the SDK gives us nobody the
 * block stays hidden instead. */
function applyViewerIdentity(container: HTMLElement, widgetApi: WidgetApi): void {
  const block = container.querySelector<HTMLElement>("#headerUser");
  widgetApi
    .getUserInformation()
    .then((user) => {
      const name = `${user.firstName || ""} ${user.lastName || ""}`.trim();
      if (!name) {
        if (block) block.hidden = true;
        return;
      }
      const initials = initialsOf(name);
      const roleLine = [user.position, user.location].filter(Boolean).join(" · ");

      setText(container, ".header-user-name", name);
      setText(container, ".header-user-avatar", initials);
      setText(container, ".header-user-role", roleLine);
      if (block) block.hidden = false;

      setText(container, "#setupViewerName", name);
      setText(container, "#setupViewerAvatar", initials);
      setText(container, "#setupViewerMeta", [user.department, user.location].filter(Boolean).join(" · ") || "—");
    })
    .catch(() => {
      // Outside a real widget host there is no signed-in user to show.
      if (block) block.hidden = true;
    });
}

/** The only real "setup" step: is a token configured, and does it actually
 * authenticate? A cheap GET /branch call proves both at once. */
function checkTokenStatus(container: HTMLElement, branchBase: string, apiToken: string): void {
  const badge = container.querySelector<HTMLElement>("#tokenStatusBadge");
  const text = container.querySelector<HTMLElement>("#tokenStatusText");
  if (!badge || !text) return;

  if (!apiToken) {
    badge.className = "live-badge demo";
    badge.textContent = "Not configured";
    text.textContent = "Paste your Staffbase Branch API token into this widget's configuration in Studio.";
    return;
  }

  staffbaseFetch(branchBase, apiToken, "/branch")
    .then((r) => {
      if (r.ok) {
        badge.className = "live-badge live";
        badge.textContent = "Connected";
        text.textContent = `Reachable · ${branchBase}`;
      } else {
        badge.className = "live-badge demo";
        badge.textContent = "Invalid";
        text.textContent = `Token rejected (HTTP ${r.status}) — check it was copied correctly.`;
      }
    })
    .catch(() => {
      badge.className = "live-badge demo";
      badge.textContent = "Unreachable";
      text.textContent = `Could not reach ${branchBase}.`;
    });
}

interface DiagnosticResult {
  label: string;
  ok: boolean;
  detail?: string;
}

/** The "BIT" (built-in test): a fuller self-check than the always-visible
 * token status above, tucked behind a small button rather than shown by
 * default — click it to actually exercise Journeys, Tasks, and Notifications
 * reachability with the configured token. */
function wireDiagnosticsButton(container: HTMLElement, branchBase: string, apiToken: string, tasksInstallationId: string): void {
  const btn = container.querySelector<HTMLButtonElement>("#runDiagnosticsBtn");
  const resultsEl = container.querySelector<HTMLElement>("#diagnosticsResults");
  if (!btn || !resultsEl) return;

  btn.addEventListener("click", async () => {
    if (!apiToken) {
      resultsEl.style.display = "";
      resultsEl.innerHTML = '<div class="ooo-meta">No token configured yet — nothing to test.</div>';
      return;
    }
    btn.disabled = true;
    const original = btn.textContent;
    btn.textContent = "Running…";
    resultsEl.style.display = "";
    resultsEl.innerHTML = '<div class="ooo-meta">Running checks…</div>';

    const results: DiagnosticResult[] = [];

    // Captures the HTTP status (or network-error message) on failure so a
    // "Fail" in this list is actually debuggable — e.g. distinguishing a
    // rejected token (401) from a CORS/network block, which look identical
    // as a bare boolean.
    async function check(label: string, fn: () => Promise<Response>) {
      try {
        const res = await fn();
        results.push({ label, ok: res.ok, detail: res.ok ? undefined : `HTTP ${res.status}` });
      } catch (e: any) {
        results.push({ label, ok: false, detail: e?.message || "network error" });
      }
    }

    await check("Token authenticates (GET /branch)", () => staffbaseFetch(branchBase, apiToken, "/branch"));
    await check("Journeys reachable", () => staffbaseFetch(branchBase, apiToken, "/branch/installations?limit=1"));
    await check("Tasks reachable", () =>
      staffbaseFetch(
        branchBase,
        apiToken,
        `/tasks/${tasksInstallationId}/task/search?updateDateFrom=2020-01-01T00:00:00.000Z&status=OPEN&limit=1`
      )
    );
    await check("Notifications endpoint reachable", () =>
      staffbaseFetch(branchBase, apiToken, "/branch/notifications", { method: "OPTIONS" })
    );

    resultsEl.innerHTML = "";
    results.forEach((r) => {
      const row = document.createElement("div");
      row.className = "ooo-row";
      row.innerHTML = '<span class="ooo-name"></span><span class="cw-pill"></span>';
      row.querySelector(".ooo-name")!.textContent = r.label + (r.detail ? ` (${r.detail})` : "");
      const pill = row.querySelector(".cw-pill")!;
      pill.classList.add(r.ok ? "ok" : "required");
      pill.textContent = r.ok ? "Pass" : "Fail";
      resultsEl.appendChild(row);
    });

    btn.disabled = false;
    btn.textContent = original;
  });
}

/** Exercises two widgetApi capabilities that could remove even more manual
 * setup later — surfaced as diagnostics rather than relied on yet, since
 * their real behavior (group-scoped filtering, Tasks-API-compatible JWTs)
 * can only be confirmed once this widget is actually installed live. */
function runSdkDiagnostics(container: HTMLElement, widgetApi: WidgetApi, tasksInstallationId: string): void {
  widgetApi
    .getUserList({ limit: 5 })
    .then((res) => {
      setText(container, "#sdkUserListStatus", `Available — org has ${res.total} users visible to this widget`);
    })
    .catch((err) => {
      setText(container, "#sdkUserListStatus", `Not available in this context (${err?.message || "error"})`);
    });

  widgetApi
    .getServiceToken(tasksInstallationId)
    .then((res) => {
      setText(
        container,
        "#sdkServiceTokenStatus",
        res.jwt ? "Available — JWT issued (not yet confirmed to authenticate against the Tasks API)" : "No token returned"
      );
    })
    .catch((err) => {
      setText(container, "#sdkServiceTokenStatus", `Not available in this context (${err?.message || "error"})`);
    });
}

interface JourneyEmployeeEntry {
  userId?: string;
  name: string;
  initials: string;
  journeyName: string;
  stepIndex: number;
  stepName: string | null;
  totalSteps: number;
  completed: boolean;
  daysOnStep?: number; // days waiting on the current step. Baseline entries set
  // this directly; real entries derive it from the current step's
  // userState.lastReceivedAt (see fetchJourneysEmployees).
}

const OVERDUE_THRESHOLD_DAYS = 3;
const CRITICAL_THRESHOLD_DAYS = 6;

// Baseline entries so the panel always shows something usable even before a
// real backend connection exists; real entries fetched from the branch get
// appended alongside these, not swapped in for them. Spans well beyond new-hire
// onboarding — journeys are journeys, not just a preboarding concept — and a
// few names are shared with other panels (Alicia Ford, Sam Whitfield) on
// purpose, to read as one continuous employee story across the dashboard
// rather than disconnected demo fixtures.
const BASELINE_EMPLOYEES_TEMPLATE: JourneyEmployeeEntry[] = [
  // New Hire - Pre Onboarding
  { name: "Jamie Cole", initials: "JC", journeyName: "New Hire - Pre Onboarding", stepIndex: 2, stepName: "~1 Week Out – Paperwork & Compliance", totalSteps: 4, completed: false, daysOnStep: 4 },
  { name: "Priya Shah", initials: "PS", journeyName: "New Hire - Pre Onboarding", stepIndex: 4, stepName: null, totalSteps: 4, completed: true, daysOnStep: 0 },
  { name: "Chris Diaz", initials: "CD", journeyName: "New Hire - Pre Onboarding", stepIndex: 1, stepName: "~10 Days Out – Set Up Your Profile", totalSteps: 4, completed: false, daysOnStep: 5 },

  // Frontline to Department Supervisor
  { name: "Derek Simmons", initials: "DS", journeyName: "Frontline to Department Supervisor", stepIndex: 1, stepName: "Manager Endorsement & Approval", totalSteps: 5, completed: false, daysOnStep: 2 },

  // Inter-Club Transfer
  { name: "Natalie Cho", initials: "NC", journeyName: "Inter-Club Transfer", stepIndex: 1, stepName: "Receiving Club Confirmation", totalSteps: 4, completed: false, daysOnStep: 6 },

  // AGM/GM Leadership Pipeline
  { name: "Daniel Esposito", initials: "DE", journeyName: "AGM/GM Leadership Pipeline", stepIndex: 2, stepName: "Club P&L Training", totalSteps: 4, completed: false, daysOnStep: 1 },

  // Certification Maintenance
  { name: "Zoe Bennett", initials: "ZB", journeyName: "Certification Maintenance", stepIndex: 4, stepName: null, totalSteps: 4, completed: true, daysOnStep: 0 },

  // Seasonal Status Transitions
  { name: "Owen Park", initials: "OP", journeyName: "Seasonal Status Transitions", stepIndex: 1, stepName: "Equipment & Badge Return", totalSteps: 4, completed: false, daysOnStep: 1 },

  // Annual Safety & Policy Audits
  { name: "Felicia Grant", initials: "FG", journeyName: "Annual Safety & Policy Audits", stepIndex: 0, stepName: "OSHA Standards Re-Acknowledgment", totalSteps: 3, completed: false, daysOnStep: 8 },

  // Performance Review & Merit Cycle
  { name: "Trevor Nash", initials: "TN", journeyName: "Performance Review & Merit Cycle", stepIndex: 2, stepName: "Merit Increase Approved", totalSteps: 4, completed: false, daysOnStep: 2 },

  // Corrective Action & Coaching — same person flagged for Timecard Discrepancy in Pay Discrepancy Log
  { name: "Alicia Ford", initials: "AF", journeyName: "Corrective Action & Coaching", stepIndex: 1, stepName: "Coaching Conversation Documented", totalSteps: 4, completed: false, daysOnStep: 5 },

  // Workplace Incident & Injury (Workers' Comp)
  { name: "Bradley Simms", initials: "BS", journeyName: "Workplace Incident & Injury (Workers' Comp)", stepIndex: 2, stepName: "Light-Duty Restrictions Coordinated with AGM", totalSteps: 4, completed: false, daysOnStep: 4 },

  // Leave Return & Re-Integration — same person currently on FMLA in the Leave of Absence Tracker
  { name: "Sam Whitfield", initials: "SW", journeyName: "Leave Return & Re-Integration", stepIndex: 0, stepName: "Return Date Confirmed", totalSteps: 4, completed: false, daysOnStep: 1 },

  // Offboarding & Asset Reclamation
  { name: "Patricia Yoon", initials: "PY", journeyName: "Offboarding & Asset Reclamation", stepIndex: 3, stepName: "Final Payroll Calculated", totalSteps: 4, completed: false, daysOnStep: 2 },
];

// Real journeys vary widely in length (confirmed live: 4 and 5 steps seen
// on this branch already, and nothing caps it at 4) — the template above
// defaults most entries to 4 for readability, so this gives each distinct
// journey a random length between 3 and 7 steps instead, and rescales each
// employee's step index proportionally so their relative progress still
// makes sense. Computed once at module load (fresh spread each time the
// widget mounts), not per render.
const JOURNEY_STEP_MIN = 3;
const JOURNEY_STEP_MAX = 7;

function randomizeJourneyStepCounts(employees: JourneyEmployeeEntry[]): JourneyEmployeeEntry[] {
  const totalsByJourney = new Map<string, number>();
  const span = JOURNEY_STEP_MAX - JOURNEY_STEP_MIN + 1;
  employees.forEach((e) => {
    if (!totalsByJourney.has(e.journeyName)) {
      totalsByJourney.set(e.journeyName, JOURNEY_STEP_MIN + Math.floor(Math.random() * span));
    }
  });
  return employees.map((e) => {
    const newTotal = totalsByJourney.get(e.journeyName)!;
    if (e.completed) return { ...e, totalSteps: newTotal, stepIndex: newTotal };
    const ratio = e.totalSteps > 0 ? e.stepIndex / e.totalSteps : 0;
    const newStepIndex = Math.min(newTotal - 1, Math.max(0, Math.round(ratio * newTotal)));
    return { ...e, totalSteps: newTotal, stepIndex: newStepIndex };
  });
}

const BASELINE_EMPLOYEES: JourneyEmployeeEntry[] = randomizeJourneyStepCounts(BASELINE_EMPLOYEES_TEMPLATE);

/** Client-side port of what used to be the backend's /api/journeys/employees:
 * lists every journey installation on the branch (not just onboarding),
 * pulls each one's report, and resolves real per-employee progress.
 *
 * Verified live against a real branch (2026-08-23): userStates entries key
 * their user by `id`, not `userId` as originally assumed — that mismatch
 * meant this always silently resolved zero real employees before. The
 * report also already inlines a `users: {id: {name, username}}` map, so
 * names come from that instead of a redundant GET /users/{id} per person.
 *
 * Completion is read from `status` (also not `completed`/`state` as
 * originally assumed). Only "not read" has been observed live so far (no
 * real completed example exists on the tested branch yet) — this endpoint
 * is undocumented (confirmed: absent from Staffbase's public API docs, and
 * a separate org's own "inofficial" endpoint notes have no captured sample
 * for this report either), so treating anything other than "not read" as
 * done is the best inference available, not a confirmed enum. Revisit once
 * a real "read"/"completed" example is observed. */
async function fetchJourneysEmployees(branchBase: string, apiToken: string): Promise<JourneyEmployeeEntry[]> {
  const installsRes = await staffbaseFetch(branchBase, apiToken, "/branch/installations?limit=200");
  if (!installsRes.ok) throw new Error("HTTP " + installsRes.status);
  const installsData = await installsRes.json();
  const journeyInstalls: any[] = (installsData.data || []).filter((i: any) => i.pluginId === "journeys");

  const reports = await Promise.all(
    journeyInstalls.map(async (j) => {
      try {
        const r = await staffbaseFetch(branchBase, apiToken, `/branch/journeys/${j.id}/report`);
        if (!r.ok) return null;
        const report = await r.json();
        return { journeyName: (j.title || "").trim() || "Untitled Journey", report };
      } catch {
        return null;
      }
    })
  );

  const validReports = reports.filter((r): r is { journeyName: string; report: any } => !!r && !!r.report?.steps?.length);

  const allIds = new Set<string>();
  validReports.forEach(({ report }) => {
    report.steps.forEach((s: any) => (s.userStates || []).forEach((u: any) => u?.id && allIds.add(u.id)));
  });
  const idsMissingFromReport = Array.from(allIds).filter((id) => {
    return !validReports.some(({ report }) => report.users && report.users[id]);
  });
  const fallbackUsers = idsMissingFromReport.length ? await resolveUsers(branchBase, apiToken, idsMissingFromReport) : {};

  function resolveName(uid: string, report: any): string {
    const inlineUser = report.users && report.users[uid];
    if (inlineUser?.name) return inlineUser.name;
    return nameOf(fallbackUsers[uid]);
  }

  const entries: JourneyEmployeeEntry[] = [];
  validReports.forEach(({ journeyName, report }) => {
    const rawSteps = report.steps;
    const ids = new Set<string>();
    rawSteps.forEach((s: any) => (s.userStates || []).forEach((u: any) => u?.id && ids.add(u.id)));
    ids.forEach((uid) => {
      const name = resolveName(uid, report);
      let stepIndex = rawSteps.length;
      for (let i = 0; i < rawSteps.length; i++) {
        const state = (rawSteps[i].userStates || []).find((u: any) => u?.id === uid);
        const isDone = !!state && !!state.status && state.status !== "not read";
        if (!isDone) {
          stepIndex = i;
          break;
        }
      }
      const completed = stepIndex >= rawSteps.length;
      // Real "days waiting": the API exposes no per-step assigned timestamp,
      // and the *current* (not-yet-delivered) step has null timestamps —
      // only the steps a person has already been pushed carry lastReceivedAt.
      // So we take the most recent lastReceivedAt across their userStates:
      // days since they were last advanced, while the journey is still
      // unfinished, is a genuine overdue signal. This flows real employees
      // into the Overdue Journey Steps panel (and its reminders), not just
      // baseline fixtures. Verified live against real userStates.
      let daysOnStep: number | undefined;
      if (!completed) {
        let latestReceived = 0;
        rawSteps.forEach((s: any) => {
          const st = (s.userStates || []).find((u: any) => u?.id === uid);
          if (st?.lastReceivedAt) {
            const t = new Date(st.lastReceivedAt).getTime();
            if (!Number.isNaN(t) && t > latestReceived) latestReceived = t;
          }
        });
        if (latestReceived > 0) daysOnStep = Math.max(0, Math.floor((Date.now() - latestReceived) / 86400000));
      }
      entries.push({
        userId: uid,
        name,
        initials: initialsOf(name),
        journeyName,
        stepIndex,
        stepName: completed ? null : rawSteps[stepIndex].name,
        totalSteps: rawSteps.length,
        completed,
        daysOnStep,
      });
    });
  });

  return entries;
}

// POST /branch/notifications (Notifications API, operation
// sendAccessorsNotification). Payload shape verified live (2026-08-24, → 201
// {notificationId}) and against the official spec at
// developers.staffbase.com/openapi/notificationsapi.yaml:
//   { accessorIds: [id], content: { <locale>: { text } }, link? }
// accessorIds is TOP-LEVEL (the nested `recipients.accessorIds` form belongs
// to the deprecated /notifications endpoint), and content is a locale-keyed
// map whose leaf field is `text` — NOT the { title, message } the original
// code sent, which the API rejected with 400 "could not parse".
function sendNotification(branchBase: string, apiToken: string, userId: string, title: string, message: string, link?: string): Promise<boolean> {
  const body: Record<string, unknown> = {
    accessorIds: [userId],
    content: { en_US: { text: message || title } },
  };
  if (link) body.link = link;
  return staffbaseFetch(branchBase, apiToken, "/branch/notifications", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
    .then((r) => r.ok)
    .catch(() => false);
}

// Resolves a real task list to create tasks in. There's no list-index
// endpoint used here, but every existing task carries its taskListId, so
// we borrow the list of an existing open task (cached after first lookup).
// (GET /tasks/{inst}/lists does enumerate lists — see fetchChecklistProgress.)
// Verified live (2026-08-23): POST /tasks/{inst}/task with a valid
// taskListId returns 201, dueDate round-trips, and DELETE removes it.
let cachedTaskListId: string | null = null;
async function getDefaultTaskListId(branchBase: string, apiToken: string, tasksInstallationId: string): Promise<string | null> {
  if (cachedTaskListId) return cachedTaskListId;
  try {
    const res = await staffbaseFetch(
      branchBase,
      apiToken,
      `/tasks/${tasksInstallationId}/task/search?updateDateFrom=2020-01-01T00:00:00.000Z&status=OPEN&limit=1`
    );
    if (!res.ok) return null;
    const data = await res.json();
    cachedTaskListId = (data.entries || [])[0]?.taskListId || null;
    return cachedTaskListId;
  } catch {
    return null;
  }
}

interface NewTask {
  title: string;
  description?: string;
  assigneeIds: string[];
  priority?: string;
  dueDate?: string;
}

function createTask(branchBase: string, apiToken: string, tasksInstallationId: string, taskListId: string, task: NewTask): Promise<boolean> {
  return staffbaseFetch(branchBase, apiToken, `/tasks/${tasksInstallationId}/task`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: task.title,
      description: task.description || "",
      priority: task.priority || "Priority_2",
      taskListId,
      assigneeIds: task.assigneeIds,
      dueDate: task.dueDate,
    }),
  })
    .then((r) => r.ok)
    .catch(() => false);
}

/** Puts a button into a "Sending…" state, then to a success label (auto-
 * reverting) or back to its original text on failure. Returns the finisher. */
function flashButton(btn: HTMLButtonElement, doneLabel: string): (ok: boolean) => void {
  const original = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Sending…";
  return (ok: boolean) => {
    btn.textContent = ok ? doneLabel : original;
    btn.disabled = false;
    if (ok) setTimeout(() => (btn.textContent = original), 2500);
  };
}

/** Small inline SVG donut showing journey completion for one employee.
 * Everything drawn here is code-derived (numbers), never user input, so the
 * innerHTML assignment at the call site stays XSS-safe. */
function progressRing(completedSteps: number, totalSteps: number, done: boolean): string {
  const size = 44;
  const stroke = 4;
  const r = (size - stroke) / 2;
  const circumference = 2 * Math.PI * r;
  const pct = totalSteps > 0 ? Math.max(0, Math.min(1, completedSteps / totalSteps)) : 0;
  const offset = circumference * (1 - pct);
  const fillClass = "prog-ring-fill" + (done ? "" : " partial");
  return (
    `<svg class="prog-ring" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="${completedSteps} of ${totalSteps} steps complete">` +
    `<circle class="prog-ring-track" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke-width="${stroke}"/>` +
    `<circle class="${fillClass}" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke-width="${stroke}" stroke-linecap="round" ` +
    `stroke-dasharray="${circumference.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" transform="rotate(-90 ${size / 2} ${size / 2})"/>` +
    `<text class="prog-ring-text" x="50%" y="50%" text-anchor="middle" dominant-baseline="central">${completedSteps}/${totalSteps}</text>` +
    `</svg>`
  );
}

function initJourneyProgress(
  container: HTMLElement,
  branchBase: string,
  apiToken: string,
  tasksInstallationId: string,
  demoMode: boolean
): { setOverdueFilterActive: () => void } {
  // In demo mode the built-in sample journeys are blended in; with it off the
  // panel shows only what the live Journeys API returns.
  const baselineEmployees = demoMode ? BASELINE_EMPLOYEES : [];
  const metaEl = container.querySelector<HTMLElement>("#journeyProgressMeta");
  const badgeEl = container.querySelector<HTMLElement>("#journeyProgressBadge");
  const listEl = container.querySelector<HTMLElement>("#journeyProgressList");
  const overdueTitleEl = container.querySelector<HTMLElement>("#overdueStepsTitle");
  const overdueListEl = container.querySelector<HTMLElement>("#overdueStepsList");
  const overdueCriticalEl = container.querySelector<HTMLElement>("#overdueStepsCritical");
  const metricOverdueEl = container.querySelector<HTMLElement>("#metricOverdueValue");
  const typeFilterEl = container.querySelector<HTMLSelectElement>("#journeyTypeFilter");
  const sortSelectEl = container.querySelector<HTMLSelectElement>("#journeySortSelect");
  const overdueToggleEl = container.querySelector<HTMLButtonElement>("#journeyOverdueToggle");
  const clearBtnEl = container.querySelector<HTMLButtonElement>("#journeyFilterClearBtn");
  if (!metaEl || !badgeEl || !listEl || !overdueTitleEl || !overdueListEl) {
    return { setOverdueFilterActive: () => {} };
  }

  function renderEmployeeList(entries: JourneyEmployeeEntry[]) {
    listEl!.innerHTML = "";
    const byName = new Map<string, JourneyEmployeeEntry[]>();
    entries.forEach((e) => {
      if (!byName.has(e.name)) byName.set(e.name, []);
      byName.get(e.name)!.push(e);
    });
    byName.forEach((rows, name) => {
      const group = document.createElement("div");
      group.className = "task-group";
      const nameEl = document.createElement("div");
      nameEl.className = "task-group-name";
      nameEl.textContent = name;
      group.appendChild(nameEl);
      rows.forEach((r) => {
        const item = document.createElement("div");
        item.className = "task-item";
        // completedSteps = current step index (0-based) = number already done;
        // a fully completed journey has stepIndex === totalSteps.
        const completedSteps = Math.min(r.stepIndex, r.totalSteps);
        const ringCell = document.createElement("span");
        ringCell.className = "roster-ring-cell";
        ringCell.innerHTML = progressRing(completedSteps, r.totalSteps, r.completed);
        const titleEl = document.createElement("span");
        titleEl.className = "task-item-title";
        titleEl.textContent = r.completed
          ? r.journeyName
          : `${r.journeyName} · Step ${r.stepIndex + 1} of ${r.totalSteps}${r.stepName ? " · " + r.stepName : ""}`;
        item.appendChild(titleEl);
        item.appendChild(ringCell);
        group.appendChild(item);
      });
      listEl!.appendChild(group);
    });
  }

  let lastOverdue: JourneyEmployeeEntry[] = [];

  // Filter/sort state for the "By Employee" list — independent of the
  // Overdue Journey Steps panel below, which always shows the full overdue
  // set regardless of what's selected here.
  let allJourneyEmployees: JourneyEmployeeEntry[] = [];
  let journeyTypeFilterValue = "";
  let journeySortMode: "name" | "behind" | "journey" = "name";
  let journeyOverdueOnly = false;

  function populateJourneyTypeFilter(entries: JourneyEmployeeEntry[]) {
    if (!typeFilterEl) return;
    const previous = typeFilterEl.value;
    typeFilterEl.innerHTML = "";
    const allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = "All Journeys";
    typeFilterEl.appendChild(allOpt);
    Array.from(new Set(entries.map((e) => e.journeyName)))
      .sort((a, b) => a.localeCompare(b))
      .forEach((journeyName) => {
        const opt = document.createElement("option");
        opt.value = journeyName;
        opt.textContent = journeyName;
        typeFilterEl!.appendChild(opt);
      });
    if (previous && entries.some((e) => e.journeyName === previous)) typeFilterEl.value = previous;
  }

  function sortJourneyEntries(entries: JourneyEmployeeEntry[], mode: typeof journeySortMode): JourneyEmployeeEntry[] {
    const sorted = entries.slice();
    if (mode === "name") {
      sorted.sort((a, b) => a.name.localeCompare(b.name));
    } else if (mode === "behind") {
      sorted.sort((a, b) => (b.completed ? -1 : b.daysOnStep || 0) - (a.completed ? -1 : a.daysOnStep || 0));
    } else {
      sorted.sort((a, b) => a.journeyName.localeCompare(b.journeyName) || a.name.localeCompare(b.name));
    }
    return sorted;
  }

  function applyJourneyFilters() {
    let entries = allJourneyEmployees.slice();
    if (journeyTypeFilterValue) entries = entries.filter((e) => e.journeyName === journeyTypeFilterValue);
    if (journeyOverdueOnly) {
      entries = entries.filter((e) => !e.completed && typeof e.daysOnStep === "number" && e.daysOnStep > OVERDUE_THRESHOLD_DAYS);
    }
    renderEmployeeList(sortJourneyEntries(entries, journeySortMode));
  }

  function setJourneyEmployees(entries: JourneyEmployeeEntry[]) {
    allJourneyEmployees = entries;
    populateJourneyTypeFilter(entries);
    applyJourneyFilters();
  }

  typeFilterEl?.addEventListener("change", () => {
    journeyTypeFilterValue = typeFilterEl.value;
    applyJourneyFilters();
  });
  sortSelectEl?.addEventListener("change", () => {
    journeySortMode = sortSelectEl.value as typeof journeySortMode;
    applyJourneyFilters();
  });
  overdueToggleEl?.addEventListener("click", () => {
    journeyOverdueOnly = !journeyOverdueOnly;
    overdueToggleEl.classList.toggle("active", journeyOverdueOnly);
    applyJourneyFilters();
  });
  clearBtnEl?.addEventListener("click", () => {
    journeyTypeFilterValue = "";
    journeySortMode = "name";
    journeyOverdueOnly = false;
    if (typeFilterEl) typeFilterEl.value = "";
    if (sortSelectEl) sortSelectEl.value = "name";
    overdueToggleEl?.classList.remove("active");
    applyJourneyFilters();
  });

  // A journey reminder is BOTH a real assigned task (so it lands in the
  // person's task list) AND a push notification — per the requirement that
  // "send reminder creates a task for the individual and also as a reminder
  // notification". Returns false only if there's nothing real to act on
  // (baseline entry with no userId, or no token configured).
  function remindJourneyPerson(person: JourneyEmployeeEntry): Promise<boolean> {
    if (!person.userId || !apiToken) return Promise.resolve(false);
    const critical = (person.daysOnStep || 0) >= CRITICAL_THRESHOLD_DAYS;
    const stepLabel = person.stepName || "your current step";
    const title = `Journey step due: ${stepLabel}`;
    const message = `Reminder: please complete "${stepLabel}" in ${person.journeyName}.`;
    const dueDate = new Date(Date.now() + 3 * 86400000).toISOString();
    const notif = sendNotification(branchBase, apiToken, person.userId, "Journey step reminder", message);
    const taskP = getDefaultTaskListId(branchBase, apiToken, tasksInstallationId).then((listId) =>
      listId
        ? createTask(branchBase, apiToken, tasksInstallationId, listId, {
            title,
            description: message,
            assigneeIds: [person.userId!],
            priority: critical ? "Priority_1" : "Priority_2",
            dueDate,
          })
        : false
    );
    return Promise.all([notif, taskP]).then(([n, t]) => n || t);
  }

  function renderOverdueSteps(entries: JourneyEmployeeEntry[]) {
    const overdue = entries
      .filter((e) => !e.completed && typeof e.daysOnStep === "number" && e.daysOnStep > OVERDUE_THRESHOLD_DAYS)
      .sort((a, b) => (b.daysOnStep || 0) - (a.daysOnStep || 0));
    lastOverdue = overdue;

    const criticalCount = overdue.filter((e) => (e.daysOnStep || 0) >= CRITICAL_THRESHOLD_DAYS).length;
    overdueTitleEl!.textContent = "Overdue Journey Steps" + (overdue.length ? ` · ${overdue.length}` : "");
    if (overdueCriticalEl) {
      if (criticalCount) {
        overdueCriticalEl.style.display = "";
        overdueCriticalEl.textContent = `${criticalCount} critical`;
      } else {
        overdueCriticalEl.style.display = "none";
      }
    }
    if (metricOverdueEl) metricOverdueEl.textContent = String(overdue.length);

    overdueListEl!.innerHTML = "";
    if (!overdue.length) {
      const empty = document.createElement("div");
      empty.className = "ooo-meta";
      empty.textContent = "No overdue steps right now.";
      overdueListEl!.appendChild(empty);
      return;
    }

    // Grouped by employee (like the other panels) so a person stuck on
    // multiple steps reads as one entry, not scattered rows — sorted so the
    // most-overdue people surface first within the group order.
    const byName = new Map<string, JourneyEmployeeEntry[]>();
    overdue.forEach((e) => {
      if (!byName.has(e.name)) byName.set(e.name, []);
      byName.get(e.name)!.push(e);
    });
    byName.forEach((rows, name) => {
      const group = document.createElement("div");
      group.className = "task-group";

      const head = document.createElement("div");
      head.className = "task-group-head";
      const nameEl = document.createElement("div");
      nameEl.className = "task-group-name";
      nameEl.textContent = name;
      head.appendChild(nameEl);

      // Per-person reminder: creates a task + fires a notification for this
      // one employee. Uses their most-overdue entry as the task subject.
      const person = rows.slice().sort((a, b) => (b.daysOnStep || 0) - (a.daysOnStep || 0))[0];
      const remindBtn = document.createElement("button");
      remindBtn.className = "remind-btn";
      remindBtn.textContent = "Remind";
      remindBtn.addEventListener("click", () => {
        const done = flashButton(remindBtn, "Reminded");
        remindJourneyPerson(person).then(done);
      });
      head.appendChild(remindBtn);
      group.appendChild(head);

      rows.forEach((e) => {
        const item = document.createElement("div");
        item.className = "task-item";
        item.innerHTML = '<span class="task-item-title"></span><span class="cw-pill"></span>';
        item.querySelector(".task-item-title")!.textContent = `${e.journeyName} · ${e.stepName}`;
        const pill = item.querySelector(".cw-pill")!;
        const critical = (e.daysOnStep || 0) >= CRITICAL_THRESHOLD_DAYS;
        pill.classList.add(critical ? "required" : "warn");
        pill.textContent = `${critical ? "Critical" : "Attention"} · ${e.daysOnStep}d`;
        group.appendChild(item);
      });
      overdueListEl!.appendChild(group);
    });
  }

  function renderBaselineOnly() {
    metaEl!.textContent = `${baselineEmployees.length} tracked`;
    badgeEl!.style.display = "none";
    setJourneyEmployees(baselineEmployees);
    renderOverdueSteps(baselineEmployees);
  }

  if (!apiToken) {
    renderBaselineOnly();
  } else {
    fetchJourneysEmployees(branchBase, apiToken)
      .then((real) => {
        const combined = baselineEmployees.concat(real);
        const journeyCount = new Set(combined.map((e) => e.journeyName)).size;
        metaEl!.textContent = `${combined.length} tracked across ${journeyCount} journeys`;
        if (real.length) {
          badgeEl!.style.display = "";
          badgeEl!.className = "live-badge live";
          badgeEl!.textContent = "Live";
        } else {
          badgeEl!.style.display = "none";
        }
        setJourneyEmployees(combined);
        renderOverdueSteps(combined);
      })
      .catch(renderBaselineOnly);
  }

  const sendRemindersBtn = container.querySelector<HTMLButtonElement>("#sendRemindersBtn");
  sendRemindersBtn?.addEventListener("click", () => {
    // One reminder (task + notification) per distinct person, using their
    // most-overdue step, so someone stuck on several steps isn't spammed.
    const byUser = new Map<string, JourneyEmployeeEntry>();
    lastOverdue
      .filter((e) => e.userId)
      .forEach((e) => {
        const existing = byUser.get(e.userId!);
        if (!existing || (e.daysOnStep || 0) > (existing.daysOnStep || 0)) byUser.set(e.userId!, e);
      });
    const people = Array.from(byUser.values());
    const done = flashButton(sendRemindersBtn, "Reminders Sent");
    if (!people.length || !apiToken) {
      // Baseline entries (or no token configured) have nothing real to
      // notify — honest visual confirmation, not a fake API claim.
      done(true);
      return;
    }
    Promise.all(people.map(remindJourneyPerson))
      .then((results) => done(results.some(Boolean)))
      .catch(() => done(false));
  });

  return {
    setOverdueFilterActive: () => {
      journeyOverdueOnly = true;
      overdueToggleEl?.classList.add("active");
      applyJourneyFilters();
    },
  };
}

interface TaskItem {
  title: string;
  priority: string;
  status: string;
  dueDate?: string;
  daysOverdue?: number;
}
interface TaskGroup {
  name: string;
  tasks: TaskItem[];
}
interface RoleChangeMember {
  name: string;
  title: string;
  userId?: string;
}
interface OverdueTaskEntry {
  userId?: string;
  name: string;
  title: string;
  dueDate?: string;
  daysOverdue: number;
}

// Real dueDate field confirmed live on Tasks API entries — this is a genuine
// calculation (past-due assigned tasks), not a fabricated count. These
// baseline entries render only in demo mode, alongside whatever is really
// overdue on the branch.
const BASELINE_OVERDUE_TASKS: OverdueTaskEntry[] = [
  { name: "Devon Marks", title: "Submit monthly facilities compliance checklist", daysOverdue: 4 },
  { name: "Zack Hall", title: "Renew CPR/AED certification", daysOverdue: 9 },
];

/** Client-side port of what used to be the backend's /api/tasks: fetches
 * open tasks, groups by assignee, resolves real names, and computes which
 * assigned tasks are genuinely past their real dueDate. */
async function fetchTeamTasksData(branchBase: string, apiToken: string, tasksInstallationId: string) {
  const url = `/tasks/${tasksInstallationId}/task/search?updateDateFrom=2020-01-01T00:00:00.000Z&status=OPEN&limit=50`;
  const res = await staffbaseFetch(branchBase, apiToken, url);
  if (!res.ok) throw new Error("HTTP " + res.status);
  const data = await res.json();
  const entries: any[] = data.entries || [];

  const idsNeeded = Array.from(new Set(entries.flatMap((t) => t.assigneeIds || [])));
  const users = await resolveUsers(branchBase, apiToken, idsNeeded);

  const groups: Record<string, TaskItem[]> = {};
  const order: string[] = [];
  const roleChangeMembers: RoleChangeMember[] = [];
  const overdueTasks: OverdueTaskEntry[] = [];
  const now = new Date();
  let assignedCount = 0;

  entries.forEach((t) => {
    const aid = (t.assigneeIds || [])[0];
    if (!aid) return; // no need for unassigned tasks — only show what's actually assigned
    const user = users[aid];
    const name = nameOf(user);
    if (!groups[name]) {
      groups[name] = [];
      order.push(name);
    }
    let daysOverdue: number | undefined;
    if (t.dueDate) {
      const dueDt = new Date(t.dueDate);
      if (dueDt < now) daysOverdue = Math.max(1, Math.floor((now.getTime() - dueDt.getTime()) / 86400000));
    }
    groups[name].push({ title: t.title, priority: t.priority, status: t.status === "OPEN" ? "Open" : t.status, dueDate: t.dueDate, daysOverdue });
    assignedCount++;
    if (user) {
      const profile = user.profile || {};
      const titleField = user.position || profile.position || profile.title || "Team Member";
      if (!roleChangeMembers.some((m) => m.userId === aid)) roleChangeMembers.push({ userId: aid, name, title: titleField });
    }
    if (daysOverdue !== undefined) {
      overdueTasks.push({ userId: aid, name, title: t.title, dueDate: t.dueDate, daysOverdue });
    }
  });

  return {
    totalOpen: assignedCount,
    peopleCount: order.length,
    groups: order.map((n) => ({ name: n, tasks: groups[n] })),
    roleChangeMembers,
    overdueTasks,
  };
}

function initTeamTasksAndRoleChange(
  container: HTMLElement,
  branchBase: string,
  apiToken: string,
  tasksInstallationId: string,
  demoMode: boolean
): { getUserId: (name: string) => string | undefined; setOverdueFilterActive: () => void } {
  const tasksMetaEl = container.querySelector<HTMLElement>("#tasksMeta");
  const tasksBadgeEl = container.querySelector<HTMLElement>("#tasksBadge");
  const tasksListEl = container.querySelector<HTMLElement>("#tasksList");
  const memberSelect = container.querySelector<HTMLSelectElement>("#promoMember");
  const currentTitleEl = container.querySelector<HTMLElement>("#promoCurrentTitle");
  const promoBadgeEl = container.querySelector<HTMLElement>("#promoBadge");
  const overdueTasksMetaEl = container.querySelector<HTMLElement>("#overdueTasksMeta");
  const overdueTasksBadgeEl = container.querySelector<HTMLElement>("#overdueTasksBadge");
  const overdueTasksListEl = container.querySelector<HTMLElement>("#overdueTasksList");
  const overdueTasksCriticalEl = container.querySelector<HTMLElement>("#overdueTasksCritical");
  const metricOverdueTasksEl = container.querySelector<HTMLElement>("#metricOverdueTasksValue");
  const taskMemberFilterEl = container.querySelector<HTMLSelectElement>("#taskMemberFilter");
  const taskSortSelectEl = container.querySelector<HTMLSelectElement>("#taskSortSelect");
  const taskOverdueToggleEl = container.querySelector<HTMLButtonElement>("#taskOverdueToggle");
  const taskFilterClearBtnEl = container.querySelector<HTMLButtonElement>("#taskFilterClearBtn");

  let titleByName: Record<string, string> = {};
  let userIdByName: Record<string, string> = {};
  let lastOverdueTasks: OverdueTaskEntry[] = [];

  // Overdue team tasks already exist as tasks, so a reminder here is a
  // notification only (no new task created) — per the requirement that this
  // is triggered through the notifications API.
  function remindTaskPerson(entry: OverdueTaskEntry): Promise<boolean> {
    if (!entry.userId || !apiToken) return Promise.resolve(false);
    const message = `Reminder: "${entry.title}" is ${entry.daysOverdue} day${entry.daysOverdue === 1 ? "" : "s"} past due.`;
    return sendNotification(branchBase, apiToken, entry.userId, "Overdue task reminder", message);
  }

  function renderOverdueTeamTasks(entries: OverdueTaskEntry[], isLive: boolean) {
    if (!overdueTasksMetaEl || !overdueTasksListEl) return;
    const sorted = entries.slice().sort((a, b) => b.daysOverdue - a.daysOverdue);
    lastOverdueTasks = sorted;
    const criticalCount = sorted.filter((e) => e.daysOverdue >= CRITICAL_THRESHOLD_DAYS).length;

    overdueTasksMetaEl.textContent = `${sorted.length} past due`;
    if (metricOverdueTasksEl) metricOverdueTasksEl.textContent = String(sorted.length);
    if (overdueTasksCriticalEl) {
      if (criticalCount) {
        overdueTasksCriticalEl.style.display = "";
        overdueTasksCriticalEl.textContent = `${criticalCount} critical`;
      } else {
        overdueTasksCriticalEl.style.display = "none";
      }
    }
    if (overdueTasksBadgeEl) {
      if (isLive) {
        overdueTasksBadgeEl.style.display = "";
        overdueTasksBadgeEl.className = "live-badge live";
        overdueTasksBadgeEl.textContent = "Live";
      } else {
        overdueTasksBadgeEl.style.display = "none";
      }
    }

    overdueTasksListEl.innerHTML = "";
    if (!sorted.length) {
      const empty = document.createElement("div");
      empty.className = "ooo-meta";
      empty.textContent = "Nothing past due right now.";
      overdueTasksListEl.appendChild(empty);
      return;
    }

    // Grouped by assignee, most-overdue first, same visual language as the
    // Overdue Journey Steps and Team Tasks panels.
    const byName = new Map<string, OverdueTaskEntry[]>();
    sorted.forEach((e) => {
      if (!byName.has(e.name)) byName.set(e.name, []);
      byName.get(e.name)!.push(e);
    });
    byName.forEach((rows, name) => {
      const group = document.createElement("div");
      group.className = "task-group";

      const head = document.createElement("div");
      head.className = "task-group-head";
      const nameEl = document.createElement("div");
      nameEl.className = "task-group-name";
      nameEl.textContent = name;
      head.appendChild(nameEl);

      // Per-person reminder: notification only, for this person's most-
      // overdue task.
      const worst = rows.slice().sort((a, b) => b.daysOverdue - a.daysOverdue)[0];
      const remindBtn = document.createElement("button");
      remindBtn.className = "remind-btn";
      remindBtn.textContent = "Remind";
      remindBtn.addEventListener("click", () => {
        const done = flashButton(remindBtn, "Reminded");
        remindTaskPerson(worst).then(done);
      });
      head.appendChild(remindBtn);
      group.appendChild(head);

      rows.forEach((e) => {
        const item = document.createElement("div");
        item.className = "task-item";
        item.innerHTML = '<span class="task-item-title"></span><span class="cw-pill required"></span>';
        item.querySelector(".task-item-title")!.textContent = e.title;
        const critical = e.daysOverdue >= CRITICAL_THRESHOLD_DAYS;
        const pill = item.querySelector(".cw-pill")!;
        pill.className = "cw-pill " + (critical ? "required" : "warn");
        pill.textContent = `${critical ? "Critical" : "Past Due"} · ${e.daysOverdue}d`;
        group.appendChild(item);
      });
      overdueTasksListEl.appendChild(group);
    });
  }

  const sendTaskRemindersBtn = container.querySelector<HTMLButtonElement>("#sendTaskRemindersBtn");
  sendTaskRemindersBtn?.addEventListener("click", () => {
    // One notification per distinct person, for their most-overdue task.
    const byUser = new Map<string, OverdueTaskEntry>();
    lastOverdueTasks
      .filter((e) => e.userId)
      .forEach((e) => {
        const existing = byUser.get(e.userId!);
        if (!existing || e.daysOverdue > existing.daysOverdue) byUser.set(e.userId!, e);
      });
    const people = Array.from(byUser.values());
    const done = flashButton(sendTaskRemindersBtn, "Reminders Sent");
    if (!people.length || !apiToken) {
      done(true);
      return;
    }
    Promise.all(people.map(remindTaskPerson))
      .then((results) => done(results.some(Boolean)))
      .catch(() => done(false));
  });

  // Sample data blended in only when demo mode is on.
  const BASELINE_TASKS: TaskGroup[] = demoMode
    ? [
        { name: "Jamie Cole", tasks: [{ title: "Submit CPR/AED certification documentation", priority: "Priority_1", status: "Open" }] },
        { name: "Priya Shah", tasks: [{ title: "Shadow 2 opening shifts with Front Desk Lead", priority: "Priority_3", status: "Open" }] },
        { name: "Chris Diaz", tasks: [{ title: "Complete lifeguard certification renewal", priority: "Priority_2", status: "Open" }] },
      ]
    : [];
  const BASELINE_MEMBERS: RoleChangeMember[] = demoMode
    ? [
        { name: "Kristina Crawford", title: "Front Desk Associate" },
        { name: "Gail Gonzalez", title: "Membership Concierge" },
        { name: "Billie Kelley", title: "Membership Concierge" },
        { name: "Greg Russell", title: "Membership Concierge" },
      ]
    : [];
  const baselineOverdueTasks: OverdueTaskEntry[] = demoMode ? BASELINE_OVERDUE_TASKS : [];

  function renderMembers(members: RoleChangeMember[]) {
    if (!memberSelect || !currentTitleEl) return;
    titleByName = {};
    userIdByName = {};
    memberSelect.innerHTML = '<option value="">Select team member…</option>';
    members.forEach((m) => {
      titleByName[m.name] = m.title;
      if (m.userId) userIdByName[m.name] = m.userId;
      const opt = document.createElement("option");
      opt.value = m.name;
      opt.textContent = `${m.name} — ${m.title}`;
      memberSelect.appendChild(opt);
    });
    currentTitleEl.classList.remove("show");
  }

  function setPromoBadge(state: string, label: string) {
    if (!promoBadgeEl) return;
    promoBadgeEl.className = "live-badge " + state;
    promoBadgeEl.textContent = label;
  }

  memberSelect?.addEventListener("change", () => {
    const name = memberSelect.value;
    if (!currentTitleEl) return;
    if (!name || !titleByName[name]) {
      currentTitleEl.classList.remove("show");
      return;
    }
    currentTitleEl.innerHTML = "Current title (via Tasks API): <strong></strong>";
    currentTitleEl.querySelector("strong")!.textContent = titleByName[name];
    currentTitleEl.classList.add("show");
  });

  renderMembers(BASELINE_MEMBERS);
  if (promoBadgeEl) promoBadgeEl.style.display = "none";

  function priorityPillClass(p: string): string {
    if (p === "Priority_1") return "required";
    if (p === "Priority_2") return "warn";
    return "";
  }

  function renderTaskGroups(groups: TaskGroup[]) {
    if (!tasksListEl) return;
    tasksListEl.innerHTML = "";
    if (!groups.length) {
      const empty = document.createElement("div");
      empty.className = "ooo-meta";
      empty.textContent = "No tasks match the current filters.";
      tasksListEl.appendChild(empty);
      return;
    }
    groups.forEach((g) => {
      const group = document.createElement("div");
      group.className = "task-group";
      const nameEl = document.createElement("div");
      nameEl.className = "task-group-name";
      nameEl.textContent = g.name;
      group.appendChild(nameEl);
      g.tasks.forEach((t) => {
        const item = document.createElement("div");
        item.className = "task-item clickable";
        item.title = "Open in Staffbase Tasks";
        item.innerHTML = '<span class="task-item-title"></span><span class="cw-pill"></span>';
        item.querySelector(".task-item-title")!.textContent = t.title;
        item.addEventListener("click", openManagerTasksApp);
        const pill = item.querySelector(".cw-pill")!;
        if (t.daysOverdue) {
          pill.className = "cw-pill " + (t.daysOverdue >= CRITICAL_THRESHOLD_DAYS ? "required" : "warn");
          pill.textContent = `${t.daysOverdue >= CRITICAL_THRESHOLD_DAYS ? "Critical" : "Past Due"} · ${t.daysOverdue}d`;
        } else {
          const pc = priorityPillClass(t.priority);
          if (pc) pill.classList.add(pc);
          pill.textContent = t.status || "Open";
        }
        group.appendChild(item);
      });
      tasksListEl.appendChild(group);
    });
  }

  // Lets a manager pull tasks for one team member at a time instead of
  // scrolling a flat list of everyone's — defaults to "All Team Members" so
  // the existing at-a-glance view is never lost, just made drillable. Sort
  // and "Overdue only" layer on top of the member filter, same data flow.
  let allTaskGroups: TaskGroup[] = [];
  let taskSortMode: "name" | "priority" | "dueDate" = "name";
  let taskOverdueOnly = false;

  function populateTaskMemberFilter(groups: TaskGroup[]) {
    if (!taskMemberFilterEl) return;
    const previousSelection = taskMemberFilterEl.value;
    taskMemberFilterEl.innerHTML = "";

    const totalTasks = groups.reduce((n, g) => n + g.tasks.length, 0);
    const allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = `All Team Members (${totalTasks})`;
    taskMemberFilterEl.appendChild(allOpt);

    groups
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name))
      .forEach((g) => {
        const opt = document.createElement("option");
        opt.value = g.name;
        opt.textContent = `${g.name} (${g.tasks.length})`;
        taskMemberFilterEl!.appendChild(opt);
      });

    if (previousSelection && groups.some((g) => g.name === previousSelection)) {
      taskMemberFilterEl.value = previousSelection;
    }
  }

  function priorityRank(p: string): number {
    if (p === "Priority_1") return 0;
    if (p === "Priority_2") return 1;
    return 2;
  }

  function sortTasksWithinGroup(tasks: TaskItem[]): TaskItem[] {
    const sorted = tasks.slice();
    if (taskSortMode === "priority") {
      sorted.sort((a, b) => priorityRank(a.priority) - priorityRank(b.priority));
    } else if (taskSortMode === "dueDate") {
      sorted.sort((a, b) => {
        if (!a.dueDate && !b.dueDate) return 0;
        if (!a.dueDate) return 1;
        if (!b.dueDate) return -1;
        return new Date(a.dueDate).getTime() - new Date(b.dueDate).getTime();
      });
    }
    return sorted;
  }

  function applyTaskFilters() {
    const selectedMember = taskMemberFilterEl?.value || "";
    let groups = selectedMember ? allTaskGroups.filter((g) => g.name === selectedMember) : allTaskGroups.slice();

    if (taskOverdueOnly) {
      groups = groups.map((g) => ({ name: g.name, tasks: g.tasks.filter((t) => !!t.daysOverdue) })).filter((g) => g.tasks.length > 0);
    }

    groups = groups.map((g) => ({ name: g.name, tasks: sortTasksWithinGroup(g.tasks) }));
    if (taskSortMode === "name") groups = groups.slice().sort((a, b) => a.name.localeCompare(b.name));

    renderTaskGroups(groups);
  }

  function setTaskGroups(groups: TaskGroup[]) {
    allTaskGroups = groups;
    populateTaskMemberFilter(groups);
    applyTaskFilters();
  }

  taskMemberFilterEl?.addEventListener("change", applyTaskFilters);
  taskSortSelectEl?.addEventListener("change", () => {
    taskSortMode = (taskSortSelectEl.value as typeof taskSortMode) || "name";
    applyTaskFilters();
  });
  taskOverdueToggleEl?.addEventListener("click", () => {
    taskOverdueOnly = !taskOverdueOnly;
    taskOverdueToggleEl.classList.toggle("active", taskOverdueOnly);
    applyTaskFilters();
  });
  taskFilterClearBtnEl?.addEventListener("click", () => {
    taskSortMode = "name";
    taskOverdueOnly = false;
    if (taskMemberFilterEl) taskMemberFilterEl.value = "";
    if (taskSortSelectEl) taskSortSelectEl.value = "name";
    taskOverdueToggleEl?.classList.remove("active");
    applyTaskFilters();
  });

  function renderBaselineOnly() {
    if (!tasksMetaEl || !tasksBadgeEl) return;
    const total = BASELINE_TASKS.reduce((n, g) => n + g.tasks.length, 0);
    tasksMetaEl.textContent = `${total} open tasks`;
    tasksBadgeEl.style.display = "none";
    setTaskGroups(BASELINE_TASKS);
    renderOverdueTeamTasks(baselineOverdueTasks, false);
  }

  if (!apiToken) {
    renderBaselineOnly();
  } else {
    fetchTeamTasksData(branchBase, apiToken, tasksInstallationId)
      .then((data) => {
        if (!tasksMetaEl || !tasksBadgeEl) return;
        const combinedGroups = BASELINE_TASKS.concat(data.groups);
        const combinedTotal = BASELINE_TASKS.reduce((n, g) => n + g.tasks.length, 0) + data.totalOpen;
        const combinedPeople = new Set(combinedGroups.map((g) => g.name)).size;
        tasksMetaEl.textContent = `${combinedTotal} open tasks · ${combinedPeople} people`;
        if (data.groups.length) {
          tasksBadgeEl.style.display = "";
          tasksBadgeEl.className = "live-badge live";
          tasksBadgeEl.textContent = "Live";
        }
        setTaskGroups(combinedGroups);

        renderOverdueTeamTasks(baselineOverdueTasks.concat(data.overdueTasks), data.overdueTasks.length > 0);

        if (data.roleChangeMembers.length) {
          renderMembers(BASELINE_MEMBERS.concat(data.roleChangeMembers));
          setPromoBadge("live", "Live");
          if (promoBadgeEl) promoBadgeEl.style.display = "";
        }
      })
      .catch(renderBaselineOnly);
  }

  return {
    getUserId: (name: string) => userIdByName[name],
    setOverdueFilterActive: () => {
      taskOverdueOnly = true;
      taskOverdueToggleEl?.classList.add("active");
      applyTaskFilters();
    },
  };
}

// ── Workday Procurement requisitions ─────────────────────────────────────────
// Modeled on the real Workday Resource Management objects: a requisition has
// header fields + Worktags (Cost Center / Spend Category / Location) + one or
// more Goods/Service lines, a Workday document status, and a downstream
// procurement chain (Requisition → Purchase Order → Receipt → Supplier
// Invoice). Status vocabulary matches Workday's Requisition_Document_Status.
// Not a live integration — Workday Procurement isn't connected in this build,
// so this is demo-mode sample data (honest, same as the other unconnected
// sources). See the accompanying local-connector plan for making it live.

type ReqStatus =
  | "Draft"
  | "In Progress"
  | "Sent Back"
  | "Denied"
  | "Successfully Completed"
  | "Closed"
  | "Canceled";

// Where the request sits in the procurement chain past the requisition itself.
type ChainStage = "Requisition" | "PO Issued" | "Received" | "Invoiced";

interface Worktags {
  costCenter: string; // e.g. "CC-4102 · Plano – Facilities"
  spendCategory: string; // e.g. "SC-REPAIRS-BLDG · Repairs & Maintenance – Building"
  location: string; // e.g. "Life Time Plano"
}

interface RequisitionLine {
  lineType: "Goods" | "Service";
  itemDescription: string;
  spendCategory: string;
  quantity?: number;
  unitOfMeasure?: string;
  unitCost?: number;
  extendedAmount: number;
}

interface Requisition {
  requisitionNumber: string; // "REQ-WD-2026-1042"
  requisitionDate: string; // "2026-08-18"
  requester: string;
  company: string; // "Life Time, Inc."
  requisitionType: string; // "Non-Catalog", "Catalog", "Delegated – Standard PO"
  supplier: string;
  worktags: Worktags;
  status: ReqStatus;
  currency: string; // "USD"
  memo?: string;
  lines: RequisitionLine[];
  chainStage: ChainStage;
  purchaseOrderNumber?: string;
  assignedTeam?: string; // routing target, e.g. "Club Facility Specialists & Engineers"
}

const REQ_CHAIN: ChainStage[] = ["Requisition", "PO Issued", "Received", "Invoiced"];

// Open vs Completed buckets by Workday status.
const OPEN_STATUSES: ReqStatus[] = ["Draft", "In Progress", "Sent Back"];

// Real Workday requisition types (the requester picks one at creation).
const REQ_TYPES = ["Non-Catalog", "Catalog", "Delegated – Standard PO", "Non-Delegated – Standard PO", "Services / Deliverables"];

// Facilities Operations routing target — the same real Life Time group the
// audit widget routes facility-ops tasks to (matched by title at runtime).
const FACOPS_GROUP_TITLE = "Club Facility Specialists & Engineers";

// Option lists for the create form — Worktag values keep Workday vocabulary.
const REQ_COST_CENTERS = [
  "CC-4102 · Plano – Facilities",
  "CC-4101 · Plano – Housekeeping",
  "CC-4108 · Plano – Aquatics",
  "CC-4110 · Plano – Fitness Floor",
  "CC-4120 · Plano – LifeCafe",
];
const REQ_SPEND_CATEGORIES = [
  "SC-REPAIRS-BLDG · Repairs & Maintenance – Building",
  "SC-REPAIRS-EQUIP · Repairs & Maintenance – Equipment",
  "SC-INSPECTIONS · Safety & Compliance Inspections",
  "SC-POOL-CHEM · Pool Chemicals & Supplies",
  "SC-SUPPLIES-JAN · Janitorial & Cleaning Supplies",
  "SC-SUPPLIES-OFFICE · Office & Admin Supplies",
];
const REQ_LOCATIONS = ["Life Time Plano", "Life Time Las Colinas", "Life Time Centennial", "Life Time Chanhassen Flagship"];

// localStorage: requisitions the manager creates in-widget persist across
// reloads (no live Workday backend), same pattern as role changes.
const REQUISITION_STORAGE_KEY = "lifetime-manager-hub:requisitions";

function loadStoredRequisitions(): Requisition[] {
  try {
    const arr = JSON.parse(localStorage.getItem(REQUISITION_STORAGE_KEY) || "[]");
    return Array.isArray(arr) ? arr : [];
  } catch {
    return [];
  }
}

function saveStoredRequisition(req: Requisition): void {
  try {
    const list = loadStoredRequisitions();
    list.unshift(req);
    localStorage.setItem(REQUISITION_STORAGE_KEY, JSON.stringify(list.slice(0, 30)));
  } catch {
    // localStorage unavailable — the req still shows this session, just won't persist
  }
}

// Resolve a Staffbase group id by its display title (best-effort), so a
// requisition pushed to Facilities Operations can actually notify that group.
// Mirrors how the audit widget looks groups up: /groups then match by title.
async function resolveGroupIdByTitle(branchBase: string, apiToken: string, title: string): Promise<string | null> {
  try {
    const res = await staffbaseFetch(branchBase, apiToken, "/groups?limit=200");
    if (!res.ok) return null;
    const data = await res.json();
    const want = title.trim().toLowerCase();
    const match = (data.data || []).find((g: any) => {
      const loc = g.config?.localization?.en_US || {};
      const name = (loc.title || loc.name || g.name || "").trim().toLowerCase();
      return name === want;
    });
    return match?.id || null;
  } catch {
    return null;
  }
}

function reqStatusPillClass(status: ReqStatus): string {
  switch (status) {
    case "Successfully Completed":
    case "Closed":
      return "ok";
    case "In Progress":
    case "Sent Back":
      return "warn";
    case "Denied":
      return "required";
    default:
      return "info"; // Draft, Canceled
  }
}

function formatUsd(n: number): string {
  return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatReqDate(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

function reqTotal(r: Requisition): number {
  return r.lines.reduce((n, l) => n + l.extendedAmount, 0);
}

// Sample requisition dates are relative to today, so the demo never shows
// dates months in the past. Numbers carry the current year for the same reason.
const SAMPLE_YEAR = new Date().getFullYear();
function sampleDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

// Realistic Life Time facilities/club requisitions across the status range so
// the demo shows Draft → In Progress → Successfully Completed → Closed, plus a
// Sent Back and a Denied, and the procurement chain at different stages.
const BASELINE_REQUISITIONS: Requisition[] = [
  {
    requisitionNumber: `REQ-WD-${SAMPLE_YEAR}-1044`,
    requisitionDate: sampleDaysAgo(2),
    requester: "Club Operations",
    company: "Life Time, Inc.",
    requisitionType: "Non-Catalog",
    supplier: "Cintas Fire Protection",
    worktags: {
      costCenter: "CC-4102 · Plano – Facilities",
      spendCategory: "SC-INSPECTIONS · Safety & Compliance Inspections",
      location: "Life Time Plano",
    },
    status: "Draft",
    currency: "USD",
    memo: "Monthly fire-safety inspection — sprinkler & extinguisher check.",
    chainStage: "Requisition",
    lines: [
      { lineType: "Service", itemDescription: "Monthly fire-safety inspection", spendCategory: "Safety & Compliance Inspections", extendedAmount: 675.0 },
    ],
  },
  {
    requisitionNumber: `REQ-WD-${SAMPLE_YEAR}-1042`,
    requisitionDate: sampleDaysAgo(6),
    requester: "Club Operations",
    company: "Life Time, Inc.",
    requisitionType: "Non-Catalog",
    supplier: "Grainger Industrial Supply",
    worktags: {
      costCenter: "CC-4102 · Plano – Facilities",
      spendCategory: "SC-REPAIRS-BLDG · Repairs & Maintenance – Building",
      location: "Life Time Plano",
    },
    status: "In Progress",
    currency: "USD",
    memo: "Fitness-floor HVAC compressor failed; replacement + labor.",
    chainStage: "Requisition",
    lines: [
      { lineType: "Service", itemDescription: "HVAC compressor replacement — labor", spendCategory: "Repairs & Maintenance – Building", extendedAmount: 1450.0 },
      { lineType: "Goods", itemDescription: "5-ton compressor unit", spendCategory: "Repairs & Maintenance – Building", quantity: 1, unitOfMeasure: "Each", unitCost: 1850.0, extendedAmount: 1850.0 },
    ],
  },
  {
    requisitionNumber: `REQ-WD-${SAMPLE_YEAR}-1039`,
    requisitionDate: sampleDaysAgo(12),
    requester: "Sherri Fisher",
    company: "Life Time, Inc.",
    requisitionType: "Catalog",
    supplier: "Lincoln Aquatics",
    worktags: {
      costCenter: "CC-4108 · Plano – Aquatics",
      spendCategory: "SC-POOL-CHEM · Pool Chemicals & Supplies",
      location: "Life Time Plano",
    },
    status: "Successfully Completed",
    currency: "USD",
    memo: "Monthly pool chemical restock.",
    chainStage: "Received",
    purchaseOrderNumber: `PO-WD-${SAMPLE_YEAR}-2087`,
    lines: [
      { lineType: "Goods", itemDescription: "Chlorine tablets (50 lb pail)", spendCategory: "Pool Chemicals & Supplies", quantity: 6, unitOfMeasure: "Pail", unitCost: 189.0, extendedAmount: 1134.0 },
      { lineType: "Goods", itemDescription: "pH balancer (25 lb bag)", spendCategory: "Pool Chemicals & Supplies", quantity: 4, unitOfMeasure: "Bag", unitCost: 42.5, extendedAmount: 170.0 },
    ],
  },
  {
    requisitionNumber: `REQ-WD-${SAMPLE_YEAR}-1035`,
    requisitionDate: sampleDaysAgo(20),
    requester: "Club Operations",
    company: "Life Time, Inc.",
    requisitionType: "Catalog",
    supplier: "Grainger Industrial Supply",
    worktags: {
      costCenter: "CC-4101 · Plano – Housekeeping",
      spendCategory: "SC-SUPPLIES-JAN · Janitorial & Cleaning Supplies",
      location: "Life Time Plano",
    },
    status: "Closed",
    currency: "USD",
    memo: "Towels & cleaning supplies restock.",
    chainStage: "Invoiced",
    purchaseOrderNumber: `PO-WD-${SAMPLE_YEAR}-2061`,
    lines: [
      { lineType: "Goods", itemDescription: "Bath towels — bulk (case of 48)", spendCategory: "Janitorial & Cleaning Supplies", quantity: 8, unitOfMeasure: "Case", unitCost: 96.0, extendedAmount: 768.0 },
      { lineType: "Goods", itemDescription: "All-purpose cleaner concentrate (gal)", spendCategory: "Janitorial & Cleaning Supplies", quantity: 12, unitOfMeasure: "Gallon", unitCost: 14.25, extendedAmount: 171.0 },
    ],
  },
  {
    requisitionNumber: `REQ-WD-${SAMPLE_YEAR}-1031`,
    requisitionDate: sampleDaysAgo(25),
    requester: "Bill Kelly",
    company: "Life Time, Inc.",
    requisitionType: "Non-Catalog",
    supplier: "FastSigns",
    worktags: {
      costCenter: "CC-4102 · Plano – Facilities",
      spendCategory: "SC-REPAIRS-BLDG · Repairs & Maintenance – Building",
      location: "Life Time Plano",
    },
    status: "Sent Back",
    currency: "USD",
    memo: "Returned by AGM: attach the vendor quote and pick a Cost Center.",
    chainStage: "Requisition",
    lines: [
      { lineType: "Service", itemDescription: "Locker-room wayfinding signage — replace 6 panels", spendCategory: "Repairs & Maintenance – Building", extendedAmount: 540.0 },
    ],
  },
];

function initRequisitions(
  container: HTMLElement,
  demoMode: boolean,
  branchBase: string,
  apiToken: string,
  widgetApi: WidgetApi
): void {
  const cardListEl = container.querySelector<HTMLElement>("#reqCardList");
  const cardViewEl = container.querySelector<HTMLElement>("#reqCardView");
  const fullViewEl = container.querySelector<HTMLElement>("#reqFullView");
  const detailViewEl = container.querySelector<HTMLElement>("#reqDetailView");
  const createViewEl = container.querySelector<HTMLElement>("#reqCreateView");
  const viewAllBtn = container.querySelector<HTMLElement>("#reqViewAllBtn");
  const newBtn = container.querySelector<HTMLButtonElement>("#reqNewBtn");
  const backBtn = container.querySelector<HTMLButtonElement>("#reqBackBtn");
  const detailBackBtn = container.querySelector<HTMLButtonElement>("#reqDetailBackBtn");
  const instrToggle = container.querySelector<HTMLElement>("#reqInstrToggle");
  const tabOpen = container.querySelector<HTMLButtonElement>("#reqTabOpen");
  const tabCompleted = container.querySelector<HTMLButtonElement>("#reqTabCompleted");
  const openListEl = container.querySelector<HTMLElement>("#reqOpenList");
  const completedListEl = container.querySelector<HTMLElement>("#reqCompletedList");
  const cardMetaEl = container.querySelector<HTMLElement>("#reqCardMeta");
  if (!cardListEl || !cardViewEl || !fullViewEl) return;

  // Manager-created requisitions (persisted) always show; sample requisitions
  // only when demo mode is on. Created ones sort to the top (most recent first).
  let requisitions: Requisition[] = loadStoredRequisitions().concat(demoMode ? BASELINE_REQUISITIONS : []);

  function showView(which: "card" | "full" | "detail" | "create") {
    cardViewEl!.style.display = which === "card" ? "" : "none";
    fullViewEl!.style.display = which === "full" ? "" : "none";
    if (detailViewEl) detailViewEl.style.display = which === "detail" ? "" : "none";
    if (createViewEl) createViewEl.style.display = which === "create" ? "" : "none";
  }

  // A single requisition summary row (used in the landing card and the tabbed
  // Open/Completed lists) — click to open the Workday-style detail.
  function buildReqRow(r: Requisition): HTMLElement {
    const row = document.createElement("div");
    row.className = "team-row req-row";
    row.style.borderBottom = "1px solid var(--border)";
    const body = document.createElement("div");
    body.className = "team-row-body";
    const nameEl = document.createElement("div");
    nameEl.className = "team-row-name";
    nameEl.textContent = r.requisitionNumber;
    const metaEl = document.createElement("div");
    metaEl.className = "team-row-meta";
    const itemCount = r.lines.length;
    metaEl.textContent = `${formatUsd(reqTotal(r))} · ${r.supplier} · ${formatReqDate(r.requisitionDate)} · ${itemCount} line${itemCount === 1 ? "" : "s"}`;
    body.appendChild(nameEl);
    body.appendChild(metaEl);
    const pill = document.createElement("span");
    pill.className = "cw-pill " + reqStatusPillClass(r.status);
    pill.textContent = r.status;
    row.appendChild(body);
    row.appendChild(pill);
    row.addEventListener("click", () => renderDetail(r));
    return row;
  }

  function renderList(el: HTMLElement | null, reqs: Requisition[], emptyText: string) {
    if (!el) return;
    el.innerHTML = "";
    if (!reqs.length) {
      const empty = document.createElement("div");
      empty.className = "ooo-meta";
      empty.textContent = emptyText;
      el.appendChild(empty);
      return;
    }
    reqs.forEach((r) => el.appendChild(buildReqRow(r)));
  }

  // ── Detail view (Workday-style header + worktags + lines + chain) ──────────
  function renderDetail(r: Requisition) {
    const set = (sel: string, text: string) => {
      const el = container.querySelector<HTMLElement>(sel);
      if (el) el.textContent = text;
    };
    set("#reqDetailNumber", r.requisitionNumber);
    const statusEl = container.querySelector<HTMLElement>("#reqDetailStatus");
    if (statusEl) {
      statusEl.className = "cw-pill " + reqStatusPillClass(r.status);
      statusEl.textContent = r.status;
    }

    // Header meta grid.
    const meta: Array<[string, string]> = [
      ["Requester", r.requester],
      ["Company", r.company],
      ["Requisition Date", formatReqDate(r.requisitionDate)],
      ["Type", r.requisitionType],
      ["Supplier", r.supplier],
      ["Total Amount", formatUsd(reqTotal(r))],
    ];
    if (r.assignedTeam) meta.push(["Routed To", r.assignedTeam]);
    if (r.purchaseOrderNumber) meta.push(["Purchase Order", r.purchaseOrderNumber]);
    if (r.memo) meta.push(["Memo", r.memo]);
    const metaWrap = container.querySelector<HTMLElement>("#reqDetailMeta");
    if (metaWrap) {
      metaWrap.innerHTML = "";
      meta.forEach(([label, value]) => {
        const item = document.createElement("div");
        item.className = "req-meta-item";
        const l = document.createElement("div");
        l.className = "req-meta-label";
        l.textContent = label;
        const v = document.createElement("div");
        v.className = "req-meta-value";
        v.textContent = value;
        item.appendChild(l);
        item.appendChild(v);
        metaWrap.appendChild(item);
      });
    }

    // Worktags (Workday's dimensional accounting tags).
    const wtWrap = container.querySelector<HTMLElement>("#reqDetailWorktags");
    if (wtWrap) {
      wtWrap.innerHTML = "";
      const tags: Array<[string, string]> = [
        ["Cost Center", r.worktags.costCenter],
        ["Spend Category", r.worktags.spendCategory],
        ["Location", r.worktags.location],
      ];
      tags.forEach(([key, val]) => {
        const chip = document.createElement("span");
        chip.className = "req-worktag";
        const k = document.createElement("span");
        k.className = "wt-key";
        k.textContent = key;
        const t = document.createElement("span");
        t.textContent = val;
        chip.appendChild(k);
        chip.appendChild(t);
        wtWrap.appendChild(chip);
      });
    }

    // Lines (Goods vs Service).
    const linesWrap = container.querySelector<HTMLElement>("#reqDetailLines");
    if (linesWrap) {
      linesWrap.innerHTML = "";
      r.lines.forEach((line) => {
        const item = document.createElement("div");
        item.className = "req-line-item";
        const top = document.createElement("div");
        top.className = "req-line-top";
        const title = document.createElement("div");
        title.className = "req-line-title";
        const typeBadge = document.createElement("span");
        typeBadge.className = "req-line-type";
        typeBadge.textContent = line.lineType;
        title.appendChild(typeBadge);
        title.appendChild(document.createTextNode(line.itemDescription));
        const amount = document.createElement("div");
        amount.className = "req-line-amount";
        amount.textContent = formatUsd(line.extendedAmount);
        top.appendChild(title);
        top.appendChild(amount);
        const sub = document.createElement("div");
        sub.className = "req-line-sub";
        const qtyPart =
          line.quantity !== undefined && line.unitCost !== undefined
            ? `${line.quantity} ${line.unitOfMeasure || "Each"} × ${formatUsd(line.unitCost)} · `
            : "";
        sub.textContent = `${qtyPart}Spend Category: ${line.spendCategory}`;
        item.appendChild(top);
        item.appendChild(sub);
        linesWrap.appendChild(item);
      });
    }
    set("#reqDetailTotal", formatUsd(reqTotal(r)));

    // Procurement chain stepper — Requisition → PO Issued → Received → Invoiced.
    const chainWrap = container.querySelector<HTMLElement>("#reqDetailChain");
    if (chainWrap) {
      chainWrap.innerHTML = "";
      // "Denied"/"Canceled"/"Sent Back"/"Draft" haven't sourced a PO yet, so the
      // chain stays at Requisition; approved ones advance per chainStage.
      const currentIdx = REQ_CHAIN.indexOf(r.chainStage);
      REQ_CHAIN.forEach((stage, i) => {
        const step = document.createElement("div");
        step.className = "req-step" + (i < currentIdx ? " done" : i === currentIdx ? " current" : "");
        if (i > 0) {
          const line = document.createElement("div");
          line.className = "req-line" + (i <= currentIdx ? " done" : "");
          step.appendChild(line);
        }
        const dot = document.createElement("div");
        dot.className = "req-dot" + (i < currentIdx ? " done" : i === currentIdx ? " current" : "");
        const lbl = document.createElement("div");
        lbl.className = "req-steplbl";
        lbl.textContent = stage;
        step.appendChild(dot);
        step.appendChild(lbl);
        chainWrap.appendChild(step);
      });
    }

    showView("detail");
  }

  // ── Landing card + tabbed lists ────────────────────────────────────────────
  // Re-rendered after a new requisition is created, so the new one appears
  // immediately without a reload.
  function refresh() {
    const openReqs = requisitions.filter((r) => OPEN_STATUSES.includes(r.status));
    const completedReqs = requisitions.filter((r) => !OPEN_STATUSES.includes(r.status));
    if (cardMetaEl) {
      cardMetaEl.textContent = requisitions.length
        ? `Workday Procurement · ${openReqs.length} open · ${completedReqs.length} completed`
        : "Connect Workday Procurement to populate requisitions.";
    }
    renderList(cardListEl, requisitions.slice(0, 4), "No requisitions yet — create one to get started.");
    renderList(openListEl, openReqs, "No open requisitions.");
    renderList(completedListEl, completedReqs, "No completed requisitions in the last 6 months.");
    if (tabOpen) tabOpen.textContent = `Open (${openReqs.length})`;
    if (tabCompleted) tabCompleted.textContent = `Completed (${completedReqs.length})`;
  }
  refresh();

  viewAllBtn?.addEventListener("click", () => showView("full"));
  backBtn?.addEventListener("click", () => showView("card"));
  detailBackBtn?.addEventListener("click", () => showView("full"));
  newBtn?.addEventListener("click", () => showView("create"));

  instrToggle?.addEventListener("click", () => {
    instrToggle.closest(".side-card")?.classList.toggle("collapsed");
  });

  tabOpen?.addEventListener("click", () => {
    tabOpen.classList.add("active");
    tabCompleted?.classList.remove("active");
    if (openListEl) openListEl.style.display = "";
    if (completedListEl) completedListEl.style.display = "none";
  });
  tabCompleted?.addEventListener("click", () => {
    tabCompleted.classList.add("active");
    tabOpen?.classList.remove("active");
    if (openListEl) openListEl.style.display = "none";
    if (completedListEl) completedListEl.style.display = "";
  });

  // ── Create requisition + push to FacOps ────────────────────────────────────
  initReqCreateForm(container, {
    onSubmit: (req) => {
      saveStoredRequisition(req);
      requisitions = loadStoredRequisitions().concat(demoMode ? BASELINE_REQUISITIONS : []);
      refresh();
    },
    branchBase,
    apiToken,
    widgetApi,
    onDone: () => showView("card"),
  });
}

interface ReqCreateHandlers {
  onSubmit: (req: Requisition) => void;
  onDone: () => void;
  branchBase: string;
  apiToken: string;
  widgetApi: WidgetApi;
}

/** Wires the "New Requisition" form: populates the Workday-vocab selects,
 * builds a Requisition on submit, routes it to Facilities Operations (with a
 * best-effort group notification when a token is configured), and hands it
 * back to the list. */
function initReqCreateForm(container: HTMLElement, h: ReqCreateHandlers): void {
  const form = container.querySelector<HTMLElement>("#reqCreateView");
  if (!form) return;
  const typeSel = container.querySelector<HTMLSelectElement>("#reqNewType");
  const supplierInput = container.querySelector<HTMLInputElement>("#reqNewSupplier");
  const ccSel = container.querySelector<HTMLSelectElement>("#reqNewCostCenter");
  const scSel = container.querySelector<HTMLSelectElement>("#reqNewSpendCategory");
  const locSel = container.querySelector<HTMLSelectElement>("#reqNewLocation");
  const lineTypeSel = container.querySelector<HTMLSelectElement>("#reqNewLineType");
  const descInput = container.querySelector<HTMLInputElement>("#reqNewDesc");
  const amountInput = container.querySelector<HTMLInputElement>("#reqNewAmount");
  const memoInput = container.querySelector<HTMLInputElement>("#reqNewMemo");
  const facopsChk = container.querySelector<HTMLInputElement>("#reqNewFacops");
  const submitBtn = container.querySelector<HTMLButtonElement>("#reqNewSubmit");
  const cancelBtn = container.querySelector<HTMLButtonElement>("#reqNewCancel");
  const confirmEl = container.querySelector<HTMLElement>("#reqNewConfirm");

  function fill(sel: HTMLSelectElement | null, options: string[]) {
    if (!sel) return;
    sel.innerHTML = "";
    options.forEach((o) => {
      const opt = document.createElement("option");
      opt.value = o;
      opt.textContent = o;
      sel.appendChild(opt);
    });
  }
  fill(typeSel, REQ_TYPES);
  fill(ccSel, REQ_COST_CENTERS);
  fill(scSel, REQ_SPEND_CATEGORIES);
  fill(locSel, REQ_LOCATIONS);

  // Requester is the signed-in manager. No invented fallback: if the SDK
  // gives us nobody, the field stays blank rather than naming someone who
  // does not exist.
  let requesterName = "—";
  h.widgetApi
    .getUserInformation()
    .then((u) => {
      const n = `${u.firstName || ""} ${u.lastName || ""}`.trim();
      if (n) requesterName = n;
    })
    .catch(() => {});

  cancelBtn?.addEventListener("click", () => {
    if (confirmEl) confirmEl.classList.remove("show");
    h.onDone();
  });

  submitBtn?.addEventListener("click", () => {
    const desc = (descInput?.value || "").trim();
    const amount = parseFloat(amountInput?.value || "");
    if (!desc || !Number.isFinite(amount) || amount <= 0) {
      if (descInput && !desc) descInput.focus();
      else amountInput?.focus();
      return;
    }
    const lineType = (lineTypeSel?.value as "Goods" | "Service") || "Service";
    const spendCategory = scSel?.value || REQ_SPEND_CATEGORIES[0];
    // Spend category display on the line is the human part after the "·".
    const scLabel = spendCategory.includes("·") ? spendCategory.split("·").slice(1).join("·").trim() : spendCategory;
    const seq = Math.floor(1000 + Math.random() * 9000);
    const routeToFacops = facopsChk ? facopsChk.checked : true;

    const req: Requisition = {
      requisitionNumber: `REQ-WD-${new Date().getFullYear()}-${seq}`,
      requisitionDate: new Date().toISOString().slice(0, 10),
      requester: requesterName,
      company: "Life Time, Inc.",
      requisitionType: typeSel?.value || REQ_TYPES[0],
      supplier: (supplierInput?.value || "").trim() || "TBD Supplier",
      worktags: {
        costCenter: ccSel?.value || REQ_COST_CENTERS[0],
        spendCategory,
        location: locSel?.value || REQ_LOCATIONS[0],
      },
      status: "In Progress",
      currency: "USD",
      memo: (memoInput?.value || "").trim() || undefined,
      chainStage: "Requisition",
      assignedTeam: routeToFacops ? FACOPS_GROUP_TITLE : undefined,
      lines: [
        {
          lineType,
          itemDescription: desc,
          spendCategory: scLabel,
          extendedAmount: Math.round(amount * 100) / 100,
          ...(lineType === "Goods" ? { quantity: 1, unitOfMeasure: "Each", unitCost: Math.round(amount * 100) / 100 } : {}),
        },
      ],
    };

    // Push to FacOps: best-effort notify the real group when a token exists.
    if (routeToFacops && h.apiToken) {
      resolveGroupIdByTitle(h.branchBase, h.apiToken, FACOPS_GROUP_TITLE).then((gid) => {
        if (gid) {
          sendNotification(
            h.branchBase,
            h.apiToken,
            gid,
            "New requisition routed",
            `${req.requisitionNumber}: ${desc} (${formatUsd(req.lines[0].extendedAmount)}) submitted to Facilities Operations by ${requesterName}.`
          );
        }
      });
    }

    h.onSubmit(req);

    // Reset the form for next time, show a confirmation, then return to list.
    if (confirmEl) {
      confirmEl.textContent = routeToFacops
        ? `${req.requisitionNumber} submitted and routed to Facilities Operations.`
        : `${req.requisitionNumber} submitted.`;
      confirmEl.classList.add("show");
    }
    if (descInput) descInput.value = "";
    if (amountInput) amountInput.value = "";
    if (memoInput) memoInput.value = "";
    if (supplierInput) supplierInput.value = "";
    setTimeout(() => {
      if (confirmEl) confirmEl.classList.remove("show");
      h.onDone();
    }, 1600);
  });
}

interface MyTaskEntry {
  title: string;
  priority: string;
  status: string;
  dueDate?: string;
  daysOverdue?: number;
}

// The signed-in manager's own tasks — baseline until a token is configured and the
// viewer's real assigned tasks resolve from the Tasks API.
const BASELINE_MY_TASKS: MyTaskEntry[] = [
  { title: "Complete quarterly club safety walkthrough", priority: "Priority_1", status: "Open", daysOverdue: 2 },
  { title: "Approve next month's group fitness class schedule", priority: "Priority_2", status: "Open" },
  { title: "Review onboarding readiness for Jordan Edwards", priority: "Priority_3", status: "Open" },
  { title: "Submit monthly labor-cost variance summary", priority: "Priority_2", status: "Open" },
];

/** Tasks assigned to the signed-in manager. The Tasks API has no server-side
 * assignee filter, so this fetches open tasks and keeps the ones whose
 * assigneeIds include the viewer's own user id (from widgetApi). */
async function fetchMyTasks(branchBase: string, apiToken: string, tasksInstallationId: string, userId: string): Promise<MyTaskEntry[]> {
  const url = `/tasks/${tasksInstallationId}/task/search?updateDateFrom=2020-01-01T00:00:00.000Z&status=OPEN&limit=50`;
  const res = await staffbaseFetch(branchBase, apiToken, url);
  if (!res.ok) throw new Error("HTTP " + res.status);
  const data = await res.json();
  const entries: any[] = data.entries || [];
  const now = new Date();
  return entries
    .filter((t) => (t.assigneeIds || []).includes(userId))
    .map((t) => {
      let daysOverdue: number | undefined;
      if (t.dueDate) {
        const d = new Date(t.dueDate);
        if (d < now) daysOverdue = Math.max(1, Math.floor((now.getTime() - d.getTime()) / 86400000));
      }
      return { title: t.title, priority: t.priority, status: t.status === "OPEN" ? "Open" : t.status, dueDate: t.dueDate, daysOverdue };
    });
}

function myTaskPriorityRank(p: string): number {
  if (p === "Priority_1") return 0;
  if (p === "Priority_2") return 1;
  return 2;
}

function initMyTasks(
  container: HTMLElement,
  branchBase: string,
  apiToken: string,
  tasksInstallationId: string,
  widgetApi: WidgetApi,
  demoMode: boolean
): void {
  const metaEl = container.querySelector<HTMLElement>("#myTasksMeta");
  const badgeEl = container.querySelector<HTMLElement>("#myTasksBadge");
  const listEl = container.querySelector<HTMLElement>("#myTasksList");
  const headingEl = container.querySelector<HTMLElement>("#myTasksHeading");
  if (!metaEl || !listEl) return;
  const baselineMyTasks = demoMode ? BASELINE_MY_TASKS : [];

  function render(tasks: MyTaskEntry[]) {
    // Overdue first, then by priority, then keep insertion order.
    const sorted = tasks
      .map((t, i) => ({ t, i }))
      .sort((a, b) => {
        const ao = a.t.daysOverdue ? 1 : 0;
        const bo = b.t.daysOverdue ? 1 : 0;
        if (ao !== bo) return bo - ao;
        if (ao && bo) return (b.t.daysOverdue || 0) - (a.t.daysOverdue || 0);
        const pr = myTaskPriorityRank(a.t.priority) - myTaskPriorityRank(b.t.priority);
        return pr !== 0 ? pr : a.i - b.i;
      })
      .map((x) => x.t);

    listEl!.innerHTML = "";
    if (!sorted.length) {
      const empty = document.createElement("div");
      empty.className = "ooo-meta";
      empty.textContent = "No open tasks assigned to you right now.";
      listEl!.appendChild(empty);
      return;
    }
    sorted.forEach((t) => {
      const item = document.createElement("div");
      item.className = "task-item clickable";
      item.title = "Open in Staffbase Tasks";
      item.style.padding = "8px 0";
      item.style.borderBottom = "1px solid var(--border)";
      item.innerHTML = '<span class="task-item-title"></span><span class="cw-pill"></span>';
      item.querySelector(".task-item-title")!.textContent = t.title;
      item.addEventListener("click", openManagerTasksApp);
      const pill = item.querySelector(".cw-pill")!;
      if (t.daysOverdue) {
        pill.className = "cw-pill required";
        pill.textContent = `Past Due · ${t.daysOverdue}d`;
      } else if (t.priority === "Priority_1") {
        pill.className = "cw-pill required";
        pill.textContent = "Priority 1";
      } else if (t.priority === "Priority_2") {
        pill.className = "cw-pill warn";
        pill.textContent = "Priority 2";
      } else {
        pill.className = "cw-pill";
        pill.textContent = "Open";
      }
      listEl!.appendChild(item);
    });
  }

  function renderBaseline() {
    metaEl!.textContent = `${baselineMyTasks.length} open task${baselineMyTasks.length === 1 ? "" : "s"}`;
    if (badgeEl) badgeEl.style.display = "none";
    render(baselineMyTasks);
  }

  if (!apiToken) {
    renderBaseline();
    return;
  }

  widgetApi
    .getUserInformation()
    .then((user) => {
      const uid = (user as { id?: string }).id;
      if (headingEl && user.firstName) headingEl.textContent = `Assigned to ${user.firstName}`;
      if (!uid) {
        renderBaseline();
        return;
      }
      fetchMyTasks(branchBase, apiToken, tasksInstallationId, uid)
        .then((mine) => {
          if (!mine.length) {
            renderBaseline();
            return;
          }
          const overdue = mine.filter((t) => t.daysOverdue).length;
          metaEl!.textContent = `${mine.length} open task${mine.length === 1 ? "" : "s"}${overdue ? ` · ${overdue} past due` : ""}`;
          if (badgeEl) {
            badgeEl.style.display = "";
            badgeEl.className = "live-badge live";
            badgeEl.textContent = "Live";
          }
          render(mine);
        })
        .catch(renderBaseline);
    })
    .catch(renderBaseline);
}

const ROLE_CHANGE_STORAGE_KEY = "lifetime-manager-hub:role-changes";

interface StoredRoleChange {
  name: string;
  title: string;
  rate: string;
}

function loadStoredRoleChanges(): StoredRoleChange[] {
  try {
    return JSON.parse(localStorage.getItem(ROLE_CHANGE_STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveStoredRoleChange(entry: StoredRoleChange): void {
  try {
    const list = loadStoredRoleChanges();
    list.unshift(entry);
    localStorage.setItem(ROLE_CHANGE_STORAGE_KEY, JSON.stringify(list.slice(0, 20)));
  } catch {
    // localStorage unavailable (e.g. private browsing) — submission still
    // works for this session, it just won't survive a reload
  }
}

function buildTransactionRow(name: string, title: string, rate: string): HTMLElement {
  const row = document.createElement("div");
  row.className = "team-row";
  row.innerHTML =
    '<div class="team-row-avatar"></div><div class="team-row-body"><div class="team-row-name"></div><div class="team-row-meta"></div></div><button class="action-btn secondary small">View</button>';
  row.querySelector(".team-row-avatar")!.textContent = initialsOf(name);
  row.querySelector(".team-row-name")!.textContent = name;
  row.querySelector(".team-row-meta")!.textContent = title + (rate ? ` · ${rate}` : "");
  return row;
}

function initPromotionLauncher(
  container: HTMLElement,
  branchBase: string,
  apiToken: string,
  getUserId: (name: string) => string | undefined
): void {
  const list = container.querySelector<HTMLElement>("#transactionList");

  // Anything submitted in a prior session persists across reloads via
  // localStorage — no backend needed for this, it's not real Staffbase data.
  if (list) {
    loadStoredRoleChanges()
      .slice()
      .reverse()
      .forEach((entry) => list.insertBefore(buildTransactionRow(entry.name, entry.title, entry.rate), list.firstChild));
  }

  const launchBtn = container.querySelector<HTMLButtonElement>("#promoLaunchBtn");
  if (!launchBtn) return;

  launchBtn.addEventListener("click", () => {
    const memberSelect = container.querySelector<HTMLSelectElement>("#promoMember");
    const titleSelect = container.querySelector<HTMLSelectElement>("#promoTitle");
    const rateInput = container.querySelector<HTMLInputElement>("#promoRate");
    const confirmEl = container.querySelector<HTMLElement>("#promoConfirm");
    const currentTitleEl = container.querySelector<HTMLElement>("#promoCurrentTitle");
    if (!memberSelect || !titleSelect || !rateInput || !confirmEl || !currentTitleEl || !list) return;

    const name = memberSelect.value;
    const title = titleSelect.value;
    if (!name || !title) return;
    const rate = rateInput.value.trim();
    const userId = getUserId(name);

    saveStoredRoleChange({ name, title, rate });
    list.insertBefore(buildTransactionRow(name, title, rate), list.firstChild);

    if (userId && apiToken) {
      sendNotification(branchBase, apiToken, userId, "Role change submitted", `${name}: ${title}${rate ? " · " + rate : ""}`);
    }

    confirmEl.classList.add("show");
    memberSelect.value = "";
    titleSelect.value = "";
    rateInput.value = "";
    currentTitleEl.classList.remove("show");
    setTimeout(() => confirmEl.classList.remove("show"), 5000);
  });
}

// ── Shift Roster & Coverage ──────────────────────────────────────────────
// Reads the roster + shift-change requests the standalone shift-roster-widget
// writes to localStorage (same-origin shared data, no backend — see
// shift-data.ts). Approving a request here writes the effect straight back
// into that shared roster so the employee widget sees it too.

function shiftTimeRange(s: Shift): string {
  return `${s.start} – ${s.end}`;
}

function requestSummary(r: ShiftChangeRequest, shift: Shift | undefined): string {
  const where = shift ? `${shift.location} · ${shiftTimeRange(shift)}` : "shift no longer on roster";
  switch (r.type) {
    case "Swap":
      return `Swap · ${where}${r.targetEmployee ? ` ↔ ${r.targetEmployee}` : ""}`;
    case "Coverage":
      return `Needs coverage · ${where}`;
    case "Call-Off":
      return `Call-off · ${where}`;
  }
}

// A demo-mode baseline so a pending swap request is always visible in
// Action Center → Time-Off & Swaps even before a real one has come in from
// the shift-roster-widget — same "always populated" rule as
// BASELINE_REQUISITIONS. shiftId targets Jordan's own Personal Training
// shift 2 days out (matching OPEN_TRAINING_SHIFT_DAY_OFFSETS' seed pattern
// in shift-data.ts), so approving it behaves exactly like a real one.
function baselineShiftRequests(): ShiftChangeRequest[] {
  return [
    {
      id: "baseline-jordan-swap",
      shiftId: `jordan-blake-${isoDateOffset(2)}`,
      requestedBy: "Jordan Blake",
      type: "Swap",
      reason: "Training certification exam that morning.",
      status: "Pending",
      submittedAt: new Date().toISOString(),
    },
  ];
}

/* ============ CHECKLIST PROGRESS ============
   Completion per Tasks task-list — a checklist — rather than per assignee, plus a reminder that goes to everyone holding an open task in
   that group. */
interface ChecklistAssignee {
  userId: string;
  name: string;
  open: number;
  overdue: number;
}
/** Only the fields this view reads off the Tasks API. */
interface RawTaskList {
  id: string;
  name?: string;
  color?: string;
  numberOfOpenTasks?: number;
  numberOfClosedTasks?: number;
}
interface RawOpenTask {
  title?: string;
  taskListId?: string;
  dueDate?: string;
  assigneeIds?: string[];
}
interface ChecklistOverdueTask {
  title: string;
  /** Who it is on, already shortened to a first name. */
  name: string;
  daysOverdue: number;
}
interface ChecklistProgress {
  id: string;
  name: string;
  color: string;
  open: number;
  closed: number;
  total: number;
  pct: number;
  overdue: number;
  assignees: ChecklistAssignee[];
  /** The actual past-due items, so the view can say which ones. */
  overdueTasks: ChecklistOverdueTask[];
}

/** How many past-due tasks in one group before it reads as critical rather
 * than merely late. Deliberately NOT CRITICAL_THRESHOLD_DAYS — that one is a
 * count of days on a single task, this is a count of tasks in a group. */
const CRITICAL_OVERDUE_COUNT = 3;

/** First name only — demo personas are shown without surnames. */
function firstNameOf(full: string): string {
  return (full || "").trim().split(/\s+/)[0] || full;
}

const BASELINE_CHECKLISTS: ChecklistProgress[] = [
  { id: "b1", name: "Daily Pool Deck Opening", color: "#1565C0", open: 3, closed: 3, total: 6, pct: 50, overdue: 1,
    assignees: [{ userId: "", name: "Jordan", open: 3, overdue: 1 }],
    overdueTasks: [{ title: "Opening checklist sign-off", name: "Jordan", daysOverdue: 1 }] },
  { id: "b2", name: "Kids Academy — Daily Opening", color: "#E8821E", open: 3, closed: 4, total: 7, pct: 57, overdue: 0,
    assignees: [{ userId: "", name: "Jordan", open: 3, overdue: 0 }], overdueTasks: [] },
  { id: "b3", name: "Weekly Pool Safety & Compliance", color: "#0E7490", open: 5, closed: 3, total: 8, pct: 38, overdue: 1,
    assignees: [{ userId: "", name: "Enrique", open: 2, overdue: 1 }, { userId: "", name: "Joel", open: 1, overdue: 0 }, { userId: "", name: "Maya", open: 1, overdue: 0 }],
    overdueTasks: [{ title: "Run weekly in-service training with the guard team", name: "Enrique", daysOverdue: 2 }] },
];

/** Reads the real task lists, then overlays open-task data so each group can
 * show how much is past due and who to chase. */
async function fetchChecklistProgress(branchBase: string, apiToken: string, tasksInstallationId: string): Promise<ChecklistProgress[]> {
  const listsRes = await staffbaseFetch(branchBase, apiToken, `/tasks/${tasksInstallationId}/lists`);
  if (!listsRes.ok) throw new Error("HTTP " + listsRes.status);
  const lists: RawTaskList[] = (await listsRes.json()) || [];

  // NOTE: the search endpoint requires a date window, and filtering on
  // startDate silently drops every task that has none (most of them) — so
  // this windows on updateDate, which every task carries.
  const openRes = await staffbaseFetch(
    branchBase,
    apiToken,
    `/tasks/${tasksInstallationId}/task/search?status=OPEN&limit=200&updateDateFrom=2020-01-01T00:00:00.000Z&updateDateTo=2100-01-01T00:00:00.000Z`
  );
  const openEntries: RawOpenTask[] = openRes.ok ? ((await openRes.json()).entries || []) : [];

  const ids = Array.from(new Set(openEntries.flatMap((t) => t.assigneeIds || [])));
  const users = ids.length ? await resolveUsers(branchBase, apiToken, ids) : {};
  const now = new Date();

  return lists.map((l) => {
    const mine = openEntries.filter((t) => t.taskListId === l.id);
    const byUser = new Map<string, ChecklistAssignee>();
    const overdueTasks: ChecklistOverdueTask[] = [];
    let overdue = 0;
    mine.forEach((t) => {
      const isLate = !!t.dueDate && new Date(t.dueDate) < now;
      if (isLate) {
        overdue++;
        const owner = (t.assigneeIds || [])[0];
        overdueTasks.push({
          title: t.title || "Untitled task",
          name: owner ? firstNameOf(nameOf(users[owner])) : "",
          daysOverdue: Math.max(1, Math.floor((now.getTime() - new Date(t.dueDate as string).getTime()) / 86400000)),
        });
      }
      (t.assigneeIds || []).forEach((uid: string) => {
        let a = byUser.get(uid);
        if (!a) {
          a = { userId: uid, name: firstNameOf(nameOf(users[uid])), open: 0, overdue: 0 };
          byUser.set(uid, a);
        }
        a.open++;
        if (isLate) a.overdue++;
      });
    });
    const open = typeof l.numberOfOpenTasks === "number" ? l.numberOfOpenTasks : mine.length;
    const closed = typeof l.numberOfClosedTasks === "number" ? l.numberOfClosedTasks : 0;
    const total = open + closed;
    return {
      id: l.id,
      name: l.name || "Untitled list",
      color: l.color && /^#/.test(l.color) ? l.color : "",
      open,
      closed,
      total,
      pct: total ? Math.round((closed / total) * 100) : 0,
      overdue,
      assignees: Array.from(byUser.values()).sort((a, b) => b.overdue - a.overdue || b.open - a.open),
      overdueTasks: overdueTasks.sort((a, b) => b.daysOverdue - a.daysOverdue),
    };
  });
}

/** Verified on this branch 2026-11-01 by driving the real app: chat is a
 * content plugin at /content/chat/{installationId}. `/chat` is NOT a route —
 * it silently redirects to the home page — and **opening a conversation does
 * not change the URL**, so there is no deep link to a 1:1. The button can
 * therefore only open Life Chat with the person named in its tooltip; a
 * {userId} placeholder is still substituted if a branch ever gains such a
 * route, and the whole value is overridable in Studio. */
const DEFAULT_CHAT_URL_PATTERN = "/content/chat/6a5684a6b05fc81e73bf4c20";

function initChecklists(
  container: HTMLElement,
  branchBase: string,
  apiToken: string,
  tasksInstallationId: string,
  demoMode: boolean,
  chatUrlPattern: string
): void {
  const listEl = container.querySelector<HTMLElement>("#checklistList");
  const metaEl = container.querySelector<HTMLElement>("#checklistMeta");
  const badgeEl = container.querySelector<HTMLElement>("#checklistBadge");
  const sortEl = container.querySelector<HTMLSelectElement>("#checklistSortSelect");
  const overdueToggleEl = container.querySelector<HTMLElement>("#checklistOverdueToggle");
  const clearBtnEl = container.querySelector<HTMLElement>("#checklistFilterClearBtn");
  const sendAllBtn = container.querySelector<HTMLButtonElement>("#sendChecklistRemindersBtn");
  container.querySelector<HTMLElement>("#checklistOpenLink")?.addEventListener("click", openManagerTasksApp);
  if (!listEl) return;

  let all: ChecklistProgress[] = [];
  let sortMode: "progress" | "overdue" | "name" = "progress";
  let overdueOnly = false;

  function remindOne(g: ChecklistProgress): Promise<boolean> {
    const targets = g.assignees.filter((a) => a.userId);
    if (!apiToken || !targets.length) return Promise.resolve(false);
    return Promise.all(
      targets.map((a) =>
        sendNotification(
          branchBase,
          apiToken,
          a.userId,
          "Task reminder",
          `You have ${a.open} open task${a.open === 1 ? "" : "s"} on the "${g.name}" checklist` +
            (a.overdue ? `, ${a.overdue} of them past due` : "") +
            ". Please update them in Tasks."
        )
      )
    ).then((rs) => rs.some(Boolean));
  }

  /** Reminds one person about their own open items on this checklist. */
  function remindPerson(g: ChecklistProgress, a: ChecklistAssignee): Promise<boolean> {
    if (!apiToken || !a.userId) return Promise.resolve(false);
    return sendNotification(
      branchBase,
      apiToken,
      a.userId,
      "Checklist reminder",
      `You have ${a.open} open task${a.open === 1 ? "" : "s"} on the "${g.name}" checklist` +
        (a.overdue ? `, ${a.overdue} of them past due` : "") +
        ". Please update them in Tasks."
    );
  }

  /** Resolves the chat URL, substituting {userId} when the pattern uses it.
   * Returns "" only when no pattern is configured at all. */
  function chatUrlFor(userId: string): string {
    const pattern = chatUrlPattern || DEFAULT_CHAT_URL_PATTERN;
    if (!pattern) return "";
    const path = pattern.replace("{userId}", encodeURIComponent(userId));
    return /^https?:\/\//.test(path) ? path : branchBase.replace(/\/api$/, "") + path;
  }

  function visible(): ChecklistProgress[] {
    const rows = overdueOnly ? all.filter((g) => g.overdue > 0) : all.slice();
    rows.sort((a, b) =>
      sortMode === "name" ? a.name.localeCompare(b.name)
        : sortMode === "overdue" ? b.overdue - a.overdue || a.pct - b.pct
        : a.pct - b.pct || b.overdue - a.overdue
    );
    return rows;
  }

  function render(): void {
    const rows = visible();
    listEl!.innerHTML = "";
    if (!rows.length) {
      const empty = document.createElement("div");
      empty.className = "ooo-meta";
      empty.textContent = overdueOnly ? "No checklist has anything past due." : "No checklists found.";
      listEl!.appendChild(empty);
      return;
    }
    rows.forEach((g) => {
      const row = document.createElement("div");
      row.className = "cl-row";

      const dot = document.createElement("span");
      dot.className = "cl-dot";
      if (g.color) dot.style.background = g.color;
      row.appendChild(dot);

      const body = document.createElement("div");
      body.className = "cl-body";

      const head = document.createElement("div");
      head.className = "cl-head";
      const name = document.createElement("span");
      name.className = "cl-name";
      name.textContent = g.name;
      const count = document.createElement("span");
      count.className = "cl-count";
      count.textContent = `${g.closed} of ${g.total} complete · ${g.pct}%`;
      head.appendChild(name);
      head.appendChild(count);
      body.appendChild(head);

      const bar = document.createElement("div");
      bar.className = "cl-bar";
      const fill = document.createElement("div");
      fill.className = "cl-fill" + (g.pct === 0 ? " none" : "");
      fill.style.width = Math.max(g.pct, 2) + "%";
      bar.appendChild(fill);
      body.appendChild(bar);

      const meta = document.createElement("div");
      meta.className = "cl-meta";
      let pill: HTMLElement | null = null;
      if (g.overdue) {
        pill = document.createElement("button");
        (pill as HTMLButtonElement).type = "button";
        pill.className = "cw-pill cl-pill " + (g.overdue >= CRITICAL_OVERDUE_COUNT ? "required" : "warn");
        pill.textContent = `${g.overdue} past due`;
        pill.title = "Show which items are past due";
        meta.appendChild(pill);
      }
      const names = g.assignees.map((a) => a.name).filter(Boolean);
      const summary = names.length
        ? names.length > 3
          ? `${names.slice(0, 3).join(", ")} +${names.length - 3}`
          : names.join(", ")
        : "Unassigned";

      // The names double as the disclosure for the per-person actions, so a
      // manager can chase one person on a checklist rather than everyone.
      const people = document.createElement("div");
      people.className = "cl-people";
      people.hidden = true;

      if (g.assignees.length) {
        const who = document.createElement("button");
        who.type = "button";
        who.className = "cl-who";
        who.setAttribute("aria-expanded", "false");
        who.textContent = summary;
        const toggle = () => {
          // `hidden` is typed boolean | "until-found", so coerce before use.
          const open = !!people.hidden;
          people.hidden = !open;
          who.setAttribute("aria-expanded", String(open));
          who.classList.toggle("open", open);
        };
        who.addEventListener("click", toggle);
        pill?.addEventListener("click", toggle);
        meta.appendChild(who);
      } else {
        const who = document.createElement("span");
        who.textContent = summary;
        meta.appendChild(who);
      }
      body.appendChild(meta);

      // Which ones are late, by name — a count alone does not tell a manager
      // what to chase.
      if (g.overdueTasks.length) {
        const head = document.createElement("div");
        head.className = "cl-people-head";
        head.textContent = "Past due";
        people.appendChild(head);
        g.overdueTasks.forEach((t) => {
          const item = document.createElement("div");
          item.className = "cl-late";
          const title = document.createElement("span");
          title.className = "cl-late-title";
          title.textContent = t.title;
          const by = document.createElement("span");
          by.className = "cl-late-by";
          // An overdue item with no owner is itself worth surfacing, so say so
          // rather than rendering a bare "3d late".
          by.textContent = `${t.name || "Unassigned"} · ${t.daysOverdue}d late`;
          item.appendChild(title);
          item.appendChild(by);
          people.appendChild(item);
        });
        const head2 = document.createElement("div");
        head2.className = "cl-people-head";
        head2.textContent = "Who to chase";
        people.appendChild(head2);
      }

      g.assignees.forEach((a) => {
        const personRow = document.createElement("div");
        personRow.className = "cl-person";

        const label = document.createElement("span");
        label.className = "cl-person-name";
        label.textContent = a.name || "Unassigned";
        const stat = document.createElement("span");
        stat.className = "cl-person-stat";
        stat.textContent = `${a.open} open${a.overdue ? ` · ${a.overdue} past due` : ""}`;
        personRow.appendChild(label);
        personRow.appendChild(stat);

        const remind = document.createElement("button");
        remind.type = "button";
        remind.className = "cl-remind sm";
        remind.textContent = "Remind";
        if (!apiToken || !a.userId) {
          remind.disabled = true;
          remind.title = apiToken ? "No linked account for this person" : "Add an API token in Setup to send reminders";
        } else {
          remind.addEventListener("click", () => {
            const done = flashButton(remind, "Sent ✓");
            remindPerson(g, a).then(done);
          });
        }
        personRow.appendChild(remind);

        const chat = document.createElement("button");
        chat.type = "button";
        chat.className = "cl-chat";
        chat.textContent = "Chat";
        const chatHref = chatUrlFor(a.userId);
        if (!chatHref) {
          chat.disabled = true;
          chat.title = "No chat URL configured for this branch";
        } else {
          // Honest label: Staffbase chat cannot be deep-linked to one
          // conversation, so this opens the chat app, not a thread.
          chat.title = `Open chat to message ${a.name || "this person"}`;
          chat.addEventListener("click", () => window.open(chatHref, "_blank", "noopener"));
        }
        personRow.appendChild(chat);

        people.appendChild(personRow);
      });
      body.appendChild(people);
      row.appendChild(body);

      const actions = document.createElement("div");
      actions.className = "cl-actions";
      const btn = document.createElement("button");
      btn.className = "cl-remind";
      btn.type = "button";
      btn.textContent = "Remind";
      const targets = g.assignees.filter((a) => a.userId).length;
      if (!apiToken || !targets) {
        btn.disabled = true;
        btn.title = !apiToken ? "Add an API token in Setup to send reminders" : "Nobody is assigned on this checklist";
      } else {
        btn.addEventListener("click", () => {
          const done = flashButton(btn, "Sent ✓");
          remindOne(g).then(done);
        });
      }
      actions.appendChild(btn);
      row.appendChild(actions);

      listEl!.appendChild(row);
    });
  }

  function setGroups(rows: ChecklistProgress[], live: boolean): void {
    all = rows;
    const totalOpen = rows.reduce((n, g) => n + g.open, 0);
    const totalOverdue = rows.reduce((n, g) => n + g.overdue, 0);
    if (metaEl) {
      metaEl.textContent = rows.length
        ? `${rows.length} checklist${rows.length === 1 ? "" : "s"} · ${totalOpen} open · ${totalOverdue} past due`
        : "No checklists found.";
    }
    if (badgeEl) badgeEl.style.display = live ? "" : "none";
    render();
  }

  sortEl?.addEventListener("change", () => {
    sortMode = (sortEl.value as typeof sortMode) || "progress";
    render();
  });
  overdueToggleEl?.addEventListener("click", () => {
    overdueOnly = !overdueOnly;
    overdueToggleEl.classList.toggle("active", overdueOnly);
    render();
  });
  clearBtnEl?.addEventListener("click", () => {
    overdueOnly = false;
    sortMode = "progress";
    if (sortEl) sortEl.value = "progress";
    overdueToggleEl?.classList.remove("active");
    render();
  });

  sendAllBtn?.addEventListener("click", () => {
    const rows = visible().filter((g) => g.assignees.some((a) => a.userId));
    if (!rows.length || !apiToken) return;
    const done = flashButton(sendAllBtn, "Sent ✓");
    Promise.all(rows.map(remindOne)).then((rs) => done(rs.some(Boolean)));
  });
  if (sendAllBtn && !apiToken) {
    sendAllBtn.disabled = true;
    sendAllBtn.title = "Add an API token in Setup to send reminders";
  }

  if (!apiToken) {
    setGroups(demoMode ? BASELINE_CHECKLISTS : [], false);
    return;
  }
  fetchChecklistProgress(branchBase, apiToken, tasksInstallationId)
    .then((rows) => setGroups(rows.length ? rows : demoMode ? BASELINE_CHECKLISTS : [], rows.length > 0))
    .catch(() => setGroups(demoMode ? BASELINE_CHECKLISTS : [], false));
}

function initShiftRoster(
  container: HTMLElement,
  branchBase: string,
  apiToken: string,
  getUserId: (name: string) => string | undefined,
  demoMode: boolean
): void {
  const coverageList = container.querySelector<HTMLElement>("#shiftCoverageList");
  const requestList = container.querySelector<HTMLElement>("#shiftRequestList");
  const swapsSubtab = container.querySelector<HTMLElement>('.cw-subtab[data-subtab="timeoff"]');
  if (!coverageList && !requestList) return;

  // Loaded once per refresh, not just once at mount — the shift-roster-widget
  // writes to this same localStorage from a separate widget instance (and
  // possibly a separate tab/page), so a request submitted after this
  // dashboard was already open would otherwise never appear until a full
  // reload. Baseline entries are merged in by id so an approved/denied
  // baseline doesn't get re-added as a duplicate on the next refresh.
  function loadRequestsWithBaseline(): ShiftChangeRequest[] {
    const stored = loadShiftChangeRequests();
    if (!demoMode) return stored;
    const storedIds = new Set(stored.map((r) => r.id));
    return stored.concat(baselineShiftRequests().filter((r) => !storedIds.has(r.id)));
  }

  let roster = loadRoster(demoMode);
  let requests = loadRequestsWithBaseline();

  function renderCoverage(): void {
    if (!coverageList) return;
    coverageList.innerHTML = "";
    const today = todayIso();
    const todaysShifts = roster
      .filter((s) => s.date === today && s.employeeName !== "Open Shift")
      .sort((a, b) => a.location.localeCompare(b.location) || a.start.localeCompare(b.start));

    if (todaysShifts.length === 0) {
      const empty = document.createElement("div");
      empty.className = "ooo-row";
      empty.innerHTML = '<span class="ooo-meta">No shifts scheduled today.</span>';
      coverageList.appendChild(empty);
    } else {
      todaysShifts.forEach((shift) => {
        const row = document.createElement("div");
        row.className = "ooo-row";
        row.innerHTML =
          '<div class="ooo-avatar"></div><span class="ooo-name"></span><span class="ooo-meta" style="margin-left:auto;"></span>';
        row.querySelector(".ooo-avatar")!.textContent = shift.initials;
        row.querySelector(".ooo-name")!.textContent = `${shift.location} · ${shift.employeeName}`;
        row.querySelector(".ooo-meta")!.textContent = shiftTimeRange(shift);
        coverageList.appendChild(row);
      });
    }

    // Flag any location with a normal presence on the roster but nobody
    // covering it today — the visible result of an approved call-off/coverage
    // request that hasn't been re-staffed yet.
    const staffedToday = new Set(todaysShifts.map((s) => s.location));
    const everStaffed = new Set(roster.map((s) => s.location));
    allLocations().forEach((loc) => {
      if (everStaffed.has(loc) && !staffedToday.has(loc)) {
        const gap = document.createElement("div");
        gap.className = "ooo-row";
        gap.innerHTML =
          '<div class="ooo-avatar red">!</div><span class="ooo-name"></span><span class="ooo-meta" style="margin-left:auto;">Uncovered</span>';
        gap.querySelector(".ooo-name")!.textContent = `${loc} · No coverage`;
        coverageList.appendChild(gap);
      }
    });
  }

  function applyApproval(request: ShiftChangeRequest): void {
    const shiftIdx = roster.findIndex((s) => s.id === request.shiftId);
    if (shiftIdx === -1) return;
    const shift = roster[shiftIdx];

    if (request.type === "Swap" && request.targetEmployee) {
      const targetShiftIdx = roster.findIndex(
        (s) => s.date === shift.date && s.employeeName === request.targetEmployee
      );
      if (targetShiftIdx !== -1) {
        const targetShift = roster[targetShiftIdx];
        const swappedName = targetShift.employeeName;
        const swappedInitials = targetShift.initials;
        roster[targetShiftIdx] = { ...targetShift, employeeName: shift.employeeName, initials: shift.initials };
        roster[shiftIdx] = { ...shift, employeeName: swappedName, initials: swappedInitials };
      } else {
        roster[shiftIdx] = { ...shift, employeeName: request.targetEmployee, initials: initialsOf(request.targetEmployee) };
      }
    } else {
      // Coverage or Call-Off (or a Swap with no target picked): the shift
      // opens up so it shows as an actionable gap on the coverage matrix.
      roster[shiftIdx] = { ...shift, employeeName: "Open Shift", initials: "OS" };
    }
    saveRoster(roster);
  }

  function renderRequests(): void {
    if (!requestList) return;
    requestList.innerHTML = "";
    const pending = requests.filter((r) => r.status === "Pending");

    if (swapsSubtab) {
      const staticCount = 3; // Martin Wolf, Fiona Travis, Steven Thompson (demo rows)
      swapsSubtab.textContent = `Time-Off & Swaps · ${staticCount + pending.length}`;
    }

    pending.forEach((request) => {
      const shift = roster.find((s) => s.id === request.shiftId);
      const row = document.createElement("div");
      row.className = "team-row";
      row.innerHTML =
        '<div class="team-row-avatar"></div>' +
        '<div class="team-row-body"><div class="team-row-flag">Shift request</div><div class="team-row-name"></div><div class="team-row-meta"></div></div>' +
        '<button class="action-btn small" data-action="approve">Approve</button>' +
        '<button class="action-btn secondary small" data-action="deny">Deny</button>';
      row.querySelector(".team-row-avatar")!.textContent = initialsOf(request.requestedBy);
      row.querySelector(".team-row-name")!.textContent = request.requestedBy;
      row.querySelector(".team-row-meta")!.textContent = requestSummary(request, shift);

      row.querySelector('[data-action="approve"]')!.addEventListener("click", () => {
        applyApproval(request);
        request.status = "Approved";
        saveShiftChangeRequests(requests);
        const userId = getUserId(request.requestedBy);
        if (userId && apiToken) {
          sendNotification(branchBase, apiToken, userId, "Shift request approved", requestSummary(request, shift));
        }
        renderCoverage();
        renderRequests();
      });
      row.querySelector('[data-action="deny"]')!.addEventListener("click", () => {
        request.status = "Denied";
        saveShiftChangeRequests(requests);
        renderRequests();
      });

      requestList.appendChild(row);
    });
  }

  // Re-reads storage and re-renders — covers a request/pickup written by the
  // shift-roster-widget after this dashboard was already mounted. A plain
  // `storage` event only fires in *other* tabs of the same origin, so it's
  // paired with a visibility check (catches switching back to this tab/app)
  // and a short poll (catches the SPA-navigation case where this widget's
  // DOM never actually reloads).
  function refresh(): void {
    roster = loadRoster(demoMode);
    requests = loadRequestsWithBaseline();
    renderCoverage();
    renderRequests();
  }

  window.addEventListener("storage", (e) => {
    if (!e.key || e.key.startsWith("lifetime-shift-roster:")) refresh();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") refresh();
  });
  setInterval(refresh, 15000);

  renderCoverage();
  renderRequests();
}
