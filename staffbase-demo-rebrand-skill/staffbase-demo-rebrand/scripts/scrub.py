"""Rule-based brand scrubber for text leaves (post locales, pages, Page Designer docs, emails, group names).

Rules live in a JSON file so the script never needs editing and never scrubs with another customer's words by accident:

    export REBRAND_RULES=~/demo-mocks/<slug>/rules.json        # see templates/rules.example.json

    {"rules": [["Old Health (?:&amp;|&) Services", "New Health"], ["Old Health", "New Health"], ["Old", "New"]],
     "bad":   "old-brand|old-audience-word|old-city|other-previous-customers|staffbase|demo"}

Rules are regex pairs applied top to bottom, so put the LONGEST and most specific first. ESCAPE regex characters (| . ( ) + * ?):
an unescaped "|" matches every space. The loader refuses rules that match an empty string, a space or a single letter. After ANY edit
to rules.json re-run the dry run and read it before --go. `bad` is the leftover check:
anything matching it after scrubbing is a leftover. Include every PREVIOUS customer, their cities, and words that must
never reach the new customer's demo (vendor name, "demo", "illustrative", codenames).

    from scrub import fix, walk, BAD
    new = walk(doc, lambda path, s: s if s.startswith('http') else fix(s))
    assert not BAD.search(json.dumps(new))

Set REBRAND_ALLOW_EMPTY=1 to import with no rules (only for read-only tools). walk() visits string VALUES only, never keys;
you decide per path what to leave alone (URLs, ids, hex colours).
"""
import json, os, re, sys


def _load():
    p = os.environ.get("REBRAND_RULES")
    if not p:
        return [], None
    d = json.load(open(os.path.expanduser(p)))
    rules = [(a, b) for a, b in d["rules"]]
    # Rules are REGEXES. An unescaped "|" or "." makes a rule match every space or character and silently garbles every string
    # (this wrote " | Teams" between all words of 15 emails once). Refuse rules that match trivial probe strings.
    for pat, _ in rules:
        rx = re.compile(pat)
        hit = [x for x in ("", " ", "a", "a b", "1", "-", ".") if rx.search(x)]
        if hit:
            raise SystemExit(f"rules.json: pattern {pat!r} matches {hit!r} and would rewrite everything. Escape regex characters (| . ( ) [ ] + * ?) with a backslash.")
        # a SHORT pattern (<= 16 chars) that starts with a function word and no \b matches inside longer words: "a the X" -> "the X" turned
        # "via the X" into "vithe X", and "a X" -> "an X" turned "via X" into "vian X". Anchor those rules with \b.
        if len(pat) <= 16 and re.match(r"(?i)(a|an|to|in|of|the|on|at|for|by) ", pat):
            raise SystemExit(f"rules.json: pattern {pat!r} starts with a short word and no \\b, so it also matches inside longer words "
                             f"('via the X' -> 'vithe X'). Write it as {chr(92)+'b'+pat!r}.")
    return rules, d.get("bad")


RULES, _BAD = _load()
if not RULES and not os.environ.get("REBRAND_ALLOW_EMPTY"):
    raise SystemExit("scrub.py: set REBRAND_RULES=<rules.json> (see templates/rules.example.json), "
                     "or REBRAND_ALLOW_EMPTY=1 for read-only use")
COMP = [(re.compile(p), r) for p, r in RULES]
BAD = re.compile(_BAD or r"(?!x)x", re.I)


def fix(s):
    for rx, r in COMP:
        s = rx.sub(r, s)
    return s


def walk(o, fn, path=""):
    """Rebuild o with fn(path, string) applied to every string value. Lists and dicts are copied."""
    if isinstance(o, dict):
        return {k: walk(v, fn, path + "/" + k) for k, v in o.items()}
    if isinstance(o, list):
        return [walk(v, fn, path + f"[{i}]") for i, v in enumerate(o)]
    if isinstance(o, str):
        return fn(path, o)
    return o


_URL = re.compile(r"https?://[^\s\"'<>)]+")


def strings(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)
    elif isinstance(o, str):
        yield o


def leftovers(obj, pattern=None):
    """Sorted old-brand words still present in the string leaves of obj. URLs are blanked first: the instance's own host
    (e.g. *.staffbase.rocks) would otherwise match a "staffbase" entry in the pattern and flag every link."""
    pat = pattern or BAD
    if pat.pattern == "(?!x)x":
        return []
    return sorted({m.group(0).lower() for t in strings(obj) for m in pat.finditer(_URL.sub(" ", t))})


def leaf_changes(old, new):
    """Yield (path, before, after) for every string leaf that differs between two identically shaped docs."""
    if isinstance(old, dict) and isinstance(new, dict):
        for k in old:
            yield from leaf_changes(old[k], new.get(k))
    elif isinstance(old, list) and isinstance(new, list):
        for a, b in zip(old, new):
            yield from leaf_changes(a, b)
    elif isinstance(old, str) and isinstance(new, str) and old != new:
        yield (old, new)


if __name__ == "__main__":
    for line in sys.stdin:
        print(fix(line.rstrip("\n")))
