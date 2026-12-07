"""Country handling.

SUPPORTED are the countries shown in the site filter and the bot. Every item gets an
`eligible` list: ["*"] when anyone can apply, otherwise the supported country codes that
can. Detection knows more countries than SUPPORTED so that, for example, a job in Spain
is not wrongly shown as open to everyone.
"""
import re

# code: (name_en, name_ar, [aliases/cities, lowercase])
COUNTRIES = {
    "EG": ("Egypt", "مصر", ["egypt", "cairo", "alexandria", "giza", "egyptian"]),
    "SA": ("Saudi Arabia", "السعودية", ["saudi", "riyadh", "jeddah", "ksa"]),
    "AE": ("UAE", "الإمارات", ["uae", "united arab emirates", "emirates", "dubai", "abu dhabi", "sharjah"]),
    "MA": ("Morocco", "المغرب", ["morocco", "casablanca", "rabat", "moroccan"]),
    "NG": ("Nigeria", "نيجيريا", ["nigeria", "lagos", "abuja", "nigerian"]),
    "KE": ("Kenya", "كينيا", ["kenya", "nairobi", "kenyan"]),
    "ZA": ("South Africa", "جنوب أفريقيا", ["south africa", "johannesburg", "cape town", "pretoria", "south african"]),
    "IN": ("India", "الهند", ["india", "bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "pune", "chennai", "indian"]),
    "PK": ("Pakistan", "باكستان", ["pakistan", "karachi", "lahore", "islamabad", "pakistani"]),
    "TR": ("Turkey", "تركيا", ["turkey", "türkiye", "turkiye", "istanbul", "ankara"]),
    "DE": ("Germany", "ألمانيا", ["germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne", "köln", "stuttgart", "düsseldorf", "leipzig", "dresden"]),
    "GB": ("United Kingdom", "بريطانيا", ["united kingdom", "uk", "england", "scotland", "wales", "london", "manchester", "edinburgh", "birmingham", "cambridge, uk", "oxford"]),
    "US": ("United States", "أمريكا", ["united states", "usa", "u.s.", "us", "nyc", "sf", "new york", "san francisco", "seattle", "austin", "boston", "chicago", "los angeles", "california", "texas", "washington, dc", "atlanta", "denver", "palo alto", "mountain view", "san jose", "sunnyvale", "menlo park", "redwood city", "cupertino", "brooklyn"]),
    "CA": ("Canada", "كندا", ["canada", "toronto", "vancouver", "montreal", "montréal", "ottawa", "calgary", "waterloo", "ontario"]),
}
SUPPORTED = list(COUNTRIES)
# Countries we only detect (so on-site roles there are not shown as global)
OTHER = {
    "FR": ["france", "paris", "lyon", "toulouse"], "NL": ["netherlands", "amsterdam", "rotterdam", "utrecht", "eindhoven", "the hague"],
    "ES": ["spain", "madrid", "barcelona"], "IT": ["italy", "milan", "rome"], "PL": ["poland", "warsaw", "krakow", "wroclaw"],
    "PT": ["portugal", "lisbon", "porto"], "IE": ["ireland", "dublin"], "CH": ["switzerland", "zurich", "zürich", "geneva"],
    "AT": ["austria", "vienna", "wien"], "SE": ["sweden", "stockholm"], "DK": ["denmark", "copenhagen"], "NO": ["norway", "oslo"],
    "FI": ["finland", "helsinki"], "BE": ["belgium", "brussels"], "AU": ["australia", "sydney", "melbourne"], "NZ": ["new zealand", "auckland"],
    "SG": ["singapore"], "JP": ["japan", "tokyo"], "KR": ["south korea", "seoul"], "CN": ["china", "beijing", "shanghai", "shenzhen"],
    "BR": ["brazil", "são paulo", "sao paulo"], "MX": ["mexico"], "AR": ["argentina"], "CO": ["colombia"], "IL": ["israel", "tel aviv"],
    "UA": ["ukraine", "kyiv"], "RO": ["romania", "bucharest"], "CZ": ["czech", "prague"], "HU": ["hungary", "budapest"],
    "GR": ["greece", "athens"], "ID": ["indonesia", "jakarta"], "PH": ["philippines", "manila"], "VN": ["vietnam", "hanoi"],
    "BD": ["bangladesh", "dhaka"], "LK": ["sri lanka"], "GH": ["ghana", "accra"], "TN": ["tunisia", "tunis"], "JO": ["jordan", "amman"],
    "QA": ["qatar", "doha"], "KW": ["kuwait"], "BH": ["bahrain"], "OM": ["oman", "muscat"], "LB": ["lebanon", "beirut"], "DZ": ["algeria", "algiers"],
    "ET": ["ethiopia", "addis ababa"], "RW": ["rwanda", "kigali"], "UG": ["uganda", "kampala"], "TZ": ["tanzania"], "SN": ["senegal", "dakar"],
    "LT": ["lithuania", "vilnius"], "LV": ["latvia", "riga"], "EE": ["estonia", "tallinn"], "BG": ["bulgaria", "sofia"], "RS": ["serbia", "belgrade"],
}
UPPER_ONLY = {"us", "uk", "sf", "nyc"}
ALIASES = {c: v[2] for c, v in COUNTRIES.items()}
ALIASES.update(OTHER)

AFRICA = {"EG", "MA", "NG", "KE", "ZA"}
ARAB = {"EG", "SA", "AE", "MA"}
MENA = ARAB | {"TR"}
EU = {"DE"}  # supported members only
EUROPE = {"DE", "GB", "TR"}
NORTH_AMERICA = {"US", "CA"}
SOUTH_ASIA = {"IN", "PK"}
ASIA = SOUTH_ASIA | {"TR", "SA", "AE"}
# Countries typically covered by "developing countries" scholarship calls
DEVELOPING = {"EG", "MA", "NG", "KE", "ZA", "IN", "PK", "TR"}
# phrase regex -> set of supported codes
REGIONS = [
    (r"\bafrica(n|ns)?\b", AFRICA),
    (r"\barab(ic|s)?\b|\bmena\b|\bmiddle east\b|\bgcc\b|\bgulf\b", MENA),
    (r"\bemea\b", EUROPE | MENA | AFRICA),
    (r"\beurope(an)?\b", EUROPE), (r"\beu\b|\beuropean union\b|\beea\b", EU),
    (r"\bnorth america(n)?\b|\bamericas\b", NORTH_AMERICA),
    (r"\bsouth asia(n)?\b", SOUTH_ASIA), (r"\basia\b|\bapac\b", ASIA),
    (r"\bdeveloping (countries|nations)\b|\blow[- ]and[- ]middle[- ]income\b|\blmic\b", DEVELOPING),
]
GLOBAL_RE = re.compile(r"\bworldwide\b|\banywhere\b|\bglobal(ly)?\b|\ball (countries|nationalities)\b|\bany (country|nationality)\b|\bopen to all\b|\binternational (students|applicants)\b|\ball nationalities\b|\bfrom any\b|\bremote\b$", re.I)
NO_ALIAS_RE = {}

def _rx(alias):
    if alias not in NO_ALIAS_RE:
        NO_ALIAS_RE[alias] = re.compile(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", re.I)
    return NO_ALIAS_RE[alias]

def detect_countries(text):
    """ISO codes of every known country named in text (supported or not)."""
    t = " " + (text or "").lower() + " "
    out = set()
    for code, aliases in ALIASES.items():
        for a in aliases:
            if a in UPPER_ONLY:
                # avoid matching the word "us" in prose: need uppercase US/UK in the original
                if re.search(r"(?<![A-Za-z])" + a.upper() + r"(?![A-Za-z])", text or ""):
                    out.add(code); break
            elif _rx(a).search(t):
                out.add(code); break
    return out

SSA = {"NG", "KE", "ZA"}  # supported countries in sub-Saharan Africa (Egypt and Morocco are not)

def detect_regions(text):
    t = (text or "").lower()
    out = set()
    if re.search(r"sub[- ]saharan", t):
        out |= SSA
        t = re.sub(r"sub[- ]saharan( africa(n)?)?", " ", t)
    for rx, codes in REGIONS:
        if re.search(rx, t): out |= codes
    return out

def is_global_text(text):
    return bool(GLOBAL_RE.search((text or "").strip()))

DEMONYMS = {"EG": ["egyptian", "egyptians"], "SA": ["saudi", "saudis"], "AE": ["emirati", "emiratis"], "MA": ["moroccan", "moroccans"],
            "NG": ["nigerian", "nigerians"], "KE": ["kenyan", "kenyans"], "ZA": ["south african", "south africans"], "IN": ["indian", "indians"],
            "PK": ["pakistani", "pakistanis"], "TR": ["turkish"], "DE": ["german", "germans"], "GB": ["british"], "US": ["american", "americans"], "CA": ["canadian", "canadians"]}
STRONG_GLOBAL = re.compile(r"\b(all nationalities|any nationality|all countries|any country|worldwide|open to all|applicants? from any|from all countries|every country)\b", re.I)
CUE = r"(?:citizens?|nationals?|residents?|students?|applicants?|candidates?|youth|people|professionals?|from|of|in|for|open to|available to|eligible)"

def nationality_countries(text):
    """Supported countries a call is open to, from nationality wording only.
    Host-country mentions ('study in Germany') do not count."""
    t = (text or "").lower()
    out = set()
    for code in COUNTRIES:
        for d in DEMONYMS.get(code, []):
            if re.search(r"(?<![a-z])" + re.escape(d) + r"(?![a-z])", t): out.add(code)
        for a in COUNTRIES[code][2]:
            if len(a) < 4 or a in ("cairo", "alexandria", "giza"): continue
            if re.search(r"(?:citizens?|nationals?|residents?|applicants?|students?|youth|candidates?)\s+(?:of|from|in)\s+" + re.escape(a) + r"(?![a-z])", t): out.add(code)
            if re.search(r"(?:open to|for|available to)\s+" + re.escape(a) + r"\s+(?:students?|citizens?|nationals?|applicants?|youth|graduates?)", t): out.add(code)
    return out

def eligibility(*, location="", remote=False, restriction=None, text="", source_regions=None, kind=None):
    """Return (eligible, label).

    eligible: ["*"] for anyone, else a sorted list of supported codes (may be empty when
              the item is open only to countries we do not list).
    kind="call": scholarships, fellowships and similar calls. Eligibility comes from the
              nationality wording in `text`, never from the host country.
    """
    loc = location or ""
    if kind == "call":
        if STRONG_GLOBAL.search(text or ""):
            return ["*"], "Open to all"
        sup = nationality_countries(text) | detect_regions(text)
        if sup: return sorted(sup), "Region or country specific"
        if re.search(r"\binternational (students|applicants|candidates)\b", text or "", re.I): return ["*"], "International"
        if source_regions: return sorted(source_regions), "Check listing"
        return [], "Check listing"
    if remote:
        r = (restriction if restriction is not None else loc) or ""
        r = r.strip()
        if not r or re.search(r"worldwide|anywhere|global|\bworld\b", r, re.I):
            return ["*"], "Worldwide"
        codes = detect_countries(r); reg = detect_regions(r)
        if codes or reg:
            return sorted({c for c in codes if c in COUNTRIES} | reg), r
        return [], r  # restricted to something we cannot map: never claim it is global
    codes = detect_countries(loc)
    if codes:
        return sorted(c for c in codes if c in COUNTRIES), loc
    return [], loc or "See listing"

def eligible_for(item, code):
    e = item.get("eligible") or []
    return "*" in e or code in e
