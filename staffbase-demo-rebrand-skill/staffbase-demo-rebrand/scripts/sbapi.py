"""Tiny Staffbase API client for demo-instance work. Standard library plus the curl binary.

Config (environment, nothing is hardcoded):
  SB_HOST        e.g. https://sbd-dm-abc.staffbase.rocks   (required)
  SB_TOKEN_FILE  path to a file holding the API token (default ./.sbtoken). chmod 600 it.
  SB_EXPECT      slug or part of the branch name you mean to change (e.g. abc or "SE Demo Env"). The token, not SB_HOST,
                 decides which instance the API answers for: with SB_EXPECT set, preflight FAILS and every write is refused
                 when GET /api/branch is a different instance. Always set it.

The token is passed to curl on stdin (-K -), so it never shows up in `ps` or in output.
Never print the token, never write it into a script, a skill or a memory note.

Usage from another script:
    import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from sbapi import call, paged, upload_media
    code, body = call('GET', '/api/posts/<id>')
    users = paged('/api/users')              # follows limit/offset until `total`
"""
import json, os, re, html, subprocess, sys

HOST = os.environ.get("SB_HOST", "").rstrip("/")
TOKEN_FILE = os.environ.get("SB_TOKEN_FILE", ".sbtoken")


def _token():
    try:
        return open(os.path.expanduser(TOKEN_FILE)).read().strip()
    except OSError:
        raise SystemExit(f"No token file at {TOKEN_FILE}. Ask the user for an API token and save it there (chmod 600).")


def _need_host():
    if not HOST:
        raise SystemExit("Set SB_HOST, e.g. export SB_HOST=https://your-instance.staffbase.rocks")


_VERIFIED = False


def branch_matches(branch, expect):
    """True when `expect` (part of the slug or of the branch name, case-insensitive) matches the branch the token belongs to."""
    e = (expect or "").strip().lower()
    return bool(e) and isinstance(branch, dict) and (e in str(branch.get("slug", "")).lower() or e in str(branch.get("name", "")).lower())


def _guard():
    """The API answers for the branch the TOKEN belongs to, whatever SB_HOST says (a BankCo token on the abc host returned
    BankCo's data, and preflight 'passed'). When SB_EXPECT is set (a slug or part of the branch name) refuse the first write
    unless /api/branch matches it."""
    global _VERIFIED
    expect = os.environ.get("SB_EXPECT", "").strip()
    if _VERIFIED or not expect:
        return
    cfg = f'header = "Authorization: Basic {_token()}"\n'
    out = subprocess.run(["curl", "-sS", "-K", "-", "-H", "Accept: application/json", HOST + "/api/branch"], input=cfg, capture_output=True, text=True).stdout
    try:
        b = json.loads(out)
    except Exception:
        b = None
    if not branch_matches(b, expect):
        got = f"{b.get('name')!r} (slug {b.get('slug')})" if isinstance(b, dict) else "no valid answer (401, wrong host or token?)"
        raise SystemExit(f"REFUSING TO WRITE: SB_EXPECT={expect!r} but this token belongs to {got}. The token decides the instance, not SB_HOST. "
                         "Use a token created on the right instance.")
    _VERIFIED = True


def _curl(args):
    if "-X" in args and args[args.index("-X") + 1].upper() != "GET":
        _guard()
    cfg = f'header = "Authorization: Basic {_token()}"\n'
    return subprocess.run(["curl", "-sS", "-K", "-"] + args, input=cfg, capture_output=True, text=True).stdout


def call(method, path, body=None, content_type="application/json", accept="application/json"):
    """Return (http_status, parsed_json_or_text_or_None)."""
    _need_host()
    args = ["-X", method, HOST + path, "-H", f"Accept: {accept}", "-w", "\n%{http_code}"]
    if body is not None:
        data = body if isinstance(body, str) else json.dumps(body)
        args += ["-H", f"Content-Type: {content_type}", "--data", data]
    out = _curl(args)
    txt, _, code = out.rpartition("\n")
    try:
        j = json.loads(txt) if txt.strip() else None
    except Exception:
        j = txt
    return int(code or 0), j


def paged(path, key="data", limit=100):
    """GET a list endpoint that returns {data:[...], total:n} and follow offset paging."""
    off, res = 0, []
    sep = "&" if "?" in path else "?"
    while True:
        c, j = call("GET", f"{path}{sep}limit={limit}&offset={off}")
        if c != 200:
            raise SystemExit(f"{path} -> {c} {str(j)[:200]}")
        res += j.get(key) or []
        off += limit
        if off >= j.get("total", 0):
            break
    return res


def all_installations():
    """Global /api/installations PLUS the channels/pages that live only inside spaces (the global list misses those:
    a channel created inside a space shows only in /api/spaces/<id>/installations)."""
    inst = paged("/api/installations")
    seen = {i["id"] for i in inst}
    for sp in paged("/api/spaces"):
        c, j = call("GET", f"/api/spaces/{sp['id']}/installations")
        if c != 200:
            continue
        for i in (j.get("data") if isinstance(j, dict) else j) or []:
            if i.get("id") and i["id"] not in seen:
                inst.append(i)
                seen.add(i["id"])
    return inst


def upload_media(file_path):
    """POST /api/media multipart (field `file`). Media made this way is token-owned and does NOT appear in File Manager."""
    _need_host()
    out = _curl(["-X", "POST", HOST + "/api/media", "-H", "Accept: application/json",
                 "-F", f"file=@{file_path}", "-w", "\n%{http_code}"])
    txt, _, code = out.rpartition("\n")
    try:
        return int(code or 0), json.loads(txt)
    except Exception:
        return int(code or 0), txt


def list_emails(limit=100):
    """All Email Designer emails, drafts and sent. There is no GET list: it is POST /api/email-service/emails/search
    with a discriminator `type` ('draft' | 'sent') and a required `limit`. Returns [(kind, email_dict), ...]."""
    res = []
    for kind in ("draft", "sent"):
        c, j = call("POST", "/api/email-service/emails/search", {"type": kind, "limit": limit})
        if c != 200 or not isinstance(j, dict):
            print(f"[emails] search {kind} -> {c}", file=sys.stderr)
            continue
        if (j.get("next") or {}).get("id"):
            print(f"[emails] more than {limit} {kind} emails: paging by cursor is not implemented", file=sys.stderr)
        res += [(kind, e) for e in j.get("data", [])]
    return res


def words(h):
    return len(html.unescape(re.sub(r"<[^>]+>", " ", h or "")).split())


if __name__ == "__main__":
    # smoke test: python3 sbapi.py GET /api/branch
    if len(sys.argv) >= 3:
        c, j = call(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else None)
        s = json.dumps(j, indent=1)[:3000] if not isinstance(j, str) else j[:3000]
        print(c); print(re.sub(r'("apitoken"\s*:\s*")[^"]+', r'\1<redacted>', s))
