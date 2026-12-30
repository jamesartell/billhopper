"""This week in Congress: what each chamber plans, day by day, and what came of it.

Sources, all official: the House Majority Leader's bill list (docs.house.gov), the House Clerk's floor log, the Senate's floor
schedule and yearly calendar, the Senate Daily Press Gallery, the Senate hearing list, and Congress.gov for House committees.
Each source is read on its own. If one is down or has changed, the page keeps what it last had from it.
"""
import html, json, re, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import transform as T

ET_ZONE = ZoneInfo("America/New_York")
MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
_MON = "|".join(MONTHS); _TIME = r"(\d{1,2})(?::(\d\d))?\s*(a\.?m\.?|p\.?m\.?|noon)"
monday = lambda d: d - timedelta(days=d.weekday())

def clock(m):
    h, mn = int(m[0]), m[1] or "00"; p = m[2].lower().replace(".", "")
    return f"{12 if p == 'noon' else h % 12 + (12 if p == 'pm' else 0):02d}:{mn}"
def near(month, day, ref):
    """The date closest to `ref` with this month and day."""
    out = []
    for y in (ref.year - 1, ref.year, ref.year + 1):
        try: out.append(date(y, MONTHS[month], int(day)))
        except ValueError: pass
    return min(out, key=lambda d: abs(d - ref)) if out else None

# ---------- House
def house_list(xml):
    r = ET.fromstring(xml); out = []
    if r.tag != "floorschedule": return None
    for c in r.iter("category"):
        items = []
        for i in c.iter("floor-item"):
            if i.get("remove-date"): continue
            n = " ".join((i.findtext("legis-num") or "").split()); f = i.find("files/file")
            items.append({"b": T.bill_id(re.sub(r"(?i)^(senate|house) amendments? to (the )?", "", n)), "n": n, "h": " ".join((i.findtext("floor-text") or "").split()), "u": (f.get("doc-url") if f is not None else "").replace("http://", "https://")})
        if items: out.append({"t": c.get("type"), "i": items})
    return {"c": int(r.get("congress-num")), "up": r.get("update-date", "")[:16], "g": out}

_DONE = re.compile(r"^On (?:the )?(?:motion|passage|agreeing).*?\b(Agreed to|Passed|Failed|Adopted)\b(.*)", re.S)
def house_day(xml):
    """One day in the Clerk's log: when it met, what it finished, and when it meets next."""
    r = ET.fromstring(xml); met, res, busy = None, {}, False
    for a in r.iter("floor_action"):  # newest first
        t = a.find("action_time"); at = (t.get("for-search") if t is not None else "")[9:14]; d = " ".join("".join(a.find("action_description").itertext()).split()); b = T.bill_id(a.findtext("action_item") or "")
        busy = busy or bool(b)
        if "House convened" in d: met = at
        m = _DONE.match(d)
        if b and m and b not in res and not re.search(r"recommit|previous question|to table|on agreeing to the \w+ amendment|amendments? \(|adjourn|reconsider", d, re.I):
            n = re.search(r"(\d+) - (\d+)", m[2]); roll = re.search(r"Roll no\. (\d+)", d)
            res[b] = {"ok": 0 if m[1] == "Failed" else 1, "how": f"{n[1]}-{n[2]}" if n else "voice vote" if "voice" in d else "no objection", **({"roll": int(roll[1])} if roll else {})}
    f = r.find(".//legislative_day_finished"); nx = f.get("next-legislative-day-convenes") if f is not None else None
    return {"t": met, "res": res, "busy": busy, "next": (datetime.strptime(nx, "%Y%m%dT%H:%M") if nx else None)}

# ---------- Senate
def senate_page(h, ref):
    """The next meeting and the last one, from the Senate's floor schedule page: {date: (time, text)}."""
    out = {}
    for block in re.findall(r"<article.*?</article>", h, re.S):
        s = re.search(r'<span class="floor-schedule">(.*?)</span>', block, re.S); m = re.search(rf"\w+,? +({'|'.join(k[:3] for k in MONTHS)})\w*\.? +(\d+), +(\d{{4}})", block)
        if not (s and m): continue
        full = next(k for k in MONTHS if k.startswith(m[1])); d = date(int(m[3]), MONTHS[full], int(m[2]))
        body = [x for x in lines(re.sub(r"<strong>.*?</strong>", "", s[1])) if x]; t = re.search(_TIME, " ".join(body))
        out[d] = (clock(t.groups()) if t else None, body, "Previous Meeting" in block)
    return out

def lines(h):
    h = re.sub(r"<(?:br|/p|/li|/div|/h\d)[^>]*>", "\n", h)
    return [x for x in (" ".join(l.split()) for l in html.unescape(re.sub(r"<[^>]+>", "", h)).split("\n")) if x]

_STAMP = re.compile(r"^\d{1,2}:\d\d\s*[ap]\.?m\.?\s*", re.I)
_OVER = re.compile(r"^(?:\*{3,}|passed|agreed|the following (?:were|bills)|items? (?:agreed|passed)|during wrap|by unanimous|adopted|discharged|confirmed|all nominations|en bloc|s\. ?\d|h\.r\. ?\d|s\.res)", re.I)
def senate_press(posts):
    """Plans from the Press Gallery's daily posts: {date: {"t": time, "pf": pro forma, "n": [plan lines]}}. Newest post wins."""
    out = {}
    for p in sorted(posts, key=lambda p: p["date"]):
        body = lines(p["content"]["rendered"]); told = re.search(rf"({_MON}) +(\d+)", html.unescape(p["title"]["rendered"])); posted = date.fromisoformat(p["date"][:10])
        day = near(told[1], told[2], posted) if told else posted
        pf = any("pro forma" in l.lower() for l in body); target, plan = None, []
        for l in body:  # a list of coming pro forma sessions
            m = re.match(rf"^(?:\w+day),? +({_MON}) +(\d+)(?:st|nd|rd|th)?,? at {_TIME}", l)
            if pf and m: d = near(m[1], m[2], day); out[d] = {"t": clock(m.groups()[2:]), "pf": 1, "n": []}
        m = re.search(rf"(?i)Senate convened (for a pro forma session )?at {_TIME}", " ".join(body))
        if m: out[day] = {**out.get(day, {}), "t": clock(m.groups()[1:]), "met": 1, **({"pf": 1} if m[1] else {})}
        for l in body:
            m = re.search(rf"(?i)(\d+)(?:st|nd|rd|th) Congress will convene(?: on \w+ (?:{_MON}) \d+(?:st|nd|rd|th)?)? at {_TIME}", l)
            if m and day <= date(day.year + (day.month > 1), 1, 3): out[date(day.year + (day.month > 1), 1, 3)] = {"t": clock(m.groups()[1:]), "new": int(m[1]), "n": []}
        for i, l in enumerate(body):  # "Expected schedule on Sunday, January 3rd:" and the starred lines under it
            m = re.match(rf"^(?:Expected )?schedule (?:on|for) (?:\w+day,? +)?({_MON}) +(\d+)", l, re.I)
            if m:
                got = []
                for x in body[i + 1:]:
                    if not x.startswith("**"): break
                    got.append(x.strip("* "))
                d = near(m[1], m[2], day)
                if got: out[d] = {**out.get(d, {}), "n": got}
        for i, l in enumerate(body):  # the adjournment line, and the plan that follows it
            txt = _STAMP.sub("", l)
            if not re.search(r"(?i)(adjourn|recess|reconvene|will convene|schedule for)", txt) or re.search(r"pro forma|sine die|Congress will convene", txt, re.I): continue
            m = re.search(rf"(?i)\b(tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b(?:,? +({_MON}) +(\d+))?", txt)
            if not m: continue
            if m[1].lower() == "tomorrow": target = day + timedelta(1)
            else: want = "monday tuesday wednesday thursday friday saturday sunday".split().index(m[1].lower()); target = day + timedelta((want - day.weekday() - 1) % 7 + 1)  # the weekday is right even when the date is mistyped
            t = re.search(rf"(?i)(?:until|reconvene|convene)\b(?: on \w+day)?(?: at)? {_TIME}", txt); plan = [txt]
            for x in body[i + 1:i + 10]:
                if _STAMP.match(x) or _OVER.match(x): break
                plan.append(x)
            if target > day: out[target] = {"t": clock(t.groups()) if t else None, "n": plan}
            break
    return out

def senate_breaks(xml):
    out = []
    for d in ET.fromstring(xml).iter("date"):
        g = lambda k: " ".join((d.findtext(k) or "").split()); why = g("action") or ("State Work Period" if g("beginDate") != g("endDate") else "")
        if g("beginDate"): out.append((date.fromisoformat(g("beginDate")), date.fromisoformat(g("endDate") or g("beginDate")), why, g("note")))
    return out

def bills_in(text):
    return list(dict.fromkeys(T.bill_id(m[0]) for m in re.finditer(r"\b(?:H\. ?R|H\. ?J\. ?Res|H\. ?Con\. ?Res|H\. ?Res|S\. ?J\. ?Res|S\. ?Con\. ?Res|S\. ?Res|S|HR)\.? ?\d{1,5}\b", text)))

def senate_hearings(xml):
    out = []
    for m in ET.fromstring(xml).iter("meeting"):
        g = lambda k: " ".join((m.findtext(k) or "").split())
        if not g("cmte_code"): continue
        out.append({"id": f"S{g('cmte_code')}{g('date_iso_8601')}{g('time')[:5]}", "ch": "S", "d": g("date_iso_8601")[:10], "tm": g("time")[:5], "c": g("cmte_code")[:4].upper(), "cn": g("committee"), "h": g("matter"), "at": g("room"), "b": bills_in(g("matter"))})
    return out

def house_meeting(x):
    x = x.get("committeeMeeting", x); st = x.get("meetingStatus", "")
    if not x.get("date"): return []
    loc = x.get("location") or {}; com = (x.get("committees") or [{}])[0]
    bills = [f"{b['type'].upper()}-{b['number']}" for b in ((x.get("relatedItems") or {}).get("bills") or []) if b.get("type")]
    when = [x["date"]] + [c.get("continuationDate", c) if isinstance(c, dict) else c for c in x.get("continuations") or []]; out = []
    for w in when:
        z = datetime.fromisoformat(w.replace("Z", "+00:00")); z = z.astimezone(ET_ZONE) if z.tzinfo else z
        out.append({"id": f"H{x['eventId']}{z:%m%d}", "ch": "H", "d": z.date().isoformat(), "tm": z.strftime("%H:%M"), "c": (com.get("systemCode") or "")[:4].upper(), "cn": com.get("name", ""), "k": x.get("type", ""), "h": " ".join((x.get("title") or "").split()), "at": " ".join(str(v) for v in (loc.get("room"), loc.get("building")) if v), "b": list(dict.fromkeys(bills)) or bills_in(x.get("title") or ""), **({"st": st} if st and st != "Scheduled" else {})})
    return out

# ---------- the page
def build(old, today, cong, get, api):
    """Three weeks: last, this and next. `get(url)` returns text or None; `api(path, **q)` reads Congress.gov."""
    first = monday(today) - timedelta(7); last = first + timedelta(20); inside = lambda d: first <= d <= last; bad = []
    days = {k: v for k, v in (old.get("days") or {}).items() if inside(date.fromisoformat(k))}; lists = {k: v for k, v in (old.get("floor") or {}).items() if inside(date.fromisoformat(k))}; meets = {m["id"]: m for m in old.get("meet") or [] if inside(date.fromisoformat(m["d"]))}
    def put(d, ch, v):
        if inside(d): days.setdefault(d.isoformat(), {})[ch] = v
    def tried(name, f):
        try: f()
        except Exception as e: bad.append(name); print(f"week: {name} could not be read ({type(e).__name__}: {e})")
    def clear(ch):  # plans change; what already happened does not
        for k, v in days.items():
            if date.fromisoformat(k) >= today: v.pop(ch, None)

    def floor():
        for i in range(3):
            w = first + timedelta(7 * i); x = get(f"https://docs.house.gov/floor/Download.aspx?file=/billsthisweek/{w:%Y%m%d}/{w:%Y%m%d}.xml")
            if x and "<floorschedule" in x[:300]:
                got = house_list(x)
                if got: lists[w.isoformat()] = {**got, "res": (lists.get(w.isoformat()) or {}).get("res", {})}
    def clerk():
        nxt = None; clear("H"); d = today
        while d >= first or (nxt is None and d > today - timedelta(40)):
            x = get(f"https://clerk.house.gov/floor/{d:%Y%m%d}.xml")
            if x and "<legislative_activity" in x[:300]:
                r = house_day(x); nxt = nxt or r["next"] or datetime.min
                put(d, "H", {"t": r["t"], "met": 1, **({} if r["busy"] or d == today and not r["next"] else {"short": 1})}); w = monday(d).isoformat()
                if r["res"] and inside(d): lists.setdefault(w, {"c": cong, "g": [], "up": "", "res": {}})["res"] = {**lists[w]["res"], **{b: {**v, "d": d.isoformat()} for b, v in r["res"].items() if v}} if w in lists else {b: {**v, "d": d.isoformat()} for b, v in r["res"].items()}
            d -= timedelta(1)
        if nxt and nxt != datetime.min and nxt.date() >= today and not days.get(nxt.date().isoformat(), {}).get("H", {}).get("met"): put(nxt.date(), "H", {"t": nxt.strftime("%H:%M")})
    def senate():
        page = senate_page(get("https://www.senate.gov/legislative/schedule/floor_schedule.htm") or "", today)
        if not page: raise ValueError("no meeting found on the page")
        clear("S")
        for d, (t, body, past) in page.items(): put(d, "S", {"t": t, "n": [] if past else body, **({"met": 1} if past else {}), **({"pf": 1} if re.search("pro forma", " ".join(body), re.I) else {})})
    def press():
        posts = json.loads(get("https://www.dailypress.senate.gov/wp-json/wp/v2/posts?per_page=15&_fields=date,link,title,content") or "[]")
        for d, v in senate_press(posts).items():
            had = days.get(d.isoformat(), {}).get("S", {})
            if inside(d): put(d, "S", {**had, **{k: x for k, x in v.items() if x is not None}, "t": v.get("t") if v.get("new") else had.get("t") or v.get("t"), **({"met": 1} if d < today else {})})
    def breaks():
        for y in sorted({first.year, last.year}):
            for a, b, why, note in senate_breaks(get(f"https://www.senate.gov/legislative/{y}_schedule.xml") or "<x/>"):
                for i in range((b - a).days + 1):
                    d = a + timedelta(i)
                    if inside(d) and why and d.weekday() < 5 and "S" not in days.get(d.isoformat(), {}): put(d, "S", {"off": "State work period"})
    def hearings():
        x = get("https://www.senate.gov/general/committee_schedules/hearings.xml")
        if not x: raise ValueError("no list")
        for k in [k for k, m in meets.items() if m["ch"] == "S" and m["d"] >= today.isoformat()]: del meets[k]
        for m in senate_hearings(x):
            if inside(date.fromisoformat(m["d"])): meets[m["id"]] = m
    def committees():
        rows, off = [], 0
        while True:
            got = api(f"committee-meeting/{cong}/house", offset=off).get("committeeMeetings", []); rows += got; off += 250
            if len(got) < 250: break
        since = (first - timedelta(28)).isoformat(); rows = sorted((r for r in rows if r.get("updateDate", "") >= since), key=lambda r: r["updateDate"], reverse=True)[:350]
        for k in [k for k, m in meets.items() if m["ch"] == "H" and m["d"] >= today.isoformat()]: del meets[k]
        with ThreadPoolExecutor(6) as pool: found = list(pool.map(lambda r: api(f"committee-meeting/{cong}/house/{r['eventId']}"), rows))
        for x in found:
            for m in house_meeting(x):
                if inside(date.fromisoformat(m["d"])): meets[m["id"]] = m
    for name, f in (("House bill list", floor), ("House floor log", clerk), ("Senate schedule", senate), ("Senate press gallery", press), ("Senate calendar", breaks), ("Senate hearings", hearings), ("House committees", committees)): tried(name, f)

    for y in {first.year, last.year}:  # the Constitution opens a new Congress at noon on January 3 of odd years unless a law picks another day
        d = date(y, 1, 3)
        if y % 2 and inside(d) and "new" in days.get(d.isoformat(), {}).get("S", {}): put(d, "H", {"t": "12:00", "new": days[d.isoformat()]["S"]["new"], "n": ["Election of the Speaker", "Swearing in of members"]})
    for v in days.values():
        for c in v.values():
            b = bills_in(" ; ".join(c.get("n") or []))
            if b: c["b"] = b
    return {"built": datetime.now(ET_ZONE).strftime("%Y-%m-%dT%H:%M"), "c": cong, "days": dict(sorted((k, v) for k, v in days.items() if v)), "floor": lists, "meet": sorted(meets.values(), key=lambda m: (m["d"], m["tm"], m["cn"])), **({"bad": bad} if bad else {})}
