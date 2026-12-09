#!/usr/bin/env python3
"""Pull a first-pass brand kit from a customer's PUBLIC website: colours, fonts, logo candidates. Standard library only.

    python3 brand_extract.py https://www.example.org --out ~/demo-mocks/<slug>/_assets/brand

Fetches the home page and up to 8 linked stylesheets (public GETs, 2 MB cap each), then writes <out>/brand.json:
  colors      top hex colours by frequency across the CSS (white/black/greys flagged as neutral)
  css_vars    custom properties whose name hints at a brand token (--color-ocean: #003c72 ...): the best signal
  fonts       most used font-family names, plus Google Fonts families linked from the page
  logos       candidate images (src/alt/class containing "logo", header or nav images), best guess first
and downloads the best logo candidate (SVG preferred) to <out>/logo.<ext>.
It is a heuristic: LOOK at the result (render the logo, compare the colours with the live site) before using it, and say which
fonts are licensed (use a Google Font of similar feel instead). Pages rendered purely by JavaScript yield little.
"""
import argparse, collections, json, os, re, sys, urllib.parse, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("url")
ap.add_argument("--out", required=True)
a = ap.parse_args()
UA = {"User-Agent": "Mozilla/5.0 (compatible; brand-extract/1.0)"}
out = os.path.expanduser(a.out)
os.makedirs(out, exist_ok=True)


def get(url, binary=False, cap=2_000_000):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(cap)
    return data if binary else data.decode("utf-8", "replace")


try:
    html = get(a.url)
except Exception as e:
    raise SystemExit(f"Could not fetch {a.url}: {e}\nSome sites block scripted fetches or reset the connection (some government sites do). "
                     "Open the site in Chrome instead and read the header colours, fonts and logo from the page (see references/ui-recipes.md), "
                     "or give make_assets.py a logo file you already have.")
css_urls = [urllib.parse.urljoin(a.url, m) for m in re.findall(r'<link[^>]+rel=["\']stylesheet["\'][^>]*href=["\']([^"\']+)', html, re.I)]
css_urls += [urllib.parse.urljoin(a.url, m) for m in re.findall(r'<link[^>]+href=["\']([^"\']+\.css[^"\']*)["\'][^>]*rel=["\']stylesheet', html, re.I)]
css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I))
fetched = 0
for u in dict.fromkeys(css_urls):
    if "fonts.googleapis.com" in u or fetched >= 8:
        continue
    try:
        css += "\n" + get(u)
        fetched += 1
    except Exception as e:
        print("skip css", u[:80], e)

def norm(h):
    h = h.lower()
    return "#" + "".join(c * 2 for c in h[1:]) if len(h) == 4 else h


hexes = collections.Counter(norm(h) for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", css))
neutral = lambda h: len({h[1:3], h[3:5], h[5:7]}) == 1
vars_ = {}
for name, val in re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\b", css):
    if re.search(r"color|brand|primary|secondary|accent|blue|navy|ocean|sky|yellow|red|green", name, re.I):
        vars_[name] = norm(val)
fam = collections.Counter()
for m in re.findall(r"font-family\s*:\s*([^;}{]+)", css):
    for f in m.split(","):
        f = f.strip().strip("'\"")
        if f and not re.search(r"[()\\]|awesome|icon|glyph", f, re.I) and not re.match(r"(?i)^(serif|sans-serif|monospace|inherit|initial|system-ui|-apple-system|courier new)$", f) and len(f) < 40:
            fam[f] += 1
gfonts = sorted({urllib.parse.unquote(x).replace("+", " ").split(":")[0] for x in re.findall(r"fonts\.googleapis\.com/css2?\?family=([^&\"']+)", html)})
logos = []
for m in re.finditer(r"<img\b[^>]*>", html, re.I):
    tag = m.group(0)
    src = re.search(r'src=["\']([^"\']+)', tag)
    if src and re.search(r"logo|brand|wordmark", tag, re.I):
        logos.append(urllib.parse.urljoin(a.url, src.group(1)))
for m in re.findall(r'<(?:link|meta)[^>]+(?:rel=["\'](?:icon|apple-touch-icon)["\']|property=["\']og:image["\'])[^>]*(?:href|content)=["\']([^"\']+)', html, re.I):
    logos.append(urllib.parse.urljoin(a.url, m))
logos = list(dict.fromkeys(logos))
logos.sort(key=lambda u: (0 if u.lower().split("?")[0].endswith(".svg") else 1, 0 if "logo" in u.lower() else 1))
brand = {"source": a.url, "colors": [[h, n, "neutral" if neutral(h) else "brand?"] for h, n in hexes.most_common(14)],
         "css_vars": vars_, "fonts": [f for f, _ in fam.most_common(8)], "google_fonts": gfonts, "logos": logos[:8], "saved_logo": None}
for u in logos[:4]:
    try:
        data = get(u, binary=True, cap=3_000_000)
        ext = os.path.splitext(urllib.parse.urlparse(u).path)[1] or ".png"
        p = os.path.join(out, "logo" + ext)
        open(p, "wb").write(data)
        brand["saved_logo"] = p
        break
    except Exception as e:
        print("logo fetch failed", u[:80], e)
json.dump(brand, open(os.path.join(out, "brand.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in brand.items() if k != "colors"}, indent=1))
print("top colours:", ", ".join(f"{h} x{n}{'' if k == 'brand?' else ' (neutral)'}" for h, n, k in brand["colors"][:10]))
print("written", os.path.join(out, "brand.json"))
