"""Builds the board for the twelve annual spending bills from Congress.gov titles, actions and enrolled text."""
import html, re
from datetime import datetime

SUBS = [  # id, full name, short name, what its bill title says, USAspending agencies
 ("ag","Agriculture, Rural Development, FDA","Agriculture",r"agricultur",["012"]),
 ("cjs","Commerce, Justice, Science","Commerce-Justice-Science",r"\bcommerce\b",["013","015","080"]),
 ("def","Defense","Defense",r"department of defense|^defense appropriations|, defense(?:,| and| appropriations)",["097"]),
 ("ew","Energy and Water Development","Energy-Water",r"energy and water",["089"]),
 ("fsgg","Financial Services and General Government","Financial Services",r"financial services",["020"]),
 ("dhs","Homeland Security","Homeland Security",r"homeland security",["070"]),
 ("int","Interior and Environment","Interior-Environment",r"\binterior\b",["014","068"]),
 ("lhhs","Labor, HHS, Education","Labor-HHS-Education",r"\blabor\b",["075","091","1601"]),
 ("leg","Legislative Branch","Legislative Branch",r"legislative branch",[]),
 ("mcva","Military Construction and Veterans Affairs","MilCon-VA",r"military construction",["036"]),
 ("nsrp","National Security, State, Related Programs","National Security-State",r"national security, department of state|state, foreign operations|department of state, foreign",["019"]),
 ("thud","Transportation, HUD","Transportation-HUD",r"transportation, (?:and )?housing|transportation-housing",["069","086"]),
]

def fiscal_year(title):
    m = re.search(r"ppropriations?\b.*?\bAct,? (?:of |for fiscal year )?(\d{4})", title) or re.search(r"[Aa]ppropriations.*?fiscal year (?:ending September 30, )?(\d{4})", title)
    return int(m[1]) if m else None

def candidate(row):
    h = row["h"]
    return row["t"] in ("HR","S","HJRES","SJRES") and "ppropriation" in h and not re.search(r"supplemental|advance appropriations|authorize appropriations|authorization act", h, re.I) and fiscal_year(h)

def covers(titles, fy):
    """Spending bills named in these titles, for one fiscal year."""
    got = []
    for t in titles:
        if "ppropriation" not in t or fiscal_year(t) != fy: continue
        got += [i for i, _, _, rx, _ in SUBS if re.search(rx, t, re.I)]
    return [s[0] for s in SUBS if s[0] in got]

def titles_for(all_titles, law, chamber):
    """The titles of the version that counts. Divisions get dropped along the way, so an earlier version can name a bill that never became law."""
    by = lambda *codes: [t["title"] for t in all_titles if t.get("billTextVersionCode") in codes]
    shown = [t["title"] for t in all_titles if t.get("titleType") == "Display Title"]
    if law: return by("ENR") or shown
    return (by("EAH", "EH") if chamber == "House" else by("EAS", "ES", "CPS")) or by("EAH", "EH", "RH", "RS", "PCS", "IH", "IS") + shown

def floor(actions, chamber, votes):
    """Last time the chamber approved the measure: tally, date, roll call number, session."""
    first, last = ("8000", "19500") if chamber == "House" else ("17000", "20500")
    hits = [a for a in actions if a.get("actionCode") in (first, last)]
    if not hits: return None
    a = max(hits, key=lambda a: (a["actionDate"], a["actionCode"] == last)); t = a["text"]; out = {"v": "", "d": a["actionDate"]}
    m = re.search(r"(\d+)\s*-\s*(\d+)", re.sub(r"[Rr]oll [Nn]o\..*|\(2/3 required\)", "", t)) if re.search(r"Yeas and Nays|Yea-Nay|recorded vote", t, re.I) else None
    rv = [v for v in a.get("recordedVotes", []) if v["chamber"] == chamber]
    if rv: out["r"], out["s"] = rv[-1]["rollNumber"], rv[-1]["sessionNumber"]
    if m: out["v"] = f"{m[1]}-{m[2]}"
    else:
        h = re.search(r"pursuant to H\. ?Res\. ?(\d+)", t)  # the House can approve a bill by adopting a separate resolution
        v = next((v for v in votes if h and v["ch"] == chamber[0] and v["b"] == f"HRES-{h[1]}" and re.search(r"agree", v["q"], re.I) and not re.search(r"previous question", v["q"], re.I)), None)
        if v: out.update(v=f"{v['y']}-{v['o']}", r=v["n"], s=v["s"], d=v["d"])
        elif re.search(r"voice vote", t, re.I): out["v"] = "Voice"
        elif re.search(r"unanimous consent", t, re.I): out["v"] = "Unanimous"
    return out

def reported(actions, chamber):
    a = next((a for a in actions if re.search(r"Committee on Appropriations.*(?:reported|Reported)|[Rr]eported by the Committee on Appropriations", a["text"]) and chamber in (a["text"] + (" House" if (a.get("actionCode") or "").startswith("H") else " Senate"))), None)
    if not a: return None
    m = re.search(r"Rept\. (\d+)-(\d+)|[Rr]eport No\. (\d+)-(\d+)", a["text"])
    return {"d": a["actionDate"], "rp": (m[2] or m[4]) if m else ""}

def stopgap_end(text):
    """End date of a continuing resolution, from its enrolled text. Section 106(3) of a stopgap holds it; later ones amend that line."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))); day = r"([A-Z][a-z]+ \d{1,2}, \d{4})"
    m = re.search(r"section 106\(3\)[^.]{0,120}?inserting ``" + day, t) or re.search(r"S(?:ec|EC)\. 106\..{0,2500}?\(3\) " + day, t)
    return datetime.strptime(m[1], "%B %d, %Y").date().isoformat() if m else None

def build(boards, cong, rows, votes, get, enrolled, manual):
    """Updates every fiscal year's board. `get(row, part)` returns a bill's titles or actions; `enrolled(row)` its final text."""
    by = {b["fy"]: b for b in boards}
    for r in sorted((r for r in rows if candidate(r)), key=lambda r: r["d"]):
        fy, law = fiscal_year(r["h"]), r["s"] == 4; ch = "House" if r["t"].startswith("H") else "Senate"
        ts, ac = get(r, "titles"), get(r, "actions")
        cr = re.search(r"continuing", r["h"], re.I); own = covers([r["h"]], fy)
        board = by.setdefault(fy, {"fy": fy, "cr": None, "rows": [{"id": s[0]} for s in SUBS]}); line = {x["id"]: x for x in board["rows"]}
        if len(own) == 1 and not cr:
            x = line[own[0]]
            if x.get("nc", cong) != cong and not x.get("law"):  # a bill from an ended Congress is dead; its successor starts over
                for k in ("n", "nc", "rp", "cd", "sn", "sd2", "crs", "sv", "sd", "cv"): x.pop(k, None)
                for k in ("h", "se"):
                    if x.get(k, {}).get("c") != cong: x.pop(k, None)
            rep = reported(ac, ch); passed = r["s"] in (2, 3, 4, 7) or r.get("r", 0) >= 2
            if ch == "House" and (rep or passed or "n" not in x):
                x.update(nc=cong, n=r["n"])
                if rep: x.update(rp=rep["rp"], cd=rep["d"])
            elif ch == "Senate" and rep: x.update(nc=cong, sn=r["n"], sd2=rep["d"])
        done = {c: floor(ac, c, votes) for c in ("House", "Senate")}
        for c, k in (("House", "h"), ("Senate", "se")):
            if not done[c]: continue
            for i in covers(titles_for(ts, law, c), fy):
                x = line[i]
                if x.get("law") and not law: continue
                if len(own) == 1 or not x.get(k) or x[k]["c"] != cong or law and x[k].get("b") and not x[k].get("own"):
                    x[k] = {**done[c], "b": f"{r['t']}-{r['n']}", "c": cong, **({"own": 1} if len(own) == 1 else {})}
        if law:
            for i in covers(titles_for(ts, True, ""), fy):
                line[i]["law"] = {"no": r.get("l", ""), "d": next((a["actionDate"] for a in ac if a.get("actionCode") == "36000"), r["d"]), "b": f"{r['t']}-{r['n']}", "c": cong, "h": done["House"], "se": done["Senate"]}
            if cr and (not board["cr"] or board["cr"]["law"] != r.get("l", "")):
                end = f"{fy}-09-30" if re.search(r"full-year", r["h"], re.I) else stopgap_end(enrolled(r))
                if end and (not board["cr"] or not board["cr"]["end"] or end > board["cr"]["end"]): board["cr"] = {"end": end, "law": r.get("l", ""), "b": f"{r['t']}-{r['n']}", "c": cong}
    for fy, b in by.items():
        for x in b["rows"]: x.update({k: v for k, v in manual.get(str(fy), {}).get(x["id"], {}).items() if v and x.get("n") == manual[str(fy)][x["id"]].get("n")})
    return sorted((b for b in by.values() if any(len(x) > 1 for x in b["rows"])), key=lambda b: -b["fy"])
