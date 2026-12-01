#!/usr/bin/env python3
"""Shift clock backend: clock in -> join a Staffbase group, clock out -> leave it.

One dependency-free process that serves the widget and the API it calls, so the
browser never sees the Staffbase API token. The widget is a single HTML file
(shift-clock-group-widget.html), found next to this folder or inside it as widget.html.
It can equally be hosted elsewhere and pointed here with ?api=.

    python3 server.py                 # simulated Staffbase (nothing live is touched)
    python3 server.py --mode live     # real group changes, needs .env (see README)
    python3 server.py --check         # live diagnostics: read-only + no-op PATCH

The group join/leave contract (verified against the Staffbase Groups API notes):

    PATCH /api/groups/{id}/members   body {"userIds": [...]}
      Content-Type: application/vnd.staffbase.accessors.group.members-add.v1+json
      Content-Type: application/vnd.staffbase.accessors.group.members-remove.v1+json

The Content-Type is the verb; application/json gets a 415. It answers 204,
is idempotent, propagates asynchronously (~1-2 s) and refuses conditional
groups. So every write here is followed by a read-back before we call it done.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Where the single-file widget may live: inside this folder, or at the repo root next to it.
WIDGET_CANDIDATES = (HERE / "widget.html", HERE.parent / "shift-clock-group-widget.html")


def find_widget() -> Path | None:
    return next((p for p in WIDGET_CANDIDATES if p.is_file()), None)


ADD_MIME = "application/vnd.staffbase.accessors.group.members-add.v1+json"
REMOVE_MIME = "application/vnd.staffbase.accessors.group.members-remove.v1+json"
# Cloudflare in front of *.staffbase.* answers 1010 to the default Python UA.
UA = "curl/8.4.0"
MAX_BODY = 4096
HISTORY_CAP = 30


# --------------------------------------------------------------------------- config
@dataclass
class Config:
    mode: str = "sim"                      # sim | live
    api_base: str = ""                     # https://<host>/api
    token: str = ""
    token_error: str = ""
    group_id: str = "sim-on-clock"
    group_name: str = "On Clock"
    allowed_users: dict = field(default_factory=dict)   # user id -> display name
    default_user: str = ""
    shift_start: str = "07:00"
    shift_end: str = "19:00"
    unit_label: str = "Medical-Surgical Unit"
    location_label: str = "Main Campus"
    allowed_origins: set = field(default_factory=set)
    state_file: Path = HERE / "state.json"
    verify_timeout: float = 8.0            # how long to wait for the group to reflect a write
    verify_interval: float = 0.6
    pending_grace: float = 25.0            # trust our own write over a stale read this long
    min_interval: float = 0.4              # per-user write throttle
    seed_history: bool = True
    sim_latency: float = 0.9               # simulated propagation delay in sim mode


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def parse_users(text: str) -> dict:
    out = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        uid, _, name = part.partition("=")
        out[uid.strip()] = name.strip() or uid.strip()
    return out


def config_from_env(mode: str | None = None) -> Config:
    load_dotenv(HERE / ".env")
    e = os.environ
    cfg = Config(mode=mode or e.get("MODE", "sim"))
    host = e.get("SB_BASE_URL", "").rstrip("/")
    cfg.api_base = host + "/api" if host and not host.endswith("/api") else host
    token = e.get("SB_TOKEN", "")
    if not token and e.get("SB_TOKEN_FILE"):
        try:
            token = Path(e["SB_TOKEN_FILE"]).expanduser().read_text().strip()
        except OSError:
            cfg.token_error = f"cannot read SB_TOKEN_FILE ({e['SB_TOKEN_FILE']})"
    cfg.token = token.removeprefix("Basic ").strip()
    # Live: the id is optional. With only a name we look the group up, and look it up again if it is ever recreated.
    cfg.group_id = e.get("ON_CLOCK_GROUP_ID", "" if cfg.mode == "live" else cfg.group_id)
    cfg.group_name = e.get("ON_CLOCK_GROUP_NAME", cfg.group_name)
    cfg.allowed_users = parse_users(e.get("ALLOWED_USERS", ""))
    if cfg.mode == "sim" and not cfg.allowed_users:
        cfg.allowed_users = {"demo": "Demo User"}
    cfg.default_user = e.get("DEFAULT_USER", next(iter(cfg.allowed_users), ""))
    cfg.shift_start = e.get("SHIFT_START", cfg.shift_start)
    cfg.shift_end = e.get("SHIFT_END", cfg.shift_end)
    cfg.unit_label = e.get("UNIT_LABEL", cfg.unit_label)
    cfg.location_label = e.get("LOCATION_LABEL", cfg.location_label)
    cfg.allowed_origins = {o.strip().rstrip("/") for o in e.get("ALLOWED_ORIGINS", "").split(",") if o.strip()}
    cfg.state_file = Path(e.get("STATE_FILE", str(cfg.state_file)))
    return cfg


def validate_live(cfg: Config) -> list[str]:
    problems = []
    if not cfg.api_base:
        problems.append("SB_BASE_URL is not set")
    if not cfg.token:
        problems.append(cfg.token_error or "SB_TOKEN or SB_TOKEN_FILE is not set")
    if not cfg.group_id and not cfg.group_name:
        problems.append("set ON_CLOCK_GROUP_NAME (or ON_CLOCK_GROUP_ID)")
    if not cfg.allowed_users:
        problems.append("ALLOWED_USERS is empty (live mode never accepts arbitrary user ids)")
    return problems


# --------------------------------------------------------------------------- errors
class ApiError(Exception):
    def __init__(self, message: str, status: int = 502, code: str = "error", retryable: bool = False):
        super().__init__(message)
        self.message, self.status, self.code, self.retryable = message, status, code, retryable


# --------------------------------------------------------------------------- Staffbase clients
class StaffbaseClient:
    """Minimal client for the group-membership calls the widget needs."""

    def __init__(self, api_base: str, token: str, timeout: float = 15.0):
        self.api_base, self.token, self.timeout = api_base.rstrip("/"), token, timeout

    def _req(self, method, path, *, body=None, content_type=None, query=None, accept="*/*"):
        url = self.api_base + path
        if query:
            url += "?" + urllib.parse.urlencode(query, doseq=True)
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": f"Basic {self.token}", "Accept": accept, "User-Agent": UA}
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ApiError(f"Could not reach Staffbase ({getattr(e, 'reason', e)})", 502, "unreachable", True)
        try:
            parsed = json.loads(raw) if raw.strip() else None
        except ValueError:
            parsed = None
        return status, parsed

    @staticmethod
    def _error(status, body) -> ApiError:
        body = body if isinstance(body, dict) else {}
        detail = body.get("devMessage") or body.get("message") or ""
        ref = body.get("ref", "")
        if status in (401, 403):
            return ApiError("Staffbase rejected the API token (it needs group-management rights).", 502, "auth")
        if status == 404:
            return ApiError(detail or "Staffbase could not find that user or group.", 502, "not_found")
        if status == 400 and ref == "ERROR_INVALID_STATE":
            return ApiError(f"{detail or 'Group refused the change'} Use a manual (internal) group, not a conditional one.",
                            502, "invalid_state")
        if status == 415:
            return ApiError("Staffbase rejected the request content type (this is a bug in the widget backend).", 502, "mime")
        return ApiError(f"Staffbase answered {status}. {detail}".strip(), 502, "upstream", status >= 500)

    def set_member(self, group_id: str, user_id: str, present: bool) -> None:
        mime = ADD_MIME if present else REMOVE_MIME
        last: ApiError | None = None
        for attempt in range(3):
            try:
                status, body = self._req("PATCH", f"/groups/{urllib.parse.quote(group_id)}/members",
                                         body={"userIds": [user_id]}, content_type=mime)
            except ApiError as e:
                last = e
            else:
                if status in (200, 204):
                    return
                last = self._error(status, body)
                if not last.retryable:
                    raise last
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
        raise last or ApiError("Staffbase did not answer")

    def _member_ids_search(self, group_id: str) -> list[str]:
        ids, cursor = [], None
        for _ in range(20):
            q = {"limit": 500, "status": ["activated", "pending"]}
            if cursor:
                q["cursor"] = cursor
            status, body = self._req("GET", f"/groups/{urllib.parse.quote(group_id)}/members/search", query=q)
            if status != 200 or not isinstance(body, dict):
                raise self._error(status, body)
            for e in body.get("entries") or []:
                u = e.get("data", e) if isinstance(e, dict) else {}
                if u.get("id"):
                    ids.append(u["id"])
            cursor = body.get("nextCursor")
            if not cursor:
                break
        return ids

    def _member_ids_legacy(self, group_id: str) -> list[str]:
        ids, offset = [], 0
        while True:
            status, body = self._req("GET", f"/groups/{urllib.parse.quote(group_id)}/users",
                                     query={"limit": 100, "offset": offset})
            if status != 200 or not isinstance(body, dict):
                raise self._error(status, body)
            page = body.get("data") or []
            ids += [u["id"] for u in page if u.get("id")]
            offset += 100
            if offset >= int(body.get("total", 0)) or not page:
                return ids

    def is_member(self, group_id: str, user_id: str) -> bool:
        try:
            return user_id in self._member_ids_search(group_id)
        except ApiError as first:
            try:  # the legacy list answers on tenants where /members/search does not
                return user_id in self._member_ids_legacy(group_id)
            except ApiError:
                raise first

    def find_group(self, name: str) -> list[dict]:
        """Exact (case-insensitive) name match. The public list only knows some groups, so fall back to the branch list."""
        want, found = name.strip().lower(), {}
        for path in ("/groups", "/branch/groups"):
            offset = 0
            while True:
                status, body = self._req("GET", path, query={"limit": 100, "offset": offset})
                if status != 200 or not isinstance(body, dict):
                    break
                page = body.get("data") or []
                for g in page:
                    if str(g.get("name", "")).strip().lower() == want and g.get("id"):
                        found[g["id"]] = g
                offset += 100
                if not page or offset >= int(body.get("total", 0)):
                    break
            if found:
                break
        return [{"id": i, "name": g.get("name"), "type": g.get("type")} for i, g in found.items()]

    def group_info(self, group_id: str) -> dict:
        status, body = self._req("GET", f"/groups/{urllib.parse.quote(group_id)}")
        if status != 200 or not isinstance(body, dict):
            raise self._error(status, body)
        name = body.get("name") or (((body.get("config") or {}).get("localization") or {}).get("en_US") or {}).get("title")
        return {"id": body.get("id", group_id), "name": name, "type": body.get("type")}


class SimClient:
    """In-memory stand-in so the widget can be demoed with nothing live touched."""

    def __init__(self, group_name: str, latency: float = 0.9):
        self.members: dict[str, float] = {}     # user id -> time it becomes visible
        self.removed: dict[str, float] = {}
        self.latency, self.group_name = latency, group_name

    def set_member(self, group_id, user_id, present):
        time.sleep(0.25)
        if present:
            self.removed.pop(user_id, None)
            self.members.setdefault(user_id, time.monotonic() + self.latency)
        else:
            if user_id in self.members:
                self.removed[user_id] = time.monotonic() + self.latency

    def is_member(self, group_id, user_id):
        now = time.monotonic()
        if user_id in self.removed and now >= self.removed[user_id]:
            self.members.pop(user_id, None)
            self.removed.pop(user_id, None)
        return user_id in self.members and now >= self.members[user_id]

    def group_info(self, group_id):
        return {"id": group_id, "name": self.group_name, "type": "simulated"}


# --------------------------------------------------------------------------- shift store
class ShiftStore:
    """Per-user shift state in a JSON file. The group is the access control; this is the timesheet."""

    def __init__(self, path: Path, cfg: Config, now):
        self.path, self.cfg, self.now = Path(path), cfg, now
        self.lock = threading.RLock()
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}

    def save(self):
        with self.lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1))
            os.replace(tmp, self.path)

    def get(self, uid: str) -> dict:
        with self.lock:
            st = self.data.get(uid)
            if st is None:
                st = {"clockedInAt": None, "breakStartedAt": None, "breakMs": 0, "adopted": False,
                      "intent": None, "history": self._seed(uid) if self.cfg.seed_history else []}
                self.data[uid] = st
                self.save()
            return st

    def _seed(self, uid: str) -> list:
        """Three plausible past shifts, anchored to today so the list never looks stale."""
        h = int(hashlib.sha256(uid.encode()).hexdigest()[:8], 16)
        sh, sm = map(int, self.cfg.shift_start.split(":"))
        eh, em = map(int, self.cfg.shift_end.split(":"))
        base = dt.datetime.fromtimestamp(self.now() / 1000).astimezone()
        out = []
        for i, days in enumerate((1, 2, 3)):
            d = base - dt.timedelta(days=days)
            s = d.replace(hour=sh, minute=sm, second=0, microsecond=0) + dt.timedelta(minutes=((h >> (i * 3)) % 13) - 5)
            e = d.replace(hour=eh, minute=em, second=0, microsecond=0) + dt.timedelta(minutes=((h >> (i * 3 + 8)) % 21) - 4)
            brk = (30, 45, 30)[i] * 60000
            start, end = int(s.timestamp() * 1000), int(e.timestamp() * 1000)
            out.append({"start": start, "end": end, "breakMs": brk, "workedMs": end - start - brk, "sample": True})
        return out


# --------------------------------------------------------------------------- app logic
class ClockApp:
    def __init__(self, cfg: Config, client=None, now=None):
        self.cfg = cfg
        self.now = now or (lambda: int(time.time() * 1000))
        self.client = client or (SimClient(cfg.group_name, cfg.sim_latency) if cfg.mode == "sim"
                                 else StaffbaseClient(cfg.api_base, cfg.token))
        self.store = ShiftStore(cfg.state_file, cfg, self.now)
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._resolve_lock = threading.Lock()
        self._last_write: dict[str, float] = {}

    # ---- helpers
    def _lock(self, uid):
        with self._locks_guard:
            return self._locks.setdefault(uid, threading.Lock())

    def resolve_user(self, uid: str | None) -> str:
        uid = uid or self.cfg.default_user
        if uid not in self.cfg.allowed_users:
            raise ApiError("That user is not enabled for this widget.", 403, "forbidden")
        return uid

    def _throttle(self, uid):
        if time.monotonic() - self._last_write.get(uid, 0.0) < self.cfg.min_interval:
            raise ApiError("One moment, the last action is still finishing.", 429, "throttled")

    def resolve_group(self, force: bool = False) -> None:
        """Find the group by name when no id is configured, or when the configured id has gone (group recreated)."""
        c = self.cfg
        if c.mode != "live" or (c.group_id and not force):
            return
        with self._resolve_lock:
            matches = self.client.find_group(c.group_name)
            if not matches:
                raise ApiError(f"No group named '{c.group_name}' exists in Staffbase.", 502, "group_missing")
            if len(matches) > 1:
                raise ApiError(f"{len(matches)} groups are named '{c.group_name}'; set ON_CLOCK_GROUP_ID.", 502, "group_ambiguous")
            if matches[0]["id"] != c.group_id:
                sys.stderr.write(f"group '{c.group_name}' resolved to {matches[0]['id']} (was {c.group_id or 'unset'})\n")
                c.group_id = matches[0]["id"]

    def _call(self, fn):
        """Run a Staffbase call that reads cfg.group_id; if the group vanished, re-resolve by name and retry once."""
        if not self.cfg.group_id and self.cfg.mode == "live":
            self.resolve_group()
        try:
            return fn()
        except ApiError as e:
            if e.code == "not_found" and "group" in e.message.lower() and self.cfg.mode == "live" and self.cfg.group_name:
                old = self.cfg.group_id
                self.resolve_group(force=True)
                if self.cfg.group_id != old:
                    return fn()
            raise

    def _await(self, uid, expected: bool) -> bool:
        deadline = time.monotonic() + self.cfg.verify_timeout
        while True:
            try:
                if self._call(lambda: self.client.is_member(self.cfg.group_id, uid)) == expected:
                    return True
            except ApiError:
                pass
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.cfg.verify_interval)

    def _end_shift(self, st, now, external=False):
        if st["clockedInAt"] is None:
            return None
        brk = st["breakMs"] + (now - st["breakStartedAt"] if st["breakStartedAt"] else 0)
        entry = {"start": st["clockedInAt"], "end": now, "breakMs": brk,
                 "workedMs": max(0, now - st["clockedInAt"] - brk)}
        if external:
            entry["external"] = True
        st["history"].insert(0, entry)
        del st["history"][HISTORY_CAP:]
        st.update(clockedInAt=None, breakStartedAt=None, breakMs=0, adopted=False)
        return entry

    def _payload(self, uid, st, member, **extra):
        shift = None
        if st["clockedInAt"] is not None:
            shift = {"clockedInAt": st["clockedInAt"], "breakMs": st["breakMs"],
                     "breakStartedAt": st["breakStartedAt"], "adopted": st["adopted"]}
        hist = st["history"]
        return {"ok": True, "userId": uid, "name": self.cfg.allowed_users.get(uid, uid),
                "onClock": member, "onBreak": bool(st["breakStartedAt"]), "shift": shift,
                "last": hist[0] if hist else None, "history": hist[:5],
                "group": {"id": self.cfg.group_id, "name": self.cfg.group_name},
                "mode": self.cfg.mode, "serverTime": self.now(), **extra}

    # ---- public operations
    def config_payload(self):
        c = self.cfg
        return {"ok": True, "mode": c.mode, "group": {"id": c.group_id, "name": c.group_name},
                "defaultUser": c.default_user, "users": [{"id": k, "name": v} for k, v in c.allowed_users.items()],
                "shift": {"start": c.shift_start, "end": c.shift_end, "unit": c.unit_label, "location": c.location_label},
                "serverTime": self.now()}

    def status(self, uid):
        uid = self.resolve_user(uid)
        with self._lock(uid):
            st, now, degraded = self.store.get(uid), self.now(), None
            try:
                member = self._call(lambda: self.client.is_member(self.cfg.group_id, uid))
            except ApiError as e:
                member, degraded = st["clockedInAt"] is not None, e.message
            intent = st.get("intent")
            pending = False
            if degraded is None and intent and now - intent["at"] < self.cfg.pending_grace * 1000 and member != intent["member"]:
                member, pending = intent["member"], True          # our write has not propagated yet
            elif degraded is None:
                if member and st["clockedInAt"] is None:           # someone added them (e.g. in Studio)
                    st.update(clockedInAt=now, breakStartedAt=None, breakMs=0, adopted=True)
                    self.store.save()
                elif not member and st["clockedInAt"] is not None:  # someone removed them
                    self._end_shift(st, now, external=True)
                    self.store.save()
            extra = {}
            if degraded:
                extra["warning"] = degraded
            if pending:
                extra["pending"] = True
            return self._payload(uid, st, member, **extra)

    def _write(self, uid, present: bool):
        self._throttle(uid)
        t0 = time.monotonic()
        self._call(lambda: self.client.set_member(self.cfg.group_id, uid, present))
        t1 = time.monotonic()
        verified = self._await(uid, present)
        t2 = time.monotonic()
        self._last_write[uid] = time.monotonic()
        steps = [{"label": "added" if present else "removed", "ms": int((t1 - t0) * 1000)},
                 {"label": "verified" if verified else "propagating", "ms": int((t2 - t1) * 1000)}]
        return verified, steps

    def clock_in(self, uid):
        uid = self.resolve_user(uid)
        with self._lock(uid):
            st = self.store.get(uid)
            verified, steps = self._write(uid, True)
            now = self.now()
            if st["clockedInAt"] is None:
                st.update(clockedInAt=now, breakStartedAt=None, breakMs=0, adopted=False)
            st["intent"] = {"member": True, "at": now}
            self.store.save()
            return self._payload(uid, st, True, action="clock-in", verified=verified, steps=steps, at=now)

    def clock_out(self, uid):
        uid = self.resolve_user(uid)
        with self._lock(uid):
            st = self.store.get(uid)
            verified, steps = self._write(uid, False)       # raises -> shift stays open, access unchanged
            now = self.now()
            entry = self._end_shift(st, now)
            st["intent"] = {"member": False, "at": now}
            self.store.save()
            return self._payload(uid, st, False, action="clock-out", verified=verified, steps=steps, at=now, ended=entry)

    def brk(self, uid, action):
        uid = self.resolve_user(uid)
        if action not in ("start", "end"):
            raise ApiError("action must be 'start' or 'end'", 400, "bad_request")
        with self._lock(uid):
            st, now = self.store.get(uid), self.now()
            if st["clockedInAt"] is None:
                raise ApiError("Clock in before starting a break.", 409, "not_clocked_in")
            if action == "start" and not st["breakStartedAt"]:
                st["breakStartedAt"] = now
            elif action == "end" and st["breakStartedAt"]:
                st["breakMs"] += now - st["breakStartedAt"]
                st["breakStartedAt"] = None
            self.store.save()
            return self._payload(uid, st, True, action=f"break-{action}", at=now)


# --------------------------------------------------------------------------- http
def make_handler(app: ClockApp):
    cfg = app.cfg

    class Handler(BaseHTTPRequestHandler):
        server_version = "ShiftClock/1.0"

        def log_message(self, fmt, *args):
            sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

        # -- origin / cors
        def _origin_ok(self) -> tuple[bool, str | None]:
            origin = self.headers.get("Origin")
            if not origin:
                return True, None
            origin = origin.rstrip("/")
            if urllib.parse.urlparse(origin).netloc == self.headers.get("Host"):
                return True, None
            return (origin in cfg.allowed_origins), origin

        def _send(self, status, payload=None, ctype="application/json", raw: bytes | None = None, cors: str | None = None):
            body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else b"")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if cors:
                self.send_header("Access-Control-Allow-Origin", cors)
                self.send_header("Vary", "Origin")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _fail(self, e: ApiError, cors=None):
            self._send(e.status, {"ok": False, "error": {"code": e.code, "message": e.message}}, cors=cors)

        def _guard(self):
            ok, cors = self._origin_ok()
            if not ok:
                self._fail(ApiError("Origin not allowed.", 403, "origin"))
                return False, None
            return True, cors

        def do_OPTIONS(self):
            ok, cors = self._origin_ok()
            if not ok or not cors:
                self._send(204 if ok else 403)
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", cors)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")
            self.end_headers()

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path in ("/", "/widget.html"):
                page = find_widget()
                if page is None:
                    self._fail(ApiError("Widget file not found. Put shift-clock-group-widget.html next to this folder, "
                                        "or open it from its hosted URL with ?api=<this server>.", 404, "no_widget"))
                else:
                    self._send(200, ctype="text/html; charset=utf-8", raw=page.read_bytes())
                return
            if u.path == "/healthz":
                self._send(200, {"ok": True, "mode": cfg.mode})
                return
            ok, cors = self._guard()
            if not ok:
                return
            try:
                if u.path == "/api/config":
                    self._send(200, app.config_payload(), cors=cors)
                elif u.path == "/api/status":
                    self._send(200, app.status((q.get("user") or [None])[0]), cors=cors)
                else:
                    self._send(404, {"ok": False, "error": {"code": "not_found", "message": "Not found"}}, cors=cors)
            except ApiError as e:
                self._fail(e, cors)

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            ok, cors = self._guard()
            if not ok:
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    raise ApiError("Request too large.", 413, "too_large")
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    raise ApiError("Body must be JSON.", 400, "bad_request")
                if not isinstance(body, dict):
                    raise ApiError("Body must be a JSON object.", 400, "bad_request")
                uid = body.get("user")
                if u.path == "/api/clock-in":
                    out = app.clock_in(uid)
                elif u.path == "/api/clock-out":
                    out = app.clock_out(uid)
                elif u.path == "/api/break":
                    out = app.brk(uid, body.get("action"))
                else:
                    raise ApiError("Not found", 404, "not_found")
                self._send(200, out, cors=cors)
            except ApiError as e:
                self._fail(e, cors)
            except Exception as e:          # never leak a traceback to the browser
                sys.stderr.write(f"unhandled: {e!r}\n")
                self._fail(ApiError("Unexpected error in the clock backend.", 500, "internal"), cors)

    return Handler


def make_server(cfg: Config, client=None, now=None, host="127.0.0.1", port=0):
    app = ClockApp(cfg, client, now)
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    httpd.daemon_threads = True
    return httpd, app


# --------------------------------------------------------------------------- diagnostics
def run_check(cfg: Config) -> int:
    """Live diagnostics. Reads, plus empty-list PATCHes that the API documents as no-ops."""
    problems = validate_live(cfg)
    if problems:
        print("Config problems:\n  - " + "\n  - ".join(problems))
        return 2
    c = StaffbaseClient(cfg.api_base, cfg.token)
    fail = 0

    def step(label, fn):
        nonlocal fail
        try:
            res = fn()
            print(f"  ok   {label}: {res}")
            return res
        except ApiError as e:
            fail += 1
            print(f"  FAIL {label}: {e.message}")

    print(f"Host   {cfg.api_base}")

    def find():
        if cfg.group_id:
            try:
                return c.group_info(cfg.group_id)
            except ApiError as e:
                print(f"  warn configured id {cfg.group_id} is not usable ({e.message}); looking up '{cfg.group_name}' by name")
        found = c.find_group(cfg.group_name)
        if len(found) != 1:
            raise ApiError(f"expected exactly one group named '{cfg.group_name}', found {len(found)}")
        return c.group_info(found[0]["id"])

    info = step("find group", find)
    if not info:
        print("1 check(s) failed")
        return 1
    gid = info["id"]
    if info.get("type") == "conditional":
        fail += 1
        print("  FAIL group is conditional: members cannot be changed directly")
    ids = step("read members", lambda: c._member_ids_search(gid))
    for uid, name in cfg.allowed_users.items():
        if ids is not None:
            print(f"  info {name} ({uid}) currently {'IN' if uid in ids else 'NOT in'} the group")
    for label, mime in (("members-add MIME routes", ADD_MIME), ("members-remove MIME routes", REMOVE_MIME)):
        def noop(m=mime):
            s, b = c._req("PATCH", f"/groups/{urllib.parse.quote(gid)}/members", body={"userIds": []}, content_type=m)
            if s not in (200, 204):
                raise c._error(s, b)
            return f"HTTP {s} (empty list, nothing changed)"
        step(label, noop)
    print("PASS" if not fail else f"{fail} check(s) failed")
    return 1 if fail else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mode", choices=("sim", "live"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8787)))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--check", action="store_true", help="live diagnostics, changes nothing")
    args = ap.parse_args(argv)

    cfg = config_from_env("live" if args.check else args.mode)
    if args.check:
        return run_check(cfg)
    if cfg.mode == "live":
        problems = validate_live(cfg)
        if problems:
            print("Refusing to start in live mode:\n  - " + "\n  - ".join(problems), file=sys.stderr)
            return 2
    httpd, app = make_server(cfg, host=args.host, port=args.port)
    try:
        app.resolve_group()
    except ApiError as e:
        print(f"warning: could not resolve the group yet ({e.message}); will retry on first use", file=sys.stderr)
    names = ", ".join(cfg.allowed_users.values())
    print(f"Shift clock on http://{args.host}:{httpd.server_address[1]}/  mode={cfg.mode}  group={cfg.group_name}  users={names}")
    if cfg.mode == "sim":
        print("SIMULATED: group changes stay in memory, nothing in Staffbase is touched.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
