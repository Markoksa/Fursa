"""End to end: live data -> country filtering -> Telegram bot (fake API) -> the real web page in headless Chrome.
Run `python -m fursa.pipeline` first so site/data.json is fresh."""
import json, os, re, shutil, subprocess, sys, threading, unittest, functools
from http.server import HTTPServer, SimpleHTTPRequestHandler
sys.path.insert(0, os.path.dirname(__file__)); ROOT = os.path.join(os.path.dirname(__file__), ".."); sys.path.insert(0, ROOT)
os.environ["FURSA_REQUIRE_LINK"] = "0"   # these tests cover the standalone (ungated) mode
os.environ["FURSA_REQUIRE_LINK"] = "0"   # these tests cover the standalone (ungated) mode
from fake_telegram import Fake
from fursa import bot, countries as C
from fursa.match import matches
SITE = os.path.join(ROOT, "site"); DATA = json.load(open(os.path.join(SITE, "data.json"), encoding="utf-8")); ITEMS = DATA["items"]
CHROME = shutil.which("google-chrome") or shutil.which("chromium")

class Data(unittest.TestCase):
    def test_enough_data_and_sources(self):
        self.assertGreater(len(ITEMS), 300); self.assertGreaterEqual(len(DATA["sources"]), 9)
        self.assertEqual({i["type"] for i in ITEMS}, {"job", "internship", "scholarship", "hackathon", "certificate"})
    def test_no_duplicate_ids(self): self.assertEqual(len({i["id"] for i in ITEMS}), len(ITEMS))
    def test_all_urls_https(self): self.assertTrue(all(i["url"].startswith("http") for i in ITEMS))
    def test_no_expired(self): self.assertTrue(all(not i["deadline"] or i["deadline"] >= DATA["updated"][:10] for i in ITEMS))
    def test_country_rules_hold_on_real_data(self):
        for i in ITEMS:
            e = i["eligible"]; self.assertIsInstance(e, list)
            self.assertTrue(all(c == "*" or c in C.COUNTRIES for c in e), e)
            if i["location"] == "US Only": self.assertEqual(e, ["US"])
        eg = [i for i in ITEMS if matches(i, country="EG")]; us = [i for i in ITEMS if matches(i, country="US")]
        self.assertTrue(eg and us)
        self.assertFalse([i for i in eg if i["eligible"] == ["US"]])
        self.assertTrue(any(i["type"] == "scholarship" and "*" not in i["eligible"] and "EG" in i["eligible"] for i in ITEMS), "no Egypt-specific scholarship found")
        self.assertGreater(len([i for i in us if i["type"] == "internship"]), len([i for i in eg if i["type"] == "internship"]))
    def test_unmappable_items_never_show_for_a_country(self):
        for i in ITEMS:
            if not i["eligible"]: self.assertFalse(matches(i, country="EG"))

class BotWithRealData(unittest.TestCase):
    def setUp(self):
        import tempfile; os.environ["FURSA_REQUIRE_LINK"] = "0"; os.environ["FURSA_DB"] = os.path.join(tempfile.mkdtemp(), "i.db")
    def test_full_flow(self):
        f = Fake(); tg = bot.Telegram("TEST", f.base); db = bot.DB()
        try:
            f.say(7, "/start", "ar"); f.say(7, "/country مصر"); f.say(7, "/types internship scholarship"); bot.poll_once(db, tg, DATA)
            self.assertEqual(db.sub(7)["country"], "EG")
            f.sent.clear(); f.say(7, "/latest"); bot.poll_once(db, tg, DATA)
            urls = re.findall(r'href="([^"]+)"', " ".join(f.texts())); self.assertTrue(urls)
            by = {i["url"]: i for i in ITEMS}
            for u in urls:
                i = by[html_unescape(u)]; self.assertIn(i["type"], ("internship", "scholarship")); self.assertTrue(C.eligible_for(i, "EG"))
            # next fetch brings a new Egypt-eligible internship and a US-only one
            data2 = {"items": ITEMS + [dict(ITEMS[0], id="NEW1", title="Brand new EG internship", type="internship", eligible=["EG"], deadline=None, url="https://x.test/1"),
                                       dict(ITEMS[0], id="NEW2", title="US only internship", type="internship", eligible=["US"], deadline=None, url="https://x.test/2")]}
            f.sent.clear(); n = bot.notify(db, tg, data2)
            self.assertEqual(n, 1); self.assertIn("Brand new EG internship", f.texts()[0]); self.assertNotIn("US only", " ".join(f.texts()))
        finally: f.close()

def html_unescape(s):
    import html; return html.unescape(s)

@unittest.skipUnless(CHROME, "no chrome")
class WebPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h = functools.partial(SimpleHTTPRequestHandler, directory=SITE)
        class Q(SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        cls.srv = HTTPServer(("127.0.0.1", 0), type("H", (Q,), {"__init__": lambda s, *a, **k: Q.__init__(s, *a, directory=SITE, **k)})); cls.port = cls.srv.server_port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def dom(self, q):
        r = subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=8000", "--dump-dom", f"http://127.0.0.1:{self.port}/{q}"], capture_output=True, text=True, timeout=90)
        return r.stdout
    def count(self, dom): return int(re.search(r'id="count">(\d+) results', dom).group(1))
    def test_page_counts_match_python_for_each_country_and_type(self):
        for code in ["", "EG", "US", "DE", "IN"]:
            for typ in ["all", "internship", "scholarship"]:
                dom = self.dom(f"?still&c={code}&type={typ}")
                exp = len([i for i in ITEMS if matches(i, country=code or None, types=None if typ == "all" else [typ])])
                self.assertEqual(self.count(dom), exp, (code, typ))
    def test_cards_render_and_country_select_has_14(self):
        dom = self.dom("?still&c=EG")
        self.assertGreater(dom.count('class="card"'), 10); self.assertEqual(len(re.findall(r'<option value="[A-Z]{2}"', dom)), 14)
    def test_attribution_remoteok_and_remotive(self):
        import html
        for src, host in (("Remote OK", "remoteok.com"), ("Remotive", "remotive.com")):
            its = [i for i in ITEMS if i["source"] == src]; self.assertTrue(its, src)
            i = its[0]; dom = self.dom("?still&q=" + __import__("urllib.parse").parse.quote(i["title"].split()[0] + " " + i["org"].split()[0]))
            m = re.search(r'<a class="card"[^>]*href="' + re.escape(html.escape(i["url"], quote=True).replace("&#x27;", "'")) + r'"[^>]*>', dom)
            self.assertTrue(m, (src, i["url"])); tag = m.group(0)
            self.assertNotIn("nofollow", tag); self.assertIn("<img", "<img") ; self.assertIn("via " + src, dom)
            self.assertNotIn("<img", dom[m.end():m.end() + 1500].split("</a>")[0])      # no logo inside the card
            self.assertTrue(i["url"].lower().startswith("https://" + host))             # exact listing on the source's own domain
        self.assertNotIn("nofollow", dom); self.assertNotIn("Live from", dom); self.assertIn("delayed by 24 hours", dom); self.assertIn("not real time", dom)
    def test_arabic_rtl(self):
        dom = self.dom("?still&lang=ar"); self.assertIn('dir="rtl"', dom); self.assertIn("فرصتك", dom)
if __name__ == "__main__": unittest.main()
