#!/usr/bin/env python3
"""Scrub the old brand out of intranet pages: stage, diff, then (only when the user said yes) publish.

    export REBRAND_RULES=~/demo-mocks/<slug>/rules.json
    python3 apply_pages.py --stage-dir pages_staged --diff-md STAGED-PAGES.md            # stage + diff only (writes nothing to the instance)
    python3 apply_pages.py --stage-dir pages_staged --go --confirmed                       # publish after the user's OK

Two page kinds, told apart by the list field `contentType`:
  HTML              -> GET /api/pages/<id>, scrub title/description/content per locale, PUT /api/pages/<id> {"contents": {locale: full content}}
  CONTENT_DOCUMENT  -> (Page Designer) GET /api/branch/pages/<id>, scrub the string leaves of `contentDocuments`,
                       PUT /api/branch/pages/<id> {"contentDocuments": ...}
**Both go live to employees immediately** (no publish step; a Page Designer PUT changes the rendered page at once). So `--go`
refuses to run without `--confirmed`: ask the user first, show STAGED-PAGES.md, and only then pass both flags.
Originals are saved to <stage-dir>/_orig/ before any write. Strings that look like URLs, hex colours or ids are never touched.
Options: --kind html|designer|both (default both), --only <6-char ids...>, --drop-locales de_DE,es_MX,es_ES (removes those locales:
HTML pages get {"contents": {loc: null}}, Page Designer docs are written without those locale keys; right when the old translations
describe another world and would show a stranger's text in a user's language).
"""
import argparse, copy, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, paged
from scrub import fix, walk, leaf_changes, leftovers

ap = argparse.ArgumentParser()
ap.add_argument("--stage-dir", default="pages_staged")
ap.add_argument("--diff-md", default="STAGED-PAGES.md")
ap.add_argument("--kind", default="both", choices=["html", "designer", "both"])
ap.add_argument("--only", nargs="*", default=[])
ap.add_argument("--drop-locales", default="")
ap.add_argument("--go", action="store_true")
ap.add_argument("--confirmed", action="store_true", help="the user explicitly approved publishing these pages")
a = ap.parse_args()
if a.go and not a.confirmed:
    raise SystemExit("Pages go live at once. Show the diff to the user, get a yes, then rerun with --go --confirmed.")
os.makedirs(os.path.join(a.stage_dir, "_orig"), exist_ok=True)
DROP = [x for x in a.drop_locales.split(",") if x]
SKIP = re.compile(r"^(https?://|#[0-9a-fA-F]{3,8}$|[0-9a-f]{24}$|[0-9a-f]{32}$)")
SKIPKEYS = {"id", "type", "src", "url", "href", "mediumId", "blockId", "externalId", "locale", "mimetype"}


def leaf(path, s):
    key = re.split(r"[/\[\]]", path.rstrip("/"))[-1] if path else ""
    if key in SKIPKEYS or SKIP.match(s.strip()):
        return s
    return fix(s)


def text(h):
    import html
    return html.unescape(re.sub(r"<[^>]+>", "\n", h))


diff = ["# Staged page changes", "", "Review before publishing. `-` is the live text, `+` is the new text.", ""]
changed_pages = left = 0
pages = paged("/api/pages")
for pg in pages:
    short = pg["id"][-6:]
    if a.only and short not in a.only:
        continue
    kind = pg.get("contentType")
    if kind == "HTML" and a.kind in ("html", "both"):
        c, cur = call("GET", f"/api/pages/{pg['id']}")
        if c != 200:
            print("GET FAIL", short, c)
            continue
        body, title = {}, (cur["contents"].get("en_US") or {}).get("title", "")
        diff += ["", f"## HTML page {short}: {title}"]
        for loc, cont in cur["contents"].items():
            if loc in DROP and loc != "en_US":
                continue
            ch = {k: fix(cont[k]) for k in ("title", "description", "content") if isinstance(cont.get(k), str) and fix(cont[k]) != cont[k]}
            if ch:
                full = copy.deepcopy(cont)
                full.update(ch)
                body[loc] = full
                for k, v in ch.items():
                    if k == "content":
                        ol = [x.strip() for x in text(cont[k]).split("\n") if x.strip()]
                        nl = [x.strip() for x in text(v).split("\n") if x.strip()]
                        for x, y in zip(ol, nl):
                            if x != y:
                                diff += [f"- [{short}/{loc}] {x[:140]}", f"+ [{short}/{loc}] {y[:140]}"]
                    else:
                        diff += [f"- [{short}/{loc}/{k}] {cont[k][:140]}", f"+ [{short}/{loc}/{k}] {v[:140]}"]
        for loc in DROP:
            if loc in cur["contents"] and loc != "en_US":
                body[loc] = None
        if body and all(v is None for v in body.values()) and cur["contents"].get("en_US"):
            # a body of only nulls is rejected (400 InvalidParameterException on `contents`): carry en_US unchanged
            body["en_US"] = copy.deepcopy(cur["contents"]["en_US"])
        if body:
            changed_pages += 1
            json.dump({"id": pg["id"], "contents": body}, open(f"{a.stage_dir}/{pg['id']}.html.json", "w"), indent=1)
            json.dump(cur, open(f"{a.stage_dir}/_orig/{pg['id']}.html.json", "w"))
            print(f"HTML  {short} {title[:50]!r}: locales {list(body)}")
            if leftovers(body):
                left += 1
                print("   !! still matches the leftover pattern after scrubbing")
            if a.go:
                c2, r = call("PUT", f"/api/pages/{pg['id']}", {"contents": body})
                print("   PUT", c2, str(r)[:160] if c2 >= 300 else "ok")
    elif kind == "CONTENT_DOCUMENT" and a.kind in ("designer", "both"):
        c, cur = call("GET", f"/api/branch/pages/{pg['id']}")
        if c != 200:
            print("GET FAIL", short, c)
            continue
        new = walk({k: v for k, v in cur["contentDocuments"].items() if k not in DROP or k == "en_US"}, leaf)
        ch = list(leaf_changes(cur["contentDocuments"], new))
        dropped = [k for k in cur["contentDocuments"] if k in DROP and k != "en_US"]
        if ch or dropped:
            changed_pages += 1
            title = ((cur["contentDocuments"].get("en_US") or {}).get("title")) or ""
            diff += ["", f"## Page Designer page {short}: {title}"]
            for x, y in ch:
                diff += [f"- {re.sub(chr(10), ' ', x)[:140]}", f"+ {re.sub(chr(10), ' ', y)[:140]}"]
            json.dump({"id": pg["id"], "contentDocuments": new}, open(f"{a.stage_dir}/{pg['id']}.json", "w"), indent=1)
            json.dump(cur, open(f"{a.stage_dir}/_orig/{pg['id']}.json", "w"))
            print(f"DESIGNER {short} {title[:50]!r}: {len(ch)} text changes")
            if leftovers(new):
                left += 1
                print("   !! still matches the leftover pattern after scrubbing")
            if a.go:
                c2, r = call("PUT", f"/api/branch/pages/{pg['id']}", {"contentDocuments": new})
                print("   PUT", c2, str(r)[:160] if c2 >= 300 else "ok (LIVE)")
open(a.diff_md, "w").write("\n".join(diff) + "\n")
print(f"pages with changes: {changed_pages}; still-matching pages: {left}; diff written to {a.diff_md}",
      "" if a.go else "(stage only, nothing sent)")
