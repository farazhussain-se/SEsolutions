#!/usr/bin/env python3
"""Rename channels/pages/spaces (all locales). Dry run unless --go.

    python3 apply_structure.py structure.json [--go]

structure.json (templates/structure.example.json):
{"installations": [
   {"match": {"title": "LegacyHealth Today"},                  # en_US title, or {"short": "50fd46"} / {"id": ...}; add "plugin": "news" to disambiguate
    "titles": {"en_US": "NewHealth Today", "de_DE": "NewHealth Aktuell", "es_MX": "NewHealth Hoy"}}],
 "spaces": [
   {"match": {"name": "LegacyHealth Montana"}, "name": "NewHealth York Hospital", "adminIDs": ["<user id>"]}]}

Installations update via POST /api/installations/<id> {"config": ...} (PUT is 405). Only the titles you list are touched; every
other locale keeps its text, so list de_DE / es_MX too, they hold the old brand in titles and menu labels (the audit shows them).
Spaces update via PUT /api/spaces/<id> {name, adminIDs?}. Channels inside spaces are found through
/api/spaces/<id>/installations, not the global list.
"""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged
from lib_resolve import find_install, inst_title

GO = "--go" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    raise SystemExit(__doc__)
spec = json.load(open(os.path.expanduser(args[0])))
fails = 0
for row in spec.get("installations", []):
    i = find_install(row["match"])
    if not i:
        print("NO MATCH", row["match"])
        fails += 1
        continue
    cfg = copy.deepcopy(i.get("config") or {})
    loc = cfg.setdefault("localization", {})
    for lang, text in (row.get("descriptions") or {}).items():
        print(f"{i['id'][-6:]} {i.get('pluginID')} [{lang}] description {(loc.get(lang) or {}).get('description')!r:.60} -> {text!r:.60}")
        loc.setdefault(lang, {})["description"] = text
    for lang, title in (row.get("titles") or {}).items():
        print(f"{i['id'][-6:]} {i.get('pluginID')} [{lang}] {(loc.get(lang) or {}).get('title')!r} -> {title!r}")
        loc.setdefault(lang, {})["title"] = title
        # menu labels use shortTitle: a rename that leaves it behind keeps the old brand in the navigation ("PastAuto News" survived two rebrands)
        short = (row.get("shortTitles") or {}).get(lang) or (title if loc[lang].get("shortTitle") else None)
        if short and loc[lang].get("shortTitle") != short:
            print(f"{i['id'][-6:]} {i.get('pluginID')} [{lang}] shortTitle {loc[lang].get('shortTitle')!r} -> {short!r}")
            loc[lang]["shortTitle"] = short
    if GO:
        c, r = call("POST", f"/api/installations/{i['id']}", {"config": cfg})
        if c >= 300:
            fails += 1
            print("  FAIL", c, str(r)[:200])
spaces = {s["id"]: s for s in paged("/api/spaces")} if spec.get("spaces") else {}
for row in spec.get("spaces", []):
    m = row["match"]
    s = next((x for x in spaces.values() if x["id"] == m.get("id") or x["id"][-6:] == m.get("short") or
              (m.get("name") and (x.get("name") or "").lower() == m["name"].lower())), None)
    if not s:
        print("NO MATCH space", m)
        fails += 1
        continue
    body = {"name": row["name"]}
    if row.get("adminIDs"):
        body["adminIDs"] = row["adminIDs"]
    print(f"space {s['id'][-6:]} {s.get('name')!r} -> {row['name']!r}", "admins " + str(row["adminIDs"]) if row.get("adminIDs") else "")
    if GO:
        c, r = call("PUT", f"/api/spaces/{s['id']}", body)
        if c >= 300:
            fails += 1
            print("  FAIL", c, str(r)[:200])
print("fails", fails, "" if GO else "(dry run, add --go)")
sys.exit(1 if fails else 0)
