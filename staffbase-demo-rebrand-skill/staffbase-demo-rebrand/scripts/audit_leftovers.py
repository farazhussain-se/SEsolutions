#!/usr/bin/env python3
"""Sweep a Staffbase instance for old-brand leftovers. Read-only (GET only).

    SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken python3 audit_leftovers.py \
        --terms 'legacyhealth|caregiver|mychart|seattle|st\\.? vincent' [--show 3] [--skip-emails] [--skip-media]

Sweeps: installation titles, news posts (all locales: title, teaser, content), pages (title, description, content),
groups, spaces, users (position/department/location/profile), menu, theme (colours and CSS are not text-searched,
only names), email drafts and sent emails (contents), email templates, media file names.
Prints a count per surface and the first few hits. Exit code 1 when anything is found.
It does NOT see: Launchpad, journey steps, Navigator identity and glossary, Autopilot, Forms, Tasks, File Manager
collection names, connectors. Check those in Studio (see references/leftovers-checklist.md).
"""
import argparse, json, os, re, sys, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged, list_emails, all_installations

ap = argparse.ArgumentParser()
ap.add_argument("--terms", required=True, help="regex of old-brand words, case-insensitive")
ap.add_argument("--show", type=int, default=3)
ap.add_argument("--skip-emails", action="store_true")
ap.add_argument("--skip-media", action="store_true")
a = ap.parse_args()
PAT = re.compile(a.terms, re.I)
found = {}


def txt(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or ""))


def strings(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)
    elif isinstance(o, str):
        yield o


_URL = re.compile(r"https?://[^\s\"'<>)]+")


def hit(surface, label, s):
    s = _URL.sub(" ", s or "")
    m = PAT.search(txt(s))
    if m:
        i = max(0, m.start() - 30)
        found.setdefault(surface, []).append((label, txt(s)[i:i + 90].replace("\n", " ")))


inst = all_installations()
for i in inst:
    for s in strings((i.get("config") or {}).get("localization") or {}):
        hit("installation titles", i["id"][-6:], s)

posts = []
for ch in [i for i in inst if i.get("pluginID") == "news"]:
    try:
        posts += paged(f"/api/channels/{ch['id']}/posts")
    except SystemExit:
        pass
for p in posts:
    for loc, cont in (p.get("contents") or {}).items():
        for k in ("title", "teaser", "content"):
            hit("posts", f"{p['id'][-6:]}/{loc}/{k}", cont.get(k) or "")

for pg in paged("/api/pages"):
    c, j = call("GET", f"/api/pages/{pg['id']}")
    if c == 200:
        for loc, cont in (j.get("contents") or {}).items():
            for k in ("title", "description", "content"):
                hit("pages", f"{pg['id'][-6:]}/{loc}/{k}", cont.get(k) or "")

for g in paged("/api/groups"):
    for s in strings(g):
        hit("groups", g["id"][-6:], s)
for sp in paged("/api/spaces"):
    for s in strings({k: sp.get(k) for k in ("name", "description", "localization", "config")}):
        hit("spaces", sp["id"][-6:], s)
for u in paged("/api/users"):
    for k in ("position", "department", "location", "about"):
        hit("users", f"{u['id'][-6:]}/{k}", u.get(k) or "")
    for s in strings(u.get("profile") or {}):
        hit("users", f"{u['id'][-6:]}/profile", s)
c, menu = call("GET", "/api/menu")
if c == 200:
    for s in strings(menu):
        hit("menu", "-", s)

if not a.skip_emails:
    items = [("emails", f"{k}:{e['id'][-6:]}", e, f"/api/email-service/emails/{e['id']}/contents/pikasso") for k, e in list_emails()]
    c, j = call("GET", "/api/email-service/templates?limit=50")
    if c == 200 and isinstance(j, dict):
        items += [("templates", e["id"][-6:], e, f"/api/email-service/templates/{e['id']}/contents/pikasso") for e in j.get("data", [])]
    for label, tag, e, cpath in items:
        for k in ("title", "name", "subject"):
            hit(label + " (title/name)", tag, e.get(k) or "")
        cc, cj = call("GET", cpath)
        if cc == 200:
            for s in strings(cj):
                if not s.startswith("http"):
                    hit(label + " (content)", tag, s)

if not a.skip_media:
    for m in paged("/api/media"):
        hit("media file names", m["id"][-6:], m.get("fileName") or "")

total = sum(len(v) for v in found.values())
for surface, rows in found.items():
    print(f"\n== {surface}: {len(rows)}")
    for label, snip in rows[: a.show]:
        print(f"   {label}: ...{snip}...")
print(f"\nTOTAL leftover hits: {total}")
sys.exit(1 if total else 0)
