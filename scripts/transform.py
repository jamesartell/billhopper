"""Turns raw public records into the small JSON files the site reads. No network here."""
import json, os, re, xml.etree.ElementTree as ET
from datetime import datetime

# id, label, title words, acronyms (case matters, so "snap" or "ai" inside ordinary words never match), committees whose bills count even without a word
ISSUES = [
 ("agriculture","Agriculture and food",r"\bfarm(?!ington)|agricult|\bcrops?\b|livestock|dairy|nutrition|\bfood\b|rural develop|\bmeat\b|poultry|\branch(?:er|ing|es)?\b|pesticide|school (?:meal|lunch)|shrimp|\bbeef\b|\bmilk\b|biosecurity",r"\bSNAP\b|\bUSDA\b",("HSAG","SSAF")),
 ("ai","Artificial intelligence",r"artificial intelligence|deepfake|chatbot|algorithm|machine learning|frontier model|generative|digital replica|data cent(?:er|re)|autonomous (?:system|weapon)",r"\bA\.?I\.?\b",()),
 ("budget","Budget and spending",r"appropriation|budget|government shutdown|debt limit|debt ceiling|continuing resolution|fiscal year|federal deficit|rescission|reconciliation pursuant",None,("HSAP","SSAP","HSBU","SSBU")),
 ("defense","Defense and security",r"\bdefense\b|military|armed forces|servicemember|national guard|\barmy\b|\bnavy\b|naval|air force|marine corps|coast guard|munition|missile|national security|homeland (?:security|defender)|disaster|terroris|cybersecurity|intelligence (?:community|authorization|surveillance|agency)|emergency management|preparedness|war powers|hostilities|medal of honor|espionage",r"\bFEMA\b|\bFISA\b|\bNDAA\b",("HSAS","SSAS","HSHM","HLIG","SLIN")),
 ("education","Education",r"educat|school|student|colleg|universit|teacher|campus|athlet|head start|literacy|scholarship",r"\bPell\b|\bFAFSA\b",()),
 ("energy","Energy and environment",r"\benergy\b|\boil\b|natural gas|nuclear|electric|\bgrid\b|pipeline|renewable|\bcoal\b|petroleum|utility|ratepayer|\bfuel|\bmining\b|mineral|geothermal|\bLNG\b|reliable power|environment|climate|wildlife|clean (?:air|water)|national (?:park|monument|forest|heritage)|historic(?:al)? (?:park|site|trail)|public land|land management|conservation|forest|\bwater|valley conduit|species|wildfire|pollut|fisher|\bfish\b|emission|habitat|wilderness|great lakes|\blands? (?:act|exchange|conveyance)|invasive|\bbird|\bpermitting\b|resource management plan|leasing program|leasing and|arctic",r"\bEPA\b|\bNEPA\b",("SSEG","HSII","SSEV")),
 ("foreign","Foreign policy",r"foreign (?!person|adversar.*fentanyl)|ukrain|israel|\bchina\b|chinese|taiwan|russia|\biran|sanction(?!s of rule)|embass|ambassador|diploma(?:t|cy)|hostilities|venezuela|\bcuba|hamas|syria|haiti|gaza|yemen|korea|\bnigeria|sudan|human rights|export control|arms (?:sale|export)|proposed (?:foreign military )?sale|indo-pacific|\bquad\b|articles imported from|genocide|war powers|department of state|treaty|property abroad",r"\bNATO\b|\bWHO\b",("HSFA","SSFR","JCSE")),
 ("health","Health care",r"health|medic(?:are|aid|al(?! of)|ine|ation)|hospital|\bdrugs?\b|cancer|disease|patient|opioid|fentanyl|nurs(?:e|ing)|pharmac|vaccin|maternal|pregnan|abortion|telehealth|physician|suicide|dementia|alzheimer|organ harvest|\bcare in rural|poisoning|autism|diabetes",r"\bFDA\b|\bNIH\b|\bACA\b",()),
 ("homeland","Immigration and border",r"immigra|\bborder|\bvisas?\b|asylum|\baliens?\b|deport|sanctuary|illegal entry|noncitizen|non-citizen|refugee|unaccompanied child|secure america|naturaliz|laken riley|migrant|citizenship",r"\bICE\b|\bDACA\b|\bCBP\b",()),
 ("housing","Housing",r"housing|\brent(?:al|er|ers)?\b|mortgage|homeowner|homebuyer|homeless|tenant|landlord|\bHome Loan|affordable home|manufactured home|real estate|\bzoning",r"\bHUD\b|\bFHA\b",()),
 ("justice","Justice and civil rights",r"\bcrim|law[- ]enforcement|police|policing|officer safety|\bcourts?\b|judicia|circuit judge|district judge|supreme court|attorney|firearm|\bguns?\b|prison|traffick|victim|sentenc|\bjustice\b|civil rights|discriminat|racis|antisemiti|women and girls in sports|\bbail\b|jail|fraud enforcement|death penalty|\bmarriage|equal rights|exploitation|religious (?:freedom|liberty)|sexual|violen|marshal\b|parole|\bstalking|juvenile",r"\bFBI\b|\bDUIs?\b|\bATF\b",("HSJU","SSJU")),
 ("labor","Jobs and labor",r"\blabor\b|worker|workforce|employ(?!ee stock)|\bwages?\b|apprentic|\bunions?\b(?! calendar)|overtime|pension|occupational|\bjobs?\b|collective bargaining|whistleblower|paid leave|child labor|independent contractor|career",None,("HSED",)),
 ("native","Native American affairs",r"\btrib(?:e|es|al)\b|\bindians?\b(?! ocean| river)|native american|alaska native|native hawaiian|\bpueblo\b|\breservation\b|wounded knee|miccosukee|lumbee|\bnavajo|cherokee|choctaw|\bsioux\b",None,("SLIA",)),
 ("oversight","Government and elections",r"election|electoral|\bvoters?\b|voting|federal employee|inspector general|transparen|\bethics|postal|post office|census|ballot|members of congress|government accountab|insider trading|censur|disapproving the behavior|federal (?:agency|agencies|purchas|contract|building)|red tape|midnight rules|rules of the house|freedom of information|district of columbia|classified|improper payment|fraudulent payment|speaker|civil service|campaign finance|redistrict|allegations relating to representative|executive resolution authorizing the en bloc",r"\bSAVE Act|\bSAVE America Act|\bDOGE\b",("HSGO","HSHA","SSRA","HSSO","SLET","SSGA")),
 ("seniors","Seniors and social safety net",r"social security|\bseniors?\b(?! executive)|older americans|\belder|medicare|medicaid|low-income|nutrition assistance|supplemental security|child care|foster|adoption|disabilit|poverty|retire(?:ment|es?\b)|caregiver|alzheimer|unemployment|parenting|welfare|needy families|child support|long-term care|nursing home",r"\bSNAP\b|\bTANF\b|\bSSI\b|\bWIC\b",("SPAG",)),
 ("business","Small business and commerce",r"small business|small entit|entrepreneur|main street|\bcommerce\b|commercial|consumer|antitrust|insurance|competition|manufactur|patent|trademark|copyright|intellectual property|franchise|startup|ticket|tourism|\bretail|direct seller|capital formation|supply chain|investor|merger|online marketplace",r"\bSBA\b",("HSSM","SSSB")),
 ("tax","Taxes and economy",r"\btax|internal revenue|tariff|\btrade\b|deduction|customs|\bbank|financ|securities|digital asset|crypto|stablecoin|digital currency|credit union|credit card|inflation|econom|impose duties|\bdeposits?\b|capital formation|affordab|federal reserve|\bcoin\b.*(?:currency|reserve)|opportunity zone|interest rate|investment",r"\bIRS\b|\bSEC\b|\bCFPB\b|\bGENIUS\b|\bCLARITY Act",("HSWM","SSFI","HSBA","SSBK")),
 ("technology","Technology",r"technolog|broadband|spectrum|\bspace\b|\bscien|research|telecom|communications (?:commission|security)|internet|online|data privacy|semiconductor|quantum|\bcyber|undersea cable|satellite|wireless|\bdrone|unmanned aircraft|social media|\b(?:kids|children) online|remote access|emergency reporting act|kari.s law|\bapp store|\b5G\b|\b6G\b|software|robot|nanotech|precision agri",r"\bNASA\b|\bFCC\b|\bGPS\b|\bNIST\b",("HSSY",)),
 ("transport","Transportation and infrastructure",r"transport|highway|\brail|amtrak|aviation|airport|aircraft|air traffic|\bbridges?\b|infrastructure|vehicle|transit\b|\bports?\b|vessel|maritime|\btruck|\bcargo|surface trans|\broads?\b(?! to)|motor carrier|shipping|\bpilots?\b(?! program)|improving travel|\bTSA\b",r"\bFAA\b|\bROTOR\b|\bCDL\b",("HSPW",)),
 ("veterans","Veterans",r"veteran|gold star|major richard star|concurrent receipt|\bGI bill|servicemembers group",r"\bVA\b|\bVSO\b",("HSVR","SSVA")),
]
_RX = [(i, re.compile(rx, re.I), acr and re.compile(acr), c) for i, _, rx, acr, c in ISSUES]

# The Library of Congress gives every bill one subject. The daily refresh reads it, and it settles bills whose titles say nothing.
AREAS = {"Agriculture and Food":["agriculture"],"Armed Forces and National Security":["defense"],"Civil Rights and Liberties, Minority Issues":["justice"],"Commerce":["business"],"Crime and Law Enforcement":["justice"],"Economics and Public Finance":["budget"],"Education":["education"],
 "Emergency Management":["defense"],"Energy":["energy"],"Environmental Protection":["energy"],"Families":["seniors"],"Finance and Financial Sector":["tax"],"Foreign Trade and International Finance":["tax","foreign"],"Government Operations and Politics":["oversight"],"Congress":["oversight"],"Health":["health"],
 "Housing and Community Development":["housing"],"Immigration":["homeland"],"International Affairs":["foreign"],"Labor and Employment":["labor"],"Law":["justice"],"Native Americans":["native"],"Public Lands and Natural Resources":["energy"],"Animals":["energy"],"Science, Technology, Communications":["technology"],"Social Welfare":["seniors"],
 "Taxation":["tax"],"Transportation and Public Works":["transport"],"Water Resources Development":["energy"]}

# Bills in the 119th Congress that got a recorded vote and whose short titles say little. Sorted by hand.
BY_HAND = {k: v.split() for v, ks in {
 "tax":"119-S-1582 119-HR-3633 119-HR-3394 119-HR-517 119-HR-1491","tax business":"119-HR-7128","oversight":"119-HR-8312 119-HR-8466 119-HR-6019 119-HR-6329","oversight transport":"119-HR-758","education justice ":"119-HR-2616","tax health seniors energy homeland defense budget":"119-HR-1","homeland budget":"119-S-2","homeland justice":"119-S-5 119-HR-29 119-HR-35","energy transport":"119-HR-4776 119-HR-1534","education foreign":"119-HR-1048 119-HR-1069 119-HR-1049 119-HR-1005",
 "education technology":"119-SJRES-7","energy":"119-HR-6409 119-HR-6398 119-HR-6387 119-HR-3898 119-HR-6703 119-HR-187 119-HR-164 119-HR-776 119-HR-4294 119-HR-375 119-HR-7618 119-HR-9640","homeland labor":"119-HR-4371","health justice":"119-HR-3492","business homeland":"119-HR-2931 119-HR-2966","education justice":"119-HR-28",
 "oversight homeland":"119-HR-22","health":"119-HR-21 119-HR-4541 119-HR-1834","justice":"119-HR-1181 119-S-3897 119-HR-2243 119-HR-5107 119-S-32 119-HRES-516 119-HRES-519 119-HRES-481 119-HR-5103","tax foreign":"119-HJRES-72 119-HJRES-117","native":"119-S-254","labor seniors":"119-S-2403","seniors":"119-S-162","justice technology ai":"119-S-146",
 "technology":"119-S-1003 119-HR-7757 119-HR-5201 119-HR-5200","foreign technology":"119-HR-2683","foreign":"119-HR-36","veterans health":"119-HR-530 119-HR-3400","veterans defense":"119-HR-2102 119-HR-9237","tax seniors":"119-HR-227","health foreign":"119-HR-1503"}.items() for k in ks.split()}

_ORDER = [x[0] for x in ISSUES]
def issues_for(text, committees=(), area=None, key=None):
    got = {i for i, rx, acr, c in _RX if rx.search(text) or (acr and acr.search(text)) or any(x in c for x in committees)} | set(AREAS.get(area, [])) | set(BY_HAND.get(key, []))
    return [i for i in _ORDER if i in got]

_NOISE = re.compile(r"(?:to|from) the Committees? on [^;]*?(?=;| with instructions|$)|Motion to Waive All Applicable Budgetary Discipline(?: Re:?)?|under chapter 8 of title 5, United States Code,?|\b(?:the )?(?:United States )?Internal Revenue Code of 1986 ", re.I)
def tag_votes(votes, bills):
    """A vote's own title comes first: amendments differ from their bill, and an old bill can be refilled with something new."""
    by = {f"{b['t']}-{b['n']}": b for b in bills}; plain = lambda s: set(re.findall(r"[a-z]{4,}", (s or "").lower())) - {"bill", "motion", "invoke", "cloture", "amended", "other", "purposes", "united", "states", "american", "america", "house", "senate", "providing"}
    for v in votes:
        b = by.get(v["b"]); t = v["h"] or ""; swap = re.search(r"concurrence by the House in the Senate amendments? to (H\.R\.|S\.) ?(\d+)", t)
        if swap: b = by.get(("HR-" if swap[1][0] == "H" else "S-") + swap[2], b)
        own = issues_for(_NOISE.sub(lambda m: "tax " if "Revenue" in m[0] else " ", t)); amdt = re.search(r"Amdt\.|amendment \(|^[A-Z][\w. ]+ of [\w ]+ (?:Part|Amendment)|Amendment No", t)
        same = b and (amdt is None) and (plain(t) & plain(b["h"]) or not own)
        v["x"] = [i for i in _ORDER if i in own or same and i in b["x"]] or (b["x"] if b else [])

STAGES = ["In committee","On the calendar","Passed one chamber","Passed House and Senate","Became law","Agreed to","Failed or blocked","Vetoed"]
def stage(btype, text):
    """Reads a bill's stage from its latest action line. A reading, not an official status."""
    t = text or ""; simple = btype in ("HRES","SRES","HCONRES","SCONRES"); house = btype.startswith("H")
    if re.search(r"Became (Public|Private) Law|^Signed by President", t): return 4
    if re.search(r"^(Pocket )?Vetoed by (the )?President|veto message", t, re.I): return 7
    if re.search(r"Presented to President|Cleared for White House", t): return 3
    if re.search(r"failed|not invoked|rejected|defeated|not agreed to|Indefinitely postponed", t, re.I) or "reconsider the vote" in t and "not invoked" in t: return 6
    if simple and re.search(r"agreed to|reconsider laid on the table|passed House", t, re.I): return 5
    if btype in ("HRES", "SRES") and re.search(r"Message on (Senate|House) action|is amended", t): return 5
    if re.search(r"Message on Senate action|Passed Senate" if house else r"Message on House action|reconsider laid on the table|Passed House", t): return 3  # the second chamber has acted
    if re.search(r"Message on (Senate|House) action|Received in the (Senate|House)|Held at the desk|reconsider laid on the table|Passed (Senate|House)", t): return 2
    if house and "Senate Legislative Calendar" in t or not house and re.search(r"Union Calendar|House Calendar|House Committee on|House Permanent", t): return 2
    if re.search(r"(Motion to proceed|Considered|Measure laid|Cloture).*Senate", t): return 2 if house else 1
    if re.search(r"Calendar|Ordered to be Reported|^Reported|Reported (by|to)|Placed on|Star Print", t): return 1
    return 0

class Committees:
    def __init__(self, rows):
        self.main, self.sub = [], []
        for c in rows:
            nm = re.sub(r"^(House|Senate|Joint) (Permanent Select |Select |Special )?Committee (on|to) (the )?", "", c["name"]); ch = {"H": "house", "S": "senate"}.get(c["ch"], "joint")
            self.main.append((ch, nm.lower(), c["id"]))
            for s in c["sub"]: self.sub.append((ch, s["name"].lower(), c["id"]))
        self.main.sort(key=lambda x: -len(x[1]))
    def find(self, btype, text):
        t = (text or "").lower()
        if "ommittee" not in t: return []
        ch = "house" if "house" in t.split("ommittee")[0] else "senate" if "senate" in t.split("ommittee")[0] or btype.startswith("S") else "house"
        out = []
        if "subcommittee on" in t:
            out = [c for ty, n, c in self.sub if ty == ch and "subcommittee on " + n in t.replace("subcommittee on the ", "subcommittee on ")]
        if not out:
            tail = t.split("ommittee", 1)[1]
            for ty, n, c in self.main:
                if ty == ch and n in tail: out.append(c); tail = tail.replace(n, "")
        return list(dict.fromkeys(out))[:4]

def bill_row(b, cm, old=None):
    la = b.get("latestAction") or {}; txt = la.get("text", ""); c = cm.find(b["type"], txt) or (old or {}).get("c", [])
    r = {"t": b["type"], "n": int(b["number"]), "h": b.get("title", ""), "d": la.get("actionDate", ""), "a": txt, "s": stage(b["type"], txt), "c": c}
    if b.get("introducedDate"): r["i"] = b["introducedDate"]
    if b.get("laws"): r["s"] = 4; r["l"] = b["laws"][0]["number"]
    m = re.search(r"Became Public Law No: ([\d-]+)", txt)
    if m: r["l"] = m[1]
    for k in ("sp", "co", "pa", "sm", "r", "z"):
        if old and k in old: r[k] = old[k]
    if old and r["s"] < old["s"] < 5: r["s"] = old["s"]  # bills do not move backwards; a procedural line can look as if they did
    r["x"] = issues_for(r["h"], c, r.get("pa"), f"{b.get('congress')}-{r['t']}-{r['n']}")
    return r

# ---------- failed votes and vetoes
_SAY = {"H": "House", "S": "Senate"}
def _signal(v):
    """What a vote says about the fate of a bill: (kind, went through), or None for amendments and side motions."""
    q, h, won = v["q"], v["h"] or "", not re.search(r"fail|reject|not (?:agreed|invoked|sustained)|defeat", v["r"], re.I)
    if re.search(r"overrid|objections of the president", q, re.I): return ("override", won and not re.search("sustain", v["r"], re.I) and (v["y"] is None or v["y"] * 3 >= (v["y"] + (v["o"] or 0)) * 2))  # two-thirds, whatever the wording
    if re.search(r"recommit|commit\b|table|previous question|reconsider|adjourn|amendment \(|^on the amendment", q, re.I) and not re.search(r"\bconcur\b", q, re.I): return None
    if re.search("instruct", q, re.I): return None
    if v["ch"] == "S":
        if "Amdt" in h.split(";")[0]: return None  # about an amendment, not the bill
        if re.search(r"cloture", q, re.I): return ("cloture", won)
        if re.search(r"motion to proceed", q, re.I): return ("proceed", won)
        if re.search(r"motion to discharge", q, re.I): return ("discharge", won)
        if re.search(r"point of order", q, re.I): return ("order", False) if re.fullmatch(r"well taken", v["r"], re.I) else None
        if re.fullmatch(r"on the motion", q, re.I): return ("concur", won) if re.search(r"\bconcur\b|recede|conference", h.split(";")[0], re.I) else None
    if re.search(r"\bconcur\b", q, re.I): return ("concur", won)
    if re.search(r"suspend the rules", q, re.I): return ("fast", won)
    if re.search(r"passage|agreeing to the (?:concurrent |joint )?resolution|^on the (?:joint |concurrent )?resolution", q, re.I): return ("pass", won)
    return None

def outcomes(rows, votes, vetoes=None):
    """Marks bills that failed a vote or were vetoed, and works out how far each had come. Other bills are left as they are.
    r = steps completed (0 committee, 1 calendar, 2 one chamber, 3 both), f = the failed vote, z = the veto and any override votes."""
    vetoes = vetoes or {}; by = {}
    for v in votes:
        if v["b"]: by.setdefault(v["b"], []).append(v)
    ref = lambda v, ok: {"d": v["d"], "k": f"{v['ch']}{v['s']}-{v['n']}", "ok": int(ok), **({"v": f"{v['y']}-{v['o']}"} if v["y"] is not None else {})}
    for b in rows:
        k = f"{b['t']}-{b['n']}"; home = b["t"][0]; away = "S" if home == "H" else "H"; a = b["a"]; law = bool(b.get("l")) or b["s"] == 4 and stage(b["t"], a) == 4
        sig = [(v, s) for v in sorted(by.get(k, []), key=lambda v: (v["d"], v["s"], v["n"])) for s in [_signal(v)] if s]; over = [(v, s[1]) for v, s in sig if s[0] == "override"]; plain = [(v, s) for v, s in sig if s[0] != "override"]
        done = {v["ch"] for v, (kind, won) in plain if won and kind in ("pass", "fast", "concur")}; reach = max(b.get("r", 0), 3 if len(done) == 2 else 2 if done else 0)
        if any(v["ch"] == away for v, _ in plain): reach = max(reach, 2)  # the second chamber only votes on what the first one passed
        if any(kind == "concur" for _, (kind, _) in plain): reach = 3
        if any(kind != "discharge" for _, (kind, _) in plain): reach = max(reach, 1)
        old = b.get("z"); told = vetoes.get(k); b.pop("f", None); base = 4 if law else stage(b["t"], a)
        if over or told or old or base == 7:
            z = {"d": (told or {}).get("d") or (old or {}).get("d") or (b["d"] if re.search(r"^(pocket )?vetoed by", a, re.I) else "")}
            for v, won in over: z[v["ch"]] = ref(v, won)
            got = [z[c]["ok"] for c in "HS" if c in z]
            z["st"] = "over" if law or got == [1, 1] else "sustained" if 0 in got else "pocket" if (told or {}).get("pocket") or re.search("pocket veto", a, re.I) or (old or {}).get("st") == "pocket" else {"H": "house", "S": "senate"}[next(c for c in "HS" if c in z)] if got else "vetoed"
            b["z"], b["r"], b["s"] = z, 3, 4 if z["st"] == "over" else 7; continue
        if b["t"] in ("HRES", "SRES", "HCONRES", "SCONRES") and not law and plain:  # the last line is often about a side motion, so the votes decide
            v, (kind, won) = plain[-1]; one = b["t"] in ("HRES", "SRES")
            if won and one and kind in ("pass", "fast", "concur"): b["s"] = 5; b.pop("r", None); continue
            if not won and base == 5 and (b["d"] == v["d"] or "reconsider" in a): base = 6
        elif b["t"] in ("HRES", "SRES") and base == 5 and by.get(k) and "reconsider" in a:  # its only votes were to send it to committee or drop it
            v = max(by[k], key=lambda v: (v["d"], v["n"])); base = 0
            if re.search("table", v["q"], re.I) and not re.search("fail|reject", v["r"], re.I): b["f"] = {"ch": v["ch"], "m": "post", **ref(v, 0)}; b["r"], b["s"] = 1, 6; continue
            b["s"] = 0
        if law or base == 5: b["s"] = 4 if law else 5; b.pop("r", None); continue
        last = plain[-1] if plain else None
        if last and not last[1][1] and not (b["d"] > last[0]["d"] and base in (2, 3)):
            v, (kind, _) = last; b["f"] = {"ch": v["ch"], "m": kind, **ref(v, 0)}; b["r"], b["s"] = reach, 6
        elif base == 6 and not re.search(r"instruct|recommit|previous question|motion to table", a, re.I) and not (last and last[1][1] and last[0]["d"] >= b["d"]):  # the action line reports a failure that has no recorded vote
            kind = "cmte" if re.search("motion to report", a, re.I) else "rule" if re.match("Rule ", a) else "post" if re.search("postponed", a, re.I) else "proceed" if re.search("motion to proceed", a, re.I) else "discharge" if re.search("motion to discharge", a, re.I) else "cloture" if re.search("cloture", a, re.I) else "pass"
            b["f"] = {"ch": "S" if re.search(r"\bSenate\b", a) else "H" if re.search(r"\bHouse\b|Roll no", a) else home, "m": kind, "d": b["d"], "ok": 0}; b["r"], b["s"] = reach, 6
        else:
            if b["s"] in (6, 7): b["s"] = base if base < 6 else 0
            if reach: b["r"] = reach; b["s"] = max(b["s"], reach) if b["s"] < 5 else b["s"]

def veto_from(actions):
    """The veto in a bill's action list, if there is one."""
    for x in actions:
        m = re.search(r"^(pocket )?vetoed by (?:the )?president", x.get("text", ""), re.I)
        if m: return {"d": x.get("actionDate", ""), **({"pocket": 1} if m[1] else {})}
    return None

def veto_list(page, cong):
    """Vetoes of one Congress from the Senate's page of a President's vetoes: {bill: {d, pocket}}."""
    t = " ".join(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", " ", page)).replace("&nbsp;", " ").split()); out = {}
    for part in re.split(r"(?=\b\d+(?:st|nd|rd|th) Congress, \w+ Session \(\d{4}\))", t):
        m = re.match(r"(\d+)\w\w Congress, \w+ Session \((\d{4})\)", part)
        if not m or int(m[1]) != cong: continue
        for r in re.finditer(r"((?:H|S)\. ?(?:R|J\. ?Res|Con\. ?Res)?\.? ?\d+) (.{3,400}?) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\.? (\d{1,2})(?:, (\d{4}))? (H\. ?Doc|S\. ?Doc|Pocket|Memorandum|\[)(?=(.{0,90}))", part):
            out[bill_id(r[1])] = {"d": datetime.strptime(f"{r[3]} {r[4]} {r[5] or m[2]}", "%b %d %Y").date().isoformat(), **({"pocket": 1} if re.search("pocket", r[6] + re.split(r"[HS]\. ?(?:R|J)", r[7])[0], re.I) else {})}
    return out

def add_detail(r, d):
    """Sponsor, cosponsor count and CRS policy area from a /bill/{congress}/{type}/{number} record."""
    if d.get("sponsors"): r["sp"] = d["sponsors"][0].get("bioguideId")
    r["co"] = (d.get("cosponsors") or {}).get("count", 0)
    if d.get("policyArea"): r["pa"] = d["policyArea"].get("name")
    r["x"] = issues_for(r["h"], r["c"], r.get("pa"), f"{d.get('congress')}-{r['t']}-{r['n']}")
    if d.get("introducedDate"): r["i"] = d["introducedDate"]

def members(rows, offices, social):
    off = {o["id"]["bioguide"]: o.get("offices", []) for o in offices}; soc = {s["id"]["bioguide"]: s.get("social", {}) for s in social}; out = []
    for m in rows:
        b, t = m["id"]["bioguide"], m["terms"][-1]; n = m["name"]
        out.append({"id": b, "lis": m["id"].get("lis", ""), "name": n.get("official_full") or f"{n['first']} {n['last']}", "last": n["last"], "p": t["party"][0], "st": t["state"],
          "ch": "S" if t["type"] == "sen" else "H", "dist": t.get("district"), "since": m["terms"][0]["start"][:4], "end": t["end"], "ph": t.get("phone", ""), "of": t.get("office") or t.get("address", ""),
          "url": t.get("url", ""), "form": t.get("contact_form", ""), "x": soc.get(b, {}).get("twitter", ""),
          "lo": [[o.get("city", ""), o.get("phone", ""), " ".join(str(z) for z in (o.get("address"), o.get("suite")) if z)] for o in off.get(b, [])]})
    return sorted(out, key=lambda m: m["last"])

def committees(rows, membership):
    def mem(k): return [[p["bioguide"], p.get("title", ""), 1 if p.get("party") == "majority" else 0] for p in membership.get(k, []) if p.get("bioguide")]
    return [{"id": c["thomas_id"], "ch": c["type"][0].upper(), "name": c["name"], "url": c.get("url", ""), "ph": c.get("phone", ""), "ad": c.get("address", ""), "ju": c.get("jurisdiction", ""), "m": mem(c["thomas_id"]),
             "sub": [{"id": c["thomas_id"] + s["thomas_id"], "name": s["name"], "m": mem(c["thomas_id"] + s["thomas_id"])} for s in c.get("subcommittees", [])]} for c in rows]

def bill_id(s):
    m = re.match(r"\s*(H|S)\.?\s*(J|CON|R)?\.?\s*(RES|R)?\.?\s*(\d+)", (s or "").upper().replace("CON.", "CON"))
    if not m: return ""
    a, b, c, n = m.groups(); t = {("H","R",None):"HR",("H",None,None):"HR",("S",None,None):"S",("H",None,"RES"):"HRES",("H",None,"R"):"HR",("S",None,"RES"):"SRES"}.get((a,b,c)) or (a + (b or "") + (c or ""))
    return f"{t}-{n}"

def senate_menu(xml, year, sess):
    out = []
    for v in ET.fromstring(xml).iter("vote"):
        g = lambda k: " ".join("".join(v.find(k).itertext()).split()) if v.find(k) is not None else ""
        d = datetime.strptime(g("vote_date") + f"-{year}", "%d-%b-%Y").date().isoformat()
        out.append({"ch": "S", "s": sess, "n": int(g("vote_number")), "d": d, "b": bill_id(g("issue")), "iss": g("issue"), "q": re.sub(r"\s*S\.Amdt\. \d+", "", g("question")), "r": g("result"), "h": g("title"), "y": int(g("vote_tally/yeas") or 0), "o": int(g("vote_tally/nays") or 0)})
    return out

VOTE = {"Yea": "Y", "Aye": "Y", "Guilty": "Y", "Nay": "N", "No": "N", "Not Guilty": "N", "Not Voting": "X", "Present": "P"}  # anything else is "O": in a Speaker election, a name

def senate_positions(xml, lis):
    """Who voted how: {member id: (code, last name, party, state)}. Senators who have left keep their Senate id."""
    r = ET.fromstring(xml); g = lambda m, k: (m.findtext(k) or "").strip()
    return {lis.get(g(m, "lis_member_id"), g(m, "lis_member_id")): (VOTE.get(g(m, "vote_cast"), "P"), g(m, "last_name"), g(m, "party")[:1], g(m, "state")) for m in r.iter("member")}

def house_roll(xml, sess):
    r = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", xml)); m = r.find("vote-metadata"); g = lambda k: (m.findtext(k) or "").strip(); who = {}
    for v in r.iter("recorded-vote"):
        l = v.find("legislator"); who[l.get("name-id")] = (VOTE.get((v.findtext("vote") or "").strip(), "O"), l.get("unaccented-name") or l.text, l.get("party", "")[:1], l.get("state", ""))
    tot = m.find("vote-totals/totals-by-vote"); n = lambda k: int(tot.findtext(k) or 0) if tot is not None else None
    return house_row(int(g("rollcall-num")), sess, g("action-date"), g("legis-num"), g("vote-question"), g("vote-result"), g("vote-desc"), n("yea-total"), n("nay-total"), g("amendment-num")), who

def house_row(n, sess, d, iss, q, r, h, y, o, am):
    return {"ch": "H", "s": sess, "n": n, "d": datetime.strptime(d, "%d-%b-%Y").date().isoformat(), "b": bill_id(iss), "iss": iss, "q": q + (f" (Amendment {am})" if am else ""), "r": r, "h": h, "y": y, "o": o}

class Rolls:
    """Member positions, one letter per member per vote, in the order of the voters list. New voters are only ever added at the end."""
    def __init__(self, voters): self.voters, self.at = voters, {(v["ch"], v["id"]): i for i, v in enumerate(voters)}; self.size = {c: sum(v["ch"] == c for v in voters) for c in "HS"}
    def pack(self, ch, who):
        for i, (_, last, party, state) in who.items():
            if (ch, i) not in self.at: self.at[(ch, i)] = len(self.voters); self.voters.append({"id": i, "ch": ch, "last": last, "p": party if party in "DR" else "I", "st": state})
        return "".join(who[v["id"]][0] if v["id"] in who else "-" for v in self.voters if v["ch"] == ch).rstrip("-")

def spending(bud, acct):
    out = []
    for code, b in bud.items():
        yrs = sorted([[y["fiscal_year"], round((y["agency_budgetary_resources"] or 0)/1e9, 2), round((y["agency_total_obligated"] or 0)/1e9, 2)] for y in b["agency_data_by_year"] if y["agency_total_obligated"]])
        out.append({"id": code, "y": yrs, "a": [[a["name"], round(a["obligated_amount"]/1e9, 3)] for a in acct.get(code, {}).get("results", [])]})
    return out

def dump(path, rows):
    """One record per line, so daily commits show readable differences."""
    with open(path, "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]\n")
