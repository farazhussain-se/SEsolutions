export interface Entry {
  start: number;
  end: number;
  breakMs: number;
  workedMs: number;
  external?: boolean;
  sample?: boolean;
}

export interface Shift {
  clockedInAt: number;
  breakMs: number;
  breakStartedAt: number | null;
  adopted: boolean;
}

export interface Step {
  label: string;
  ms: number;
}

/** What the backend (server.py) answers for status, clock-in, clock-out and break. */
export interface Status {
  ok: boolean;
  userId: string;
  name: string;
  onClock: boolean;
  onBreak: boolean;
  shift: Shift | null;
  last: Entry | null;
  history: Entry[];
  group: { id: string; name: string };
  mode: "live" | "sim" | "demo";
  serverTime: number;
  warning?: string;
  pending?: boolean;
  action?: string;
  verified?: boolean;
  steps?: Step[];
  at?: number;
  ended?: Entry | null;
}

export interface ClockConfig {
  ok: boolean;
  mode: string;
  group: { id: string; name: string };
  defaultUser: string;
  users: { id: string; name: string }[];
  shift: { start: string; end: string };
  /** Which extra screens the backend offers. Absent on older backends: the widget then shows the clock only. */
  features?: { roster?: boolean };
  serverTime: number;
}

/** A shift as the schedule describes it. `date` is YYYY-MM-DD, `start`/`end` are HH:MM; a night shift ends the next morning. */
export interface Brief {
  date: string;
  start: string;
  end: string;
  hours: number;
  kind: "day" | "night";
}

export interface RosterShift extends Brief {
  id: string;
  today: boolean;
  /** Set while a swap request for this shift is waiting for an answer. */
  swapId: string | null;
  /** Open shifts only: whether this person may take it, and if not, why. */
  canClaim?: boolean;
  reason?: string | null;
}

export interface RosterSwap {
  id: string;
  status: "pending" | "accepted" | "declined" | "cancelled";
  colleague: { name: string; role: string };
  give: Brief;
  get: Brief;
  createdAt: number;
  resolveAt: number;
  resolvedAt: number | null;
}

/** What the backend answers for the schedule, a claim, a swap request and a cancellation. */
export interface Roster {
  ok: boolean;
  serverTime: number;
  mine: RosterShift[];
  open: RosterShift[];
  swaps: RosterSwap[];
  replySeconds: number;
  result?: { kind: "claimed" | "swap-requested" | "swap-cancelled"; shift?: RosterShift; swap?: RosterSwap };
}

export interface SwapOption extends Brief {
  id: string;
  colleague: { name: string; role: string };
}

export interface SwapOptions {
  ok: boolean;
  shiftId: string;
  options: SwapOption[];
}

export interface CallOptions {
  method?: string;
  body?: string;
}

/** The only thing the widget needs from a backend: JSON in, JSON out, throw on failure. */
export interface Transport {
  call<T = unknown>(path: string, opts?: CallOptions): Promise<T>;
  reset?(): void;
}

export type RefreshScope = "page" | "app" | "none";

export interface ClockOptions {
  /** Base URL of the backend (server.py). Empty means demo mode. */
  backendUrl: string;
  /** Run entirely in the browser with no backend. */
  demo: boolean;
  /** Overrides the signed-in user. For testing only. */
  userId?: string;
  /** What to reload after a clock in/out: this page, the whole app, or nothing. */
  refresh: RefreshScope;
  /** Pause before reloading so Staffbase has time to apply the membership change (ms). */
  refreshDelay: number;
  /** Staffbase content language, e.g. en_US. */
  locale?: string;
  /** Optional accent colour, 6 hex digits. */
  brand?: string;
}
