#!/usr/bin/env python3
"""Phone alerts. refresh.py adds what changed to alerts-queue.json; this sends each person the part they follow.

The queue is saved with the data and emptied only once the alerts are out, so a problem while sending means they are
tried again at the next update, for up to three days. It names bills and members, never the people who follow them.

Needs two repository secrets: SUPABASE_SECRET_KEY (reads who follows what) and VAPID_PRIVATE_KEY (signs the alerts).
It reads the names of the bills and members a person follows, never their notes, and prints no personal details.
"""
import hashlib, json, os, re, sys, time, urllib.error, urllib.request
from datetime import date, datetime, timedelta, timezone
import transform as T

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TYPE = {"HR": "H.R.", "S": "S.", "HJRES": "H.J.Res.", "SJRES": "S.J.Res.", "HCONRES": "H.Con.Res.", "SCONRES": "S.Con.Res.", "HRES": "H.Res.", "SRES": "S.Res."}
CH = {"H": "House", "S": "Senate"}
SERVICES = re.compile(r"^https://(fcm\.googleapis\.com|jmt17\.google\.com|[a-z0-9.-]+\.push\.services\.mozilla\.com|[a-z0-9.-]+\.push\.apple\.com|[a-z0-9.-]+\.notify\.windows\.com)/")
VETO = {"vetoed": "Vetoed by the President", "house": "House voted to override the veto", "senate": "Senate voted to override the veto", "sustained": "Override failed, veto stands", "pocket": "Pocket vetoed", "over": "Became law over a veto"}

def says(b):
    if b.get("z"): return VETO[b["z"]["st"]]
    f = b.get("f")
    if f: return "Failed in committee" if f["m"] == "cmte" else f"Set aside in the {CH[f['ch']]}" if f["m"] == "post" else f"{'Blocked' if f['m'] in ('cloture', 'proceed', 'discharge', 'order', 'rule') else 'Failed'} in the {CH[f['ch']]}"
    return ["In committee", "On the calendar", f"Passed the {CH[b['t'][0]]}", f"Passed the {CH['S' if b['t'][0] == 'H' else 'H']} too", "Became law", "Agreed to", "Failed", "Vetoed"][b["s"]]
def clip(t, n): return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"

def changes(before, after, today):
    """What is new between two copies of the data. Nothing on a first load, so nobody gets a flood of old news."""
    out = {"bills": [], "votes": []}; live = max(after, default=0)
    for c, new in after.items():
        old = before.get(c)
        if not old: continue
        titles = {f"{b['t']}-{b['n']}": b["h"] for b in new["bills"]}; url = lambda s: s if c == live else "#list"
        if old["meta"].get("loaded", 0) >= .95 * old["meta"].get("total", 1e9):
            was = {(b["t"], b["n"]): b for b in old["bills"]}
            for b in new["bills"]:
                o = was.get((b["t"], b["n"]))
                if o and says(o) != says(b) and b["s"]: out["bills"].append({"key": f"{c}-{b['t']}-{b['n']}", "t": f"{TYPE[b['t']]} {b['n']}: {says(b)}", "b": clip(b["h"], 140), "u": url(f"#bill-{b['t'].lower()}-{b['n']}")})
        had = {(v["ch"], v["s"], v["n"]) for v in old["votes"]}; pos = {p["id"]: p["p"] for p in new["positions"]}; seats = {ch: [v for v in new["voters"] if v["ch"] == ch] for ch in "HS"}
        for v in reversed(new["votes"]):
            if (v["ch"], v["s"], v["n"]) in had or not v["b"] or v["d"] < (today - timedelta(4)).isoformat(): continue
            line = pos.get(f"{v['ch']}{v['s']}-{v['n']}", ""); sig = T._signal(v); t, n = v["b"].split("-")
            who = {m["id"]: [m["last"], x] for m, x in zip(seats[v["ch"]], line) if x in "YNPX"}
            if who: out["votes"].append({"on": f"{TYPE[t]} {n}", "final": bool(sig and sig[0] in ("pass", "fast", "concur", "override")), "who": who, "b": clip(f"{TYPE[t]} {n}: " + ((v["ch"] == "H" and v["h"]) or titles.get(v["b"]) or v["h"] or v["q"]).rstrip("."), 120) + f". {v['r'] or 'Voted'}{'' if v['y'] is None else ' ' + str(v['y']) + '-' + str(v['o'])}.", "u": url(f"#vote-{v['ch'].lower()}{v['s']}-{v['n']}")})
    return out

def queue_path(): return os.path.join(ROOT, "alerts-queue.json")
def queue(now=None):
    """Batches still to send, without any too old to be news."""
    try: q = json.load(open(queue_path(), encoding="utf-8"))
    except (FileNotFoundError, ValueError): return []
    return [b for b in q if b["at"] >= ((now or datetime.now(timezone.utc)) - timedelta(days=3)).isoformat()]
def keep(q):
    with open(queue_path(), "w", encoding="utf-8") as f: f.write("[" + ",\n".join(json.dumps(b, ensure_ascii=False, separators=(",", ":")) for b in q) + "]\n")
def add(new):
    q = queue()
    if new["bills"] or new["votes"]: q.append({"at": datetime.now(timezone.utc).isoformat(), **new})
    keep(q)
def tag(d): return hashlib.sha256(d["endpoint"].encode()).hexdigest()[:20]  # stands for one device without revealing it
def merged(batches):
    bills = {}
    for b in batches:
        for x in b["bills"]: bills.pop(x["key"], None); bills[x["key"]] = x  # only the newest step of each bill
    return {"bills": list(bills.values()), "votes": [v for b in batches for v in b["votes"]]}
def patient(f, tries=4, wait=5):
    """Tries again after a short wait when a service does not answer."""
    for n in range(tries):
        try: return f()
        except Exception as e:
            code = getattr(e, "code", None) or getattr(getattr(e, "response", None), "status_code", None)
            if n == tries - 1 or code and 400 <= code < 500 and code not in (408, 429): raise
            time.sleep(wait * 3 ** n)

SAY = {"Y": "voted Yes", "N": "voted No", "P": "voted Present", "X": "did not vote"}
def names(l): return l[0] if len(l) == 1 else f"{l[0]} and {l[1]}" if len(l) == 2 else f"{', '.join(l[:2])} and {len(l) - 2} more"
def messages(keys, bills, votes, new):
    """The alerts one device should get. More than three become one, so a busy day does not fill a screen."""
    out = [{"t": x["t"], "b": x["b"], "u": x["u"]} for x in new["bills"] if bills and x["key"] in keys]; n = len(out)
    for v in new["votes"] if votes != "off" else []:
        if votes == "final" and not v["final"]: continue
        by = {}
        for i, (last, x) in v["who"].items():
            if "member-" + i in keys: by.setdefault(x, []).append(last)
        if by: out.append({"t": clip("; ".join(f"{names(l)} {SAY[x]}" for x, l in by.items()), 90), "b": v["b"], "u": v["u"], "s": clip("; ".join(f"{names(l)} {SAY[x]}" for x, l in by.items()), 60) + " on " + v["on"]})
    if len(out) <= 3: return [{k: m[k] for k in "tbu"} for m in out]
    return [{"t": f"{len(out)} updates from Congress", "b": "\n".join(m.get("s") or clip(m["t"], 70) for m in out[:3]) + f"\nand {len(out) - 3} more", "u": "#list" if n else "#following"}]

def database(base, key):
    head = {"apikey": key, "User-Agent": "billhopper", "Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key.startswith("eyJ") else {})}  # older projects use a signed key, which needs both
    def call(path, method="GET"):
        def ask():
            with urllib.request.urlopen(urllib.request.Request(f"{base}/rest/v1/{path}", method=method, headers=head), timeout=60) as r: t = r.read(); return json.loads(t) if t else []
        return patient(ask)
    def every(path):
        off = 0
        while True:
            got = call(f"{path}&limit=1000&offset={off}"); yield from got; off += 1000
            if len(got) < 1000: return
    return call, every

def send(batches, base, key, push):
    """`push(device, message)` returns False when the device is gone. Gives back what is still to be sent."""
    from urllib.parse import quote
    call, every = database(base, key); devices = list(every("push_devices?select=user_id,endpoint,p256dh,auth,bills,votes&order=user_id,endpoint")); people = sorted({d["user_id"] for d in devices}); keys = {}
    for i in range(0, len(people), 50):
        for r in every(f"saved_items?select=user_id,key&user_id=in.({','.join(people[i:i + 50])})&order=user_id,key"): keys.setdefault(r["user_id"], set()).add(r["key"])
    sent = gone = failed = 0; left = []
    for d in devices:
        if not SERVICES.match(d["endpoint"]): continue
        due = [b for b in batches if "to" not in b or tag(d) in b["to"]]; mine = messages(keys.get(d["user_id"], set()), d["bills"], d["votes"], merged(due)) if due else []; some = False
        for m in mine:
            try: ok = patient(lambda: push(d, m), 3, 2)
            except Exception as e:
                failed += 1; print(f"One alert did not go out ({type(e).__name__})")
                if not some: left += [(tag(d), b) for b in due]; break  # nothing reached this device, so all of it is tried again
                continue
            if ok: sent += 1; some = True
            else:
                gone += 1
                try: call(f"push_devices?user_id=eq.{d['user_id']}&endpoint=eq.{quote(d['endpoint'], safe='')}", "DELETE")
                except Exception: pass  # it is found gone again next time
                break
    print(f"Alerts: {sent} sent, {gone} devices no longer there, {failed} failed" + (" and will be tried again" if left else ""))
    return [{**b, "to": to} for b in batches if (to := sorted({t for t, x in left if x is b}))]

def main():
    from pywebpush import webpush, WebPushException
    test = "--test" in sys.argv; todo = [] if test else queue()
    if not test and not todo: keep([]); return print("Nothing new to send.")
    site = json.load(open(os.path.join(ROOT, "site", "data", "accounts.json"), encoding="utf-8")); secret = os.environ["VAPID_PRIVATE_KEY"].strip()
    contact = f"mailto:{os.environ.get('GITHUB_REPOSITORY', 'billhopper/x').split('/')[0]}@users.noreply.github.com"  # push services ask for a contact; this one keeps your email private
    def push(d, m):
        try: webpush({"endpoint": d["endpoint"], "keys": {"p256dh": d["p256dh"], "auth": d["auth"]}}, json.dumps(m), vapid_private_key=secret, vapid_claims={"sub": contact}, ttl=86400, timeout=20); return True
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410): return False
            raise
    if test:  # one message to prove the whole chain works; refuses once real people have signed up
        devices = list(database(site["url"].rstrip("/"), os.environ["SUPABASE_SECRET_KEY"].strip())[1]("push_devices?select=endpoint,p256dh,auth&order=user_id,endpoint"))
        if not devices: sys.exit("The database answered, but no phone or computer has alerts turned on yet.")
        if len(devices) > 5: sys.exit("More than five devices have alerts on, so no test was sent.")
        for d in devices: print("Test alert", "sent" if SERVICES.match(d["endpoint"]) and push(d, {"t": "Billhopper alerts are working", "b": "You will hear when a bill you track moves or a member you follow votes.", "u": "#alerts"}) else "not accepted: turn alerts off and on again on that device")
        return
    keep(send(todo, site["url"].rstrip("/"), os.environ["SUPABASE_SECRET_KEY"].strip(), push))

if __name__ == "__main__": main()
