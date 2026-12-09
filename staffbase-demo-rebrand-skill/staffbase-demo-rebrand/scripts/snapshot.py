#!/usr/bin/env python3
"""Read-only snapshot of a Staffbase instance BEFORE a rebrand, so the old state can be diffed or restored.

    SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken python3 snapshot.py --out ~/demo-mocks/<old-brand>/_snapshot-YYYY-MM-DD

Only GET requests. Every endpoint is best-effort: a non-200 is recorded in _status.json, never fatal.
Fields called apitoken / token / secret are redacted. The directory is created mode 700.
Page Designer docs (/api/branch/pages/<id>) and email contents are saved per item in subfolders.
"""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged, list_emails, all_installations

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
a = ap.parse_args()
out = os.path.expanduser(a.out)
os.makedirs(out, mode=0o700, exist_ok=True)
os.chmod(out, 0o700)
status = {}
SECRET = re.compile(r'("(?:apitoken|token|secret|clientSecret|password)"\s*:\s*")[^"]*(")', re.I)


def save(name, obj):
    s = SECRET.sub(r"\1<redacted>\2", json.dumps(obj, indent=1))
    p = os.path.join(out, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(s)
    os.chmod(p, 0o600)


def get(name, path, pg=False):
    try:
        data = paged(path) if pg else (lambda r: (status.__setitem__(name, r[0]), r[1])[1])(call("GET", path))
        if pg:
            status[name] = 200
        if data is not None and not isinstance(data, str) and status.get(name) == 200:
            save(name + ".json", data)
        return data
    except SystemExit as e:
        status[name] = str(e)[:120]
    return None


get("branch", "/api/branch")
get("installations", "/api/installations", pg=True)
inst = all_installations()
save("installations_incl_spaces.json", inst)
pages = get("pages", "/api/pages", pg=True) or []
get("menu", "/api/menu")
get("spaces", "/api/spaces", pg=True)
get("groups", "/api/groups", pg=True)
get("users", "/api/users", pg=True)
get("campaigns", "/api/campaigns", pg=True)
get("media", "/api/media", pg=True)
get("profilefields", "/api/branch/profilefields")
themes = get("themes", "/api/theming/themes")

# posts: every news channel (channels in a space may be missing from the global list: also check spaces)
news = [i for i in inst if i.get("pluginID") == "news"]
posts = []
for ch in news:
    try:
        for p in paged(f"/api/channels/{ch['id']}/posts"):
            p["_channel"] = ch["id"]
            posts.append(p)
    except SystemExit as e:
        status[f"posts:{ch['id']}"] = str(e)[:100]
save("posts.json", posts)
status["posts"] = len(posts)

# Page Designer documents (one file per page; the PUT goes LIVE, so keep originals)
n = 0
for p in pages:
    if p.get("contentType") != "CONTENT_DOCUMENT":
        continue
    c, j = call("GET", f"/api/branch/pages/{p['id']}")
    if c == 200:
        save(f"page-designer/{p['id']}.json", j)
        n += 1
status["page_designer_docs"] = n

# Email service (drafts, sent, templates)
em = list_emails()
status["emails"] = len(em)
save("emails/_list.json", [dict(e, _kind=k) for k, e in em])
for kind, e in em:
    cc, cj = call("GET", f"/api/email-service/emails/{e['id']}/contents/pikasso")
    if cc == 200:
        save(f"emails/{kind}-{e['id']}.json", cj)
c, j = call("GET", "/api/email-service/templates?limit=50")
status["templates_list"] = c
if c == 200 and isinstance(j, dict):
    save("emails/_templates.json", j)
    for t in j.get("data", []) or []:
        cc, cj = call("GET", f"/api/email-service/templates/{t['id']}/contents/pikasso")
        if cc == 200:
            save(f"emails/template-{t['id']}.json", cj)

save("_status.json", status)
print(json.dumps(status, indent=1))
print("snapshot written to", out)
