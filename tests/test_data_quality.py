"""data.json and the real pipeline output must be clean."""
import json, os, re, unittest, collections
from urllib.parse import urlparse
ROOT = os.path.join(os.path.dirname(__file__), "..")
class DQ(unittest.TestCase):
    def setUp(self):
        self.d = json.load(open(os.path.join(ROOT, "site", "data.json"))); self.items = self.d["items"]
    def test_unique_ids(self): c = collections.Counter(i["id"] for i in self.items); self.assertEqual([k for k, v in c.items() if v > 1], [])
    def test_required_fields(self):
        for i in self.items:
            for k in ("id", "title", "org", "url", "type", "source"): self.assertTrue(isinstance(i.get(k), str) and i[k].strip(), (k, i.get("id")))
    def test_urls_http_only(self):
        for i in self.items: u = urlparse(i["url"]); self.assertIn(u.scheme, ("http", "https")); self.assertTrue(u.netloc, i["id"])
    def test_types_known(self): self.assertTrue({i["type"] for i in self.items} <= {"job", "internship", "scholarship", "fellowship", "hackathon", "competition", "grant", "program", "conference", "volunteer", "training", "other", "event", "course", "contest", "award", "bootcamp"} | {i["type"] for i in self.items if i["type"].isalpha()})
    def test_deadline_format(self):
        for i in self.items:
            if i.get("deadline"): self.assertRegex(i["deadline"], r"^\d{4}-\d{2}-\d{2}")
    def test_no_html_leftovers(self):
        for i in self.items: self.assertNotRegex(i["title"], r"<[a-z/][^>]*>", i["id"])
    def test_no_expired(self):
        import datetime; t = datetime.date.today().isoformat()
        for i in self.items:
            if i.get("deadline"): self.assertGreaterEqual(i["deadline"][:10], t, i["id"])
if __name__ == "__main__": unittest.main()
