#!/usr/bin/env python3
"""Apply rewritten posts (from helper agents) to the instance. Dry run unless --go.

    export SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken
    python3 apply_posts.py --posts _snapshot/posts.json --out 'out_S*.json' [--shift-days 1] [--only 6charid ...] [--drop-locales de_DE,es_MX] [--go]

--posts   snapshot posts.json (full post objects incl. contents and published)
--out     glob of rewrite files, each {postId: {"title":..., "teaser":..., "content":...}} (en_US only)
A rewrite may carry "fr_FR": {title, teaser, content} (or any locale key): it is written as that locale.
Other locales (de_DE ...) are NOT rewritten by the agents: they get the rule scrubber (scrub.fix) so no old brand survives, or are
removed entirely with --drop-locales (PUT {"contents": {"de_DE": null}}), which is right when the old translations describe another world.
--only limits the run to the given 6-character post ids (try one post first).

PUT /api/posts/<id> with {"published": ..., "contents": {only the locales that changed}}  -> 200.
SAFETY: published dates are never moved into the future. A +1 day shift once pushed two already-published posts past "now",
which hid them from the feed. Shifted dates are capped at now (the post keeps its original date instead).
Nothing here sets targeting, channel or draft state. Creating NEW posts: see references/api-cheatsheet.md.
"""
import argparse, copy, datetime as dt, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call
from scrub import fix, walk

ap = argparse.ArgumentParser()
ap.add_argument("--posts", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--shift-days", type=int, default=0)
ap.add_argument("--only", nargs="*", default=[])
ap.add_argument("--drop-locales", default="")
ap.add_argument("--go", action="store_true")
a = ap.parse_args()

posts = json.load(open(os.path.expanduser(a.posts)))
new = {}
for f in sorted(glob.glob(a.out)):
    new.update(json.load(open(f)))
print("rewrites", len(new), "posts", len(posts))
now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
fails = n = 0
for p in posts:
    pid = p["id"]
    if a.only and pid[-6:] not in a.only:
        continue
    if pid not in new:
        print("NO REWRITE", pid[-6:], (p["contents"].get("en_US") or {}).get("title", "")[:50])
        continue
    cont = copy.deepcopy(p["contents"])
    r = new[pid]
    en = cont["en_US"]
    en["title"], en["teaser"], en["content"] = r["title"], r["teaser"], r["content"]
    for loc in list(cont):
        if loc != "en_US":
            cont[loc] = walk(cont[loc], lambda path, s: s if s.startswith("http") else fix(s))
    for loc, tr in r.items():
        if isinstance(tr, dict) and loc not in ("title", "teaser", "content"):
            cont[loc] = dict(cont.get(loc) or {}, **{k: tr[k] for k in ("title", "teaser", "content") if k in tr})
    drop = [x for x in a.drop_locales.split(",") if x and x in cont and x not in r]
    for loc in drop:
        cont.pop(loc)
    changed = {loc: v for loc, v in cont.items() if v != p["contents"].get(loc)}
    changed.update({loc: None for loc in drop})
    body = {"contents": changed}
    if a.shift_days and p.get("published"):
        pub = dt.datetime.fromisoformat(p["published"].replace("Z", "")) + dt.timedelta(days=a.shift_days)
        if pub <= now:
            body["published"] = pub.strftime("%Y-%m-%dT%H:%M:00Z")
    n += 1
    if a.go:
        c, j = call("PUT", f"/api/posts/{pid}", body)
        if c == 400 and "published" in body and "published" in str(j):
            # an approval channel refuses any PUT that carries `published` (even the same value): write the text, keep the date
            body.pop("published")
            c, j = call("PUT", f"/api/posts/{pid}", body)
            print("NOTE", pid[-6:], "date kept (approval channel refuses `published`)" if c == 200 else "retry without published failed")
        if c != 200:
            fails += 1
            print("FAIL", pid[-6:], c, str(j)[:200])
print("posts", n, "fails", fails, "" if a.go else "(dry run, add --go)")
