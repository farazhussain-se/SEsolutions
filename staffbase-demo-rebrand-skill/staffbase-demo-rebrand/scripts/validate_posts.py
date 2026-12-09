#!/usr/bin/env python3
"""Validate helper-agent post rewrites before applying them.

    python3 validate_posts.py --bad 'legacyhealth|caregiver|staffbase|demo|illustrative' [--words 210 290] out_S1.json out_S2.json ...

For each out_Sn.json the matching in_Sn.json must sit next to it (same ids). Checks: id set matches, body word count in range,
teaser 10-35 words (short-form channels such as Shorts, Social Wall or shoutouts are 30-60 words: put them in their own batch and pass `--words 30 120`), no banned terms, only <p><strong><ul><li> tags in the body, no HTML in title or teaser.
Prints one line per post and ALL OK / PROBLEMS (exit 1 on problems).
"""
import argparse, html, json, re, sys

ap = argparse.ArgumentParser()
ap.add_argument("--bad", required=True)
ap.add_argument("--words", nargs=2, type=int, default=[210, 290])
ap.add_argument("files", nargs="+")
a = ap.parse_args()
bad = re.compile(a.bad, re.I)
words = lambda h: len(html.unescape(re.sub(r"<[^>]+>", " ", h or "")).split())
ok = True
for f in a.files:
    d = json.load(open(f))
    inp = json.load(open(f.replace("out_", "in_")))
    ids = {x["id"] for x in inp}
    if ids != set(d):
        print(f, "ID MISMATCH missing", ids - set(d), "extra", set(d) - ids)
        ok = False
    for k, v in d.items():
        w, tw = words(v["content"]), len(v["teaser"].split())
        flags = []
        if not a.words[0] <= w <= a.words[1]:
            flags.append(f"words={w}")
        if not 10 <= tw <= 35:
            flags.append(f"teaser={tw}")
        m = set(x.lower() for x in bad.findall(json.dumps(v)))
        if m:
            flags.append("banned:" + ",".join(m))
        if re.search(r"<(?!/?(p|strong|ul|li)\b)[^>]+>", v["content"]):
            flags.append("bad tags")
        if "<" in v["teaser"] or "<" in v["title"]:
            flags.append("html in title/teaser")
        print(f[-10:], k[-6:], w, tw, flags or "ok")
        ok = ok and not flags
print("ALL OK" if ok else "PROBLEMS")
sys.exit(0 if ok else 1)
