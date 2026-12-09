#!/usr/bin/env python3
"""Per-post audience targeting for the "biggest contrast" moment (frontline vs desk). Dry run unless --go.

    python3 apply_targeting.py targeting.json [--go]

targeting.json (templates/targeting.example.json):
{"channels": [
  {"match": {"title": "Hospital & Clinic Operations News"},
   "postLevelTargeting": true,                                  # POST /api/installations/<id> {"config":..., "postLevelTargetingEnabled": true}
   "all_posts": {"groups": [{"name": "Frontline Team"}]},        # every post in the channel gets these groups
   "posts": [{"title_contains": "Your time is your time", "groups": [{"name": "Frontline Team"}]},
             {"short": "5397f0", "groups": [{"id": "<24 hex>"}]}]}]}

Per post: PUT /api/posts/<id> {"typedAccessorIds": {"groupIds": [...], "branchAccess": false}}. branchAccess false = only those groups
see the post. Channel-level audience (typedAccessorIds on the installation) cannot be set through this call. Groups are resolved by
id, short id or name (conditional groups included). Unknown groups abort the row instead of silently widening the audience.
"""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged
from lib_resolve import find_install, find_group, inst_title

GO = "--go" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    raise SystemExit(__doc__)
spec = json.load(open(os.path.expanduser(args[0])))
fails = 0


def gids(refs):
    out = []
    for r in refs:
        g = find_group(r)
        if not g:
            raise SystemExit(f"unknown group {r}: refusing to continue (would widen the audience)")
        out.append(g["id"])
    return out


for row in spec["channels"]:
    ch = find_install(row["match"])
    if not ch:
        print("NO MATCH", row["match"])
        fails += 1
        continue
    t = inst_title(ch)
    print(f"channel {ch['id'][-6:]} {t!r}: postLevelTargeting={row.get('postLevelTargeting')}")
    if GO and row.get("postLevelTargeting"):
        c, r = call("POST", f"/api/installations/{ch['id']}", {"config": ch.get("config") or {}, "postLevelTargetingEnabled": True})
        if c >= 300:
            fails += 1
            print("  FAIL enabling", c, str(r)[:200])
            continue
    posts = paged(f"/api/channels/{ch['id']}/posts")
    rules = []
    if row.get("all_posts"):
        ids = gids(row["all_posts"]["groups"])
        rules += [(p, ids) for p in posts]
    for pr in row.get("posts", []):
        ids = gids(pr["groups"])
        for p in posts:
            en = (p.get("contents") or {}).get("en_US") or {}
            if (pr.get("short") and p["id"][-6:] == pr["short"]) or pr.get("id") == p["id"] or \
               (pr.get("title_contains") and pr["title_contains"].lower() in (en.get("title") or "").lower()):
                rules.append((p, ids))
    for p, ids in rules:
        en = (p.get("contents") or {}).get("en_US") or {}
        print(f"  post {p['id'][-6:]} {en.get('title', '')[:50]!r} -> groups {[i[-6:] for i in ids]}")
        if GO:
            c, r = call("PUT", f"/api/posts/{p['id']}", {"typedAccessorIds": {"groupIds": ids, "branchAccess": False}})
            if c != 200:
                fails += 1
                print("    FAIL", c, str(r)[:200])
print("fails", fails, "" if GO else "(dry run, add --go)")
sys.exit(1 if fails else 0)
