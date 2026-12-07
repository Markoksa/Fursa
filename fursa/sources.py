"""Opportunity sources. Only official public APIs and RSS feeds, no HTML scraping.

Each source has `parse_*(payload) -> [Item]` (pure, unit tested on saved fixtures) and is
registered in SOURCES with the URL(s) to fetch. `fetch_all` runs them, isolating failures.
"""
import hashlib, html, json, re, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from . import countries as C

UA = {"User-Agent": "FursaBot/0.2 (student project; low volume; contact via GitHub)"}
JUNIOR = re.compile(r"\b(intern|internship|junior|jr\.?|entry[- ]level|trainee|graduate|apprentice|apprenticeship|working student|werkstudent|student|co-?op|new grad|early career|fellow(ship)?)\b", re.I)
INTERN = re.compile(r"intern|co-?op|apprentice|werkstudent|working student|praktikum|trainee", re.I)

def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def clean(s, n=220):
    s = html.unescape(html.unescape(s or "")).replace("\xa0", " ")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] + ("…" if len(s) > n else "")

def day(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d")

def clean_prize(v):
    """'$ 0' / '0' / '' -> None (unknown, never shown as zero). '$ 150' -> '$150'."""
    v = re.sub(r"\s+", " ", str(v or "")).strip()
    nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", v) if x.replace(",", "").replace(".", "").isdigit()]
    if not nums or max(nums) == 0: return None
    return re.sub(r"([$€£])\s+(?=\d)", r"\1", v)

def item(*, id, title, org, type, url, source, summary="", location="", remote=False, eligible, label=None, tags=None,
         posted=None, deadline=None, prize=None):
    return {"id": id, "title": clean(title, 160), "org": clean(org, 80), "type": type, "url": url, "source": source,
            "summary": summary, "location": label or location or "", "remote": bool(remote), "eligible": eligible,
            "tags": [clean(t, 24) for t in (tags or []) if t][:4], "posted": posted, "deadline": deadline, "prize": clean_prize(prize)}

def hid(prefix, s):
    return prefix + hashlib.sha1(s.encode()).hexdigest()[:12]

def jtype(title, extra=""):
    return "internship" if INTERN.search(title + " " + extra) else "job"

# ---------------------------------------------------------------- remote job boards
def parse_remotive(d):
    out = []
    for j in d.get("jobs", []):
        loc = j.get("candidate_required_location") or "Worldwide"
        el, lab = C.eligibility(location=loc, remote=True)
        t = jtype(j["title"])
        if t == "job" and not JUNIOR.search(j["title"]): pass  # keep: Remotive volume is small
        out.append(item(id="rem" + str(j["id"]), title=j["title"], org=j["company_name"], type=t, url=j["url"], source="Remotive",
                        summary=clean(j["description"]), location=loc, remote=True, eligible=el, label=lab, tags=j.get("tags"),
                        posted=(j.get("publication_date") or "")[:10] or None, prize=j.get("salary") or None))
    return out

def parse_himalayas(d):
    out = []
    for j in d.get("jobs", []):
        sen = " ".join(j.get("seniority") or [])
        if not (JUNIOR.search(j["title"]) or re.search("entry|junior|intern", sen, re.I)): continue
        lr = j.get("locationRestrictions") or []
        if len(lr) == 0 or len(lr) > 60: el, lab = ["*"], "Worldwide"
        else:
            codes = set(); [codes.update(C.detect_countries(x)) for x in lr]
            el = sorted(c for c in codes if c in C.COUNTRIES); lab = ", ".join(lr[:3])
        out.append(item(id=hid("him", j["guid"]), title=j["title"], org=j["companyName"], type=jtype(j["title"]), url=j["applicationLink"],
                        source="Himalayas", summary=clean(j.get("excerpt") or j.get("description")), location=lab, remote=True,
                        eligible=el, label=lab, tags=(j.get("categories") or [])[:3], posted=day(j["pubDate"]),
                        deadline=day(j["expiryDate"]) if j.get("expiryDate") else None))
    return out

def parse_arbeitnow(d):
    out = []
    for j in d.get("data", []):
        jt = " ".join(j.get("job_types") or [])
        if not (JUNIOR.search(j["title"]) or JUNIOR.search(jt)): continue
        loc = ", ".join(dict.fromkeys(x.strip() for x in (j.get("location") or "Germany").split(",") if x.strip()))
        el, lab = C.eligibility(location=loc + ", Germany", remote=False) if not C.detect_countries(loc) else C.eligibility(location=loc)
        out.append(item(id=hid("arb", j["slug"]), title=j["title"], org=j["company_name"], type=jtype(j["title"], jt), url=j["url"],
                        source="Arbeitnow", summary=clean(j["description"]), location=loc, remote=bool(j.get("remote")),
                        eligible=el, label=loc, tags=(j.get("tags") or [])[:3], posted=day(j["created_at"])))
    return out

def parse_remoteok(d):
    out = []
    for j in d:
        if not isinstance(j, dict) or "position" not in j: continue
        if not (JUNIOR.search(j["position"]) or any(JUNIOR.search(t) for t in j.get("tags", []))): continue
        loc = j.get("location") or "Worldwide"
        el, lab = C.eligibility(location=loc, remote=True)
        sal = None
        if j.get("salary_min") and int(j["salary_min"]) > 0: sal = f"${int(j['salary_min'])//1000}k-{int(j['salary_max'])//1000}k"
        out.append(item(id="rok" + str(j["id"]), title=j["position"], org=j["company"], type=jtype(j["position"]), url=j.get("url") or j["apply_url"],
                        source="Remote OK", summary=clean(j.get("description")), location=loc, remote=True, eligible=el, label=lab,
                        tags=j.get("tags"), posted=(j.get("date") or "")[:10] or None, prize=sal))
    return out

def parse_jobicy(d):
    out = []
    for j in d.get("jobs", []):
        lvl = j.get("jobLevel") or ""
        if not (JUNIOR.search(j["jobTitle"]) or re.search("junior|entry|intern", lvl, re.I)): continue
        geo = j.get("jobGeo") or "Anywhere"
        el, lab = C.eligibility(location=geo, remote=True)
        out.append(item(id="jby" + str(j["id"]), title=j["jobTitle"], org=j["companyName"], type=jtype(j["jobTitle"]), url=j["url"],
                        source="Jobicy", summary=clean(j.get("jobExcerpt")), location=geo, remote=True, eligible=el, label=lab,
                        tags=j.get("jobIndustry") if isinstance(j.get("jobIndustry"), list) else [], posted=(j.get("pubDate") or "")[:10] or None,
                        deadline=(j.get("expiryDate") or "")[:10] or None))
    return out

def parse_workingnomads(d):
    out = []
    for j in d:
        if not JUNIOR.search(j["title"]): continue
        loc = j.get("location") or "Anywhere"
        el, lab = C.eligibility(location=loc, remote=True)
        out.append(item(id=hid("wn", j["url"]), title=j["title"], org=j["company_name"], type=jtype(j["title"]), url=j["url"], source="Working Nomads",
                        summary=clean(j.get("description")), location=loc, remote=True, eligible=el, label=lab,
                        tags=[j.get("category_name")], posted=(j.get("pub_date") or "")[:10] or None))
    return out

def parse_wwr(xml_bytes):
    out = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        title = it.findtext("title") or ""
        if not JUNIOR.search(title): continue
        region = it.findtext("region") or "Anywhere in the World"
        el, lab = C.eligibility(location=region, remote=True)
        org, _, role = title.partition(": ")
        pub = it.findtext("pubDate") or ""
        try: posted = datetime.strptime(pub[:25], "%a, %d %b %Y %H:%M:%S").strftime("%Y-%m-%d")
        except Exception: posted = None
        out.append(item(id=hid("wwr", it.findtext("link") or title), title=role or title, org=org if role else "We Work Remotely", type=jtype(title),
                        url=it.findtext("link"), source="We Work Remotely", summary=clean(it.findtext("description")), location=region, remote=True,
                        eligible=el, label=lab, tags=[it.findtext("category")], posted=posted))
    return out

# ---------------------------------------------------------------- company career boards (Greenhouse / Lever public APIs)
GREENHOUSE = ["stripe", "airbnb", "databricks", "figma", "cloudflare", "discord", "instacart", "robinhood", "coinbase", "datadog", "mongodb",
              "twilio", "gitlab", "reddit", "pinterest", "lyft", "dropbox", "asana", "elastic", "anthropic", "scaleai", "samsara", "okta", "vercel", "brex", "duolingo"]
LEVER = ["spotify", "palantir", "zoox"]

def parse_greenhouse(d, company):
    out = []
    for j in d.get("jobs", []):
        if not JUNIOR.search(j["title"]): continue
        loc = (j.get("location") or {}).get("name") or ""
        remote = bool(re.search(r"remote", loc, re.I))
        if remote: el, lab = C.eligibility(location=re.sub(r"(?i)remote\s*[-,:]?\s*", "", loc) or "Worldwide", remote=True)
        else: el, lab = C.eligibility(location=loc)
        out.append(item(id="gh" + str(j["id"]), title=j["title"], org=j.get("company_name") or company, type=jtype(j["title"]), url=j["absolute_url"],
                        source="Greenhouse boards", location=loc, remote=remote, eligible=el, label=loc or lab,
                        summary=f'{j.get("company_name") or company} is hiring: {j["title"]}.', posted=(j.get("first_published") or j.get("updated_at") or "")[:10] or None))
    return out

def parse_lever(d, company):
    out = []
    for j in d if isinstance(d, list) else []:
        cat = j.get("categories") or {}
        if not (JUNIOR.search(j["text"]) or JUNIOR.search(cat.get("commitment") or "")): continue
        loc = cat.get("location") or j.get("country") or ""
        remote = j.get("workplaceType") == "remote"
        el, lab = C.eligibility(location=loc, remote=remote) if loc else ([], "")
        if not el and j.get("country") and not remote: el = [j["country"]] if j["country"] in C.COUNTRIES else []
        out.append(item(id="lv" + j["id"][:12], title=j["text"], org=company.title(), type=jtype(j["text"], cat.get("commitment") or ""), url=j["hostedUrl"],
                        source="Lever boards", location=loc, remote=remote, eligible=el, label=loc, tags=[cat.get("team")],
                        summary=clean(j.get("descriptionPlain")), posted=day(int(j["createdAt"]) // 1000)))
    return out

SIMPLIFY_MAX = 450
def parse_simplify(d, now=None):
    """SimplifyJobs open-source internship list (MIT licensed GitHub repo)."""
    now = now or time.time()
    rows = [j for j in d if j.get("active") and j.get("is_visible", True) and now - j.get("date_posted", 0) < 60 * 86400]
    rows.sort(key=lambda j: -j.get("date_posted", 0))
    out = []
    for j in rows[:SIMPLIFY_MAX]:
        locs = j.get("locations") or []
        loc = "; ".join(locs[:3])
        remote = any(re.search("remote", l, re.I) for l in locs)
        codes = set(); [codes.update(C.detect_countries(l)) for l in locs]
        # Simplify lists US and Canada roles. "City, ST" with no country is a US state code.
        if not codes and any(re.search(r",\s*[A-Z]{2}$", l) for l in locs): codes.add("US")
        el = sorted(c for c in codes if c in C.COUNTRIES)
        out.append(item(id="sim" + j["id"][:12], title=j["title"], org=j["company_name"], type="internship", url=j["url"], source="SimplifyJobs",
                        location=loc, remote=remote, eligible=el, label=loc, tags=[j.get("category")] + (j.get("terms") or [])[:1],
                        summary=f'{j["company_name"]}: {j["title"]}. Terms: {", ".join(j.get("terms") or [])}.', posted=day(j["date_posted"])))
    return out

# ---------------------------------------------------------------- hackathons
def parse_devpost(pages):
    out = []
    for d in pages:
        for h in d.get("hackathons", []):
            if h.get("invite_only"): continue
            loc = h["displayed_location"]["location"]
            online = loc.lower() == "online"
            m = re.search(r"- ([A-Z][a-z]{2} \d{1,2}), (\d{4})", h["submission_period_dates"] or "")
            dl = None
            if m:
                try: dl = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%b %d %Y").strftime("%Y-%m-%d")
                except Exception: pass
            prize = clean(h.get("prize_amount") or "", 30)
            el, lab = (["*"], "Online") if online else C.eligibility(location=loc)
            out.append(item(id="dev" + str(h["id"]), title=h["title"], org=h.get("organization_name") or "Devpost", type="hackathon", url=h["url"].split("?")[0],
                            source="Devpost", summary=f'{h["registrations_count"]} registered. {h["submission_period_dates"]}. Check the eligibility rules on the page.',
                            location=loc, remote=online, eligible=el, label=lab, tags=[t["name"] for t in h.get("themes", [])][:3], deadline=dl,
                            prize=prize if prize and prize != "$0" else None))
    return out

# ---------------------------------------------------------------- RSS: scholarships, internships, fellowships
def classify(t):
    t = t.lower()
    if "hackathon" in t or "competition" in t or "challenge" in t or "contest" in t: return "hackathon"
    if "intern" in t or "traineeship" in t or "apprentice" in t: return "internship"
    if "scholarship" in t or "bursary" in t or "fellowship" in t or "grant" in t or "master" in t or "phd" in t or "funded" in t or "award" in t: return "scholarship"
    if "job" in t or "vacanc" in t or "recruit" in t or "hiring" in t: return "job"
    return None

def parse_deadline(text):
    m = re.search(r"Deadline:?\s*([A-Z][a-z]+ \d{1,2},? \d{4}|\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]+,? \d{4})", text)
    if not m: return None
    g = re.sub(r"(\d)(st|nd|rd|th)", r"\1", m.group(1)).replace(",", "")
    for fm in ("%B %d %Y", "%d %B %Y"):
        try: return datetime.strptime(g, fm).strftime("%Y-%m-%d")
        except Exception: pass
    return None

def parse_rss(xml_bytes, name, source_regions=None):
    out = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        title = clean(it.findtext("title"), 160); desc = it.findtext("description") or ""
        cats = [c.text for c in it.findall("category") if c.text]
        t = classify(title + " " + " ".join(cats))
        if not t: continue
        text = clean(title + ". " + desc, 1200)
        el, lab = C.eligibility(text=text, kind="call", source_regions=source_regions)
        pub = it.findtext("pubDate")
        try: posted = datetime.strptime(pub[:25], "%a, %d %b %Y %H:%M:%S").strftime("%Y-%m-%d")
        except Exception: posted = None
        link = it.findtext("link")
        out.append(item(id=hid("rss", link), title=title, org=name, type=t, url=link, source=name, summary=clean(desc), location="", remote=False,
                        eligible=el, label=lab, tags=[],
                        posted=posted, deadline=parse_deadline(clean(desc, 1500))))
    return out

OFA = "https://www.opportunitiesforafricans.com"
RSS_FEEDS = [("Opportunities for Africans", OFA + "/feed/", C.AFRICA), (  "Opportunities for Africans", OFA + "/category/internships/feed/", C.AFRICA),
             ("Opportunities for Africans", OFA + "/category/scholarships/feed/", C.AFRICA), ("Opportunities for Africans", OFA + "/category/fellowships/feed/", C.AFRICA),
             ("Opportunity Desk", "https://opportunitydesk.org/feed/", None), ("Opportunity Desk", "https://opportunitydesk.org/category/internships/feed/", None),
             ("Opportunity Desk", "https://opportunitydesk.org/category/scholarships/feed/", None),
             ("Scholars4Dev", "https://www.scholars4dev.com/feed/", C.DEVELOPING), ("Scholars4Dev", "https://www.scholars4dev.com/category/scholarships-for-developing-countries/feed/", C.DEVELOPING),
             ("Opportunities for Youth", "https://opportunitiesforyouth.org/feed/", None), ("Chevening", "https://www.chevening.org/feed/", None)]

# ---------------------------------------------------------------- curated evergreen free learning (hand picked)
CERTS = [("freeCodeCamp Certifications", "freeCodeCamp", "Web design, JavaScript, Python, data and ML. Free, project based.", "https://www.freecodecamp.org/learn", ["Web", "Python"]),
 ("CS50x: Introduction to Computer Science", "Harvard / edX", "Free course with a free certificate when you submit the projects.", "https://cs50.harvard.edu/x/", ["CS"]),
 ("Kaggle Learn Courses", "Kaggle", "Short free courses in Python, SQL and ML. Certificate on completion.", "https://www.kaggle.com/learn", ["Data", "ML"]),
 ("Microsoft Learn Training Paths", "Microsoft", "Free paths for Azure, AI and data, with skills badges.", "https://learn.microsoft.com/training/", ["Cloud", "AI"]),
 ("Cisco Networking Academy: Intro courses", "Cisco", "Free intro courses in networking and cybersecurity with digital badges.", "https://www.netacad.com/", ["Networking", "Security"]),
 ("Google Digital Garage", "Google", "Free digital marketing and career courses with certificates.", "https://learndigital.withgoogle.com/digitalgarage", ["Marketing"]),
 ("Elements of AI", "University of Helsinki", "Free intro to AI with a certificate, in many languages.", "https://www.elementsofai.com/", ["AI"]),
 ("Hugging Face Courses", "Hugging Face", "Free NLP, LLM and agents courses with certificates of completion.", "https://huggingface.co/learn", ["AI", "ML"]),
 ("Google Cloud Skills Boost: free labs", "Google Cloud", "Free introductory labs and learning paths with skill badges.", "https://www.cloudskillsboost.google/", ["Cloud"]),
 ("AWS Skill Builder: free digital training", "Amazon Web Services", "600+ free digital courses, including cloud fundamentals.", "https://skillbuilder.aws/", ["Cloud"]),
 ("Coursera Financial Aid", "Coursera", "Apply for financial aid or audit most courses free to learn at no cost.", "https://www.coursera.support/s/article/209819033-Apply-for-Financial-Aid-or-a-Scholarship", ["Courses"]),
 ("GitHub Student Developer Pack", "GitHub", "Free tools, cloud credits and courses for verified students.", "https://education.github.com/pack", ["Students", "Tools"])]

def curated():
    return [item(id="cert" + re.sub(r"\W", "", t)[:20], title=t, org=o, type="certificate", url=u, source="Curated", summary=s, location="Online",
                 remote=True, eligible=["*"], label="Online", tags=tg) for t, o, s, u, tg in CERTS]

# ---------------------------------------------------------------- registry
def fetch_json(url): return json.loads(http_get(url))

def src_remotive(): return parse_remotive(fetch_json("https://remotive.com/api/remote-jobs"))
def src_himalayas():
    out, cur = [], None
    for _ in range(8):
        d = fetch_json("https://himalayas.app/jobs/api?limit=20" + (f"&cursor={cur}" if cur else ""))
        out += parse_himalayas(d); cur = d.get("nextCursor")
        if not cur: break
        time.sleep(1)
    return out
def src_arbeitnow(): return parse_arbeitnow(fetch_json("https://www.arbeitnow.com/api/job-board-api"))
def src_remoteok(): return parse_remoteok(fetch_json("https://remoteok.com/api"))
def src_jobicy(): return parse_jobicy(fetch_json("https://jobicy.com/api/v2/remote-jobs?count=100"))
def src_workingnomads(): return parse_workingnomads(fetch_json("https://workingnomads.com/api/exposed_jobs/"))
def src_wwr(): return parse_wwr(http_get("https://weworkremotely.com/remote-jobs.rss"))
def src_greenhouse():
    out = []
    for c in GREENHOUSE:
        try: out += parse_greenhouse(fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{c}/jobs"), c)
        except Exception as e: print("  greenhouse", c, e)
        time.sleep(0.3)
    return out
def src_lever():
    out = []
    for c in LEVER:
        try: out += parse_lever(fetch_json(f"https://api.lever.co/v0/postings/{c}?mode=json"), c)
        except Exception as e: print("  lever", c, e)
    return out
def src_simplify(): return parse_simplify(fetch_json("https://raw.githubusercontent.com/SimplifyJobs/Summer2026-Internships/dev/.github/scripts/listings.json"))
def src_devpost():
    pages = []
    for p in range(1, 5):
        pages.append(fetch_json(f"https://devpost.com/api/hackathons?status[]=upcoming&status[]=open&per_page=40&page={p}")); time.sleep(1)
    return parse_devpost(pages)
def src_rss():
    out = []
    for name, url, reg in RSS_FEEDS:
        try: out += parse_rss(http_get(url), name, reg)
        except Exception as e: print("  rss", url, e)
        time.sleep(0.5)
    return out

SOURCES = {"remotive": src_remotive, "himalayas": src_himalayas, "arbeitnow": src_arbeitnow, "remoteok": src_remoteok, "jobicy": src_jobicy,
           "workingnomads": src_workingnomads, "wwr": src_wwr, "greenhouse": src_greenhouse, "lever": src_lever, "simplify": src_simplify,
           "devpost": src_devpost, "rss": src_rss, "curated": curated}

def fetch_all(only=None):
    items, report = [], {}
    for name, fn in SOURCES.items():
        if only and name not in only: continue
        try:
            got = fn(); items += got; report[name] = len(got)
        except Exception as e:
            report[name] = f"ERROR {e}"
    return items, report
