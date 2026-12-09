#!/usr/bin/env python3
"""Contact sheets of every post's image, so photos carrying the old brand's world (nurses, wards, signs, logos) can be vetted by eye.

    export SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken
    python3 contact_sheet.py --posts _snapshot/posts.json --out sheets/ [--labels out_S1.json out_S2.json ...] [--per-sheet 30]

Downloads each post's `thumb` image (authenticated GET, cached in <out>/thumbs), then writes sheet-1.png, sheet-2.png ...: a grid
with the post's 6-character id and a label (the rewritten title and image_topic when --labels files are given, else the current title).
Look at the sheets, then write an image plan {postShortId: sourcePostShortId} for apply_images.py: replace any photo that shows
clinical, hospital, signage or another brand with a neutral photo already used by another post.
"""
import argparse, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont
import sbapi

ap = argparse.ArgumentParser()
ap.add_argument("--posts", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--labels", nargs="*", default=[])
ap.add_argument("--per-sheet", type=int, default=30)
a = ap.parse_args()
out = os.path.expanduser(a.out)
th = os.path.join(out, "thumbs")
os.makedirs(th, exist_ok=True)
posts = json.load(open(os.path.expanduser(a.posts)))
lab = {}
for f in a.labels:
    lab.update(json.load(open(os.path.expanduser(f))))


def fetch(p):
    img = (p["contents"].get("en_US") or {}).get("image") or {}
    url = (img.get("thumb") or img.get("compact") or img.get("original") or {}).get("url")
    dest = os.path.join(th, p["id"][-6:] + ".jpg")
    if not url or (os.path.exists(dest) and os.path.getsize(dest) > 200):
        return dest if url else None
    sbapi._curl(["-L", "--max-time", "30", "-o", dest, url])
    return dest if os.path.exists(dest) and os.path.getsize(dest) > 200 else None


with ThreadPoolExecutor(8) as ex:
    paths = list(ex.map(fetch, posts))
try:
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 13)
    bold = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 14)
except OSError:
    font = bold = ImageFont.load_default()
CW, CH, COLS = 300, 210, 6
cells = list(zip(posts, paths))
for n in range(0, len(cells), a.per_sheet):
    chunk = cells[n:n + a.per_sheet]
    rows = (len(chunk) + COLS - 1) // COLS
    sheet = Image.new("RGB", (CW * COLS, CH * rows), (245, 245, 245))
    d = ImageDraw.Draw(sheet)
    for i, (p, path) in enumerate(chunk):
        x, y = (i % COLS) * CW, (i // COLS) * CH
        if path:
            try:
                im = Image.open(path).convert("RGB")
                im.thumbnail((CW - 8, 150))
                sheet.paste(im, (x + 4, y + 4))
            except Exception:
                d.text((x + 8, y + 60), "unreadable", fill=(180, 0, 0), font=font)
        short = p["id"][-6:]
        l = lab.get(p["id"], {})
        title = l.get("title") or (p["contents"].get("en_US") or {}).get("title", "")
        d.text((x + 4, y + 158), f"{short}  {l.get('image_topic', '')}", fill=(0, 40, 120), font=bold)
        d.text((x + 4, y + 176), title[:44], fill=(40, 40, 40), font=font)
        d.text((x + 4, y + 192), title[44:88], fill=(40, 40, 40), font=font)
    sheet.save(os.path.join(out, f"sheet-{n // a.per_sheet + 1}.png"))
print("sheets:", (len(cells) + a.per_sheet - 1) // a.per_sheet, "->", out)
