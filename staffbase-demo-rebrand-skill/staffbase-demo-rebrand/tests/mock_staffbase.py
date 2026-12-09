"""A small in-memory imitation of the Staffbase endpoints the rebrand scripts use, for testing writes without touching an instance.

It reproduces the traps met on sbd-dm-abc (Dec 2026) so the scripts are proven to avoid them:
  PUT /api/installations/<id>        -> 405 (POST updates)           theme PUT without the vendor content type -> 415
  PATCH on a sent email               -> 409                          PUT group whose config has an image   -> 400
  channels inside spaces              -> only via /api/spaces/<id>/installations (missing from /api/installations)
  conditional groups                  -> hidden from /api/groups, visible by id and in users' groupIDs
  .example public email on a user     -> 400                          approval channel + API-created post   -> Draft (published null)
Not a faithful API: shapes were copied from real responses, behaviour is the minimum needed. Used by tests/run_tests.py.
"""
import copy, json, re, threading, datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

H = lambda n, k=1: f"{k:02x}".rjust(n, "0")[-n:]
def oid(prefix, n): return (prefix + "0" * 24)[:20] + f"{n:04x}"
THEME_CT = "application/vnd.staffbase.theming.themes.theme+json"


def fixture():
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    old = (now - dt.timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:00Z")
    recent = (now - dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:00Z")
    loc = lambda t, d=None: {"en_US": {"title": t, **({"description": d} if d else {})}, "de_DE": {"title": t + " DE"}}
    img = {"original": {"url": "https://x/img.png"}}
    post = lambda n, t, c, pub=old: {"id": oid("a", n), "published": pub, "contents": {
        "en_US": {"title": t, "teaser": "Teaser about " + t, "content": c, "image": img},
        "de_DE": {"title": t + " (de)", "teaser": "Old Health Teaser", "content": "<p>Old Health Inhalt</p>"}}}
    S = {
        "branch": {"id": oid("b", 1), "name": "Test Env", "slug": "test-env", "config": {"whitelabelConfig": {"mailLogoURL": "x"}, "customCSS": ""}},
        "spaces": [{"id": oid("5", 1), "name": "Old Health Montana", "adminIDs": []}, {"id": oid("5", 2), "name": "All employees", "adminIDs": []}],
        "installations": [
            {"id": oid("c", 1), "pluginID": "news", "config": {"localization": loc("Old Health Today")}, "postLevelTargetingEnabled": False},
            {"id": oid("c", 2), "pluginID": "news", "config": {"localization": loc("Leadership Updates")}, "approvalRequired": True},
            {"id": oid("c", 4), "pluginID": "email-folders", "config": {"localization": loc("All Old Health Employees")}},
            {"id": oid("c", 5), "pluginID": "email-folders", "config": {"localization": loc("Leadership Updates")}},
        ],
        "space_installs": {oid("5", 1): [{"id": oid("c", 3), "pluginID": "news", "config": {"localization": loc("Caregiver Stories Channel")}}]},
        "posts": {
            oid("c", 1): [post(1, "Old Health flu clinics", "<p>Old Health caregivers get flu shots.</p>"),
                          post(2, "Winter weather", "<p>Roads.</p>", pub=recent)],
            oid("c", 2): [post(4, "Message from Old Health leaders", "<p>Dear caregivers.</p>")],
            oid("c", 3): [post(3, "Caregiver wellness", "<p>Old Health Caregiver wellness program.</p>")]},
        "pages": [
            {"id": oid("d", 1), "contentType": "HTML", "contents": {"en_US": {"title": "About Old Health", "description": "Old Health intro", "content": "<p>Old Health and our caregivers. <a href='https://oldhealth.example/x'>link</a></p>"}}},
            {"id": oid("d", 2), "contentType": "HTML", "contents": {"en_US": {"title": "IT help", "content": "<p>Call the desk.</p>"}}},
            {"id": oid("d", 3), "contentType": "CONTENT_DOCUMENT", "contents": {"en_US": {"title": "Home"}}}],
        "designer": {oid("d", 3): {"id": oid("d", 3), "contentDocuments": {"en_US": {"title": "Old Health Home", "content": {"blocks": {
            "b1": {"type": "text", "text": "Welcome Old Health caregivers", "src": "https://oldhealth.example/logo.png", "color": "#0c2e6e"}}, "content": ["b1"]}}}}},
        "groups": {
            oid("e", 1): {"id": oid("e", 1), "name": "Old Frontline", "type": "conditional", "conditions": [{"tags": ["profile:workertype:frontline"]}], "config": {"localization": {"en_US": {"title": "Old Frontline"}}}, "_hidden": True},
            oid("e", 2): {"id": oid("e", 2), "name": "Caregiver Stories", "type": "enumeration", "config": {"image": {"url": "https://x/i.png"}, "localization": {"en_US": {"title": "Caregiver Stories"}}}},
            oid("e", 3): {"id": oid("e", 3), "name": "__Admins: Corporate Communications", "type": "enumeration", "config": {"localization": {"en_US": {"title": "__Admins: Corporate Communications"}}}},
            oid("e", 4): {"id": oid("e", 4), "name": "Old Everyone", "type": "enumeration", "config": {"localization": {"en_US": {"title": "Old Everyone"}}}},
        },
        "users": [
            {"id": oid("f", 1), "firstName": "Maria", "lastName": "Alvarez", "location": "Missoula, MT", "position": "RN", "department": "Unit", "profile": {"grouptagregion": "montana"}, "groupIDs": [oid("e", 1), oid("e", 4)]},
            {"id": oid("f", 2), "firstName": "David", "lastName": "Reeves", "location": "Seattle", "position": "Nurse Manager", "department": "Ops", "profile": {}, "groupIDs": [oid("e", 2), oid("e", 3)]},
            {"id": oid("f", 3), "firstName": "Zed", "lastName": "Old Health", "location": "Seattle", "position": "Analyst", "profile": {}, "groupIDs": []}],
        "media": [{"id": oid("1", 1), "externalId": "ext-old-logo", "fileName": "oldhealth-logo.png"}, {"id": oid("1", 2), "externalId": "ext-new-logo", "fileName": "new-logo.png"}],
        "emails": {
            oid("2", 1): {"meta": {"id": oid("2", 1), "title": "Old Health Today: Weekly Caregiver Digest", "thumbnailUrl": "t"}, "kind": "draft", "contents": {"contents": [
                {"type": "CUSTOMIZED_BLOCK", "content": {"columns": [{"columnItems": [
                    {"type": "IMAGE", "content": {"mediumId": oid("1", 1), "src": "https://x/ext-old-logo.png", "alt": "Old Health logo", "href": "https://oldhealth.example/"}},
                    {"type": "PARAGRAPH", "content": {"textMarkupValue": "<p style=\"color:#0c2e6e\">Old Health caregivers, welcome.</p>"}},
                    {"type": "BUTTON", "content": {"text": "Read", "href": "https://x/read", "backgroundColor": "#0c2e6e"}}]}]}}], "personalizationFallbacks": {}}},
            oid("2", 2): {"meta": {"id": oid("2", 2), "title": "Old Health Review", "thumbnailUrl": "t"}, "kind": "sent", "contents": {"contents": [
                {"type": "CUSTOMIZED_BLOCK", "content": {"columns": [{"columnItems": [{"type": "PARAGRAPH", "content": {"textMarkupValue": "<p>Old Health review</p>"}}]}]}}], "personalizationFallbacks": {}}}},
        "templates": {oid("3", 1): {"meta": {"id": oid("3", 1), "name": "Weekly Caregiver Digest"}, "contents": {"content": [
            {"type": "CUSTOMIZED_BLOCK", "content": {"columns": [{"columnItems": [{"type": "IMAGE", "content": {"mediumId": "", "src": "x", "alt": "InsureCo logo", "href": "https://insureco.example/"}}]}]}}]}}},
        "themes": {oid("4", 1): {"id": oid("4", 1), "name": "Default", "enabled": True,
                                 "globalTheme": {"customColors": [{"color": "#0C2E6E", "id": "u1", "title": "Old Health Blue"}], "buttons": [{"id": "primary", "backgroundColor": "#0c2e6e", "textColor": "#fff", "ghostTextColor": "#0c2e6e"}, {"id": "secondary", "backgroundColor": "#e1e1e1", "textColor": "#171719", "ghostTextColor": "#171719"}], "logo": {}},
                                 "desktopTheme": {"components": {"aiAssistant": {"icon": {}}}, "customCss": "a{color:#0c2e6e;font-family:'Inter'}", "safeCustomCss": "b{color:#0c2e6e;font-family:'Inter'}"},
                                 "emailTheme": {"headerColor": "#0c2e6e"}}},
        "menu": {"items": []}, "log": [],
    }
    return S


class Handler(BaseHTTPRequestHandler):
    S = None
    protocol_version = "HTTP/1.0"

    def log_message(self, *a): pass

    def _send(self, code, obj=None):
        body = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _page(self, items, q):
        off, lim = int(q.get("offset", [0])[0]), int(q.get("limit", [100])[0])
        return {"data": items[off:off + lim], "total": len(items)}

    def do(self, method):
        S = self.S
        u = urlparse(self.path)
        p, q = u.path, parse_qs(u.query)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        ct = self.headers.get("Content-Type", "")
        try:
            body = json.loads(raw) if raw and "json" in ct else None
        except Exception:
            body = None
        S["log"].append((method, p, body, ct))
        if not self.headers.get("Authorization", "").startswith("Basic "):
            return self._send(401, {"message": "no auth"})
        m = lambda rx: re.fullmatch(rx, p)
        if method == "GET":
            if m("/api/branch"): return self._send(200, S["branch"])
            if m("/api/branch/profilefields"): return self._send(200, {"schema": {}})
            if m("/api/installations"): return self._send(200, self._page(S["installations"], q))
            if (r := m(r"/api/installations/(\w+)")):
                i = next((x for x in S["installations"] + sum(S["space_installs"].values(), []) if x["id"] == r[1]), None)
                return self._send(200, i) if i else self._send(404, {"message": "nf"})
            if m("/api/spaces"): return self._send(200, self._page(S["spaces"], q))
            if (r := m(r"/api/spaces/(\w+)/installations")): return self._send(200, {"data": S["space_installs"].get(r[1], [])})
            if (r := m(r"/api/channels/(\w+)/posts")): return self._send(200, self._page(S["posts"].get(r[1], []), q))
            if (r := m(r"/api/posts/(\w+)")):
                po = next((x for v in S["posts"].values() for x in v if x["id"] == r[1]), None)
                return self._send(200, po) if po else self._send(404, {})
            if m("/api/pages"): return self._send(200, self._page([{"id": x["id"], "contentType": x["contentType"]} for x in S["pages"]], q))
            if (r := m(r"/api/pages/(\w+)")):
                pg = next((x for x in S["pages"] if x["id"] == r[1]), None)
                return self._send(200, pg) if pg else self._send(404, {})
            if (r := m(r"/api/branch/pages/(\w+)")):
                return self._send(200, S["designer"][r[1]]) if r[1] in S["designer"] else self._send(404, {})
            if m("/api/menu"): return self._send(200, S["menu"])
            if m("/api/groups"): return self._send(200, self._page([g for g in S["groups"].values() if not g.get("_hidden")], q))
            if (r := m(r"/api/groups/(\w+)")): return self._send(200, S["groups"][r[1]]) if r[1] in S["groups"] else self._send(404, {})
            if m("/api/users"): return self._send(200, self._page(S["users"], q))
            if (r := m(r"/api/users/(\w+)")):
                us = next((x for x in S["users"] if x["id"] == r[1]), None)
                return self._send(200, us) if us else self._send(404, {})
            if m("/api/media"): return self._send(200, self._page(S["media"], q))
            if m("/api/campaigns"): return self._send(200, self._page([], q))
            if m("/api/theming/themes"): return self._send(200, list(S["themes"].values()))
            if (r := m(r"/api/theming/themes/(\w+)")): return self._send(200, S["themes"][r[1]])
            if m("/api/email-service/templates"): return self._send(200, {"data": [t["meta"] for t in S["templates"].values()]})
            if (r := m(r"/api/email-service/templates/(\w+)/contents/pikasso")): return self._send(200, S["templates"][r[1]]["contents"])
            if (r := m(r"/api/email-service/emails/(\w+)/contents/pikasso")): return self._send(200, S["emails"][r[1]]["contents"])
            if (r := m(r"/api/email-service/emails/(\w+)")): return self._send(200, S["emails"][r[1]]["meta"])
        if method == "POST":
            if m("/api/email-service/emails/search"):
                kind = (body or {}).get("type")
                if kind not in ("draft", "sent") or "limit" not in body: return self._send(400, {"message": "need type and limit"})
                d = [e["meta"] for e in S["emails"].values() if e["kind"] == kind]
                return self._send(200, {"data": d, "next": {"id": ""}, "totalItems": len(d)})
            if (r := m(r"/api/installations/(\w+)")):
                i = next((x for x in S["installations"] + sum(S["space_installs"].values(), []) if x["id"] == r[1]), None)
                if not i: return self._send(404, {})
                if "config" in body: i["config"] = body["config"]
                if "postLevelTargetingEnabled" in body: i["postLevelTargetingEnabled"] = body["postLevelTargetingEnabled"]
                return self._send(200, i)
            if (r := m(r"/api/channels/(\w+)/posts")):
                ch = next((x for x in S["installations"] + sum(S["space_installs"].values(), []) if x["id"] == r[1]), None)
                if not ch: return self._send(404, {})
                po = {"id": oid("a", 100 + sum(len(v) for v in S["posts"].values())), "published": None if (ch.get("approvalRequired") or "published" not in body) else body["published"],
                      "contents": body["contents"], "notificationChannels": body.get("notificationChannels")}
                S["posts"].setdefault(r[1], []).append(po)
                return self._send(201, po)
            if m("/api/media"): return self._send(201, {"id": oid("1", 9), "externalId": "ext-up"})
            if m("/api/branch"): S["branch"].update(body or {}); return self._send(200, S["branch"])
        if method == "PUT":
            if m(r"/api/installations/\w+"): return self._send(405, {"message": "Method Not Allowed"})
            if (r := m(r"/api/posts/(\w+)")):
                po = next((x for v in S["posts"].values() for x in v if x["id"] == r[1]), None)
                if not po: return self._send(404, {})
                ch = next((cid for cid, v in S["posts"].items() if po in v), None)
                appr = next((x for x in S["installations"] + sum(S["space_installs"].values(), []) if x["id"] == ch and x.get("approvalRequired")), None)
                if "published" in body and appr:  # real API: a PUT carrying `published` is refused in an approval channel
                    return self._send(400, {"ref": "ERROR_INVALID_PARAMETER", "message": "Parameter 'published' is invalid.",
                                            "devMessage": "Cannot publish a post when there is no approval and approval is required"})
                for k, v in body.items():
                    if k == "contents":
                        for loc, c in v.items():
                            if c is None: po["contents"].pop(loc, None)
                            else: po["contents"].setdefault(loc, {}).update(c)
                    else: po[k] = v
                return self._send(200, po)
            if (r := m(r"/api/spaces/(\w+)")):
                sp = next((x for x in S["spaces"] if x["id"] == r[1]), None)
                if not sp: return self._send(404, {})
                sp.update(body)
                return self._send(200, sp)
            if (r := m(r"/api/groups/(\w+)")):
                g = S["groups"].get(r[1])
                if not g: return self._send(404, {})
                if (g.get("config") or {}).get("image"): return self._send(400, {"message": "Parameter 'config' is invalid."})
                g.update({k: v for k, v in body.items() if k in ("name", "config", "conditions")})
                return self._send(200, g)
            if (r := m(r"/api/users/(\w+)")):
                us = next((x for x in S["users"] if x["id"] == r[1]), None)
                if not us: return self._send(404, {})
                if str(body.get("publicEmailAddress", "")).endswith(".example"): return self._send(400, {"message": "bad email"})
                for k, v in body.items():
                    if k == "profile": us["profile"].update(v)
                    else: us[k] = v
                return self._send(200, us)
            if (r := m(r"/api/pages/(\w+)")):
                pg = next((x for x in S["pages"] if x["id"] == r[1]), None)
                if not pg: return self._send(404, {})
                if body["contents"] and all(v is None for v in body["contents"].values()):
                    return self._send(400, {"type": "InvalidParameterException", "extended": {"parameterName": "contents"}})  # as the real API does
                for loc, v in body["contents"].items():
                    if v is None: pg["contents"].pop(loc, None)
                    else: pg["contents"][loc] = v
                return self._send(200, pg)
            if (r := m(r"/api/branch/pages/(\w+)")):
                if r[1] not in S["designer"]: return self._send(404, {})
                S["designer"][r[1]]["contentDocuments"] = body["contentDocuments"]
                return self._send(200, S["designer"][r[1]])
            if (r := m(r"/api/theming/themes/(\w+)")):
                if ct != THEME_CT: return self._send(415, {"message": "unsupported media type"})
                S["themes"][r[1]].update(body)
                return self._send(204)
            if (r := m(r"/api/email-service/emails/(\w+)/contents/pikasso")):
                if "localesToDelete" not in body or "personalizationFallbacks" not in body: return self._send(400, {"message": "schema"})
                S["emails"][r[1]]["contents"]["contents"] = body["contents"]
                return self._send(204)
            if (r := m(r"/api/email-service/templates/(\w+)/contents/pikasso")):
                if "content" not in body: return self._send(400, {"message": "schema"})
                S["templates"][r[1]]["contents"]["content"] = body["content"]
                return self._send(204)
        if method == "PATCH":
            if (r := m(r"/api/email-service/emails/(\w+)")):
                e = S["emails"][r[1]]
                if e["kind"] == "sent": return self._send(409, {"message": "email already sent"})
                e["meta"].update(body)
                return self._send(200, e["meta"])
            if (r := m(r"/api/email-service/templates/(\w+)")):
                S["templates"][r[1]]["meta"].update(body)
                return self._send(200, S["templates"][r[1]]["meta"])
        return self._send(404, {"message": f"mock: no route {method} {p}"})

    def do_GET(self): self.do("GET")
    def do_POST(self): self.do("POST")
    def do_PUT(self): self.do("PUT")
    def do_PATCH(self): self.do("PATCH")
    def do_DELETE(self): self.do("DELETE")


def start(port=0):
    S = fixture()
    handler = type("H", (Handler,), {"S": S})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, S


if __name__ == "__main__":
    httpd, S = start(8799)
    print("mock Staffbase on http://127.0.0.1:8799 (Ctrl-C to stop)")
    threading.Event().wait()
