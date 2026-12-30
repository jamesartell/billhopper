"""Official bill summaries, written by the Congressional Research Service and read through the Congress.gov API.

Each bill keeps its newest summary: the first sentence or two as a short answer, and the whole thing for depth.
They are saved a hundred bills to a file in data/sum/, so a page loads only the one it needs.
"""
import json, os, re
from html import escape, unescape
from html.parser import HTMLParser

KEEP = {"p": "p", "div": "p", "ul": "ul", "ol": "ol", "li": "li", "b": "b", "strong": "b", "i": "i", "em": "i", "h1": "b", "h2": "b", "h3": "b", "h4": "b"}

class _Clean(HTMLParser):
    """Keeps paragraphs, lists, bold and italics. Everything else, links and styling included, becomes plain text."""
    def __init__(self): super().__init__(convert_charrefs=True); self.out = []; self.open = []; self.skip = 0
    def handle_starttag(self, t, a):
        if t in ("script", "style"): self.skip += 1
        if t == "br": self.out.append(" ")
        k = KEEP.get(t)
        if not k: return
        if k == "p" and "li" in self.open: self.out.append(" "); return
        if k in ("p", "ul", "ol"):
            while self.open and self.open[-1] in ("p", "b", "i"): self.out.append(f"</{self.open.pop()}>")
        self.out.append(f"<{k}>"); self.open.append(k)
    def handle_endtag(self, t):
        if t in ("script", "style"): self.skip = max(0, self.skip - 1)
        k = KEEP.get(t)
        if k not in self.open or (k == "p" and "li" in self.open): return
        while self.open:
            x = self.open.pop(); self.out.append(f"</{x}>")
            if x == k: break
    def handle_data(self, d):
        if not self.skip: self.out.append(escape(d.replace("\u00a0", " "), quote=False))

def tidy(html):
    p = _Clean(); p.feed(html); p.close(); s = "".join(p.out) + "".join(f"</{x}>" for x in reversed(p.open))
    s = re.sub(r"\s+", " ", s); s = re.sub(r"<(p|b|i|li)>\s*</\1>", "", s); s = re.sub(r"\s*(</?(?:p|ul|ol|li)>)\s*", r"\1", s)
    out, at = [], 0  # words outside any paragraph or list get a paragraph of their own
    for m in re.finditer(r"<(p|ul|ol)>", s):
        if m.start() < at: continue
        loose = s[at:m.start()].strip(); out += [f"<p>{loose}</p>"] if loose else []; depth, end = 0, len(s)
        for n in re.finditer(rf"<(/?){m[1]}>", s[m.start():]):
            depth += -1 if n[1] else 1
            if not depth: end = m.start() + n.end(); break
        out.append(s[m.start():end]); at = end
    loose = s[at:].strip(); return "".join(out + ([f"<p>{loose}</p>"] if loose else []))

words = lambda h: re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?[bi]>", "", h)))).replace(" .", ".").replace(" ,", ",").strip()
DOTS = re.compile(r"(?:\b(?:[A-Z]|U\.S|D\.C|H\.R|S|H|No|Nos|Sec|Secs|Dr|Mr|Mrs|Ms|Jr|Sr|St|Inc|Co|Corp|Ltd|vs|v|Gen|Lt|Col|Sen|Rep|Pub|Stat|Res|Con|Art|Fed|Reg|e\.g|i\.e|etc|Jan|Feb|Aug|Sept|Oct|Nov|Dec))\.$")
def sentences(t):
    out, at = [], 0
    for m in re.finditer(r"[.!?][\"”)]?\s+(?=[\"“(]?[A-Z0-9])", t):
        if DOTS.search(t[at:m.start() + 1]) or t.count("(", at, m.end()) > t.count(")", at, m.end()): continue
        out.append(t[at:m.end()].strip()); at = m.end()
    return out + [t[at:].strip()] if t[at:].strip() else out

NOTE = re.compile(r"^(\[?\(?\s*)?(The following (analysis|summary) |This (analysis|summary) (is|reflects|covers)|\(?(This measure|This bill) has not been amended)", re.I)
def make(raw):
    """The short answer and the full summary from one official text, or None when there is nothing in it."""
    s = tidy(raw); s = re.sub(r"^<p><b>[^<]{0,400}</b></p>", "", s) or s; s = re.sub(r"^<p><b>[^<]{0,400}</b>\s*(?=\S)(?!</p>)", "<p>", s)
    ps = [(words(h), bool(re.fullmatch(r"\s*(<b>[^<]*</b>\s*)+", h))) for h in re.findall(r"<(?:p|li)>(.*?)(?=</p>|</li>|<ul>|<ol>)", s)]; ps = [p for p in ps if p[0]]
    lead = next((w for w, head in ps if len(w) > 25 and not head and not NOTE.match(w)), ps[0][0] if ps else ""); lead = re.sub(r"^\(Sec(tion|s)?\.? [^)]{1,30}\)\s*", "", lead)
    if not lead: return None
    short = ""
    for x in sentences(lead):
        if short and len(short) + len(x) > 340: break
        short = f"{short} {x}".strip()
    # A lead that ends in a colon introduces a list, so its first points come along.
    if short.endswith(":") or (len(short) == len(lead) and re.search(r"\b(would|to|must|by|that)$", short)):
        pts = [words(x) for x in re.findall(r"<li>(.*?)(?=</li>|<ul>|<ol>)", s)][:3]; short = f"{short} {'; '.join(p.rstrip(';,. ').removesuffix(' and').rstrip(',;') for p in pts)}." if pts else short
    return {"s": short if len(short) <= 700 else short[:680].rsplit(" ", 1)[0] + " ...", "f": s}

def path(root, t, n): return os.path.join(root, "sum", f"{t}-{n // 100}.json")

def update(root, items):
    """Merges official summaries into the files, newest version of each bill winning. Returns how many bills changed."""
    best = {}
    for x in items:
        b = x.get("bill") or {}; t, n = b.get("type"), str(b.get("number") or "")
        if not t or not n.isdigit() or not x.get("text"): continue
        k, rank = (t.upper(), int(n)), (x.get("actionDate") or "", x.get("lastSummaryUpdateDate") or x.get("updateDate") or "")
        if k not in best or rank >= best[k][0]: best[k] = (rank, x)
    files, changed = {}, 0
    for (t, n), (rank, x) in best.items():
        try: m = make(x["text"])
        except Exception as e: print(f"Skipped the summary of {t} {n} ({type(e).__name__})"); continue
        if not m: continue
        p = path(root, t, n)
        if p not in files:
            try: files[p] = json.load(open(p, encoding="utf-8"))
            except FileNotFoundError: files[p] = {}
        old = files[p].get(str(n)); new = {"d": rank[0], "v": x.get("actionDesc") or "", **m}
        if old != new and (not old or "f" not in old or new["d"] >= old["d"]): files[p][str(n)] = new; changed += 1
    os.makedirs(os.path.join(root, "sum"), exist_ok=True)
    for p, rows in files.items():
        with open(p, "w", encoding="utf-8") as f: f.write("{\n" + ",\n".join(f'"{k}":{json.dumps(rows[k], ensure_ascii=False, separators=(",", ":"))}' for k in sorted(rows, key=int)) + "\n}\n")
    return changed
