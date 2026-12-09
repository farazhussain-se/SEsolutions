#!/usr/bin/env python3
"""Turn a customer logo into the PNG set a Staffbase theme, emails and Launchpad need. Needs Pillow only (plus an SVG renderer for SVG logos).

    python3 make_assets.py --logo brand/logo.svg --primary '#003c72' --out assets/ [--tiles tiles.json]

Writes (transparent PNGs, cropped to the artwork):
  logo-primary.png   logo recoloured to --primary   (theme logo, email header, light backgrounds)
  logo-white.png     logo in white                  (dark backgrounds)
  icon-square.png    512x512, white logo on --primary (Navigator/AI icon, app icon)
  tile-<name>.png    256x256 rounded Launchpad tiles from tiles.json: [{"name": "oracle", "text": "Or", "color": "#c74634"}, ...]
SVG logos are rendered with qlmanage (macOS), rsvg-convert, inkscape or cairosvg, whichever exists. Recolouring assumes a
SINGLE-COLOUR logo on a light background (alpha is derived from darkness); a multi-colour logo becomes a silhouette: pass a PNG
that already has transparency in that case (its alpha channel is used as is). Check the PNGs by eye before uploading.
Multi-colour logos (a crest, a badge): pass --mode multi. The background is made transparent by flood-filling the light
border (the artwork keeps its colours), logo-primary.png is the crest itself and logo-white.png is a white silhouette (rarely
wanted). --lockup "Line one|Line two" adds logo-lockup.png and logo-lockup-white.png: the crest beside a two-line wordmark in
--primary, the form a header and an email masthead need. Small sources are upscaled 3x so edges stay smooth, but a 250 px JPEG is
still only good for headers and icons: ask for a larger file when you can.
Upload with sbapi.upload_media(), then use the returned media id in theme_transform.py and apply_emails.py.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--logo", required=True)
ap.add_argument("--primary", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--tiles")
ap.add_argument("--mode", default="auto", choices=["auto", "single", "multi"])
ap.add_argument("--lockup", help='"Line one|Line two" wordmark beside the logo')
a = ap.parse_args()
out = os.path.expanduser(a.out)
os.makedirs(out, exist_ok=True)
hexrgb = lambda h: tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
PRIMARY = hexrgb(a.primary)


def normalize_svg(text):
    """Make a website SVG renderable: drop a hidden-sprite style on the root (height:0; position:absolute; display:none,
    as some customer sites ship their logo) and wrap the artwork in a SQUARE viewBox so qlmanage's square thumbnail never crops a wide logo."""
    import re
    m = re.search(r"<svg\b[^>]*>", text, re.I)
    if not m:
        return text
    tag = m.group(0)
    new = re.sub(r"""\sstyle=(["'])[^"']*?\1""", "", tag, count=1) if re.search(r"height:\s*0|width:\s*0|display:\s*none|position:\s*absolute", tag, re.I) else tag
    vb = re.search(r"""viewBox=["']\s*([-\d.]+)[ ,]+([-\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)\s*["']""", new)
    if vb:
        x, y, w, h = (float(v) for v in vb.groups())
        side = max(w, h)
        sq = f'viewBox="{x - (side - w) / 2:g} {y - (side - h) / 2:g} {side:g} {side:g}"'
        new = new.replace(vb.group(0), sq)
        new = re.sub(r"""\s(width|height)=(["'])[^"']*\2""", "", new)
        new = new.replace("<svg", '<svg width="1000" height="1000"', 1)
    return text.replace(tag, new, 1)


def render_svg(svg):
    tmp = tempfile.mkdtemp()
    fixed = os.path.join(tmp, "src.svg")
    with open(svg, encoding="utf-8", errors="replace") as fh:
        open(fixed, "w", encoding="utf-8").write(normalize_svg(fh.read()))
    svg = fixed
    png = os.path.join(tmp, "r.png")
    if shutil.which("qlmanage"):
        subprocess.run(["qlmanage", "-t", "-s", "3000", "-o", tmp, svg], capture_output=True)
        f = [x for x in os.listdir(tmp) if x.endswith(".png")]
        if f:
            return os.path.join(tmp, f[0])
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-w", "3000", "-o", png, svg], capture_output=True)
    elif shutil.which("inkscape"):
        subprocess.run(["inkscape", svg, "-w", "3000", "-o", png], capture_output=True)
    else:
        try:
            import cairosvg
            cairosvg.svg2png(url=svg, write_to=png, output_width=3000)
        except ImportError:
            raise SystemExit("No SVG renderer (qlmanage, rsvg-convert, inkscape, cairosvg). Supply a PNG logo instead.")
    if not os.path.exists(png):
        raise SystemExit("SVG rendering failed")
    return png


src = a.logo
if src.lower().endswith(".svg"):
    src = render_svg(os.path.expanduser(src))
im = Image.open(os.path.expanduser(src)).convert("RGBA")
alpha = im.getchannel("A")
opaque = alpha.getextrema()[0] == 255
mode = a.mode
if mode == "auto":
    rgb_small = im.convert("RGB").resize((64, 64))
    colours = {(r // 48, g // 48, b // 48) for r, g, b in rgb_small.getdata() if not (r > 215 and g > 215 and b > 215)}
    mode = "multi" if len(colours) > 6 else "single"
art = im
if mode == "multi" and opaque:
    big = im.convert("RGB").resize((im.width * 3, im.height * 3), Image.LANCZOS)
    for xy in ((0, 0), (big.width - 1, 0), (0, big.height - 1), (big.width - 1, big.height - 1)):
        ImageDraw.floodfill(big, xy, (255, 0, 255), thresh=70)
    r, g, b = big.split()
    key = ImageChops.multiply(ImageChops.multiply(r.point(lambda v: 255 if v == 255 else 0), g.point(lambda v: 255 if v == 0 else 0)),
                              b.point(lambda v: 255 if v == 255 else 0))
    alpha = ImageChops.invert(key).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(0.8))
    art = big.convert("RGBA")
    art.putalpha(alpha)
elif mode == "single" and opaque:  # derive alpha from darkness against the lightest pixel
    L = im.convert("L")
    dark = L.getextrema()[0]
    scale = 255.0 / max(1, 255 - dark)
    alpha = L.point(lambda v: max(0, min(255, int((255 - v) * scale))))
    art = im
bbox = alpha.point(lambda v: 255 if v > 12 else 0).getbbox()
if not bbox:
    raise SystemExit("could not find any artwork in the logo")
alpha = alpha.crop(bbox)
art = art.crop(bbox)
print("logo mode:", mode, "| artwork", art.size)


def colored(rgb):
    layer = Image.new("RGBA", alpha.size, rgb + (255,))
    layer.putalpha(alpha)
    return layer


primary = art.convert("RGBA") if mode == "multi" else colored(PRIMARY)
white = colored((255, 255, 255))
primary.save(f"{out}/logo-primary.png")
white.save(f"{out}/logo-white.png")
if mode == "multi":  # coloured crest on white: a white silhouette on the primary colour reads as a blob
    icon = Image.new("RGBA", (512, 512), (255, 255, 255, 255))
    lg = primary.resize((int(primary.width * 400 / primary.height), 400), Image.LANCZOS)
    if lg.width > 400:
        lg = primary.resize((400, int(primary.height * 400 / primary.width)), Image.LANCZOS)
else:
    icon = Image.new("RGBA", (512, 512), PRIMARY + (255,))
    lg = white.resize((360, max(1, int(white.height * 360 / white.width))), Image.LANCZOS)
    if lg.height > 360:
        lg = white.resize((int(white.width * 360 / white.height), 360), Image.LANCZOS)
icon.paste(lg, ((512 - lg.width) // 2, (512 - lg.height) // 2), lg)
icon.save(f"{out}/icon-square.png")
made = ["logo-primary.png", "logo-white.png", "icon-square.png"]


def font_(size, bold=True):
    for p in ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Georgia.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


if a.lockup:
    l1, l2 = (a.lockup.split("|") + [""])[:2]
    H = 360
    mark = primary.resize((int(primary.width * H / primary.height), H), Image.LANCZOS)
    f1, f2 = font_(104), font_(72, bold=False)
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = max(int(tmp.textlength(l1, font=f1)), int(tmp.textlength(l2, font=f2)))
    for name, col in (("logo-lockup.png", PRIMARY), ("logo-lockup-white.png", (255, 255, 255))):
        W = mark.width + 60 + tw + 20
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        canvas.paste(mark, (0, 0), mark)
        d = ImageDraw.Draw(canvas)
        y0 = (H - (104 + 28 + 72)) // 2 - 10
        d.text((mark.width + 60, y0), l1, font=f1, fill=col + (255,))
        d.text((mark.width + 60, y0 + 104 + 28), l2, font=f2, fill=col + (255,))
        canvas.save(f"{out}/{name}")
        made.append(name)
if a.tiles:
    def font(size):
        for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()
    for t in json.load(open(os.path.expanduser(a.tiles))):
        tile = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        d.rounded_rectangle([0, 0, 255, 255], radius=52, fill=hexrgb(t["color"]) + (255,))
        f = font(110 if len(t["text"]) <= 2 else 64)
        box = d.textbbox((0, 0), t["text"], font=f)
        d.text(((256 - (box[2] - box[0])) / 2 - box[0], (256 - (box[3] - box[1])) / 2 - box[1]), t["text"], font=f, fill=(255, 255, 255, 255))
        tile.save(f"{out}/tile-{t['name']}.png")
        made.append(f"tile-{t['name']}.png")
print("wrote", ", ".join(made), "to", out, "| logo artwork", alpha.size)
