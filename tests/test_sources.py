import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fursa import sources as S
F = os.path.join(os.path.dirname(__file__), "fixtures")
def J(n):
    with open(os.path.join(F, n), encoding="utf-8") as f: return json.load(f)
def B(n):
    with open(os.path.join(F, n), "rb") as f: return f.read()
REQ = ["id", "title", "org", "type", "url", "source", "eligible", "tags", "location", "remote"]
TYPES = {"job", "internship", "scholarship", "hackathon", "certificate"}

class T(unittest.TestCase):
    def check(self, items, name, minimum=1):
        self.assertGreaterEqual(len(items), minimum, f"{name}: no items parsed")
        for i in items:
            for k in REQ: self.assertIn(k, i, f"{name} missing {k}")
            self.assertIn(i["type"], TYPES); self.assertTrue(i["url"].startswith("http"), (name, i["url"])); self.assertTrue(i["title"])
            self.assertIsInstance(i["eligible"], list)
        self.assertEqual(len({i["id"] for i in items}), len(items), f"{name}: duplicate ids")
    def test_remotive(self): self.check(S.parse_remotive(J("remotive.json")), "remotive")
    def test_himalayas(self): self.check(S.parse_himalayas(J("himalayas.json")), "himalayas", 0)
    def test_arbeitnow(self):
        its = S.parse_arbeitnow(J("arbeitnow.json")); self.check(its, "arbeitnow")
        self.assertTrue(all(len(set(x.strip() for x in i["location"].split(","))) == len([x for x in i["location"].split(",")]) for i in its), "duplicate city names")
    def test_remoteok(self): self.check(S.parse_remoteok(J("remoteok.json")), "remoteok", 0)
    def test_jobicy(self): self.check(S.parse_jobicy(J("jobicy.json")), "jobicy", 0)
    def test_greenhouse(self): self.check(S.parse_greenhouse(J("greenhouse.json"), "stripe"), "greenhouse")
    def test_lever(self): self.check(S.parse_lever(J("lever.json"), "spotify"), "lever")
    def test_simplify(self):
        its = S.parse_simplify(J("simplify.json"), now=max(x["date_posted"] for x in J("simplify.json")) + 86400); self.check(its, "simplify")
        self.assertTrue(all(i["type"] == "internship" for i in its))
    def test_devpost(self):
        its = S.parse_devpost([J("devpost.json")]); self.check(its, "devpost")
        online = [i for i in its if i["remote"]]; self.assertTrue(all(i["eligible"] == ["*"] for i in online))
    def test_ofa_rss(self):
        its = S.parse_rss(B("ofa.xml"), "Opportunities for Africans", S.C.AFRICA); self.check(its, "ofa")
    def test_wwr(self): self.check(S.parse_wwr(B("wwr.xml")), "wwr", 0)
    def test_curated(self):
        its = S.curated(); self.check(its, "curated", 8); self.assertTrue(all(i["eligible"] == ["*"] for i in its))
    def test_deadline_parse(self):
        self.assertEqual(S.parse_deadline("Application Deadline: December 17, 2026 Applications"), "2026-12-17")
        self.assertEqual(S.parse_deadline("Deadline: 5 January 2027"), "2027-01-05"); self.assertIsNone(S.parse_deadline("no date here"))
    def test_clean(self): self.assertEqual(S.clean("<p>a&nbsp;b</p>"), "a b"); self.assertEqual(S.clean("x" * 300, 10), "xxxxxxxxxx…")
    def test_junior_filter(self):
        self.assertTrue(S.JUNIOR.search("Software Engineering Intern")); self.assertFalse(S.JUNIOR.search("Senior Staff Engineer"))
if __name__ == "__main__": unittest.main()
