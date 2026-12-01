"""A stand-in for the Staffbase Groups API, built from the documented live behaviour.

Mirrors: vendor-MIME-as-verb on PATCH /members (415 otherwise), 204 + idempotent,
asynchronous visibility, 404 for unknown users (atomic), 400 for conditional groups,
and a legacy /users list for tenants where /members/search is missing.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ADD = "application/vnd.staffbase.accessors.group.members-add.v1+json"
REMOVE = "application/vnd.staffbase.accessors.group.members-remove.v1+json"


class MockStaffbase:
    def __init__(self, group_id="g1", group_type="enumeration", users=("u1", "u2"), delay=0.0):
        self.group_id, self.group_type, self.users, self.delay = group_id, group_type, set(users), delay
        self._members: set[str] = set()
        self._pending: list[tuple[float, str, str]] = []     # (visible_at, "add"|"remove", uid)
        self.patch_log: list[dict] = []                      # every PATCH, for assertions
        self.fail_next: list[int] = []                       # statuses to return for upcoming PATCHes
        self.search_enabled = True
        self.extra_groups: list[dict] = []                   # other groups the list endpoints report
        self.lock = threading.Lock()
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, status, obj=None):
                body = json.dumps(obj).encode() if obj is not None else b""
                self.send_response(status)
                if body:
                    self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _auth(self):
                if not self.headers.get("Authorization", "").startswith("Basic "):
                    self._json(401, {"statusCode": 401, "ref": "ERROR_LOGIN_REQUIRED"})
                    return False
                return True

            def do_GET(self):
                if not self._auth():
                    return
                path = self.path.split("?")[0]
                gid = mock.group_id
                if path == f"/api/groups/{gid}":
                    return self._json(200, {"id": gid, "name": "On Clock", "type": mock.group_type})
                if path == f"/api/groups/{gid}/members/search":
                    if not mock.search_enabled:
                        return self._json(404, {"statusCode": 404, "ref": "ERROR_RESOURCE_NOT_FOUND"})
                    ids = mock.visible()
                    return self._json(200, {"entries": [{"data": {"id": i}} for i in sorted(ids)], "total": len(ids)})
                if path == f"/api/groups/{gid}/users":
                    ids = mock.visible()
                    return self._json(200, {"total": len(ids), "limit": 100, "offset": 0, "data": [{"id": i} for i in sorted(ids)]})
                if path in ("/api/groups", "/api/branch/groups"):
                    items = [{"id": gid, "name": "On Clock", "type": mock.group_type}] + mock.extra_groups
                    return self._json(200, {"total": len(items), "limit": 100, "offset": 0, "data": items})
                self._json(404, {"statusCode": 404, "ref": "ERROR_RESOURCE_NOT_FOUND",
                                 "message": "Group '%s' could not be found." % path.rsplit("/", 1)[-1]})

            def do_PATCH(self):
                if not self._auth():
                    return
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                ct = self.headers.get("Content-Type")
                try:
                    ids = json.loads(raw).get("userIds", [])
                except Exception:
                    ids = []
                mock.patch_log.append({"path": self.path, "content_type": ct, "userIds": ids})
                if self.path != f"/api/groups/{mock.group_id}/members":
                    return self._json(404, {"statusCode": 404, "ref": "ERROR_RESOURCE_NOT_FOUND",
                                            "message": "Group '%s' could not be found." % self.path.split("/")[3]})
                if mock.fail_next:
                    return self._json(mock.fail_next.pop(0), {"statusCode": 500, "message": "boom"})
                if ct not in (ADD, REMOVE):
                    return self._json(415, {"identifier": 70004, "statusCode": 415, "ref": "ERROR_EXTERNAL_WEBAPPLICATIONEXCEPTION"})
                if mock.group_type == "conditional":
                    return self._json(400, {"statusCode": 400, "ref": "ERROR_INVALID_STATE",
                                            "message": "Members of conditional groups can't be modified directly!"})
                for i in ids:
                    if i not in mock.users:
                        return self._json(404, {"statusCode": 404, "type": "NotFoundException",
                                                "ref": "ERROR_RESOURCE_NOT_FOUND", "message": f"User '{i}' could not be found."})
                with mock.lock:
                    for i in ids:
                        mock._pending.append((time.monotonic() + mock.delay, "add" if ct == ADD else "remove", i))
                self._json(204)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    # -- test controls
    def visible(self) -> set:
        with self.lock:
            now = time.monotonic()
            due = [p for p in self._pending if p[0] <= now]
            self._pending = [p for p in self._pending if p[0] > now]
            for _, action, uid in sorted(due):
                (self._members.add if action == "add" else self._members.discard)(uid)
            return set(self._members)

    def force(self, uid, present: bool):
        """Change membership out-of-band, like an admin doing it in Studio."""
        with self.lock:
            (self._members.add if present else self._members.discard)(uid)

    @property
    def api_base(self):
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api"

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
