#!/usr/bin/env python3
"""Rename and re-point audience groups. Dry run unless --go.

    python3 apply_groups.py groups.json [--go]

groups.json (templates/groups.example.json):
{"groups": [
  {"match": {"name": "Clinic & Hospital Operations Team"},          # or {"short": "f2c685"} / {"id": ...}
   "name": "Hospital & Clinical Team Members",
   "description": "Frontline team members at our hospitals.",        # optional
   "conditions": [{"tags": ["profile:grouptagworkertype:frontline"]}]}   # optional; only applied to groups that already have conditions
]}

Guards (each one cost time in the NewHealth run):
 - groups whose name starts with "__" are system groups (e.g. "__Admins: ..."): refused unless the row has "allow_system": true.
   Never address a group by a guessed id.
 - groups with an image fail PUT with 400 "Parameter 'config' is invalid": reported as SKIPPED, rename them in Studio.
 - the PUT body is {name, config (with localization en_US title/description), conditions?}; the result is read back and checked.
 - manual-group membership cannot be changed by API (PATCH /members is 415): use Studio > Users > Groups > Add members.
"""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call
from lib_resolve import find_group

GO = "--go" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    raise SystemExit(__doc__)
spec = json.load(open(os.path.expanduser(args[0])))
fails = skipped = 0
for row in spec["groups"]:
    g = find_group(row["match"])
    if not g:
        print("NO MATCH", row["match"])
        fails += 1
        continue
    gid = g["id"]
    if g.get("name", "").startswith("__") and not row.get("allow_system"):
        print("REFUSED system group", g["name"], gid[-6:])
        skipped += 1
        continue
    cfg = copy.deepcopy(g.get("config") or {})
    if cfg.get("image"):
        print("SKIPPED (has image, PUT would 400: rename in Studio):", g["name"], gid[-6:])
        skipped += 1
        continue
    loc = cfg.setdefault("localization", {}).setdefault("en_US", {})
    loc["title"] = row["name"]
    if row.get("description"):
        loc["description"] = row["description"]
    body = {"name": row["name"], "config": cfg}
    if g.get("conditions") is not None and row.get("conditions"):
        body["conditions"] = row["conditions"]
    print(f"{gid[-6:]} {g.get('name')!r} -> {row['name']!r} | conditions {json.dumps(g.get('conditions'))} -> "
          f"{json.dumps(body.get('conditions', g.get('conditions')))}")
    if GO:
        c, r = call("PUT", f"/api/groups/{gid}", body)
        if c != 200:
            fails += 1
            print("  FAIL", c, str(r)[:200])
            continue
        c2, g2 = call("GET", f"/api/groups/{gid}")
        if c2 != 200 or g2.get("name") != row["name"]:
            fails += 1
            print("  READ-BACK MISMATCH", g2.get("name") if isinstance(g2, dict) else g2)
print("fails", fails, "skipped", skipped, "" if GO else "(dry run, add --go)")
sys.exit(1 if fails else 0)
