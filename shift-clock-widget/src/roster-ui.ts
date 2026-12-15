import type { Brief, CallOptions, Roster, RosterShift, SwapOption, SwapOptions } from "./types";

/**
 * The schedule screens: My shifts, Open shifts (claim) and Swaps. They sit behind a tab strip above the clock and only
 * appear when the backend says it has a schedule (features.roster), so an older backend simply keeps the clock alone.
 * Styles live inside the widget root like the rest, because the widget may be rendered inside a shadow root.
 */
export const ROSTER_CSS = `
.cw-tabs { display: flex; gap: 4px; padding: 4px; background: var(--bg-gray); border: 1px solid var(--border); border-radius: 14px; }
.cw-tabs[hidden] { display: none; }
.cw-tab { flex: 1 1 auto; min-height: 40px; padding: 0 4px; border: 0; border-radius: 10px; background: transparent; color: var(--text-light); font: inherit; font-size: .8rem; font-weight: 600; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 5px; white-space: nowrap; }
.cw-tab[aria-selected="true"] { background: var(--bg); color: var(--text); box-shadow: 0 1px 3px rgba(0,0,0,.14); }
.cw-tab:focus-visible, .cw-mini:focus-visible, .cw-select:focus-visible { outline: 3px solid color-mix(in srgb, var(--primary) 45%, transparent); outline-offset: 1px; }
.cw-badge { min-width: 18px; height: 18px; padding: 0 5px; border-radius: 999px; background: var(--primary); color: #fff; font-size: .66rem; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; }
.cw-badge[hidden] { display: none; }
.cw-view { display: grid; gap: 12px; }
.cw-view[hidden] { display: none; }
.cw-sub { font-size: .8rem; color: var(--text-light); margin: -2px 0 8px; }
.cw-row-right { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.cw-recent li > div:first-child { min-width: 0; }
.cw-mini { min-height: 40px; min-width: 74px; padding: 0 14px; border-radius: 11px; border: 1px solid var(--border); background: var(--bg-gray); color: var(--text); font: inherit; font-size: .82rem; font-weight: 700; cursor: pointer; }
.cw-mini.cw-go { background: var(--primary); border-color: transparent; color: #fff; }
.cw-mini:hover:not(:disabled) { filter: brightness(1.06); }
.cw-mini:disabled { opacity: .5; cursor: not-allowed; }
.cw-chip { display: inline-block; margin-left: 6px; padding: 1px 7px; border-radius: 999px; font-size: .66rem; font-weight: 700; vertical-align: 1px; background: color-mix(in srgb, var(--primary) 12%, transparent); color: var(--primary); }
.cw-chip.warn { background: color-mix(in srgb, var(--warning) 18%, transparent); color: #b45309; }
.cw-chip.ok { background: color-mix(in srgb, var(--success) 15%, transparent); color: var(--success-strong); }
.cw-chip.mute { background: var(--bg-gray); color: var(--text-light); border: 1px solid var(--border); }
.cw-why { font-size: .74rem; color: var(--text-light); margin-top: 2px; }
.cw-note { padding: 10px 12px; border-radius: 12px; font-size: .84rem; border: 1px solid var(--border); background: var(--bg-gray); }
.cw-note[hidden] { display: none; }
.cw-note.ok { border-color: color-mix(in srgb, var(--success) 40%, var(--border)); background: color-mix(in srgb, var(--success) 10%, var(--bg)); }
.cw-note.bad { border-color: color-mix(in srgb, var(--danger) 40%, var(--border)); background: color-mix(in srgb, var(--danger) 8%, var(--bg)); }
.cw-field { display: grid; gap: 6px; margin: 2px 0 8px; }
.cw-field label { font-size: .72rem; font-weight: 700; letter-spacing: .07em; text-transform: uppercase; color: var(--text-light); }
.cw-select { width: 100%; min-height: 44px; padding: 0 12px; border: 1px solid var(--border); border-radius: 12px; background: var(--bg); color: var(--text); font: inherit; font-size: .92rem; }
.cw-recent .cw-block { padding-top: 2px; }
@media (prefers-color-scheme: dark) {
  .cw-chip.warn { color: var(--warning); }
  .cw-badge, .cw-mini.cw-go { color: #0b1220; }
}
`;

type Tab = "clock" | "mine" | "open" | "swaps";
const ORDER: Tab[] = ["clock", "mine", "open", "swaps"];

/** Markup for the tab strip and the three schedule screens. `uid` keeps element ids unique when two widgets share a page. */
export function rosterShell(uid: string): { tabs: string; views: string } {
  const id = (k: string) => `cw-${k}-${uid}`;
  const tab = (k: Tab, label: string, extra = "") =>
    `<button type="button" role="tab" class="cw-tab" id="${id("t-" + k)}" data-tab="${k}" aria-controls="${id("p-" + k)}" aria-selected="false" tabindex="-1">${label}${extra}</button>`;
  const panel = (k: Tab, inner: string) =>
    `<div class="cw-view" role="tabpanel" data-view="${k}" id="${id("p-" + k)}" aria-labelledby="${id("t-" + k)}" hidden>${inner}</div>`;
  return {
    tabs:
      `<div class="cw-tabs" role="tablist" aria-label="Shifts" data-el="tabs" hidden>` +
      tab("clock", "Clock") +
      tab("mine", "My shifts") +
      tab("open", "Open shifts", `<span class="cw-badge" data-el="badgeOpen" hidden></span>`) +
      tab("swaps", "Swaps", `<span class="cw-badge" data-el="badgeSwaps" hidden></span>`) +
      `</div>`,
    views:
      panel(
        "mine",
        `<section class="cw-card cw-recent" aria-label="My shifts"><h2>Upcoming shifts</h2><ul data-el="mineList"></ul></section>`,
      ) +
      panel(
        "open",
        `<div class="cw-note" data-el="openMsg" hidden></div>` +
          `<section class="cw-card cw-recent" aria-label="Open shifts"><h2>Open shifts</h2>` +
          `<p class="cw-sub">Extra shifts you can pick up. A claimed shift goes straight onto your schedule.</p><ul data-el="openList"></ul></section>`,
      ) +
      panel(
        "swaps",
        `<div class="cw-note" data-el="swapMsg" hidden></div>` +
          `<section class="cw-card cw-recent" aria-label="Swap a shift"><h2>Swap a shift</h2>` +
          `<div class="cw-field"><label for="${id("swap")}">Your shift</label><select class="cw-select" id="${id("swap")}" data-el="swapMine"></select></div>` +
          `<p class="cw-sub" data-el="swapHint"></p><ul data-el="swapOptions"></ul></section>` +
          `<section class="cw-card cw-recent" aria-label="Swap requests"><h2>Requests</h2><ul data-el="swapList"></ul></section>`,
      ),
  };
}

export interface RosterCtx {
  root: HTMLElement;
  /** The id given to rosterShell. */
  uid: string;
  /** The signed-in user the backend should answer for. */
  user: string;
  api: <T>(path: string, o?: CallOptions) => Promise<T>;
  fDay: Intl.DateTimeFormat;
  fTime: Intl.DateTimeFormat;
  /** Server-corrected "now" in ms. */
  now: () => number;
  say: (msg: string) => void;
  friendly: (e: unknown) => string;
}

export function mountRoster(ctx: RosterCtx): { start(): void; destroy(): void } {
  const { root } = ctx;
  const q = (k: string) => root.querySelector(`[data-el="${k}"]`) as HTMLElement;
  const el = {
    tabs: q("tabs"),
    badgeOpen: q("badgeOpen"),
    badgeSwaps: q("badgeSwaps"),
    mineList: q("mineList"),
    openList: q("openList"),
    openMsg: q("openMsg"),
    swapMsg: q("swapMsg"),
    swapMine: q("swapMine") as HTMLSelectElement,
    swapOptions: q("swapOptions"),
    swapHint: q("swapHint"),
    swapList: q("swapList"),
  };
  const tabBtn = (t: Tab) => root.querySelector(`[data-tab="${t}"]`) as HTMLButtonElement;
  const view = (t: Tab) => root.querySelector(`[data-view="${t}"]`) as HTMLElement;
  const enc = encodeURIComponent;

  const R = {
    data: null as Roster | null,
    tab: "clock" as Tab,
    busy: new Set<string>(),
    chosen: "",
    options: [] as SwapOption[],
    loadingOptions: false,
  };
  let destroyed = false;
  let revealed = false;
  let timer = 0;
  const noteTimers = new Map<HTMLElement, number>();

  // ── formatting. The schedule is plain dates and clock times, so they are built in the viewer's own time zone.
  const at = (date: string, hhmm: string) => {
    const [y, m, d] = date.split("-").map(Number);
    const [h, mi] = hhmm.split(":").map(Number);
    return new Date(y, m - 1, d, h, mi).getTime();
  };
  const day = (b: Brief) => ctx.fDay.format(at(b.date, b.start));
  const span = (b: Brief) => ctx.fTime.format(at(b.date, b.start)) + " – " + ctx.fTime.format(at(b.date, b.end));
  const kind = (b: Brief) => (b.kind === "night" ? "Night shift" : "Day shift");
  const whole = (b: Brief) => day(b) + " · " + span(b);
  const started = (s: Brief) => at(s.date, s.start) <= ctx.now();

  // ── small DOM helpers
  function h<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, text?: string): HTMLElementTagNameMap[K] {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  const chip = (text: string, tone = "") => h("span", "cw-chip" + (tone ? " " + tone : ""), text);
  function btn(label: string, act: string, id: string, cls = "cw-mini", disabled = false) {
    const b = h("button", cls, label);
    b.type = "button";
    b.dataset.act = act;
    b.dataset.id = id;
    b.disabled = disabled;
    return b;
  }
  function row(left: HTMLElement[], right: HTMLElement[]) {
    const li = h("li");
    const l = h("div");
    l.append(...left);
    const r = h("div", "cw-row-right");
    r.append(...right);
    li.append(l, r);
    return li;
  }
  const empty = (text: string) => h("li", "cw-empty", text);
  function flash(node: HTMLElement, tone: "ok" | "bad", text: string) {
    node.className = "cw-note " + tone;
    node.textContent = text;
    node.hidden = false;
    window.clearTimeout(noteTimers.get(node));
    noteTimers.set(node, window.setTimeout(() => (node.hidden = true), 12000));
  }

  // ── rendering
  function renderMine() {
    el.mineList.replaceChildren();
    if (!R.data) return void el.mineList.append(empty("Loading your schedule…"));
    if (!R.data.mine.length) return void el.mineList.append(empty("No upcoming shifts."));
    for (const s of R.data.mine) {
      const d = h("div", "cw-day", day(s));
      if (s.today) d.append(chip("Today"));
      if (s.swapId) d.append(chip("Swap pending", "warn"));
      const right: HTMLElement[] = [h("div", "cw-hrs", s.hours + "h")];
      if (!s.swapId && !started(s)) right.push(btn("Swap", "to-swap", s.id));
      el.mineList.append(row([d, h("div", "cw-span", span(s) + " · " + kind(s))], right));
    }
  }

  function renderOpen() {
    el.openList.replaceChildren();
    if (!R.data) return void el.openList.append(empty("Loading open shifts…"));
    if (!R.data.open.length) return void el.openList.append(empty("No open shifts right now. Check back soon."));
    for (const s of R.data.open) {
      const left: HTMLElement[] = [h("div", "cw-day", day(s)), h("div", "cw-span", span(s) + " · " + kind(s))];
      if (s.canClaim === false && s.reason) left.push(h("div", "cw-why", s.reason));
      const busy = R.busy.has("claim:" + s.id);
      el.openList.append(
        row(left, [h("div", "cw-hrs", s.hours + "h"), btn(busy ? "Claiming…" : "Claim", "claim", s.id, "cw-mini cw-go", busy || s.canClaim === false)]),
      );
    }
  }

  function renderSwaps() {
    const d = R.data;
    // The picker is only rebuilt when its choices change, so a background refresh never closes it while it is open.
    const avail: RosterShift[] = d ? d.mine.filter((s) => !s.swapId && !started(s)) : [];
    const sig = avail.map((s) => s.id).join(",");
    if (el.swapMine.dataset.sig !== sig) {
      el.swapMine.dataset.sig = sig;
      el.swapMine.replaceChildren();
      el.swapMine.append(new Option(avail.length ? "Choose a shift" : d ? "No shifts available to swap" : "Loading…", ""));
      for (const s of avail) el.swapMine.append(new Option(whole(s), s.id));
      if (!avail.some((s) => s.id === R.chosen)) {
        R.chosen = "";
        R.options = [];
      }
    }
    el.swapMine.value = R.chosen;
    el.swapMine.disabled = !avail.length;

    el.swapOptions.replaceChildren();
    if (!R.chosen) {
      setText(el.swapHint, avail.length ? "Pick one of your shifts to see who you can swap with." : "");
    } else if (R.loadingOptions) {
      setText(el.swapHint, "Finding colleagues…");
    } else if (!R.options.length) {
      setText(el.swapHint, "No compatible swaps for this shift right now.");
    } else {
      setText(el.swapHint, "Choose a shift to swap for. Your colleague will be asked to agree.");
      for (const o of R.options) {
        const key = "swap:" + o.id;
        const name = h("div", "cw-day", o.colleague.name);
        if (o.colleague.role) name.append(chip(o.colleague.role, "mute"));
        el.swapOptions.append(
          row(
            [name, h("div", "cw-span", whole(o) + " · " + kind(o))],
            [h("div", "cw-hrs", o.hours + "h"), btn(R.busy.has(key) ? "Sending…" : "Request", "request", o.id, "cw-mini cw-go", R.busy.has(key))],
          ),
        );
      }
    }

    el.swapList.replaceChildren();
    if (!d) return void el.swapList.append(empty("Loading requests…"));
    if (!d.swaps.length) return void el.swapList.append(empty("No swap requests yet."));
    for (const w of d.swaps) {
      const name = h("div", "cw-day", w.colleague.name);
      const tone = w.status === "accepted" ? "ok" : w.status === "pending" || w.status === "declined" ? "warn" : "mute";
      name.append(chip(w.status === "pending" ? "Waiting for an answer" : w.status[0].toUpperCase() + w.status.slice(1), tone));
      const right: HTMLElement[] = [];
      if (w.status === "pending") right.push(btn(R.busy.has("cancel:" + w.id) ? "Cancelling…" : "Cancel", "cancel", w.id, "cw-mini", R.busy.has("cancel:" + w.id)));
      el.swapList.append(
        row([name, h("div", "cw-span", "You give: " + whole(w.give)), h("div", "cw-span", "You get: " + whole(w.get))], right),
      );
    }
  }
  const setText = (node: HTMLElement, t: string) => {
    if (node.textContent !== t) node.textContent = t;
  };

  function renderBadges() {
    const open = R.data ? R.data.open.filter((s) => s.canClaim !== false).length : 0;
    const pending = R.data ? R.data.swaps.filter((w) => w.status === "pending").length : 0;
    el.badgeOpen.hidden = !open;
    setText(el.badgeOpen, String(Math.min(open, 99)));
    el.badgeSwaps.hidden = !pending;
    setText(el.badgeSwaps, String(pending));
  }

  function render() {
    renderBadges();
    renderMine();
    renderOpen();
    renderSwaps();
  }

  // ── tabs
  function paint(t: Tab) {
    R.tab = t;
    for (const x of ORDER) {
      const on = x === t;
      tabBtn(x).setAttribute("aria-selected", String(on));
      tabBtn(x).tabIndex = on ? 0 : -1;
      view(x).hidden = !on;
    }
  }
  function show(t: Tab, focus = false) {
    paint(t);
    if (focus) tabBtn(t).focus();
    if (t !== "clock") void load();
    schedule();
  }
  function reveal() {
    if (revealed) return;
    revealed = true;
    const clock = view("clock");
    clock.setAttribute("role", "tabpanel");
    clock.id = `cw-p-clock-${ctx.uid}`;
    clock.setAttribute("aria-labelledby", `cw-t-clock-${ctx.uid}`);
    el.tabs.hidden = false;
    paint("clock");
  }

  // ── talking to the backend
  async function load() {
    if (destroyed) return;
    try {
      const next = await ctx.api<Roster>("/api/roster?user=" + enc(ctx.user));
      if (destroyed) return;
      noticeAnswers(R.data, next);
      R.data = next;
      reveal();
    } catch (_e) {
      /* offline or refused: the clock card already says so; the next poll tries again */
    }
    if (!destroyed) {
      render();
      schedule();
    }
  }

  /** A pending request that has just been answered: tell the person, wherever they are. */
  function noticeAnswers(prev: Roster | null, next: Roster) {
    if (!prev) return;
    for (const w of next.swaps) {
      const before = prev.swaps.find((x) => x.id === w.id);
      if (!before || before.status !== "pending" || w.status === "pending") continue;
      if (w.status === "accepted") {
        const m = `${w.colleague.name} accepted your swap. Your schedule is updated.`;
        flash(el.swapMsg, "ok", m);
        ctx.say(m);
      } else if (w.status === "declined") {
        const m = `${w.colleague.name} couldn't swap. Your schedule is unchanged.`;
        flash(el.swapMsg, "bad", m);
        ctx.say(m);
      }
    }
  }

  function schedule() {
    window.clearTimeout(timer);
    if (destroyed) return;
    const waiting = !!R.data && R.data.swaps.some((w) => w.status === "pending");
    const delay = waiting ? 3000 : R.tab === "clock" ? 60000 : 20000;
    timer = window.setTimeout(async () => {
      if (!document.hidden) await load();
      else schedule();
    }, delay);
  }

  const post = (path: string, body: Record<string, unknown>) =>
    ctx.api<Roster>(path, { method: "POST", body: JSON.stringify({ user: ctx.user, ...body }) });

  async function claim(id: string) {
    const key = "claim:" + id;
    if (R.busy.has(key)) return;
    R.busy.add(key);
    renderOpen();
    try {
      const out = await post("/api/roster/claim", { shiftId: id });
      R.data = out;
      const s = out.result && out.result.shift;
      const m = "Shift claimed" + (s ? ": " + whole(s) : "") + ". It is on your schedule.";
      flash(el.openMsg, "ok", m);
      ctx.say(m);
    } catch (e) {
      const m = ctx.friendly(e);
      flash(el.openMsg, "bad", m);
      ctx.say("Error: " + m);
      await load(); // the list may have changed under us: someone else may have taken it
    } finally {
      R.busy.delete(key);
      if (!destroyed) {
        render();
        schedule();
      }
    }
  }

  async function choose(id: string) {
    R.chosen = id;
    R.options = [];
    R.loadingOptions = !!id;
    renderSwaps();
    if (!id) return;
    try {
      const out = await ctx.api<SwapOptions>(`/api/roster/swap-options?user=${enc(ctx.user)}&shift=${enc(id)}`);
      if (R.chosen === id) R.options = out.options;
    } catch (e) {
      flash(el.swapMsg, "bad", ctx.friendly(e));
    }
    R.loadingOptions = false;
    if (!destroyed) renderSwaps();
  }

  async function requestSwap(optionId: string) {
    const mine = R.chosen;
    const key = "swap:" + optionId;
    if (!mine || R.busy.has(key)) return;
    R.busy.add(key);
    renderSwaps();
    try {
      const out = await post("/api/roster/swap", { myShiftId: mine, theirShiftId: optionId });
      R.data = out;
      R.chosen = "";
      R.options = [];
      const w = out.result && out.result.swap;
      const m = `Request sent${w ? " to " + w.colleague.name : ""}. Their answer will show here.`;
      flash(el.swapMsg, "ok", m);
      ctx.say(m);
    } catch (e) {
      const m = ctx.friendly(e);
      flash(el.swapMsg, "bad", m);
      ctx.say("Error: " + m);
      await load();
      if (R.chosen) await choose(R.chosen);
    } finally {
      R.busy.delete(key);
      if (!destroyed) {
        render();
        schedule();
      }
    }
  }

  async function cancel(id: string) {
    const key = "cancel:" + id;
    if (R.busy.has(key)) return;
    R.busy.add(key);
    renderSwaps();
    try {
      R.data = await post("/api/roster/swap/cancel", { swapId: id });
      flash(el.swapMsg, "ok", "Request cancelled.");
      ctx.say("Request cancelled.");
    } catch (e) {
      const m = ctx.friendly(e);
      flash(el.swapMsg, "bad", m);
      ctx.say("Error: " + m);
      await load();
    } finally {
      R.busy.delete(key);
      if (!destroyed) {
        render();
        schedule();
      }
    }
  }

  // ── wiring
  root.addEventListener("click", (ev) => {
    const target = ev.target as HTMLElement;
    const tab = target.closest("[data-tab]") as HTMLElement | null;
    if (tab && root.contains(tab)) return void show(tab.dataset.tab as Tab);
    const a = target.closest("[data-act]") as HTMLElement | null;
    if (!a || !root.contains(a) || (a as HTMLButtonElement).disabled) return;
    const id = a.dataset.id || "";
    switch (a.dataset.act) {
      case "claim":
        return void claim(id);
      case "to-swap":
        show("swaps");
        el.swapMine.value = id;
        return void choose(id);
      case "request":
        return void requestSwap(id);
      case "cancel":
        return void cancel(id);
    }
  });
  el.swapMine.addEventListener("change", () => void choose(el.swapMine.value));
  el.tabs.addEventListener("keydown", (e) => {
    const i = ORDER.indexOf(R.tab);
    const n = e.key === "ArrowRight" ? (i + 1) % ORDER.length : e.key === "ArrowLeft" ? (i + ORDER.length - 1) % ORDER.length : e.key === "Home" ? 0 : e.key === "End" ? ORDER.length - 1 : -1;
    if (n < 0) return;
    e.preventDefault();
    show(ORDER[n], true);
  });

  return {
    start() {
      void load();
    },
    destroy() {
      destroyed = true;
      window.clearTimeout(timer);
      noteTimers.forEach((t) => window.clearTimeout(t));
    },
  };
}
