#!/usr/bin/env python3
"""Re-theme a Staffbase theme JSON: palette, buttons, logo, Navigator (AI) icon, fonts, custom CSS colours.

Dry run first, then PUT:
    export SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken
    python3 theme_transform.py --theme-id <themeId> --config rebrand.json            # writes theme_new.json, prints a diff report
    python3 theme_transform.py --theme-id <themeId> --config rebrand.json --go       # PUT it

rebrand.json:
{
  "hex":   {"#0c2e6e": "#003c72", "...": "..."},        # every old colour -> new colour, lowercase 6-digit keys
  "primary":   {"background": "#003c72", "text": "#ffffff", "ghost": "#003c72"},
  "secondary": {"background": "#ffbe00", "text": "#282828", "ghost": "#282828"},
  "extra_colors": [{"title": "Spotlight Yellow", "color": "#FFBE00"}],
  "logo":  {"media_external_id": "<externalId of uploaded logo png>", "name": "logo-navy.png"},
  "ai_icon": {"media_external_id": "<externalId of square icon>", "name": "icon-square.png"},
  "fonts": {"google_import": "@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600;700&display=swap');",
            "replace": {"'Inter'": "'Public Sans'", "Poppins": "'Source Serif 4'"}},
  "text_replace": {"NewHealth": "POLICECO"},                  # old name -> new name in custom colour titles and the logo file name
  "old_brand_words": ["LegacyHealth", "MedTechCo"]           # reported as leftovers in titles / css
}
Get the current theme with: GET /api/theming/themes/<id>  (list: /api/theming/themes). Save it as theme_now.json first.
The PUT needs Content-Type: application/vnd.staffbase.theming.themes.theme+json (plain application/json is rejected). 204 = ok.
Media for the logo: upload with sbapi.upload_media(), then use the returned externalId in
{HOST}/api/media/secure/external/v2/image/upload/<externalId>.png  (and /t_preview/ for the small variant).
"""
import argparse, copy, json, os, re, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sbapi import call, HOST

ap = argparse.ArgumentParser()
ap.add_argument("--theme-id", required=True)
ap.add_argument("--config", required=True)
ap.add_argument("--now", default="theme_now.json")
ap.add_argument("--out", default="theme_new.json")
ap.add_argument("--go", action="store_true")
a = ap.parse_args()

cfg = json.load(open(a.config))
if not os.path.exists(a.now):
    c, j = call("GET", f"/api/theming/themes/{a.theme_id}")
    if c != 200:
        raise SystemExit(f"GET theme -> {c}")
    json.dump(j, open(a.now, "w"), indent=1)
j = json.load(open(a.now))
new = copy.deepcopy(j)
HEX = {k.lower(): v for k, v in cfg.get("hex", {}).items()}


def img(ext, t=False):
    return f"{HOST}/api/media/secure/external/v2/image/upload/{'t_preview/' if t else ''}{ext}.png"


def hexsub(s):
    return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: HEX.get(m.group(0).lower(), m.group(0)), s)


# --- global theme: custom colours, buttons, logo
g = new["globalTheme"]
for c in g.get("customColors", []):
    c["color"] = HEX.get(c["color"].lower(), c["color"]).upper()
for extra in cfg.get("extra_colors", []):
    g["customColors"].append({"color": extra["color"], "id": str(uuid.uuid4()), "title": extra["title"]})
for b in g.get("buttons", []):
    for k in ("backgroundColor", "ghostTextColor", "textColor"):  # every button (primary, secondary, danger ...) follows the palette map
        if isinstance(b.get(k), str):
            b[k] = HEX.get(b[k].lower(), b[k])
    for bid in ("primary", "secondary"):
        if b["id"] == bid and cfg.get(bid):
            p = cfg[bid]
            b.update(backgroundColor=p["background"], textColor=p["text"], ghostTextColor=p.get("ghost", p["background"]))
if cfg.get("logo"):
    L = cfg["logo"]
    g["logo"] = {"icon": {"url": img(L["media_external_id"], True)}, "name": L["name"], "original": {"url": img(L["media_external_id"])}}

TR = cfg.get("text_replace", {})
for c in g.get("customColors", []):
    for old, newv in TR.items():
        c["title"] = c["title"].replace(old, newv)
# --- desktop theme: component colours (json), Navigator icon, fonts, css
d = new["desktopTheme"]
comp = json.loads(hexsub(json.dumps(d["components"])))
if cfg.get("ai_icon") and "aiAssistant" in comp:
    I = cfg["ai_icon"]
    comp["aiAssistant"]["icon"].update({"icon": {"url": img(I["media_external_id"], True)}, "name": I["name"],
                                        "original": {"url": img(I["media_external_id"])}})
d["components"] = comp
fonts = cfg.get("fonts", {})
REPL = fonts.get("replace", {})


def css(s):
    s = hexsub(s)
    for old, newv in REPL.items():
        s = s.replace(old, newv)
    return s


d["customCss"] = css(d.get("customCss", ""))
if fonts.get("google_import") and fonts["google_import"] not in d["customCss"]:
    d["customCss"] = fonts["google_import"] + "\n" + d["customCss"]
d["safeCustomCss"] = css(d.get("safeCustomCss", ""))
if fonts.get("google_import") and d["safeCustomCss"].strip() and fonts["google_import"] not in d["safeCustomCss"]:
    # the new-UX intranet reads safeCustomCss: without the import the new font names never load (fallback fonts)
    d["safeCustomCss"] = fonts["google_import"] + "\n" + d["safeCustomCss"]
if "emailTheme" in new:
    new["emailTheme"] = json.loads(hexsub(json.dumps(new["emailTheme"])))


# --- report
def flat(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat(v, p + "/" + k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from flat(v, p + f"[{i}]")
    else:
        yield p, o


A, B = dict(flat(j)), dict(flat(new))
ch = [(k, A.get(k), B.get(k)) for k in sorted(set(A) | set(B)) if A.get(k) != B.get(k)]
print("changed leaves:", len(ch))
for k, x, y in ch:
    print(" ", k, "(css)" if "ustomCss" in k or "safeCustomCss" in k else f"{str(x)[:60]} -> {str(y)[:60]}")
words = cfg.get("old_brand_words", [])
if words:
    left = re.findall("(?i)" + "|".join(map(re.escape, words)), json.dumps(new))
    print("leftover old-brand words in new theme:", len(left), left[:6])
leftover_hex = sorted({h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", json.dumps(new))} & set(HEX))
print("old colours still present:", leftover_hex)
json.dump(new, open(a.out, "w"), indent=1)

if a.go:
    body = json.dumps({k: v for k, v in new.items() if k in ("desktopTheme", "emailTheme", "globalTheme", "name", "enabled")})
    c, r = call("PUT", f"/api/theming/themes/{a.theme_id}", body, content_type="application/vnd.staffbase.theming.themes.theme+json")
    print("PUT ->", c, str(r)[:300] if c >= 300 else "ok")
else:
    print("dry run: nothing sent (add --go to PUT)")
