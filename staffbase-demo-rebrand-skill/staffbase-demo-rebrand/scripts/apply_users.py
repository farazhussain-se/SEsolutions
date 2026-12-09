#!/usr/bin/env python3
"""Move users to the new customer's geography and set the demo personas. Dry run unless --go.

    python3 apply_users.py users.json [--go]

users.json (see templates/users.example.json):
{"users": [
   {"match": {"name": "Maria Alvarez"},                      # or {"short": "50fa9b"} / {"id": ...} / {"email": ...}
    "set": {"location": "York, PA", "position": "Registered Nurse", "department": "Nursing, Med-Surg 4 West",
            "profile": {"grouptagregion": "york-hospital", "workertype": "frontline"}}},
   {"match": {"name": "David Reeves"}, "set": {"profile": {"grouptagregion": "corporate", "workertype": "office"}},
    "role": "WeBranchReaderRole"}]}

`set` is the PUT /api/users/<id> body (profile is merged server-side). `role` is applied with a second PUT {"branchRole": ...}:
WeBranchReaderRole = normal User ("role":{"type":"user"} would produce Restricted). Public email addresses on .example
domains are rejected (400): leave email alone. Rows that cannot be matched are reported, never guessed.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call
from lib_resolve import find_user

GO = "--go" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    raise SystemExit(__doc__)
spec = json.load(open(os.path.expanduser(args[0])))
fails = 0
for row in spec["users"]:
    u = find_user(row["match"])
    if not u:
        print("NO MATCH", row["match"])
        fails += 1
        continue
    s = row.get("set") or {}
    show = {k: (u.get(k), v) for k, v in s.items() if k != "profile"}
    prof = {k: ((u.get("profile") or {}).get(k), v) for k, v in (s.get("profile") or {}).items()}
    print(f"{u['id'][-6:]} {u.get('firstName')} {u.get('lastName')}:", {k: f"{a} -> {b}" for k, (a, b) in show.items()},
          {k: f"{a} -> {b}" for k, (a, b) in prof.items()}, ("role -> " + row["role"]) if row.get("role") else "")
    if GO:
        if s:
            c, j = call("PUT", f"/api/users/{u['id']}", s)
            if c != 200:
                fails += 1
                print("  FAIL", c, str(j)[:200])
        if row.get("role"):
            c, j = call("PUT", f"/api/users/{u['id']}", {"branchRole": row["role"]})
            if c != 200:
                fails += 1
                print("  ROLE FAIL", c, str(j)[:200])
print("fails", fails, "" if GO else "(dry run, add --go)")
sys.exit(1 if fails else 0)
