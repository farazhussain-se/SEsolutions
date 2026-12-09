#!/usr/bin/env python3
"""Create news posts in a channel. Idempotent: a post whose title already exists in the channel is skipped. Dry run unless --go.

    python3 create_posts.py posts.json [--go]

posts.json (templates/posts.example.json):
{"channel": {"title": "York Updates"},                 # or {"id": ...}; channels inside spaces are found too
 "image_from": "646f2a",                                # default: short id of an existing post whose image object is copied
 "posts": [{"published": "2026-12-02T12:40:00Z", "title": "...", "teaser": "...", "content": "<p>...</p>", "image_from": "5296d8"}]}

Body sent: {"published", "notificationChannels": [], "contents": {"en_US": {title, teaser, content, image}}}.
notificationChannels [] means no push and no email: nobody is notified. A channel that requires approval turns API-created
posts into Drafts (published cannot be forced); the report shows the resulting state. Body HTML: p, strong, ul, li only.
Spread `published` back over the last days so the feed looks alive, never into the future.

UNPUBLISHED DRAFTS FOR A LIVE PUSH DEMO (the presenter presses Publish in Studio): a post with `"draft": true` is created with NO `published`
and `notificationChannels: []` (it can never fire at creation), then gets its audience and push in follow-up PUTs, and is read back:
 {"draft": true, "title": "...", "teaser": "...", "content": "<p>...</p>", "locales": {"es_MX": {"title","teaser","content"}},
  "audience_groups": [{"name": "West Region (Los Angeles)"}],     # omitted = everyone (branchAccess true)
  "push": true}                                                     # notificationChannels ["push"] once the audience is set
`"replace": "<6-char id of an existing DRAFT>"` rewrites that draft in place (text, locales, audience, push) instead of creating a new
one; it refuses any post that is already published. `"drop_locales": ["fr_FR"]` removes stale translations on a replace.
Nothing here ever publishes, schedules or sends. Group names are resolved BEFORE anything is created; an unknown group skips the post.
"""
import json, os, re, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged
from lib_resolve import find_install

GO = "--go" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    raise SystemExit(__doc__)
spec = json.load(open(os.path.expanduser(args[0])))
ch = find_install(spec["channel"])
if not ch:
    raise SystemExit(f"channel not found: {spec['channel']}")
existing = {((p.get("contents") or {}).get("en_US") or {}).get("title") for p in paged(f"/api/channels/{ch['id']}/posts")}
pool = None
now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def image_of(short):
    global pool
    if pool is None:
        pool = {}
        for i in __import__("lib_resolve").installs():
            if i.get("pluginID") == "news":
                try:
                    for p in paged(f"/api/channels/{i['id']}/posts"):
                        pool[p["id"][-6:]] = p
                except SystemExit:
                    pass
    p = pool.get(short)
    return ((p or {}).get("contents") or {}).get("en_US", {}).get("image") if p else None


fails = made = skipped = 0


def draft_audience(p):
    """ids of the audience groups, or None for everyone; SystemExit-free: returns False on an unknown group."""
    if not p.get("audience_groups"):
        return None
    from lib_resolve import find_group
    ids = []
    for m in p["audience_groups"]:
        g = find_group(m)
        if not g:
            print("  UNKNOWN GROUP", m, "-> post skipped (an unknown group must never widen the audience)")
            return False
        ids.append(g["id"])
    return ids


def draft_followups(pid, p, ids):
    """audience, then push, then read back. Never touches `published`."""
    global fails
    acc = {"groupIds": ids, "branchAccess": False} if ids else {"branchAccess": True}
    c, j = call("PUT", f"/api/posts/{pid}", {"typedAccessorIds": acc})
    if c >= 300:
        fails += 1
        print("  FAIL audience", c, str(j)[:200])
        return
    if p.get("push"):
        c, j = call("PUT", f"/api/posts/{pid}", {"notificationChannels": ["push"]})
        if c >= 300:
            fails += 1
            print("  FAIL push", c, str(j)[:200])
            return
    c, back = call("GET", f"/api/posts/{pid}")
    if c == 200 and isinstance(back, dict):
        print(f"  readback: published={back.get('published')} notificationChannels={back.get('notificationChannels')} audience={back.get('typedAccessorIds')}")
        if back.get("published"):
            fails += 1
            print("  !! THIS DRAFT IS PUBLISHED. It should not be.")


for p in spec["posts"]:
    if p.get("replace"):
        short = p["replace"]
        cur = next((x for x in paged(f"/api/channels/{ch['id']}/posts") if x["id"].endswith(short)), None)
        if cur is None:
            c0, cur = call("GET", f"/api/posts/{short}") if len(short) == 24 else (404, None)
        if not cur or not isinstance(cur, dict):
            print("NOT FOUND draft to replace:", short)
            fails += 1
            continue
        if cur.get("published"):
            print("REFUSED: post", short, "is published; replace only rewrites drafts")
            fails += 1
            continue
        ids = draft_audience(p)
        if ids is False:
            fails += 1
            continue
        old_en = (cur.get("contents") or {}).get("en_US") or {}
        contents = {"en_US": dict(title=p["title"], teaser=p["teaser"], content=p["content"])}
        for loc, tr in (p.get("locales") or {}).items():
            contents[loc] = {k: tr[k] for k in ("title", "teaser", "content") if k in tr}
            if old_en.get("image"):
                contents[loc]["image"] = old_en["image"]
        for loc in p.get("drop_locales", []):
            contents[loc] = None
        print(("REPLACE draft " if GO else "would replace draft ") + f"{short} -> {p['title'][:60]!r}")
        if GO:
            c, j = call("PUT", f"/api/posts/{cur['id']}", {"contents": contents})
            if c >= 300:
                fails += 1
                print("  FAIL", c, str(j)[:200])
                continue
            made += 1
            draft_followups(cur["id"], p, ids)
        continue
    if p["title"] in existing:
        print("SKIP (exists):", p["title"][:60])
        skipped += 1
        continue
    is_draft = bool(p.get("draft"))
    ids = draft_audience(p) if is_draft else None
    if ids is False:
        fails += 1
        continue
    if not is_draft:
        when = dt.datetime.fromisoformat(p["published"].replace("Z", ""))
        if when > now:
            print("WARN published is in the future, capping to now:", p["title"][:50])
            p["published"] = now.strftime("%Y-%m-%dT%H:%M:00Z")
    if re.search(r"<(?!/?(p|strong|ul|li)\b)[^>]+>", p["content"]):
        print("WARN body has tags other than p/strong/ul/li:", p["title"][:50])
    en = {"title": p["title"], "teaser": p["teaser"], "content": p["content"]}
    src = p.get("image_from") or spec.get("image_from")
    if src:
        img = image_of(src)
        if img:
            en["image"] = img
        else:
            print("WARN no image found for", src)
    body = {"notificationChannels": [], "contents": {"en_US": en}}
    if not is_draft:
        body["published"] = p["published"]
    for loc, tr in (p.get("locales") or {}).items():
        body["contents"][loc] = dict({k: tr[k] for k in ("title", "teaser", "content") if k in tr}, **({"image": en["image"]} if en.get("image") else {}))
    words = len(re.sub(r"<[^>]+>", " ", p["content"]).split())
    print(("CREATE " if GO else "would create ") + f"{'DRAFT (unpublished)' if is_draft else p['published']} {p['title'][:60]!r} ({words} words)")
    if GO:
        c, j = call("POST", f"/api/channels/{ch['id']}/posts", body)
        if c >= 300:
            fails += 1
            print("  FAIL", c, str(j)[:200])
        else:
            made += 1
            print("  ->", c, j.get("id", "")[-6:] if isinstance(j, dict) else "", "published" if (j or {}).get("published") else "check state (maybe Draft)")
            if is_draft and isinstance(j, dict) and j.get("id"):
                draft_followups(j["id"], p, ids)
print(f"created {made} skipped {skipped} fails {fails}", "" if GO else "(dry run, add --go)")
sys.exit(1 if fails else 0)
