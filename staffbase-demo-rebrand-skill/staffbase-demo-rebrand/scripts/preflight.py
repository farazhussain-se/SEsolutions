#!/usr/bin/env python3
"""Check everything a rebrand needs before touching anything. Read-only.

    export SB_HOST=https://<instance> SB_TOKEN_FILE=~/.sbtoken REBRAND_RULES=~/demo-mocks/<slug>/rules.json
    python3 preflight.py

Reports OK / WARN / FAIL for: python and curl, token file (mode 600), instance reachable and the token is an admin token
(branch, users, installations, themes, email search all answer 200), rules.json loads and compiles, optional tools (PIL for
graphics, ffmpeg for clips, qlmanage/rsvg-convert/cairosvg for SVG logos), and prints the instance name, size and how many
news channels live only inside spaces (the ones the global list misses). Exit 1 on any FAIL.
"""
import json, os, re, shutil, stat, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("REBRAND_ALLOW_EMPTY", "1")
import sbapi
from sbapi import call, paged

bad = 0


def show(level, msg):
    global bad
    print(f"{level:5} {msg}")
    if level == "FAIL":
        bad += 1


show("OK" if sys.version_info >= (3, 8) else "FAIL", f"python {sys.version.split()[0]}")
show("OK" if shutil.which("curl") else "FAIL", "curl on PATH (the API client shells out to it)")
tf = os.path.expanduser(sbapi.TOKEN_FILE)
if not os.path.exists(tf):
    show("FAIL", f"token file {sbapi.TOKEN_FILE} missing: ask the user for an admin API token, save it there, chmod 600")
else:
    mode = stat.S_IMODE(os.stat(tf).st_mode)
    show("OK" if mode & 0o077 == 0 else "WARN", f"token file {sbapi.TOKEN_FILE} mode {oct(mode)}" + ("" if mode & 0o077 == 0 else " (chmod 600 it)"))
if not sbapi.HOST:
    show("FAIL", "SB_HOST not set")
if sbapi.HOST and os.path.exists(tf):
    c, b = call("GET", "/api/branch")
    if c != 200:
        show("FAIL", f"GET /api/branch -> {c}: wrong host or token")
    else:
        expect = os.environ.get("SB_EXPECT", "").strip()
        if not expect:
            show("WARN", f"SB_EXPECT not set. The token decides the instance, not SB_HOST: this token belongs to {b.get('name')!r} "
                         f"(slug {b.get('slug')}). Set SB_EXPECT=<slug or part of the name you mean to change>.")
        elif not sbapi.branch_matches(b, expect):
            show("FAIL", f"WRONG INSTANCE: SB_EXPECT={expect!r} but the token belongs to {b.get('name')!r} (slug {b.get('slug')}), "
                         f"whatever SB_HOST says. Do not run anything: get a token created on the right instance.")
        show("OK", f"instance {b.get('name')!r} (slug {b.get('slug')})")
        for label, path in (("users", "/api/users?limit=1"), ("installations", "/api/installations?limit=1"),
                            ("themes", "/api/theming/themes")):
            c, j = call("GET", path)
            extra = f", total {j.get('total')}" if isinstance(j, dict) and "total" in j else ""
            show("OK" if c == 200 else "FAIL", f"GET {path.split('?')[0]} -> {c}{extra}")
        c, j = call("POST", "/api/email-service/emails/search", {"type": "draft", "limit": 1})
        show("OK" if c == 200 else "WARN", f"email search -> {c}" + (f", drafts {j.get('totalItems')}" if c == 200 else " (email service not enabled for this token?)"))
        try:
            inst = sbapi.all_installations()
            glob = {i["id"] for i in paged("/api/installations")}
            only = [i for i in inst if i["id"] not in glob and i.get("pluginID") == "news"]
            show("OK", f"{len(inst)} installations, {len([i for i in inst if i.get('pluginID') == 'news'])} news channels, "
                       f"{len(only)} of them only inside spaces (global list misses them)")
        except SystemExit as e:
            show("WARN", f"installation scan failed: {e}")
rp = os.environ.get("REBRAND_RULES")
if rp and os.path.exists(os.path.expanduser(rp)):
    try:
        d = json.load(open(os.path.expanduser(rp)))
        [re.compile(x[0]) for x in d["rules"]]
        re.compile(d.get("bad") or "x")
        show("OK", f"rules.json: {len(d['rules'])} rules, leftover pattern {'set' if d.get('bad') else 'MISSING'}")
        if not d.get("bad"):
            show("WARN", "rules.json has no \"bad\" pattern: the leftover checks will find nothing")
    except Exception as e:
        show("FAIL", f"rules.json invalid: {e}")
else:
    show("WARN", "REBRAND_RULES not set or file missing (needed by apply_posts/pages/emails and the leftover check)")
try:
    import PIL
    show("OK", f"PIL {PIL.__version__} (graphics and logo assets)")
except ImportError:
    show("WARN", "PIL missing: pip install pillow (make_assets.py, File Manager graphics)")
show("OK" if shutil.which("ffmpeg") else "WARN", "ffmpeg (optional, motion clips for File Manager)")
svg = [t for t in ("qlmanage", "rsvg-convert", "inkscape") if shutil.which(t)]
try:
    import cairosvg  # noqa
    svg.append("cairosvg")
except ImportError:
    pass
show("OK" if svg else "WARN", f"SVG renderer: {svg or 'none (give make_assets.py a PNG logo instead)'}")
print("\nPreflight", "FAILED" if bad else "passed")
sys.exit(1 if bad else 0)
