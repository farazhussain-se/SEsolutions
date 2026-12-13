#!/usr/bin/env python3
"""Who sees which language? Read-only. Answers "who is a French user" and "which channels have French" without guessing.

    export SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken SB_EXPECT=<slug>
    python3 audit_locales.py [--locale fr_FR] [--names]

Prints:
  1. the instance's `availableLocales` and `defaultLocale` (GET /api/branch config). A locale that is not in availableLocales cannot
     be chosen by anyone (this instance had fr_FR but no fr_CA, so French Canadian is written as fr_FR).
  2. users per `config.locale` (a user sees a post in that locale, and falls back to the default locale when the post has no such translation).
     --names lists the users whose locale is not the default.
  3. every news channel (space-only channels included): channel title locales, number of posts and how many carry each locale.
     With --locale X only the channels that have X on at least one post are printed.
Limits: the posts listing (`/api/channels/<id>/posts`) does NOT return unpublished drafts, so draft posts are not counted here; fetch a draft by
id (`GET /api/posts/<id>`) to see its locales. A persona's language is a user setting: the audit only reads it.
"""
import argparse, collections, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged, all_installations

ap = argparse.ArgumentParser()
ap.add_argument("--locale", default="")
ap.add_argument("--names", action="store_true")
a = ap.parse_args()

c, br = call("GET", "/api/branch")
cfg = (br or {}).get("config") or {} if c == 200 and isinstance(br, dict) else {}
default = cfg.get("defaultLocale") or "en_US"
print(f"instance: {(br or {}).get('name', '?')}")
print(f"availableLocales: {', '.join(cfg.get('availableLocales') or []) or 'not reported'}   defaultLocale: {default}")

users = paged("/api/users")
by = collections.Counter(((u.get("config") or {}).get("locale") or default) for u in users)
print(f"\nusers by locale ({len(users)} users): " + ", ".join(f"{k} {v}" for k, v in by.most_common()))
if a.names:
    for u in users:
        loc = (u.get("config") or {}).get("locale") or default
        if loc != default:
            print(f"  {loc}  {u.get('firstName', '')} {u.get('lastName', '')}  ({u.get('position') or ''})")

print("\nchannels (title locales | posts | posts per locale):")
shown = 0
for i in all_installations():
    if i.get("pluginID") != "news":
        continue
    loc_titles = (i.get("config") or {}).get("localization") or {}
    en = (loc_titles.get("en_US") or {}).get("title") or "(untitled)"
    posts = paged(f"/api/channels/{i['id']}/posts")
    n = collections.Counter(l for p in posts for l in (p.get("contents") or {}))
    if a.locale and not n.get(a.locale):
        continue
    shown += 1
    per = ", ".join(f"{l} {k}" for l, k in sorted(n.items()))
    print(f"  {en[:38]:38} | titles: {','.join(sorted(loc_titles)) or '-':22} | {len(posts):3} posts | {per or '-'}")
if a.locale and not shown:
    print(f"  no channel has a post in {a.locale}")
