#!/usr/bin/env python3
"""Rebrand Email Designer drafts, sent emails and templates: scrub text, swap the logo, retitle. Dry run unless --go.

    export REBRAND_RULES=~/demo-mocks/<slug>/rules.json
    python3 apply_emails.py --logo-media <mediaId of the new logo png> [--logo-alt NewHealth] [--old-logo-media id,id]
                            [--hex-map hex.json] [--extra-bad 'sun ?life'] [--kinds draft,sent,templates] [--only 6-char ids]
                            [--backup-dir email_backups] [--go]

For every email/template it GETs the live contents (/api/email-service/emails/<id>/contents/pikasso, templates likewise),
backs the original up, scrubs every string leaf (URLs excluded), maps hex colours, swaps logos and writes it back:
  emails    PUT .../emails/<id>/contents/pikasso {"contents", "localesToDelete": [], "personalizationFallbacks": {}}   (204)
  templates PUT .../templates/<id>/contents/pikasso {"content"}
Logo swap: an IMAGE item is replaced (mediumId, src, alt) when its mediumId is in --old-logo-media, or its alt/href matches the
leftover pattern (rules.json "bad" plus --extra-bad). An image `href` that matches the pattern (a template tile can link to another
brand's site) is reset to the instance root.
Titles: drafts and templates are retitled by the same rules (PATCH). Sent emails are listed as SKIPPED for the title: PATCH on a sent
email returns 409, so their titles and list thumbnails stay old; their contents can still be rewritten (only deleting them fixes the
list entry, which needs the user's OK). Pass --thumb to set the draft thumbnail to the logo.
Originals are kept in --backup-dir (never overwritten by later runs); undo with restore_emails.py.
Images other than logos (photos with another brand's logo or sign) are NOT detected: zoom on them in Studio.
"""
import argparse, copy, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged, list_emails, HOST
from scrub import fix, BAD, leftovers, strings, _URL

ap = argparse.ArgumentParser()
ap.add_argument("--logo-media")
ap.add_argument("--logo-alt", default="")
ap.add_argument("--old-logo-media", default="")
ap.add_argument("--hex-map")
ap.add_argument("--extra-bad", default="")
ap.add_argument("--kinds", default="draft,sent,templates")
ap.add_argument("--only", nargs="*", default=[])
ap.add_argument("--backup-dir", default="email_backups")
ap.add_argument("--thumb", action="store_true")
ap.add_argument("--drop-locales", default="", help="e.g. fr_FR,de_DE: delete these locale versions of DRAFT emails (an old-language copy keeps the old brand: the text scrubber only knows English rules)")
ap.add_argument("--show-leftovers", action="store_true", help="print the text around each leftover word so you can write phrase rules")
ap.add_argument("--go", action="store_true")
a = ap.parse_args()
os.makedirs(a.backup_dir, exist_ok=True)
HEX = {k.lower().lstrip("#"): v.lstrip("#") for k, v in json.load(open(os.path.expanduser(a.hex_map))).items()} if a.hex_map else {}
OLD = {x for x in a.old_logo_media.split(",") if x}
PAT = re.compile("|".join(x for x in (BAD.pattern if BAD.pattern != "(?!x)x" else "", a.extra_bad) if x) or r"(?!x)x", re.I)
logo_src = None
if a.logo_media:
    m = next((x for x in paged("/api/media") if x["id"] == a.logo_media), None)
    if not m:
        raise SystemExit(f"media {a.logo_media} not found")
    logo_src = f"{HOST}/api/media/secure/external/v2/image/upload/{m['externalId']}.png"


def tx(s):
    if re.match(r"^https?://", s):
        return s
    s = re.sub(r"#([0-9a-fA-F]{6})\b", lambda m: "#" + HEX.get(m.group(1).lower(), m.group(1)), s)
    return fix(s)


def walk(o):
    if isinstance(o, dict):
        return {k: walk(v) for k, v in o.items()}
    if isinstance(o, list):
        return [walk(v) for v in o]
    return tx(o) if isinstance(o, str) else o


def images(o, res):
    if isinstance(o, dict):
        if o.get("type") == "IMAGE" and isinstance(o.get("content"), dict):
            res.append(o["content"])
        for v in o.values():
            images(v, res)
    elif isinstance(o, list):
        for v in o:
            images(v, res)


def transform(doc, key):
    p = copy.deepcopy(doc)
    p[key] = walk(p[key])
    imgs, swaps = [], 0
    images(p[key], imgs)
    for c in imgs:
        is_old_logo = c.get("mediumId") in OLD
        brand_alt = bool(c.get("alt") and PAT.search(c["alt"]))
        if c.get("href") and PAT.search(c["href"].replace(HOST, "")):
            c["href"] = HOST + "/"
        if logo_src and (is_old_logo or brand_alt):
            c["mediumId"], c["src"] = a.logo_media, logo_src
            c["alt"] = a.logo_alt or c.get("alt", "")
            swaps += 1
        elif brand_alt:
            c["alt"] = fix(c["alt"])
    return p, swaps


items = []
for kind, e in list_emails():
    if kind in a.kinds.split(","):
        items.append((kind, e, f"/api/email-service/emails/{e['id']}", "contents"))
if "templates" in a.kinds.split(","):
    c, tl = call("GET", "/api/email-service/templates?limit=50")
    for t in (tl or {}).get("data", []) if c == 200 else []:
        items.append(("template", t, f"/api/email-service/templates/{t['id']}", "content"))
fails = 0
for kind, e, base, key in items:
    short = e["id"][-6:]
    if a.only and short not in a.only:
        continue
    c, doc = call("GET", base + "/contents/pikasso")
    if c != 200:
        print("GET FAIL", kind, short, c)
        fails += 1
        continue
    bp = f"{a.backup_dir}/{kind}-{e['id']}.json"
    if not os.path.exists(bp):  # keep the FIRST original: a later run must never overwrite it with an already-changed state
        json.dump(doc, open(bp, "w"))
        json.dump({"title": e.get("title"), "name": e.get("name"), "kind": kind}, open(bp[:-5] + ".meta.json", "w"))
    new, swaps = transform(doc, key)
    changed = json.dumps(new, sort_keys=True) != json.dumps(doc, sort_keys=True)
    title_field = "name" if kind == "template" else "title"
    old_title = e.get(title_field) or ""
    new_title = fix(old_title)
    left = leftovers(new[key], PAT)
    shown = repr(new_title[:40]) if new_title != old_title else "(same)"
    print(f"{kind:9} {short} {old_title[:40]!r}: content {'changed' if changed else 'same'}, logo swaps {swaps}, "
          f"title -> {shown}, leftover {left}")
    if a.show_leftovers and left:
        import html as _h
        shown = set()
        for t in strings(new[key]):
            tt = _h.unescape(re.sub(r"<[^>]+>", " ", _URL.sub(" ", t)))
            for m in PAT.finditer(tt):
                ctx = re.sub(r"\s+", " ", tt[max(0, m.start() - 55):m.end() + 55])
                if ctx not in shown and len(shown) < 6:
                    shown.add(ctx)
                    print("      ...", ctx)
    if not a.go:
        continue
    drop = [l for l in a.drop_locales.split(",") if l and key == "contents" and kind == "draft" and l in (new.get("contents") or {})]
    for l in drop:
        new["contents"].pop(l)
        print(f"   dropping locale {l}")
    if changed or drop:
        body = {"contents": new["contents"], "localesToDelete": drop, "personalizationFallbacks": new.get("personalizationFallbacks") or {}} \
            if key == "contents" else {"content": new["content"]}
        c1, r = call("PUT", base + "/contents/pikasso", body)
        if c1 >= 300:
            fails += 1
            print("   PUT FAIL", c1, str(r)[:160])
    meta = {}
    if new_title != old_title:
        meta[title_field] = new_title
    if a.thumb and logo_src and kind == "draft":
        meta["thumbnailUrl"] = logo_src
    if meta:
        c2, r2 = call("PATCH", base, meta)
        if c2 == 409:
            print("   SKIPPED title/thumbnail: email already sent (409), delete it to change the list entry")
        elif c2 >= 300:
            fails += 1
            print("   PATCH FAIL", c2, str(r2)[:160])
print("fails", fails, "" if a.go else "(dry run, add --go)")
sys.exit(1 if fails else 0)
