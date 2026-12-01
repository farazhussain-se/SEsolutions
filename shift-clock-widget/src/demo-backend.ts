import type { CallOptions, ClockConfig, Entry, Status, Transport } from "./types";

/**
 * Built-in stand-in for the real backend, so the widget works with nothing behind it.
 * Same request/response shapes as server.py. State lives in this browser only.
 */
interface DemoState {
  v: 1;
  member: boolean;
  clockedInAt: number | null;
  breakStartedAt: number | null;
  breakMs: number;
  history: Entry[];
}

const KEY = "shiftclock.widget.demo.v1";
const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

const CONFIG: ClockConfig = {
  ok: true,
  mode: "demo",
  group: { id: "demo-group", name: "On Clock" },
  defaultUser: "demo",
  users: [{ id: "demo", name: "Demo user" }],
  shift: { start: "07:00", end: "19:00", unit: "Medical-Surgical Unit", location: "Main Campus" },
  serverTime: 0,
};

function seed(): Entry[] {
  const [sh, sm] = CONFIG.shift.start.split(":").map(Number);
  const [eh, em] = CONFIG.shift.end.split(":").map(Number);
  return [
    [1, 3, 8, 30],
    [2, -2, 11, 45],
    [3, 5, -1, 30],
  ].map(([days, jin, jout, brk]) => {
    const s = new Date();
    s.setDate(s.getDate() - days);
    s.setHours(sh, sm + jin, 0, 0);
    const e = new Date(s);
    e.setHours(eh, em + jout, 0, 0);
    const breakMs = brk * 60000;
    return { start: s.getTime(), end: e.getTime(), breakMs, workedMs: e.getTime() - s.getTime() - breakMs, sample: true };
  });
}

const fresh = (): DemoState => ({ v: 1, member: false, clockedInAt: null, breakStartedAt: null, breakMs: 0, history: seed() });

export function createDemoBackend(): Transport {
  let st: DemoState;
  try {
    st = JSON.parse(localStorage.getItem(KEY) || "null");
  } catch (_e) {
    st = null as unknown as DemoState;
  }
  if (!st || st.v !== 1) st = fresh();
  const save = () => {
    try {
      localStorage.setItem(KEY, JSON.stringify(st));
    } catch (_e) {
      /* storage blocked: keep going in memory */
    }
  };

  const payload = (extra: Partial<Status> = {}): Status => ({
    ok: true,
    userId: "demo",
    name: "Demo user",
    onClock: st.member,
    onBreak: !!st.breakStartedAt,
    shift:
      st.clockedInAt == null
        ? null
        : { clockedInAt: st.clockedInAt, breakMs: st.breakMs, breakStartedAt: st.breakStartedAt, adopted: false },
    last: st.history[0] || null,
    history: st.history.slice(0, 5),
    group: CONFIG.group,
    mode: "demo",
    serverTime: Date.now(),
    ...extra,
  });

  function endShift(now: number): Entry | null {
    if (st.clockedInAt == null) return null;
    const brk = st.breakMs + (st.breakStartedAt ? now - st.breakStartedAt : 0);
    const entry: Entry = { start: st.clockedInAt, end: now, breakMs: brk, workedMs: Math.max(0, now - st.clockedInAt - brk) };
    st.history.unshift(entry);
    st.history.length = Math.min(st.history.length, 30);
    st.clockedInAt = null;
    st.breakStartedAt = null;
    st.breakMs = 0;
    return entry;
  }

  return {
    reset() {
      try {
        localStorage.removeItem(KEY);
      } catch (_e) {
        /* ignore */
      }
    },
    async call<T>(path: string, opts?: CallOptions): Promise<T> {
      const body = opts && opts.body ? JSON.parse(opts.body) : {};
      const route = path.split("?")[0];
      let out: unknown;
      if (route === "/api/config") out = { ...CONFIG, serverTime: Date.now() };
      else if (route === "/api/status") out = payload();
      else if (route === "/api/clock-in" || route === "/api/clock-out") {
        const joining = route === "/api/clock-in";
        const vms = 900 + Math.floor(Math.random() * 500);
        await wait(450 + vms); // roughly what the real round trip feels like
        const now = Date.now();
        let ended: Entry | null = null;
        st.member = joining;
        if (joining) {
          if (st.clockedInAt == null) {
            st.clockedInAt = now;
            st.breakStartedAt = null;
            st.breakMs = 0;
          }
        } else ended = endShift(now);
        save();
        out = payload({
          action: route.slice(5),
          verified: true,
          at: now,
          ended,
          steps: [
            { label: joining ? "added" : "removed", ms: 450 },
            { label: "verified", ms: vms },
          ],
        });
      } else if (route === "/api/break") {
        if (st.clockedInAt == null) throw new Error("Clock in before starting a break.");
        const now = Date.now();
        if (body.action === "start" && !st.breakStartedAt) st.breakStartedAt = now;
        else if (body.action === "end" && st.breakStartedAt) {
          st.breakMs += now - st.breakStartedAt;
          st.breakStartedAt = null;
        }
        save();
        out = payload({ action: "break-" + body.action, at: now });
      } else throw new Error("Not found");
      return out as T;
    },
  };
}
