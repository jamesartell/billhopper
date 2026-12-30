#!/usr/bin/env python3
"""Refreshes site/data from public sources. Needs CONGRESS_API_KEY (free at https://api.congress.gov/sign-up/).

First run pulls every bill of the current Congress. Later runs pull only what changed.
When a new Congress begins, the old one moves to site/data/archive/<number>/ and keeps updating until April,
because the President can still sign its last bills in January.
"""
import http.client, json, os, re, shutil, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import alerts as N, approps as A, outlines as O, summaries as S, transform as T, week as W

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "data")
KEY = os.environ.get("CONGRESS_API_KEY", "")
OUTLINES = int(os.environ.get("OUTLINES_PER_RUN", "1500"))  # bills whose text is read for an outline
DETAILS = int(os.environ.get("DETAILS_PER_RUN", "3000"))  # sponsor lookups; the API allows 5,000 calls an hour
API, GH = "https://api.congress.gov/v3", "https://raw.githubusercontent.com/unitedstates/congress-legislators/main"
AGENCIES = sorted({a for s in A.SUBS for a in s[4]})
OWN = ["meta", "bills", "members", "committees", "votes", "positions", "voters"]

def fetch(url, tries=7):
    """Reads one address. Busy servers and dropped connections are tried again, waiting longer each time."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "billhopper"}), timeout=90) as r: return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            if e.code not in (429, 500, 502, 503, 504) or n == tries - 1: raise
            wait = 60 * (n + 1) if e.code == 429 else 5 * 2 ** n
        except (OSError, http.client.HTTPException):  # includes timeouts, resets and answers that stop halfway
            if n == tries - 1: raise
            wait = 5 * 2 ** n
        note(f"waiting {min(wait, 300)}s to ask {urllib.parse.urlsplit(url).netloc}{urllib.parse.urlsplit(url).path} again"); time.sleep(min(wait, 300))

def together(f, items):
    """Runs lookups six at a time and gives the answers in order. Congress.gov allows 5,000 an hour, which this stays under."""
    with ThreadPoolExecutor(6) as pool: yield from pool.map(f, items)
def note(t): print(f"{datetime.now():%H:%M:%S} {t}", flush=True)

missed = []
def soft(what, f, other):
    """For one record out of thousands: if it cannot be read, skip it and get it next time. Many in a row means something is really wrong."""
    try: got = f(); missed[:] = []; return got
    except Exception as e:
        missed.append(what); print(f"Skipped {what} ({type(e).__name__})")
        if len(missed) >= 8: raise
        return other

def api(path, **q):
    t = fetch(f"{API}/{path}?{urllib.parse.urlencode({'format': 'json', 'limit': 250, 'api_key': KEY, **q})}")
    return json.loads(t) if t else {}

def pages(path, field, **q):
    off = 0
    while True:
        got = api(path, offset=off, **q).get(field, []); yield from got; off += 250
        if off % 5000 == 0: note(f"{path}: {off} read")
        if len(got) < 250: return

def load(path, default):
    try:
        with open(os.path.join(OUT, path + ".json"), encoding="utf-8") as f: return json.load(f)
    except FileNotFoundError: return default

def save(path, rows): T.dump(os.path.join(OUT, path + ".json"), rows)
def save_obj(path, o):
    with open(os.path.join(OUT, path + ".json"), "w", encoding="utf-8") as f: json.dump(o, f)

def congress_on(d):
    """Congress and session in office on a date. A new Congress starts January 3 of odd years; its data is taken from January 4."""
    y = d.year if d >= date(d.year, 1, 4) else d.year - 1
    return (y - 1789) // 2 + 1, 1 if y % 2 else 2

def outline(cong, base, rows, limit):
    note("outlines")
    try: O.update(os.path.join(OUT, base), rows, cong, lambda u: fetch(u, 4), together, limit, date.today())
    except Exception as e: print(f"Outlines skipped this time ({type(e).__name__}: {e})")

def one_congress(cong, sess, base, boards, today):
    """Bills, votes and the appropriations boards for one Congress, saved under `base`."""
    first = 1787 + 2 * cong; meta = load(base + "meta", {})
    mem, com = load(base + "members", []), load(base + "committees", []); cm = T.Committees(com)
    rows = {(r["t"], r["n"]): r for r in load(base + "bills", [])}
    full = len(rows) < .95 * meta.get("total", 1e9); q = {"sort": "updateDate desc"}
    if not full: q = {"fromDateTime": (datetime.fromisoformat(meta["built"]) - timedelta(days=2)).strftime("%Y-%m-%dT00:00:00Z")}
    changed = []
    for b in pages(f"bill/{cong}", "bills", **q):
        k = (b["type"], int(b["number"])); rows[k] = T.bill_row(b, cm, rows.get(k)); changed.append(k)
    total = api(f"bill/{cong}", limit=1).get("pagination", {}).get("count", len(rows))
    todo = sorted((k for k in rows if "co" not in rows[k]), key=lambda k: -rows[k]["s"]) if full else list(dict.fromkeys(changed + [k for k, r in rows.items() if "co" not in r]))
    note(f"{cong}: {len(rows)} bills listed, looking up {min(len(todo), DETAILS)} of {len(todo)} that need details"); todo = todo[:DETAILS]
    for k, d in zip(todo, together(lambda k: soft(f"{k[0]} {k[1]}", lambda: api(f"bill/{cong}/{k[0].lower()}/{k[1]}").get("bill", {}), {}), todo)):
        if d: T.add_detail(rows[k], d)
    note("details done")
    # The first time, every summary of this Congress. After that, only those written or changed since the last run.
    note("summaries"); have = meta.get("sums") and os.path.isdir(os.path.join(OUT, base + "sum")); since = {"sort": "updateDate asc", "fromDateTime": q["fromDateTime"] if have and not full else f"{first}-01-03T00:00:00Z", "toDateTime": f"{date.today() + timedelta(days=1)}T00:00:00Z"}
    try: got = list(pages(f"summaries/{cong}", "summaries", **since)); print(f"{cong}: {len(got)} summaries read, {S.update(os.path.join(OUT, base), got)} bills changed"); have = True
    except Exception as e: have = False; print(f"Summaries skipped this time ({type(e).__name__})")
    for r in rows.values(): r.pop("sm", None)
    outline(cong, base, list(rows.values()), OUTLINES)
    first_save = lambda: save(base + "bills", sorted(rows.values(), key=lambda r: (r["d"], r["n"]), reverse=True))

    note("votes"); title = {f"{t}-{n}": r["h"] for (t, n), r in rows.items()}; vid = lambda ch, s, n: f"{ch}{s}-{n}"
    votes = {vid(v["ch"], v["s"], v["n"]): v for v in load(base + "votes", [])}; pos = {p["id"]: p for p in load(base + "positions", [])}; rolls = T.Rolls(load(base + "voters", []))
    lis = {m["lis"]: m["id"] for m in mem if m["lis"]}; lisroot = "https://www.senate.gov/legislative/LIS"
    for s in range(1, sess + 1):
        year = first + s - 1
        for v in pages(f"house-vote/{cong}/{s}", "houseRollCallVotes"):
            k = vid("H", s, v["rollCallNumber"])
            if k in pos: continue
            x = soft(f"House vote {v['rollCallNumber']}", lambda: fetch(f"https://clerk.house.gov/evs/{year}/roll{v['rollCallNumber']:03d}.xml"), None)
            if x: votes[k], who = T.house_roll(x, s); pos[k] = {"id": k, "p": rolls.pack("H", who)}
        menu = fetch(f"{lisroot}/roll_call_lists/vote_menu_{cong}_{s}.xml")
        for v in T.senate_menu(menu, year, s) if menu and "<vote_summary" in menu else []:
            k = vid("S", s, v["n"]); votes[k] = v
            if k not in pos:
                x = soft(f"Senate vote {v['n']}", lambda: fetch(f"{lisroot}/roll_call_votes/vote{cong}{s}/vote_{cong}_{s}_{v['n']:05d}.xml"), None)
                if x: pos[k] = {"id": k, "p": rolls.pack("S", T.senate_positions(x, lis))}
    note(f"{len(votes)} votes")
    for v in votes.values(): v["h"] = v["h"] or title.get(v["b"], "")
    ordered = sorted(votes.values(), key=lambda v: (v["d"], v["ch"], v["n"]), reverse=True)
    fresh = {f"{t}-{n}" for t, n in changed}; ov = {v["b"] for v in ordered if re.search(r"overrid|objections of the president", v["q"], re.I)}; vetoes = {}
    try: vetoes = T.veto_list(fetch("https://www.senate.gov/legislative/vetoes/TrumpDJ2.htm") or "", cong)
    except Exception as e: print(f"Senate veto list could not be read ({e})")
    for (t, n), r in rows.items():  # a veto is only certain from the full action list, so ask for it where one is likely
        k = f"{t}-{n}"
        if k not in vetoes and not (r.get("z") or {}).get("d") and (k in ov or re.search("veto", r["a"], re.I) or r.get("z") or r["s"] == 3 and k in fresh and not full):
            z = soft(f"actions of {t} {n}", lambda: T.veto_from(list(pages(f"bill/{cong}/{t.lower()}/{n}/actions", "actions"))), None)
            if z: vetoes[k] = z
    T.outcomes(rows.values(), ordered, vetoes); first_save()
    T.tag_votes(ordered, rows.values())
    save(base + "votes", ordered); save(base + "positions", list(pos.values())); save(base + "voters", rolls.voters)

    path = lambda r: f"bill/{cong}/{r['t'].lower()}/{r['n']}"
    text = lambda r: fetch(f"https://www.govinfo.gov/content/pkg/BILLS-{cong}{r['t'].lower()}{r['n']}enr/html/BILLS-{cong}{r['t'].lower()}{r['n']}enr.htm")
    note("spending bills")
    boards = A.build(boards, cong, rows.values(), ordered, lambda r, part: list(pages(f"{path(r)}/{part}", part)), text, load("approps-votes", {}))
    save_obj(base + "meta", {"built": today.isoformat(), "congress": cong, "session": sess, "total": total, "loaded": len(rows), "fy": today.year if today.month > 11 else today.year - 1, "sums": bool(have)})
    print(f"{cong}: {len(rows)} of {total} bills, {len(votes)} votes, {len(pos)} with positions")
    return boards

def this_week(today=None):
    """The schedule page. Light enough to run several times a day."""
    now = today or datetime.now(W.ET_ZONE).date(); save_obj("week", W.build(load("week", {}), now, congress_on(now)[0], fetch, api))

def held():
    """What the site knows now, by Congress, so the alert sender can tell what a refresh changed."""
    out = {}
    for base in ["", *(f"archive/{c}/" for c in load("archives", [])[:1])]:
        m = load(base + "meta", {})
        if m: out[m["congress"]] = {"meta": m, **{k: load(base + k, []) for k in ("bills", "votes", "positions", "voters")}}
    return out

def main(today=None):
    if not KEY: sys.exit("Set CONGRESS_API_KEY first. A key is free at https://api.congress.gov/sign-up/")
    today = today or date.today(); cong, sess = congress_on(today); had = load("meta", {}).get("congress"); past = load("archives", [])
    if had and had != cong:
        os.makedirs(os.path.join(OUT, "archive", str(had)), exist_ok=True)
        for f in OWN: shutil.move(os.path.join(OUT, f + ".json"), os.path.join(OUT, "archive", str(had), f + ".json"))
        if os.path.isdir(os.path.join(OUT, "sum")): shutil.move(os.path.join(OUT, "sum"), os.path.join(OUT, "archive", str(had), "sum"))
        past = sorted({had, *past}, reverse=True); save_obj("archives", past)

    import yaml
    y = lambda f: yaml.safe_load(fetch(f"{GH}/{f}.yaml"))
    save("members", T.members(y("legislators-current"), y("legislators-district-offices"), y("legislators-social-media")))
    save("committees", T.committees(y("committees-current"), y("committee-membership-current")))
    save("subs", [{"id": s[0], "name": s[1], "short": s[2], "ag": s[4]} for s in A.SUBS])

    boards = load("approps", [])
    if cong - 1 in past and today < date(today.year, 4, 1) and sess == 1: boards = one_congress(cong - 1, 2, f"archive/{cong - 1}/", boards, today)
    save("approps", one_congress(cong, sess, "", boards, today))

    note("reports and agency money"); save("reports", [{"id": r["id"], "h": r["title"], "d": r["publishDate"][:10], "x": T.issues_for(r["title"])} for r in api("crsreport").get("CRSReports", [])])
    us, fy = "https://api.usaspending.gov/api/v2/agency", load("meta", {})["fy"]
    save("spending", T.spending({a: json.loads(fetch(f"{us}/{a}/budgetary_resources/")) for a in AGENCIES}, {a: json.loads(fetch(f"{us}/{a}/federal_account/?fiscal_year={fy}&limit=10") or "{}") for a in AGENCIES}))

LAST = os.path.join(OUT, "..", "..", "last-full.json")
def hours_since():
    """Hours since a full update last finished."""
    try: return (datetime.now(timezone.utc) - datetime.fromisoformat(json.load(open(LAST))["finished"])).total_seconds() / 3600
    except (FileNotFoundError, ValueError, KeyError): return 1e6

if __name__ == "__main__":
    if "--week" in sys.argv: this_week()
    elif "--backup" in sys.argv and hours_since() < 3: print(f"The full update already ran {hours_since():.1f} hours ago, so this backup has nothing to do.")
    elif "--outlines" in sys.argv: m = load("meta", {}); outline(m["congress"], "", load("bills", []), int(sys.argv[sys.argv.index("--outlines") + 1]))
    else:
        before = held(); main(); note("weekly schedule"); this_week(); note("finished")
        N.add(N.changes(before, held(), datetime.now(W.ET_ZONE).date()))
        with open(LAST, "w") as f: json.dump({"finished": datetime.now(timezone.utc).isoformat()}, f)
