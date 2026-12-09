#!/usr/bin/env python3
"""Put emails and templates back to the state saved by apply_emails.py. Dry run unless --go.

    python3 restore_emails.py --backup-dir email_backups [--only 6charid ...] [--go]

For each <kind>-<id>.json in the backup dir: PUT the saved contents and, for drafts and templates, PATCH the saved title or name back
(sent emails keep whatever title they have: PATCH on a sent email is 409). Newsletter drafts you rebuilt on purpose can be excluded
with --only. The backup is the state BEFORE the first apply_emails run that touched the item.
"""
import argparse, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call

ap = argparse.ArgumentParser()
ap.add_argument("--backup-dir", required=True)
ap.add_argument("--only", nargs="*", default=[])
ap.add_argument("--go", action="store_true")
a = ap.parse_args()
fails = 0
for f in sorted(glob.glob(os.path.join(os.path.expanduser(a.backup_dir), "*.json"))):
    if f.endswith(".meta.json"):
        continue
    kind, eid = os.path.basename(f)[:-5].split("-", 1)
    if a.only and eid[-6:] not in a.only:
        continue
    doc = json.load(open(f))
    meta = json.load(open(f[:-5] + ".meta.json")) if os.path.exists(f[:-5] + ".meta.json") else {}
    print(f"{kind:9} {eid[-6:]} -> restore contents" + (f" and title {meta.get('title') or meta.get('name')!r}" if kind != "sent" and (meta.get("title") or meta.get("name")) else ""))
    if not a.go:
        continue
    if kind == "template":
        c, r = call("PUT", f"/api/email-service/templates/{eid}/contents/pikasso", {"content": doc["content"]})
        c2 = call("PATCH", f"/api/email-service/templates/{eid}", {"name": meta["name"]})[0] if meta.get("name") else 200
    else:
        c, r = call("PUT", f"/api/email-service/emails/{eid}/contents/pikasso",
                    {"contents": doc["contents"], "localesToDelete": [], "personalizationFallbacks": doc.get("personalizationFallbacks") or {}})
        c2 = call("PATCH", f"/api/email-service/emails/{eid}", {"title": meta["title"]})[0] if kind == "draft" and meta.get("title") else 200
    if c >= 300 or c2 >= 300:
        fails += 1
        print("  FAIL", c, c2, str(r)[:120])
print("fails", fails, "" if a.go else "(dry run, add --go)")
sys.exit(1 if fails else 0)
