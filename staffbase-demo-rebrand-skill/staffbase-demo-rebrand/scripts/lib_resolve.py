"""Shared lookups for the apply_* scripts: find users, groups and channels by short id, name or title.

The API hides things from list endpoints (conditional groups, space-only channels), so these helpers go the long way round:
 - groups: union of GET /api/groups, every user's groupIDs and the ids cached in REBRAND_GROUP_CACHE (default ./.group_ids.json),
   then GET /api/groups/<id> for each. The cache matters: a conditional group whose rule matches nobody any more (users were moved
   to new tags first) is in nobody's groupIDs and is hidden from the list, so it can only be found again by a remembered id.
   Run apply_groups BEFORE apply_users when you can; the cache covers the case where you did not.
 - channels: sbapi.all_installations() (global list plus /api/spaces/<id>/installations)
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged, all_installations

_cache = {}


def users():
    if "users" not in _cache:
        _cache["users"] = paged("/api/users")
    return _cache["users"]


def find_user(m):
    """m: {"id"|"short"|"name"|"email"}"""
    for u in users():
        if m.get("id") == u["id"] or m.get("short") == u["id"][-6:]:
            return u
        if m.get("name") and m["name"].lower() == f"{u.get('firstName', '')} {u.get('lastName', '')}".strip().lower():
            return u
        if m.get("email") and m["email"].lower() in (str(u.get("publicEmailAddress") or "").lower(), str(u.get("email") or "").lower()):
            return u
    return None


def groups():
    """All groups incl. conditional ones the list endpoint hides. Returns {id: group}."""
    if "groups" not in _cache:
        cache = os.path.expanduser(os.environ.get("REBRAND_GROUP_CACHE", ".group_ids.json"))
        ids = {g["id"] for g in paged("/api/groups")}
        if os.path.exists(cache):
            ids |= set(json.load(open(cache)))
        for u in users():
            c, x = call("GET", "/api/users/" + u["id"])
            if c == 200:
                ids |= set(x.get("groupIDs", []))
        res = {}
        for gid in ids:
            c, g = call("GET", "/api/groups/" + gid)
            if c == 200:
                res[gid] = g
        _cache["groups"] = res
        json.dump(sorted(res), open(cache, "w"))
    return _cache["groups"]


def find_group(m):
    """m: {"id"|"short"|"name"} or a plain string (id, short id or name)."""
    if isinstance(m, str):
        m = {"id": m} if len(m) == 24 else {"short": m} if len(m) <= 8 and not " " in m else {"name": m}
    if m.get("id"):
        c, g = call("GET", "/api/groups/" + m["id"])
        return g if c == 200 else None
    for gid, g in groups().items():
        if m.get("short") == gid[-6:] or (m.get("name") and m["name"].lower() == g.get("name", "").lower()):
            return g
    return None


def installs():
    if "inst" not in _cache:
        _cache["inst"] = all_installations()
    return _cache["inst"]


def inst_title(i, loc="en_US"):
    return (((i.get("config") or {}).get("localization") or {}).get(loc) or {}).get("title")


def find_installs(m):
    """All installations matching m: {"id"|"short"|"title"|"plugin"}; title matches the en_US title (case-insensitive)."""
    hits = []
    for i in installs():
        if m.get("id") == i["id"] or m.get("short") == i["id"][-6:]:
            return [i]
        if m.get("title") and (inst_title(i) or "").lower() == m["title"].lower() and (not m.get("plugin") or i.get("pluginID") == m["plugin"]):
            hits.append(i)
    return hits


def find_install(m):
    """One installation or None. A title can exist twice (a news channel AND an email folder both called "NewHealth Today"):
    an ambiguous match stops the run and lists the candidates, instead of silently renaming the wrong object.
    Disambiguate with "plugin": "news" (also: page, email-folders, journeys, staffbase.forms) or by short id."""
    hits = find_installs(m)
    if len(hits) > 1:
        raise SystemExit(f"AMBIGUOUS match {m}: " + ", ".join(f"{h['id'][-6:]}({h.get('pluginID')})" for h in hits) +
                         ' -> add "plugin": "<pluginID>" or use "short"')
    return hits[0] if hits else None
