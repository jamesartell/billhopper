"""An outline of a bill, taken from its own text, for bills that have no official summary yet.

It copies and shortens what the bill says. It does not interpret anything. The text comes from govinfo.gov, the
Government Publishing Office's site. An official summary replaces the outline as soon as there is one.
"""
import json, os, re, xml.etree.ElementTree as E

HOUSE, SENATE = ("ih", "rh", "rfh", "eh", "rds", "rfs", "rs", "es", "eas", "enr"), ("is", "rs", "rfs", "es", "rdh", "rfh", "rh", "eh", "enr")
VERSION = {"ih": "as introduced", "is": "as introduced", "rh": "as reported by committee", "rs": "as reported by committee", "eh": "as passed by the House", "rfs": "as passed by the House", "rds": "as passed by the House",
           "es": "as passed by the Senate", "rfh": "as passed by the Senate", "rdh": "as passed by the Senate", "ats": "as agreed to by the Senate", "ath": "as agreed to by the House", "enr": "as finally passed", "pcs": "as placed on the Senate calendar", "pch": "as placed on the House calendar"}

def versions(t, stage):
    """Text versions to try, the likeliest and newest first."""
    h = t[0] == "H"; first = "ih" if h else "is"
    if stage == 0: return [first, "pcs", "rh" if h else "rs"]
    if t in ("HRES", "SRES"): return ["eh", "ath", "rh", "ih"] if h else ["ats", "es", "rs", "is"]
    late = ["enr"] if stage in (3, 4, 5, 7) else []
    if stage == 1: return (["rh", "pcs"] if h else ["rs", "pcs"]) + [first]
    return late + (["eh", "rfs", "rds", "pcs", "rh"] if h else ["es", "rfh", "rdh", "rs", "pcs"]) + [first]

SKIP = {"quoted-block", "footnote", "graphic", "toc", "after-quoted-block", "header-in-text"}
def words(e, stop=()):
    """The words of one element, without quoted blocks of new law and without the parts named in `stop`."""
    if e is None: return ""
    out = [e.text or ""]
    for c in e:
        if c.tag in SKIP: out.append(" [new text] " if c.tag == "quoted-block" else " ")
        elif c.tag == "quote": out.append("\u201c" + words(c, stop) + "\u201d")
        elif c.tag not in stop and c.tag != "deleted-phrase": out.append(words(c, stop))
        out.append(c.tail or "")
    return re.sub(r"\s+", " ", "".join(out))

CITE = re.compile(r"\s*\((?:[^()]*\bU\.S\.C\.|[^()]*\bStat\.|Public Law|[^()]*\bCFR\b)[^()]*(?:\([^()]*\)[^()]*)*\)")
def neat(s):
    s = CITE.sub("", s); s = re.sub(r"\s+([,.;:)])", r"\1", re.sub(r"\s+", " ", s)).strip()
    return re.sub(r"\s*\[new text\]\s*[.;]?\s*", " ", s).strip()

ABBR = re.compile(r"(?:\b(?:[A-Z]|No|Sec|Dr|Mr|Mrs|Ms|Jr|Sr|St|Inc|Co|Corp|Ltd|Gen|Pub|Stat|Res|Con|Art|Fed|Reg|U\.S|D\.C|H\.R|e\.g|i\.e))\.$")
def clip(s, n=420):
    """The first sentence, or as much of it as fits."""
    for m in re.finditer(r"\.\u201d?(?=\s+[A-Z\u201c])", s):
        if not ABBR.search(s[:m.start() + 1]): s = s[:m.end()]; break
    if len(s) <= n: return s
    return re.sub(r"[\s,;:(\u2014-]+$", "", s[:n].rsplit(" ", 1)[0]) + " ..."

# Renumbering and punctuation, which every amendment has and no reader needs.
DRY = re.compile(r"(in (sub)?paragraph \\S+, )?by (redesignating|striking (the (period|semicolon|comma)|\u201c[;,.]?\\s*(and|or)?[;,.]?\u201d))", re.I)
UNITS = ("subsection", "paragraph", "subparagraph", "clause")
def opening(sec):
    """What a section says first: its own words, or those of its first part with any."""
    own = neat(words(sec.find("text")))
    parts = [c for c in sec if c.tag in UNITS]
    if not own and parts: return opening(parts[0])
    new = next((c for c in sec if c.tag == "quoted-block"), None)
    if new is not None and not parts:  # new wording for an older law: show how it begins
        first = next((w for w in (neat(words(t)) for t in new.iter("text")) if len(w) > 25), "")
        if first:
            say = f"\u201c{clip(first, 240)}\u201d"; cut = re.sub(r"\s*[\u2014:-]+$", "", own)
            return f"{cut}: {say}" if cut.endswith("as follows") else re.sub(r"\s*the following( new [a-z]+)*$", " new wording", cut) + f", which begins: {say}"
    if parts and re.search(r"[\u2014:-]$", own):  # the sentence carries on in a list, so bring its first points along
        pts = [neat(f"{words(p.find('header'))}".strip() and f"{words(p.find('header'))}: {opening(p)}" or opening(p)) for p in parts[:6]]; pts = [re.sub(r"(;| and| or|\.|;\s*(and|or))+$", "", p).strip() for p in pts if p]
        real = [p for p in pts if not DRY.match(p)]; pts = real or pts
        pts = [re.sub(r"\s*(the following( new [a-z]+)?|as follows)?:$", lambda m: " new wording" if m[1] else "", p) for p in pts]
        own = re.sub(r"[\u2014:-]+$", ":", own) + " " + "; ".join(pts[:3]) + ("; and more" if len(pts) > 3 or len(parts) > 6 else "") + "."; own = own.replace(".\u201d.", ".\u201d")
    return own

DULL = re.compile(r"^(in general|general|short title|definitions?|purposes?)$", re.I)
def end(s): return re.sub(r"\s*[:;,\u2014]$", "", s) + ("" if re.search(r"(\.|\.\.\.|[.?!]\u201d)$", s) else ".") if s else ""
def big(s): return s[:1].upper() + s[1:]
def section(sec):
    h = neat(words(sec.find("header"))).rstrip("."); low = h.lower()
    if re.match(r"(short titles?|table of contents|references?$)", low): return None
    if re.match(r"definitions?\b", low): return [h, "Says what key terms mean in this bill.", []]
    if re.match(r"(congressional )?findings?\b", low): return [h, "Gives the reasons for the bill, as its authors see them.", []]
    subs = [neat(words(s.find("header"))).rstrip(".") for s in sec if s.tag == "subsection"]
    return [h, end(clip(opening(sec))), [s for s in subs if s and not DULL.match(s)][:12]]

def purpose(root):
    t = neat(words(root.find(".//official-title"))); t = re.sub(r",? and for other purposes\.?$", "", t).rstrip(".")
    if not t: return ""
    if re.match(r"To [a-z]", t): return f"Its stated purpose is t{t[1:]}."
    m = re.match(r"A bill to (.+)", t, re.I) or re.match(r"An act to (.+)", t, re.I)
    if m: return f"Its stated purpose is to {m[1]}."
    if re.match(r"(Making|Providing|Expressing|Recognizing|Supporting|Honoring|Congratulating|Condemning|Designating|Commemorating|Celebrating|Calling|Directing|Declaring|Electing|Proposing|Disapproving|Amending|Commending|Urging|Affirming|Requesting|Authorizing|Establishing|Encouraging|Remembering|Acknowledging|Raising|Relating|[A-Z][a-z]+ing)\b", t): return f"Its stated purpose is {t[0].lower()}{t[1:]}."
    return t + "."

MAX, READER = 60, 3  # raise READER after changing how bills are read, and every outline is made again
def outline(xml):
    root = E.fromstring(re.sub(r"<!DOCTYPE[^>]*(\[[^\]]*\])?>", "", re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)\w+;", " ", xml)))
    if root.tag not in ("bill", "resolution"): return None
    bodies = [b for b in root if b.tag in ("legis-body", "resolution-body")]; bodies = [b for b in bodies if b.get("changed") != "deleted"] or bodies
    if not bodies: return None
    if root.tag == "bill": bodies = bodies[-1:]
    out, more = [], 0
    def walk(e):
        nonlocal more
        for c in e:
            if c.tag == "section":
                s = section(c)
                if s and (s[0] or s[1]):
                    if len(out) < MAX: out.append(s)
                    else: more += 1
            elif c.tag in ("division", "title", "subtitle", "part", "chapter", "subchapter"):
                h = neat(words(c.find("header"))); n = neat(words(c.find("enum"))).rstrip(".")
                if h and len(out) < MAX: out.append([f"{c.tag.capitalize()} {n}: {h}".replace(" :", ":")])
                walk(c)
    for b in bodies: walk(b)
    while out and len(out[-1]) == 1: out.pop()
    # A bill with one bare section, or a resolution: its points are the outline.
    if len(out) == 1 and not out[0][0]:
        sec = next(c for b in bodies for c in b.iter("section")); parts = [c for c in sec.iter() if c.tag == "paragraph"] if root.tag == "resolution" else [c for c in sec if c.tag in UNITS]
        if len(parts) > 1: lead = re.sub(r"[\u2014:-]+$", "", clip(neat(words(sec.find("text"))))); out = [["", lead + ":" if lead else "", []]] + [["", end(big(re.sub(r"(;| and)+$", "", clip(opening(p))))), []] for p in parts[:20]]; more = max(0, len(parts) - 20)
    return {"s": purpose(root), "x": out, **({"m": more} if more else {})} if out or purpose(root) else None

def path(root, t, n): return os.path.join(root, "sum", f"{t}-{n // 100}.json")

def update(root, rows, cong, fetch, together, limit, today, say=print):
    """Outlines for bills with no official summary: those that have moved first, then the newest."""
    files = {}
    def shelf(t, n):
        p = path(root, t, n)
        if p not in files:
            try: files[p] = json.load(open(p, encoding="utf-8"))
            except FileNotFoundError: files[p] = {}
        return files[p]
    def due(r):
        old = shelf(r["t"], r["n"]).get(str(r["n"]))
        if not old: return True
        if "f" in old: return False
        if "x" in old: return old.get("g") != r["s"] or old.get("p") != READER
        # No text was found last time. Text of a new bill can take days, so look again for two months, at most every other day.
        return old.get("g") != r["s"] or (r.get("i", "") >= str(today.fromordinal(today.toordinal() - 60)) and old.get("no", "") < str(today.fromordinal(today.toordinal() - 1)))
    todo = sorted((r for r in rows if due(r)), key=lambda r: (r["s"] == 0, -int((r.get("i") or r["d"] or "0").replace("-", "") or 0), r["n"])); left = len(todo); todo = todo[:limit]
    bad = []
    def one(r):
        for v in versions(r["t"], r["s"]):
            k = f"BILLS-{cong}{r['t'].lower()}{r['n']}{v}"
            try:
                x = fetch(f"https://www.govinfo.gov/content/pkg/{k}/xml/{k}.xml")
                if not x or "<legis-body" not in x and "<resolution-body" not in x: continue
                o = outline(x)
                if o: return {"o": VERSION.get(v, ""), "g": r["s"], "p": READER, **o}
            except Exception as e:
                bad.append(k)
                if len(bad) < 9: say(f"Skipped the text of {k} ({type(e).__name__})")
                return None
        return {"no": str(today), "g": r["s"]}
    got = none = 0; say(f"{left} bills to read")
    for r, o in zip(todo, together(one, todo)):
        if not o: continue
        shelf(r["t"], r["n"])[str(r["n"])] = o; got += "x" in o; none += "no" in o
    os.makedirs(os.path.join(root, "sum"), exist_ok=True)
    for p, d in files.items():
        if d:
            with open(p, "w", encoding="utf-8") as f: f.write("{\n" + ",\n".join(f'"{k}":{json.dumps(d[k], ensure_ascii=False, separators=(",", ":"))}' for k in sorted(d, key=int)) + "\n}\n")
    say(f"{cong}: outlined {got} bills, {none} have no text yet, {max(0, left - limit)} left for later runs")
