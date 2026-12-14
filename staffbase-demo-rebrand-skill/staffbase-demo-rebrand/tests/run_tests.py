#!/usr/bin/env python3
"""End-to-end test of every rebrand script against the in-memory mock (tests/mock_staffbase.py). Touches no real instance.

    python3 ~/.claude/skills/staffbase-demo-rebrand/tests/run_tests.py

Simulates a whole rebrand of a synthetic "Old Health" instance to "New Health": preflight, snapshot, leftover audit, posts (incl. a
channel that lives only inside a space), users, groups (conditional, image and system groups), structure, targeting, pages (HTML and
Page Designer, with the two-key publish guard), emails (logo swap, sent-email 409), idempotent post creation (and the approval-channel
Draft), theme PUT (vendor content type) and a final audit that must show only the known unfixable leftovers.
Exit 0 only if every check passes.
"""
import json, os, subprocess, sys, tempfile, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
SC = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, HERE)
import mock_staffbase as M

httpd, S = M.start(0)
port = httpd.server_address[1]
T = tempfile.mkdtemp(prefix="rebrand-test-")
tok = os.path.join(T, ".tok")
open(tok, "w").write("dGVzdDp0ZXN0")
os.chmod(tok, 0o600)
ENV = dict(os.environ, SB_HOST=f"http://127.0.0.1:{port}", SB_TOKEN_FILE=tok, REBRAND_RULES=os.path.join(T, "rules.json"), PYTHONDONTWRITEBYTECODE="1")
W = lambda name, obj: (open(os.path.join(T, name), "w").write(json.dumps(obj)), os.path.join(T, name))[1]
RULES = W("rules.json", {"rules": [["Old Health", "New Health"], ["Caregiver", "Team Member"], ["caregivers", "team members"], ["caregiver", "team member"], ["InsureCo", "New Health"]],
                         "bad": "old health|caregiver|insureco|127\\.0\\.0\\.1"})
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"   | {detail}"))


def run(script, *args):
    r = subprocess.run([sys.executable, "-I", os.path.join(SC, script), *args], capture_output=True, text=True, env=ENV, cwd=T)
    return r.returncode, r.stdout + r.stderr


def writes(mark):
    return [(m, p) for m, p, b, ct in S["log"][mark:] if m not in ("GET",) and not p.endswith("/search")]


oid = M.oid
P = {n: oid("a", n) for n in (1, 2, 3, 4)}
G = {n: oid("e", n) for n in (1, 2, 3, 4)}
CH = {n: oid("c", n) for n in (1, 2, 3, 4)}
# 1 preflight
c, o = run("preflight.py")
check("preflight passes", c == 0 and "Preflight passed" in o, o[-300:])
check("preflight sees the space-only channel", "1 of them only inside spaces" in o, o)
check("preflight warns when SB_EXPECT is not set (the token decides the instance, not SB_HOST)", "SB_EXPECT not set" in o, o)
# the token decides the instance: a BankCo token on the abc host answered with BankCo's data and preflight "passed"
r = subprocess.run([sys.executable, "-I", os.path.join(SC, "preflight.py")], capture_output=True, text=True, env=dict(ENV, SB_EXPECT="test-env"), cwd=T)
check("preflight accepts SB_EXPECT matching the slug", r.returncode == 0 and "SB_EXPECT not set" not in r.stdout, r.stdout[-300:])
r = subprocess.run([sys.executable, "-I", os.path.join(SC, "preflight.py")], capture_output=True, text=True, env=dict(ENV, SB_EXPECT="st-en"), cwd=T)
check("preflight accepts SB_EXPECT that is part of the slug (abc for sbd-dm-abc)", r.returncode == 0 and "WRONG INSTANCE" not in r.stdout, r.stdout[-300:])
r = subprocess.run([sys.executable, "-I", os.path.join(SC, "preflight.py")], capture_output=True, text=True, env=dict(ENV, SB_EXPECT="bankco"), cwd=T)
check("preflight FAILS on the wrong instance (SB_EXPECT does not match the token's branch)", r.returncode == 1 and "WRONG INSTANCE" in r.stdout, r.stdout[-300:])
mk = len(S["log"])
probe = ("import sys; sys.path.insert(0, %r); import sbapi; print(sbapi.call('POST', '/api/posts/x/publish', {}))" % SC)
r = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True, env=dict(ENV, SB_EXPECT="bankco"), cwd=T)
check("sbapi refuses a write on the wrong instance and sends nothing", r.returncode != 0 and "REFUSING TO WRITE" in (r.stdout + r.stderr) and not writes(mk), (r.stdout + r.stderr)[-300:])
r = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True, env=dict(ENV, SB_EXPECT="Test Env"), cwd=T)
check("sbapi allows the write when SB_EXPECT matches the name", "REFUSING" not in (r.stdout + r.stderr) and writes(mk), (r.stdout + r.stderr)[-300:])
# 2 snapshot
snap = os.path.join(T, "snap")
mk = len(S["log"])
c, o = run("snapshot.py", "--out", snap)
posts = json.load(open(f"{snap}/posts.json"))
check("snapshot includes posts from the space-only channel", {P[3]} <= {p["id"] for p in posts} and len(posts) == 4, [p["id"][-4:] for p in posts])
check("snapshot fetched Page Designer docs only for CONTENT_DOCUMENT pages", sum(1 for m, p, b, ct in S["log"][mk:] if p.startswith("/api/branch/pages/")) == 1)
check("snapshot saved drafts and sent emails", len([f for f in os.listdir(f"{snap}/emails") if f.startswith(("draft-", "sent-"))]) == 2)
check("snapshot is read-only", not writes(mk), writes(mk))
# 3 audit before
c, o = run("audit_leftovers.py", "--terms", "old health|caregiver|insureco", "--skip-media", "--show", "50")
check("audit finds leftovers (exit 1)", c == 1, o[-200:])
for surf in ("posts", "groups", "pages", "emails (content)", "installation titles"):
    check(f"audit reports surface: {surf}", f"== {surf}" in o)
check("audit sees the space-only channel's English post", f"{P[3][-6:]}/en_US" in o)
# 4 posts
OUT = W("out_S1.json", {P[1]: {"title": "Flu clinics at New Health", "teaser": "Walk-in flu shots for team members.", "content": "<p>Team members get flu shots.</p>"},
                        P[2]: {"title": "Winter weather", "teaser": "Roads.", "content": "<p>Roads and plans.</p>"},
                        P[3]: {"title": "Team member wellness", "teaser": "A wellness programme.", "content": "<p>New Health wellness.</p>"},
                        P[4]: {"title": "Message from New Health leaders", "teaser": "Our priorities.", "content": "<p>Dear team members.</p>",
                               "image_topic": "leadership", "fr_FR": {"title": "Message de la direction", "teaser": "Nos priorités.", "content": "<p>Chers employés.</p>"}}})
mk = len(S["log"])
c, o = run("apply_posts.py", "--posts", f"{snap}/posts.json", "--out", os.path.join(T, "out_S*.json"), "--shift-days", "1")
check("apply_posts dry run writes nothing", c == 0 and not writes(mk), o[-200:])
p2_before = [x for v in S["posts"].values() for x in v if x["id"] == P[2]][0]["published"]
p1_before = [x for v in S["posts"].values() for x in v if x["id"] == P[1]][0]["published"]
c, o = run("apply_posts.py", "--posts", f"{snap}/posts.json", "--out", os.path.join(T, "out_S*.json"), "--shift-days", "1", "--go")
get = lambda pid: [x for v in S["posts"].values() for x in v if x["id"] == pid][0]
check("apply_posts rewrote en_US, scrubbed de_DE", get(P[3])["contents"]["en_US"]["title"] == "Team member wellness" and "Old Health" not in json.dumps(get(P[3])["contents"]["de_DE"]), o[-300:])
check("apply_posts shifted an old post by a day", get(P[1])["published"] != p1_before)
check("apply_posts did NOT push a recent post into the future", get(P[2])["published"] == p2_before, (p2_before, get(P[2])["published"]))
check("apply_posts survives an approval channel that 400s on `published` (retries without it, text still written)", "fails 0" in o and "date kept" in o and get(P[4])["contents"]["en_US"]["title"] == "Message from New Health leaders", o[-300:])
check("apply_posts wrote the French locale", get(P[4])["contents"].get("fr_FR", {}).get("title") == "Message de la direction")
c, o = run("apply_posts.py", "--posts", f"{snap}/posts.json", "--out", os.path.join(T, "out_S*.json"), "--only", P[1][-6:], "--drop-locales", "de_DE", "--go")
check("apply_posts --only --drop-locales removed the old locale on that post only", "de_DE" not in get(P[1])["contents"] and "de_DE" in get(P[2])["contents"], o[-300:])
# image swap
mk = len(S["log"])
IP = W("image_plan.json", {P[1][-6:]: P[3][-6:], "ffffff": P[3][-6:]})
c, o = run("apply_images.py", IP)
check("apply_images stops on an unknown post (dry run)", c == 1 and "NOT FOUND" in o and not writes(mk), o[-200:])
c, o = run("apply_images.py", W("image_plan_ok.json", {P[1][-6:]: P[3][-6:]}), "--go")
check("apply_images copies the source post's image object", get(P[1])["contents"]["en_US"]["image"] == get(P[3])["contents"]["en_US"]["image"], o[-200:])
# 5 users
mk = len(S["log"])
U = W("users.json", {"users": [{"match": {"name": "Maria Alvarez"}, "set": {"location": "York, PA", "profile": {"grouptagregion": "york-hospital", "workertype": "frontline"}}},
                              {"match": {"short": oid("f", 2)[-6:]}, "set": {"position": "Senior Analyst"}, "role": "WeBranchReaderRole"}]})
c, o = run("apply_users.py", U)
check("apply_users dry run writes nothing", c == 0 and not writes(mk))
c, o = run("apply_users.py", U, "--go")
us = {u["firstName"]: u for u in S["users"]}
check("apply_users updated profile (merged) and role", us["Maria"]["profile"] == {"grouptagregion": "york-hospital", "workertype": "frontline"} and us["David"].get("branchRole") == "WeBranchReaderRole", o)
c, o = run("apply_users.py", W("users_bad.json", {"users": [{"match": {"name": "Nobody Here"}, "set": {"location": "x"}}]}), "--go")
check("apply_users reports unmatched users and exits 1", c == 1 and "NO MATCH" in o)
# 6 groups
GJ = W("groups.json", {"groups": [
    {"match": {"name": "Old Frontline"}, "name": "New Frontline", "conditions": [{"tags": ["profile:workertype:frontline"]}]},
    {"match": {"name": "Caregiver Stories"}, "name": "Team Member Stories"},
    {"match": {"id": G[3]}, "name": "Hacked Admin Group"},
    {"match": {"name": "Old Everyone"}, "name": "New Everyone", "description": "All of New Health."}]})
c, o = run("apply_groups.py", GJ, "--go")
check("apply_groups renamed the conditional group hidden from the list", S["groups"][G[1]]["name"] == "New Frontline", o)
check("apply_groups skipped the group with an image (would 400)", S["groups"][G[2]]["name"] == "Caregiver Stories" and "SKIPPED" in o)
check("apply_groups refused the system group", S["groups"][G[3]]["name"].startswith("__Admins") and "REFUSED" in o)
check("apply_groups renamed a plain group with description", S["groups"][G[4]]["name"] == "New Everyone" and S["groups"][G[4]]["config"]["localization"]["en_US"]["description"] == "All of New Health.")
# 7 structure
mk = len(S["log"])
ST = W("structure.json", {"installations": [
    {"match": {"title": "Old Health Today"}, "titles": {"en_US": "New Health Today", "de_DE": "New Health Heute"}},
    {"match": {"title": "Caregiver Stories Channel"}, "titles": {"en_US": "Team Member Stories", "de_DE": "Team-Mitglieder Geschichten"}},
    {"match": {"title": "All Old Health Employees"}, "titles": {"en_US": "Corporate Services Updates", "de_DE": "Corporate Services Updates"}}],
    "spaces": [{"match": {"name": "Old Health Montana"}, "name": "New Health York", "adminIDs": [oid("f", 1)]}]})
S["installations"][0]["config"]["localization"]["en_US"]["shortTitle"] = "Old Health News"   # menu label
c, o = run("apply_structure.py", ST, "--go")
check("apply_structure also renames the shortTitle (menu label) when one exists", S["installations"][0]["config"]["localization"]["en_US"]["shortTitle"] == "New Health Today", o[-300:])
space_inst = S["space_installs"][oid("5", 1)][0]
check("apply_structure renamed global and space-only channels in all given locales", S["installations"][0]["config"]["localization"]["de_DE"]["title"] == "New Health Heute" and space_inst["config"]["localization"]["en_US"]["title"] == "Team Member Stories", o)
check("apply_structure renamed the space", S["spaces"][0]["name"] == "New Health York" and S["spaces"][0]["adminIDs"] == [oid("f", 1)])
check("apply_structure uses POST for installations (PUT is 405)", not [1 for m, p in writes(mk) if m == "PUT" and p.startswith("/api/installations")])
c, o = run("apply_structure.py", W("structure_amb.json", {"installations": [{"match": {"title": "Leadership Updates"}, "titles": {"en_US": "Leadership News"}}]}), "--go")
check("apply_structure refuses an ambiguous title (news channel and email folder share it)", c != 0 and "AMBIGUOUS" in o and S["installations"][1]["config"]["localization"]["en_US"]["title"] == "Leadership Updates", o[-200:])
c, o = run("apply_structure.py", W("structure_amb2.json", {"installations": [{"match": {"title": "Leadership Updates", "plugin": "news"}, "titles": {"en_US": "Leadership Updates"}}]}), "--go")
check("apply_structure accepts it once plugin is given", c == 0, o[-200:])
c, o = run("apply_structure.py", W("structure_desc.json", {"installations": [{"match": {"short": CH[4][-6:]}, "descriptions": {"en_US": "New Health newsletters."}}]}), "--go")
check("apply_structure writes descriptions", S["installations"][2]["config"]["localization"]["en_US"].get("description") == "New Health newsletters.", o[-200:])
# 8 targeting
mk = len(S["log"])
TG = W("targeting.json", {"channels": [{"match": {"title": "New Health Today"}, "postLevelTargeting": True, "posts": [{"title_contains": "flu", "groups": [{"name": "New Frontline"}]}]}]})
c, o = run("apply_targeting.py", TG, "--go")
check("apply_targeting enabled post-level targeting and set the post audience", S["installations"][0]["postLevelTargetingEnabled"] is True and
      get(P[1]).get("typedAccessorIds") == {"groupIds": [G[1]], "branchAccess": False}, o)
mk = len(S["log"])
c, o = run("apply_targeting.py", W("targeting_bad.json", {"channels": [{"match": {"title": "New Health Today"}, "posts": [{"title_contains": "weather", "groups": [{"name": "No Such Group"}]}]}]}), "--go")
check("apply_targeting aborts on an unknown group instead of widening the audience", c != 0 and "weather" not in str(get(P[2]).get("typedAccessorIds")), o[-200:])
# 9 pages
mk = len(S["log"])
stage = os.path.join(T, "stage")
c, o = run("apply_pages.py", "--stage-dir", stage, "--diff-md", os.path.join(T, "STAGED.md"))
check("apply_pages stages and diffs without writing", c == 0 and not writes(mk) and "- " in open(os.path.join(T, "STAGED.md")).read(), o[-200:])
c, o = run("apply_pages.py", "--stage-dir", stage, "--go")
check("apply_pages --go refuses without --confirmed", c != 0 and not writes(mk))
c, o = run("apply_pages.py", "--stage-dir", stage, "--go", "--confirmed")
html = S["pages"][0]["contents"]["en_US"]
dsg = S["designer"][oid("d", 3)]["contentDocuments"]["en_US"]
check("apply_pages published the HTML page (text scrubbed, link kept)", "New Health" in html["content"] and "oldhealth.example/x" in html["content"], html)
check("apply_pages published the Page Designer page (text yes; src and colour untouched)", dsg["title"] == "New Health Home" and "New Health" in dsg["content"]["blocks"]["b1"]["text"]
      and dsg["content"]["blocks"]["b1"]["src"] == "https://oldhealth.example/logo.png" and dsg["content"]["blocks"]["b1"]["color"] == "#0c2e6e", dsg)
check("apply_pages saved originals before writing", len(os.listdir(os.path.join(stage, "_orig"))) == 2)
# a page whose only change is dropping an old locale: a body of only nulls is a 400 on the real API, so en_US must travel with it
S["pages"][1]["contents"]["de_DE"] = {"title": "IT-Hilfe", "content": "<p>Rufen Sie den Desk an.</p>"}
c, o = run("apply_pages.py", "--stage-dir", stage, "--only", oid("d", 2)[-6:], "--drop-locales", "de_DE", "--go", "--confirmed")
check("apply_pages drops a locale on a page with no other change (en_US carried, no 400)", c == 0 and "PUT 200" in o and "de_DE" not in S["pages"][1]["contents"]
      and S["pages"][1]["contents"]["en_US"]["title"] == "IT help", o[-300:])
# 10 emails
own = f"http://127.0.0.1:{port}/openlink/content/news/article/1"
S["emails"][oid("2", 1)]["contents"]["contents"][0]["content"]["columns"][0]["columnItems"].append(
    {"type": "IMAGE", "content": {"mediumId": "", "src": f"http://127.0.0.1:{port}/img.png", "alt": "story", "href": own}})
HEX = W("hex.json", {"#0c2e6e": "#003c72"})
c, o = run("apply_emails.py", "--logo-media", oid("1", 2), "--logo-alt", "New Health", "--old-logo-media", oid("1", 1), "--hex-map", HEX, "--extra-bad", "sun ?life|oldhealth",
           "--backup-dir", os.path.join(T, "bk"), "--thumb", "--go")
d = S["emails"][oid("2", 1)]
dj = json.dumps(d["contents"])
check("apply_emails: draft logo swapped, alt set, brand link reset", "ext-new-logo" in dj and '"alt": "New Health"' in dj and "oldhealth.example" not in dj, o[-400:])
check("apply_emails: links to the instance's own host are left alone and not reported as leftovers", own in dj and "leftover ['127" not in o, o[-300:])
check("apply_emails: draft text scrubbed and colours mapped", "Old Health" not in dj and "#003c72" in dj and "#0c2e6e" not in dj)
check("apply_emails: draft retitled", d["meta"]["title"] == "New Health Today: Weekly Team Member Digest", d["meta"])
sent = S["emails"][oid("2", 2)]
check("apply_emails: sent email contents rewritten, title left (409 handled)", "Old Health" not in json.dumps(sent["contents"]) and sent["meta"]["title"] == "Old Health Review" and "SKIPPED" in o, o[-300:])
t = S["templates"][oid("3", 1)]
check("apply_emails: template renamed and InsureCo logo fixed", t["meta"]["name"] == "Weekly Team Member Digest" and "insureco" not in json.dumps(t["contents"]).lower() and "InsureCo" not in json.dumps(t["contents"]), t)
check("apply_emails: backups written (3 originals plus their meta files)", len([f for f in os.listdir(os.path.join(T, "bk")) if not f.endswith(".meta.json")]) == 3 and len(os.listdir(os.path.join(T, "bk"))) == 6)
# 10b backups are never overwritten, restore undoes the run
bk = os.path.join(T, "bk")
orig = json.load(open(os.path.join(bk, f"draft-{oid('2', 1)}.json")))
check("apply_emails kept the FIRST original (it still has the old logo and brand)", "Old Health" in json.dumps(orig) and os.path.exists(os.path.join(bk, f"draft-{oid('2', 1)}.meta.json")))
c, o = run("restore_emails.py", "--backup-dir", bk, "--go")
d2 = S["emails"][oid("2", 1)]
check("restore_emails puts the draft's content and title back", "Old Health" in json.dumps(d2["contents"]) and d2["meta"]["title"] == "Old Health Today: Weekly Caregiver Digest", (c, o[-200:], d2["meta"]))
check("restore_emails restores the sent email's content and the template name", "Old Health" in json.dumps(S["emails"][oid("2", 2)]["contents"]) and S["templates"][oid("3", 1)]["meta"]["name"] == "Weekly Caregiver Digest", o[-200:])
c, o = run("apply_emails.py", "--logo-media", oid("1", 2), "--logo-alt", "New Health", "--old-logo-media", oid("1", 1), "--hex-map", HEX, "--extra-bad", "sun ?life|oldhealth", "--backup-dir", bk, "--thumb", "--go")
# rule linter
bad_rules = W("bad_rules.json", {"rules": [["Old Health", "New Health"], [" | Demo | Slack", " | Teams"]], "bad": "x"})
r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {SC!r}); import scrub"], capture_output=True, text=True, env=dict(ENV, REBRAND_RULES=bad_rules))
check("rule linter refuses an unescaped | (matches every space)", r.returncode != 0 and "would rewrite everything" in (r.stdout + r.stderr), r.stderr[-200:])
short_rules = W("short_rules.json", {"rules": [["a the New Health", "the New Health"]], "bad": "x"})
r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {SC!r}); import scrub"], capture_output=True, text=True, env=dict(ENV, REBRAND_RULES=short_rules))
check("rule linter refuses a short article rule without \\b ('via the X' became 'vithe X')", r.returncode != 0 and "no \\b" in (r.stdout + r.stderr), r.stderr[-200:])
ok_rules = W("ok_rules.json", {"rules": [["\\ba the New Health", "the New Health"]], "bad": "x"})
r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {SC!r}); import scrub; assert scrub.fix('via the New Health app') == 'via the New Health app'"], capture_output=True, text=True, env=dict(ENV, REBRAND_RULES=ok_rules))
check("a \\b-anchored article rule loads and leaves 'via the X' alone", r.returncode == 0, r.stderr[-200:])
# 11 create posts
future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:00Z")
CP = W("posts_new.json", {"channel": {"title": "New Health Today"}, "image_from": P[1][-6:], "posts": [
    {"published": "2026-12-01T20:10:00Z", "title": "Flu clinic locations", "teaser": "Where to go.", "content": "<p>Go.</p>"},
    {"published": future, "title": "Future dated", "teaser": "Capped.", "content": "<p>Soon.</p>"}]})
c, o = run("create_posts.py", CP, "--go")
titles = [p["contents"]["en_US"]["title"] for p in S["posts"][CH[1]]]
check("create_posts created both posts", "Flu clinic locations" in titles and "Future dated" in titles, o)
fut = [p for p in S["posts"][CH[1]] if p["contents"]["en_US"]["title"] == "Future dated"][0]
check("create_posts capped a future date and sent no notifications", fut["published"] <= dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:59Z") and fut["notificationChannels"] == [], fut)
check("create_posts copied the image object", fut["contents"]["en_US"].get("image"))
n_before = len(S["posts"][CH[1]])
c, o = run("create_posts.py", CP, "--go")
check("create_posts is idempotent (second run creates nothing)", len(S["posts"][CH[1]]) == n_before and "SKIP (exists)" in o, o)
# 11b unpublished push drafts (the presenter presses Publish live): never published, audience set before push, readback
mk = len(S["log"])
DP = W("posts_draft.json", {"channel": {"title": "New Health Today"}, "image_from": P[1][-6:], "posts": [
    {"draft": True, "title": "Storm tonight", "teaser": "Slow down.", "content": "<p>Rain.</p>", "audience_groups": [{"name": "New Frontline"}], "push": True,
     "locales": {"es_MX": {"title": "Tormenta esta noche", "teaser": "Despacio.", "content": "<p>Lluvia.</p>"}}},
    {"draft": True, "title": "Holiday hours", "teaser": "Call us.", "content": "<p>Hours.</p>", "push": True},
    {"draft": True, "title": "Wrong audience", "teaser": "x", "content": "<p>x</p>", "audience_groups": [{"name": "No Such Group"}], "push": True}]})
c, o = run("create_posts.py", DP, "--go")
pd = lambda t: [x for x in S["posts"][CH[1]] if x["contents"]["en_US"]["title"] == t]
d1, d2 = (pd("Storm tonight") or [None])[0], (pd("Holiday hours") or [None])[0]
creates = [b for m, pth, b, ct in S["log"][mk:] if m == "POST" and "/posts" in pth]
check("create_posts draft: created with NO published and notificationChannels [] (cannot fire at creation)", d1 and d2 and all("published" not in b and b["notificationChannels"] == [] for b in creates), (creates, o[-300:]))
check("create_posts draft: audience set, then push, still unpublished", d1 and d1["published"] is None and d1["notificationChannels"] == ["push"] and d1["typedAccessorIds"] == {"groupIds": [G[1]], "branchAccess": False}, d1)
check("create_posts draft: no audience = everyone (branchAccess true); es_MX written", d2 and d2["typedAccessorIds"] == {"branchAccess": True} and d1["contents"]["es_MX"]["title"] == "Tormenta esta noche", (d2, o[-200:]))
check("create_posts draft: an unknown audience group skips the post (never widens it)", not pd("Wrong audience") and "UNKNOWN GROUP" in o, o[-300:])
RP = W("posts_replace.json", {"channel": {"title": "New Health Today"}, "posts": [{"replace": d1["id"][-6:], "title": "Rain tonight", "teaser": "Allow extra time.", "content": "<p>Heavy rain.</p>",
       "audience_groups": [{"name": "New Frontline"}], "push": True, "drop_locales": ["fr_FR"], "locales": {"es_MX": {"title": "Lluvia esta noche", "teaser": "Calcule tiempo extra.", "content": "<p>Lluvia fuerte.</p>"}}}]})
c, o = run("create_posts.py", RP, "--go")
check("create_posts replace: rewrites the draft in place (en + es_MX), still unpublished", d1["contents"]["en_US"]["title"] == "Rain tonight" and d1["contents"]["es_MX"]["title"] == "Lluvia esta noche" and d1["published"] is None, (d1, o[-300:]))
RP2 = W("posts_replace_pub.json", {"channel": {"title": "New Health Today"}, "posts": [{"replace": P[1][-6:], "title": "Hijack", "teaser": "x", "content": "<p>x</p>"}]})
c, o = run("create_posts.py", RP2, "--go")
check("create_posts replace REFUSES a published post", c != 0 and "REFUSED" in o and get(P[1])["contents"]["en_US"]["title"] != "Hijack", o[-200:])
c, o = run("create_posts.py", W("posts_appr.json", {"channel": {"title": "Leadership Updates", "plugin": "news"}, "posts": [{"published": "2026-12-01T20:10:00Z", "title": "Priorities", "teaser": "t", "content": "<p>x</p>"}]}), "--go")
dr = [p for p in S["posts"][CH[2]] if p["contents"]["en_US"]["title"] == "Priorities"][0]
check("create_posts reports an approval channel's Draft", dr["published"] is None and "Draft" in o, o)
# 12 theme
TC = W("theme_cfg.json", {"hex": {"#0c2e6e": "#003c72"}, "primary": {"background": "#003c72", "text": "#ffffff"}, "secondary": {"background": "#ffbe00", "text": "#282828"},
                          "logo": {"media_external_id": "ext-new-logo", "name": "logo.png"}, "ai_icon": {"media_external_id": "ext-new-logo", "name": "icon.png"},
                          "fonts": {"google_import": "@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600&display=swap');", "replace": {"'Inter'": "'Public Sans'"}}, "old_brand_words": ["Old Health"]})
c, o = run("theme_transform.py", "--theme-id", oid("4", 1), "--config", TC, "--now", os.path.join(T, "theme_now.json"), "--out", os.path.join(T, "theme_new.json"))
# first call fetches the theme (GET returns a list for /themes but object for /themes/<id>)
check("theme_transform dry run sends no PUT", c == 0 and "dry run" in o, o[-300:])
mk = len(S["log"])
c, o = run("theme_transform.py", "--theme-id", oid("4", 1), "--config", TC, "--now", os.path.join(T, "theme_now.json"), "--out", os.path.join(T, "theme_new.json"), "--go")
th = S["themes"][oid("4", 1)]
check("theme_transform puts the font import into safeCustomCss too (new-UX fonts load)", "fonts.googleapis.com" in th["desktopTheme"]["safeCustomCss"] and "Public Sans" in th["desktopTheme"]["safeCustomCss"] and "#003c72" in th["desktopTheme"]["safeCustomCss"], th["desktopTheme"]["safeCustomCss"])
check("theme_transform PUT accepted (vendor content type) and applied", c == 0 and th["globalTheme"]["buttons"][0]["backgroundColor"] == "#003c72" and "Public Sans" in th["desktopTheme"]["customCss"]
      and "#003c72" in th["desktopTheme"]["customCss"] and "ext-new-logo" in json.dumps(th["globalTheme"]["logo"]), o[-300:])
# 12b apply_emails --drop-locales: an old-language copy of a draft keeps the old brand (the rules only know English)
S["emails"][oid("2", 9)] = {"meta": {"id": oid("2", 9), "title": "Plain bilingual", "thumbnailUrl": "t"}, "kind": "draft",
                            "contents": {"contents": {"en_US": {"blocks": []}, "fr_FR": {"blocks": [{"x": "Bonjour"}]}}}}
mk = len(S["log"])
c, o = run("apply_emails.py", "--only", oid("2", 9)[-6:], "--drop-locales", "fr_FR", "--backup-dir", os.path.join(T, "bk2"), "--go")
put = [b for m, p, b, ct in S["log"][mk:] if m == "PUT" and p.endswith("/contents/pikasso")]
check("apply_emails --drop-locales sends localesToDelete and removes the locale from contents", put and put[0]["localesToDelete"] == ["fr_FR"] and "fr_FR" not in put[0]["contents"], (o[-300:], put))
S["emails"].pop(oid("2", 9))
# 13 audit after
c, o = run("audit_leftovers.py", "--terms", "old health|caregiver|insureco", "--skip-media")
surfaces = sorted(l[3:].split(":")[0] for l in o.splitlines() if l.startswith("== "))
check("final audit shows only the known unfixable leftovers (image group name, sent-email title)", surfaces == ["emails (title/name)", "groups"], (surfaces, o[-600:]))
# 14 make_assets.normalize_svg: a website logo shipped as a hidden sprite (a customer site: style="height:0;position:absolute;width:0") rendered blank,
# and a wide logo in qlmanage's square thumbnail was cropped. Extract the function (the script parses argv at import) and test it.
import re, shutil
src = open(os.path.join(SC, "make_assets.py")).read()
ns = {}
exec(re.search(r"def normalize_svg\(text\):.*?(?=\n\ndef render_svg)", src, re.S).group(0), ns)
hidden = ('<svg viewBox="0 0 278 54"\n  style="height:0;overflow:hidden;position:absolute;width:0;"\n  aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
          '<path d="M0 0h10v10z" fill="#005689"/></svg>')
fixed = ns["normalize_svg"](hidden)
check("normalize_svg drops the hidden-sprite style and keeps the artwork", "height:0" not in fixed and 'fill="#005689"' in fixed and 'aria-hidden="true"' in fixed, fixed)
check("normalize_svg wraps a wide logo in a square viewBox (no cropping)", 'viewBox="0 -112 278 278"' in fixed and 'width="1000" height="1000"' in fixed, fixed)
plain = '<svg width="40" height="20" viewBox="0 0 40 20"><rect width="40" height="20"/></svg>'
check("normalize_svg keeps a normal logo's art and squares its box", "<rect" in ns["normalize_svg"](plain) and 'viewBox="0 -10 40 40"' in ns["normalize_svg"](plain), ns["normalize_svg"](plain))
try:
    from PIL import Image
    have_pil = True
except ImportError:
    have_pil = False
if shutil.which("qlmanage") and have_pil:
    svg_in = os.path.join(T, "hidden-logo.svg")
    open(svg_in, "w").write('<svg viewBox="0 0 300 60" style="height:0;position:absolute;width:0" xmlns="http://www.w3.org/2000/svg">'
                            '<rect x="0" y="0" width="300" height="60" fill="#005689"/></svg>')
    c, o = run("make_assets.py", "--logo", svg_in, "--primary", "#005689", "--mode", "single", "--out", os.path.join(T, "assets_svg"))
    im = Image.open(os.path.join(T, "assets_svg", "logo-primary.png"))
    check("make_assets renders a hidden-sprite wide SVG to a full, uncropped logo (5:1)", c == 0 and 4.5 < im.width / im.height < 5.5, (c, im.size, o[-200:]))
# 15 audit_locales.py is read-only and answers "which language does who see" (users per locale, channels per locale)
mk = len(S["log"])
c, o = run("audit_locales.py", "--names")
check("audit_locales runs read-only and reports locales, users and channels", c == 0 and "availableLocales:" in o and "users by locale" in o and "channels (title locales" in o and not writes(mk), (c, o[-400:], writes(mk)))
c, o = run("audit_locales.py", "--locale", "zz_ZZ")
check("audit_locales --locale says plainly when no channel has that locale", c == 0 and "no channel has a post in zz_ZZ" in o, o[-300:])
# 16 the overview that a no-task call shows: three sections, every script and template named, and SKILL.md wired to it
SK = os.path.join(HERE, "..")
ov = open(os.path.join(SK, "references", "overview.md")).read()
skill_md = open(os.path.join(SK, "SKILL.md")).read()
scripts_all = sorted(f for f in os.listdir(SC) if f.endswith(".py"))
templates_all = sorted(f for f in os.listdir(os.path.join(SK, "templates")) if f.endswith(".example.json"))
missing = [f for f in scripts_all if f not in ov] + [f for f in templates_all if f.split(".")[0] not in ov]
check("overview.md has its three sections and names every script and template (add new ones there)",
      all(h in ov for h in ("## 1. What it is", "## 2. What it can do", "## 3. How to use it")) and not missing, missing)
check("SKILL.md shows the overview on a no-task call and states the real check count",
      "Called with no task" in skill_md and "references/overview.md" in skill_md and f"({len(results) + 1} checks" in skill_md,
      (f"({len(results) + 1} checks" in skill_md, "references/overview.md" in skill_md))
print(f"\n{sum(results)}/{len(results)} checks passed")
httpd.shutdown()
sys.exit(0 if all(results) else 1)
