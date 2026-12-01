import type { WidgetApi } from "widget-sdk";
import { CSS, HTML } from "./template";
import { createDemoBackend } from "./demo-backend";
import type { CallOptions, ClockConfig, ClockOptions, Entry, RefreshScope, Status, Transport } from "./types";

export interface Deps {
  /** The Staffbase widget API: tells us who is signed in and which groups they are in. */
  widgetApi?: Pick<WidgetApi, "getUserInformation">;
  /** Override the page reload (tests). */
  reload?: (scope: RefreshScope) => void;
}

/**
 * This widget runs inside the Staffbase page itself (not an iframe), so it can reload that page.
 * "page" reloads the frame the widget is in; "app" reloads the whole app window (menus and spaces too).
 */
export function reloadHost(scope: RefreshScope): void {
  if (scope === "none") return;
  try {
    if (scope === "app" && window.top && window.top !== window) {
      window.top.location.reload();
      return;
    }
  } catch (_e) {
    /* top window not reachable: reload our own */
  }
  window.location.reload();
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

function httpTransport(base: string): Transport {
  const root = base.replace(/\/$/, "");
  return {
    async call<T>(path: string, opts?: CallOptions): Promise<T> {
      const init: RequestInit = { cache: "no-store", method: opts && opts.method };
      if (opts && opts.body) {
        init.body = opts.body;
        init.headers = { "Content-Type": "application/json" }; // GETs stay "simple" requests: no CORS preflight
      }
      const r = await fetch(root + path, init);
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      let j: any = null;
      try {
        j = await r.json();
      } catch (_e) {
        /* not JSON */
      }
      if (!r.ok || !j || j.ok === false) throw new Error((j && j.error && j.error.message) || `Request failed (${r.status})`);
      return j as T;
    },
  };
}

interface State {
  cfg: ClockConfig | null;
  user: string;
  st: Status | null;
  skew: number;
  busy: "clock-in" | "clock-out" | "break" | null;
  step: number;
  err: string;
  flash: { kind: string; at: number; verified: boolean; demo: boolean; ms: number } | null;
  syncedAt: number;
  offline: boolean;
  fatal: boolean;
  refreshing: boolean;
}

const ICON = {
  play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>',
  stop: '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2.5"/></svg>',
  pause:
    '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6.5" y="5" width="4" height="14" rx="1.5"/><rect x="13.5" y="5" width="4" height="14" rx="1.5"/></svg>',
  check:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  people:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
};

export function mountShiftClock(container: HTMLElement, opts: ClockOptions, deps: Deps = {}): { destroy(): void } {
  container.innerHTML = `<div class="cw-root" data-state="loading"><style>${CSS}</style><div class="cw-wrap">${HTML}</div></div>`;
  const root = container.querySelector<HTMLElement>(".cw-root") as HTMLElement;
  if (/^[0-9a-f]{6}$/i.test(opts.brand || "")) root.style.setProperty("--primary", "#" + opts.brand);

  // Everything is looked up from our own root, never from `document`: the widget may live in a shadow root.
  const q = (k: string) => root.querySelector(`[data-el="${k}"]`) as HTMLElement;
  const el = {
    pillTxt: q("pillTxt"),
    meta: q("meta"),
    faceLabel: q("faceLabel"),
    faceValue: q("faceValue"),
    faceSub: q("faceSub"),
    progress: q("progress"),
    bar: q("bar"),
    barFill: q("barFill"),
    pStart: q("pStart"),
    pEnd: q("pEnd"),
    stWorked: q("stWorked"),
    stBreak: q("stBreak"),
    stEnds: q("stEnds"),
    btnMain: q("btnMain") as HTMLButtonElement,
    btnBreak: q("btnBreak") as HTMLButtonElement,
    err: q("err"),
    access: q("access"),
    accName: q("accName"),
    accChip: q("accChip"),
    accMsg: q("accMsg"),
    recent: q("recent"),
    syncDot: q("syncDot"),
    syncTxt: q("syncTxt"),
    live: q("live"),
    resetDemo: q("resetDemo"),
  };

  const LOCALE = (opts.locale || navigator.language || "en-US").replace("_", "-");
  const safeFmt = (o: Intl.DateTimeFormatOptions) => {
    try {
      return new Intl.DateTimeFormat(LOCALE, o);
    } catch (_e) {
      return new Intl.DateTimeFormat("en-US", o);
    }
  };
  const fTime = safeFmt({ hour: "numeric", minute: "2-digit" });
  const fDay = safeFmt({ weekday: "short", month: "short", day: "numeric" });
  const fSecs = safeFmt({ hour: "numeric", minute: "2-digit", second: "2-digit" });

  const demo = opts.demo || !opts.backendUrl;
  const transport: Transport = demo ? createDemoBackend() : httpTransport(opts.backendUrl);
  const S: State = { cfg: null, user: opts.userId || "", st: null, skew: 0, busy: null, step: 0, err: "", flash: null, syncedAt: 0, offline: false, fatal: false, refreshing: false };
  let destroyed = false;
  const timers: number[] = [];
  const now = () => Date.now() + S.skew;

  // ── formatting
  const pad = (n: number) => String(n).padStart(2, "0");
  const clock = (ms: number) => {
    const s = Math.max(0, Math.floor(ms / 1000));
    return pad(Math.floor(s / 3600)) + ":" + pad(Math.floor((s % 3600) / 60)) + ":" + pad(s % 60);
  };
  const hm = (ms: number) => {
    const m = Math.max(0, Math.round(ms / 60000));
    return Math.floor(m / 60) + "h " + pad(m % 60) + "m";
  };
  const mins = (ms: number) => Math.round(Math.max(0, ms) / 60000) + "m";
  const sameDay = (a: number, b: number) => new Date(a).toDateString() === new Date(b).toDateString();
  const setText = (node: HTMLElement, t: string) => {
    if (node.textContent !== t) node.textContent = t;
  };
  const friendly = (e: unknown) =>
    e instanceof TypeError ? "Can't reach the clock service. Check your connection and try again." : (e as Error).message || "Something went wrong.";

  function shiftWindow() {
    const cfg = S.cfg as ClockConfig;
    const [sh, sm] = cfg.shift.start.split(":").map(Number);
    const [eh, em] = cfg.shift.end.split(":").map(Number);
    const s = new Date(now());
    s.setHours(sh, sm, 0, 0);
    const e = new Date(now());
    e.setHours(eh, em, 0, 0);
    if (e <= s) e.setDate(e.getDate() + 1);
    return { start: s.getTime(), end: e.getTime() };
  }
  function metrics() {
    const sh = S.st && S.st.shift;
    if (!sh) return { worked: 0, brk: 0, liveBreak: 0 };
    const liveBreak = sh.breakStartedAt ? now() - sh.breakStartedAt : 0;
    const brk = sh.breakMs + liveBreak;
    return { worked: Math.max(0, now() - sh.clockedInAt - brk), brk, liveBreak };
  }

  // ── backend
  const api = <T>(path: string, o?: CallOptions) => transport.call<T>(path, o);
  function apply(st: Status) {
    S.st = st;
    S.skew = st.serverTime - Date.now();
    S.syncedAt = Date.now();
    S.offline = false;
  }
  async function identify(): Promise<string> {
    if (opts.userId) return opts.userId;
    if (demo) return "demo";
    // Whatever goes wrong here is an identity problem, never "the network": report it as such.
    const fail = () => new Error("Could not identify the signed-in user.");
    if (!deps.widgetApi) throw fail();
    let u;
    try {
      u = await deps.widgetApi.getUserInformation();
    } catch (_e) {
      throw fail();
    }
    if (!u || !u.id) throw fail();
    return u.id;
  }
  async function refreshStatus() {
    if (S.busy || S.refreshing || !S.cfg || S.fatal || destroyed) return;
    try {
      apply(await api<Status>("/api/status?user=" + encodeURIComponent(S.user)));
    } catch (e) {
      S.offline = e instanceof TypeError;
      if (!S.offline) S.err = friendly(e);
    }
    if (!destroyed) render();
  }

  /** Wait (briefly) until Staffbase itself reports the new group membership for the signed-in user. */
  async function waitForStaffbase(groupId: string, want: boolean, budgetMs: number): Promise<boolean> {
    const wa = deps.widgetApi;
    if (!wa) return false;
    const until = Date.now() + budgetMs;
    while (Date.now() < until && !destroyed) {
      try {
        const u = await wa.getUserInformation();
        if ((u.groupIDs || []).includes(groupId) === want) return true;
      } catch (_e) {
        return false;
      }
      await sleep(500);
    }
    return false;
  }

  /** After a successful clock in/out, reload so anything keyed to the group appears or goes away. */
  async function refreshHostPage(kind: string, out: Status) {
    if (opts.refresh === "none" || out.mode === "demo") return; // the demo never touches the host page
    S.refreshing = true;
    render();
    if (out.mode === "live") await waitForStaffbase(out.group.id, kind === "clock-in", 4000);
    await sleep(opts.refreshDelay);
    if (destroyed) return;
    (deps.reload || reloadHost)(opts.refresh);
  }

  async function act(kind: "clock-in" | "clock-out" | "break", body?: Record<string, unknown>) {
    if (S.busy || S.refreshing) return;
    S.busy = kind;
    S.err = "";
    S.flash = null;
    S.step = 0;
    render();
    const t = window.setTimeout(() => {
      S.step = 1;
      render();
    }, 1300);
    let changed: Status | null = null;
    try {
      const out = await api<Status>("/api/" + kind, { method: "POST", body: JSON.stringify({ user: S.user, ...body }) });
      apply(out);
      if (kind !== "break") {
        S.flash = { kind, at: out.at || Date.now(), verified: !!out.verified, demo: out.mode === "demo", ms: out.steps && out.steps[1] ? out.steps[1].ms : 0 };
        say(kind === "clock-in" ? "Clocked in. You joined " + (S.cfg as ClockConfig).group.name + "." : "Clocked out. You left " + (S.cfg as ClockConfig).group.name + ".");
        changed = out;
      }
    } catch (e) {
      S.err = friendly(e);
      say("Error: " + S.err);
    } finally {
      window.clearTimeout(t);
      S.busy = null;
      if (!destroyed) render();
    }
    if (changed) await refreshHostPage(kind, changed);
  }
  function say(msg: string) {
    el.live.textContent = "";
    window.setTimeout(() => {
      el.live.textContent = msg;
    }, 50);
  }

  // ── render
  function setButton(btn: HTMLButtonElement, key: string, html: string, disabled: boolean) {
    if (btn.dataset.k !== key) {
      btn.innerHTML = html;
      btn.dataset.k = key;
    }
    btn.disabled = disabled;
  }

  function render() {
    const cfg = S.cfg;
    const st = S.st;
    if (!cfg || !st) {
      root.dataset.state = "loading";
      setText(el.pillTxt, S.fatal ? "Unavailable" : S.offline ? "Offline" : "Loading");
      if (S.fatal) setButton(el.btnMain, "fatal", "Clock unavailable", true);
      else setButton(el.btnMain, "load", '<span class="cw-spin"></span>Loading…', true);
      el.err.hidden = !S.err;
      setText(el.err, S.err);
      syncFooter();
      return;
    }

    const clockBusy = !!S.busy && S.busy !== "break";
    root.dataset.state = clockBusy || S.refreshing ? "busy" : st.onClock ? (st.onBreak ? "break" : "on") : "off";
    const w = shiftWindow();
    const n = now();
    const m = metrics();
    const lastToday: Entry | null = st.last && sameDay(st.last.end, n) && !st.onClock ? st.last : null;

    setText(el.meta, fDay.format(n) + " · " + cfg.shift.unit + " · " + cfg.shift.location);
    setText(
      el.pillTxt,
      S.refreshing ? "Updating page…" : S.busy === "clock-in" ? "Clocking in…" : S.busy === "clock-out" ? "Clocking out…" : st.onClock ? (st.onBreak ? "On break" : "On shift") : "Off the clock",
    );

    const big = el.faceValue;
    big.classList.remove("cw-small");
    if (st.onClock && st.shift) {
      if (st.onBreak) {
        setText(el.faceLabel, "On break");
        setText(big, clock(m.liveBreak));
        setText(el.faceSub, "Shift timer paused at " + hm(m.worked));
      } else {
        setText(el.faceLabel, "Time worked");
        setText(big, clock(m.worked));
        setText(el.faceSub, "Clocked in " + fTime.format(st.shift.clockedInAt) + (st.shift.adopted ? " (picked up from the group)" : ""));
      }
    } else if (lastToday) {
      big.classList.add("cw-small");
      setText(el.faceLabel, "Shift complete");
      setText(big, hm(lastToday.workedMs) + " worked");
      setText(el.faceSub, "Clocked out " + fTime.format(lastToday.end) + " · break " + mins(lastToday.breakMs));
    } else {
      big.classList.add("cw-small");
      setText(el.faceLabel, "Scheduled shift");
      setText(big, fTime.format(w.start) + " – " + fTime.format(w.end));
      setText(
        el.faceSub,
        n < w.start - 30 * 60000 ? "Starts in " + hm(w.start - n) : n < w.end ? "Started at " + fTime.format(w.start) + " · not clocked in yet" : "Shift window has ended",
      );
    }

    const on = !!(st.onClock && st.shift);
    el.progress.hidden = !on;
    if (on) {
      const pct = Math.min(100, Math.round((m.worked / (w.end - w.start)) * 100));
      el.barFill.style.width = pct + "%";
      el.bar.setAttribute("aria-valuenow", String(pct));
      setText(el.pStart, fTime.format(w.start));
      setText(el.pEnd, fTime.format(w.end));
    }
    setText(el.stWorked, on ? hm(m.worked) : lastToday ? hm(lastToday.workedMs) : "–");
    setText(el.stBreak, on ? mins(m.brk) : lastToday ? mins(lastToday.breakMs) : "–");
    setText(el.stEnds, fTime.format(w.end));

    const locked = !!S.busy || S.refreshing;
    if (clockBusy) {
      setButton(el.btnMain, "busy-" + S.busy, '<span class="cw-spin"></span>' + (S.busy === "clock-in" ? "Clocking in…" : "Clocking out…"), true);
      el.btnMain.classList.toggle("cw-out", S.busy === "clock-out");
    } else {
      setButton(el.btnMain, st.onClock ? "out" : "in", st.onClock ? ICON.stop + "Clock out" : ICON.play + (lastToday ? "Clock back in" : "Clock in"), locked);
      el.btnMain.classList.toggle("cw-out", st.onClock);
    }
    el.btnBreak.hidden = !st.onClock;
    if (st.onClock) setButton(el.btnBreak, st.onBreak ? "endbrk" : "brk", ICON.pause + (st.onBreak ? "End break" : "Start break"), locked);

    el.err.hidden = !S.err;
    setText(el.err, S.err);

    // group access panel
    const g = cfg.group.name;
    const f = S.flash;
    const how = f ? (f.demo ? " · simulated" : f.verified ? " · verified in " + (f.ms / 1000).toFixed(1) + "s" : " · still syncing") : "";
    let tone = "";
    let chip: string;
    let msg: string;
    setText(el.accName, g + " group");
    if (S.refreshing) {
      tone = "busy";
      chip = "Updating…";
      msg = "Refreshing your page so your content updates…";
    } else if (S.busy === "clock-in") {
      tone = "busy";
      chip = "Joining…";
      msg = S.step ? "Confirming your membership…" : "Adding you to " + g + "…";
    } else if (S.busy === "clock-out") {
      tone = "busy";
      chip = "Leaving…";
      msg = S.step ? "Confirming the change…" : "Removing you from " + g + "…";
    } else if (st.onClock) {
      tone = "ok";
      chip = "Joined";
      msg = f && f.kind === "clock-in" ? "Added at " + fTime.format(f.at) + how : st.pending ? "Syncing your membership…" : "You're in " + g + ". Clocking out removes you.";
    } else {
      chip = "Not joined";
      msg = f && f.kind === "clock-out" ? "Removed at " + fTime.format(f.at) + how : "Clock in to join " + g + ".";
    }
    el.access.className = "cw-access " + tone;
    setText(el.accChip, chip);
    setText(el.accMsg, msg);
    const ico = el.access.querySelector(".cw-access-ico");
    if (ico) ico.innerHTML = tone === "ok" ? ICON.check : ICON.people;

    renderRecent();
    syncFooter();
  }

  function renderRecent() {
    const st = S.st as Status;
    const h = (st.history || []).filter((x) => !(st.shift && x.start === st.shift.clockedInAt));
    const sig = JSON.stringify(h.map((x) => [x.start, x.end]));
    if (el.recent.dataset.sig === sig) return;
    el.recent.dataset.sig = sig;
    el.recent.replaceChildren();
    if (!h.length) {
      const li = document.createElement("li");
      li.className = "cw-empty";
      li.textContent = "No shifts yet.";
      el.recent.append(li);
      return;
    }
    for (const x of h.slice(0, 4)) {
      const li = document.createElement("li");
      const left = document.createElement("div");
      const right = document.createElement("div");
      const d = document.createElement("div");
      d.className = "cw-day";
      d.textContent = fDay.format(x.start);
      const s = document.createElement("div");
      s.className = "cw-span";
      s.textContent = fTime.format(x.start) + " – " + fTime.format(x.end) + (x.external ? " · ended outside the widget" : "");
      left.append(d, s);
      const hrs = document.createElement("div");
      hrs.className = "cw-hrs";
      hrs.textContent = hm(x.workedMs);
      const b = document.createElement("div");
      b.className = "cw-brk";
      b.textContent = "break " + mins(x.breakMs);
      right.append(hrs, b);
      li.append(left, right);
      el.recent.append(li);
    }
  }

  function syncFooter() {
    let cls = "live";
    let txt = "";
    const st = S.st;
    if (S.fatal) {
      cls = "off";
      txt = "Not available for this account";
    } else if (S.offline) {
      cls = "off";
      txt = "Can't reach the clock service · retrying";
    } else if (st && st.warning) {
      cls = "sim";
      txt = "Staffbase is not answering · showing last known state";
    } else if (st && st.mode === "demo") {
      cls = "sim";
      txt = "Demo mode · runs in this page, nothing is sent anywhere";
    } else if (st && st.mode === "sim") {
      cls = "sim";
      txt = "Simulated · group changes stay in memory";
    } else if (st) txt = "Live · synced " + fSecs.format(S.syncedAt);
    else {
      cls = "";
      txt = "Connecting…";
    }
    el.syncDot.className = "cw-dot " + cls;
    setText(el.syncTxt, txt);
    el.resetDemo.hidden = !demo;
  }

  // ── wiring
  const onVisible = () => {
    if (!document.hidden) void refreshStatus();
  };
  el.btnMain.addEventListener("click", () => void act(S.st && S.st.onClock ? "clock-out" : "clock-in"));
  el.btnBreak.addEventListener("click", () => void act("break", { action: S.st && S.st.onBreak ? "end" : "start" }));
  el.resetDemo.addEventListener("click", () => {
    if (transport.reset) transport.reset();
    mountShiftClock(container, opts, deps);
  });

  (async function boot() {
    try {
      if (!demo && !opts.backendUrl) throw new Error("Set the Backend URL in the widget settings.");
      S.user = await identify();
      S.cfg = await api<ClockConfig>("/api/config");
      apply(await api<Status>("/api/status?user=" + encodeURIComponent(S.user)));
    } catch (e) {
      S.err = friendly(e);
      S.offline = e instanceof TypeError; // network failure: keep retrying
      S.fatal = !S.offline; // the service answered and said no: don't
    }
    if (destroyed) return;
    render();
    timers.push(window.setInterval(() => { if (S.st && !destroyed) render(); }, 1000)); // live timer
    timers.push(window.setInterval(() => void refreshStatus(), 15000)); // pick up changes made in Studio
    document.addEventListener("visibilitychange", onVisible);
  })();

  return {
    destroy() {
      destroyed = true;
      timers.forEach((t) => window.clearInterval(t));
      document.removeEventListener("visibilitychange", onVisible);
    },
  };
}
