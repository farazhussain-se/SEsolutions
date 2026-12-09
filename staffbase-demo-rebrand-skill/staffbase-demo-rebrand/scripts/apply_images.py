#!/usr/bin/env python3
"""Swap post images by copying the image object of another post. Dry run unless --go.

    python3 apply_images.py image_plan.json [--go]

image_plan.json: {"<target post 6-char id>": "<source post 6-char id>", ...} (all channels, space-only ones included).
Use it after contact_sheet.py: replace photos that show clinical scenes, signage or another brand with a neutral photo that another
post already uses. Each target is read, its en_US `image` replaced by the source's image object, and written back with
PUT /api/posts/<id> {"contents": {"en_US": <full en_US>}}. Targets or sources that cannot be found stop the row, nothing is guessed.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged
from lib_resolve import installs

GO = "--go" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    raise SystemExit(__doc__)
plan = json.load(open(os.path.expanduser(args[0])))
posts = {}
for i in installs():
    if i.get("pluginID") == "news":
        try:
            for p in paged(f"/api/channels/{i['id']}/posts"):
                posts[p["id"][-6:]] = p
        except SystemExit:
            pass
fails = 0
for t, s in plan.items():
    if t not in posts or s not in posts:
        print("NOT FOUND", t, s)
        fails += 1
        continue
    img = (posts[s]["contents"].get("en_US") or {}).get("image")
    en = dict(posts[t]["contents"]["en_US"])
    print(f"{t} {en.get('title', '')[:50]!r}: image <- {s} {(posts[s]['contents']['en_US'].get('title') or '')[:40]!r}")
    if GO:
        en["image"] = img
        c, j = call("PUT", f"/api/posts/{posts[t]['id']}", {"contents": {"en_US": en}})
        if c != 200:
            fails += 1
            print("  FAIL", c, str(j)[:200])
print("fails", fails, "" if GO else "(dry run, add --go)")
sys.exit(1 if fails else 0)
