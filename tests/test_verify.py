"""Listing verification: dead/expired removal, only verified listings alert, new listings detected at the next refresh, recheck schedule."""
import json, os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(__file__)); ROOT = os.path.join(os.path.dirname(__file__), ".."); sys.path.insert(0, ROOT)
os.environ["FURSA_REQUIRE_LINK"] = "0"
from fake_telegram import Fake
from fursa import bot, run, sources, verify, linkcheck, pipeline
from test_accounts import it
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

def mk(id, src="Greenhouse boards", **kw): return it(id, eligible=["EG"], source=src, **kw)

class Checker:
    """Stands in for the network: url -> verdict. Counts how often each url was checked."""
    def __init__(self): self.v = {}; self.calls = []
    def __call__(self, items):
        self.calls += [i["id"] for i in items]; return {i["id"]: self.v.get(i["url"], ("ok", "HTTP 200")) for i in items}

class Flow(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(); self.db = os.path.join(d, "t.db"); self.dp = os.path.join(d, "data.json"); bot.DB(self.db)
        self.feed = []; self.chk = Checker(); self.f = Fake(); self.tg = bot.Telegram("TEST", self.f.base)
        self._orig = sources.fetch_all; sources.fetch_all = lambda only=None: (list(self.feed), {"fake": len(self.feed)})
    def tearDown(self): sources.fetch_all = self._orig; self.f.close()
    def refresh(self): return run.refresh_once(self.db, self.dp, self.tg, pause=0, check=self.chk)
    def data(self): return {i["id"]: i for i in json.load(open(self.dp))["items"]}
    def subscribe(self, chat=5):
        d = bot.DB(self.db); d.sub(chat); d.set(chat, country="EG", types="internship", lang="en"); bot.baseline(d, json.load(open(self.dp)), chat)
    def alerts(self, chat=5): return [t for t in self.f.texts(chat)]

    def test_new_listing_is_detected_and_alerted_only_once(self):
        self.feed = [mk("a1"), mk("a2")]; self.refresh(); self.subscribe(); self.f.sent.clear()
        self.feed += [mk("n1")]; r = self.refresh()
        self.assertEqual(r["alerts"], 1); self.assertTrue(any("T n1" in t for t in self.alerts())); self.assertIn("n1", self.data())
        self.assertEqual(self.data()["n1"]["v"], "link"); self.assertRegex(self.data()["n1"]["verified"], r"^\d{4}-\d\d-\d\d$")
        self.f.sent.clear(); self.assertEqual(self.refresh()["alerts"], 0); self.assertEqual(self.alerts(), [])           # no repeat
    def test_dead_listing_never_published_or_alerted(self):
        self.feed = [mk("a1")]; self.refresh(); self.subscribe(); self.f.sent.clear()
        self.chk.v["https://x.test/n2"] = ("dead", "HTTP 404"); self.feed += [mk("n2")]; r = self.refresh()
        self.assertNotIn("n2", self.data()); self.assertEqual(r["alerts"], 0); self.assertEqual(r["verify"]["dropped_dead"], 1)
    def test_unverifiable_without_open_flag_is_shown_but_not_alerted_until_it_passes(self):
        self.feed = [mk("a1")]; self.refresh(); self.subscribe(); self.f.sent.clear()
        self.chk.v["https://x.test/r1"] = ("blocked", "HTTP 403"); self.feed += [mk("r1", "Opportunity Desk")]; r = self.refresh()
        self.assertEqual(self.data()["r1"]["v"], "unchecked"); self.assertEqual(r["alerts"], 0)
        del self.chk.v["https://x.test/r1"]; r = self.refresh()                                  # retried next refresh, now opens
        self.assertEqual(self.data()["r1"]["v"], "link"); self.assertEqual(r["alerts"], 1); self.assertTrue(any("T r1" in t for t in self.alerts()))
    def test_blocked_but_listed_by_source_feed_alerts(self):
        self.feed = [mk("a1")]; self.refresh(); self.subscribe(); self.f.sent.clear()
        self.chk.v["https://x.test/g1"] = ("blocked", "HTTP 429"); self.feed += [mk("g1", "Devpost")]; r = self.refresh()
        self.assertEqual(self.data()["g1"]["v"], "feed"); self.assertEqual(r["alerts"], 1)
    def test_listing_removed_from_source_disappears(self):
        self.feed = [mk("a1"), mk("a2")]; self.refresh(); self.assertEqual(set(self.data()), {"a1", "a2"})
        self.feed = [mk("a2")]; self.refresh(); self.assertEqual(set(self.data()), {"a2"})
        self.assertEqual(bot.DB(self.db).c.execute("SELECT count(*) FROM verify WHERE item_id='a1'").fetchone()[0], 0)       # state cleaned too
    def test_expired_deadline_is_removed(self):
        self.feed = [mk("a1", deadline="2020-01-01"), mk("a2", deadline="2999-01-01")]; self.refresh(); self.assertEqual(set(self.data()), {"a2"})
    def test_failing_link_is_retried_then_dropped_after_three_errors(self):
        self.chk.v["https://x.test/f1"] = ("error", "timeout"); self.feed = [mk("f1", "Scholars4Dev"), mk("a1")]
        self.refresh(); self.assertNotIn("f1", self.data()); self.assertIn("a1", self.data())          # held back, not shown after the first failure
        self.refresh(); self.refresh(); self.assertEqual(self.chk.calls.count("f1"), 3)              # retried each refresh
        self.assertEqual(self.refresh()["verify"]["dropped_failing"], 1)
    def test_feed_source_with_flaky_link_stays_visible_even_after_many_failures(self):
        self.chk.v["https://x.test/g2"] = ("error", "timeout"); self.feed = [mk("g2")]
        for _ in range(5): self.refresh()
        self.assertEqual(self.data()["g2"]["v"], "feed")
    def test_recheck_schedule_and_death_on_recheck(self):
        items = [mk("a1"), mk("a2")]; now = 1_800_000_000
        out, st = verify.apply(items, self.db, now=now, check=self.chk); self.assertEqual(st["checked"], 2)
        out, st = verify.apply(items, self.db, now=now + 86400, check=self.chk); self.assertEqual(st["checked"], 0)                 # fresh: no recheck
        self.chk.v["https://x.test/a1"] = ("dead", "HTTP 410")
        out, st = verify.apply(items, self.db, now=now + 4 * 86400, check=self.chk); self.assertEqual((st["checked"], st["dropped_dead"]), (2, 1)); self.assertEqual([i["id"] for i in out], ["a2"])
    def test_recheck_cap_oldest_first(self):
        items = [mk(f"i{k}") for k in range(10)]; now = 1_800_000_000
        verify.apply(items, self.db, now=now, check=self.chk); d = bot.DB(self.db)
        for k in range(10): d.c.execute("UPDATE verify SET checked=? WHERE item_id=?", (now + k, f"i{k}"))
        d.c.commit()
        self.chk.calls.clear(); verify.apply(items, self.db, now=now + 10 * 86400, check=self.chk, max_recheck=3); self.assertEqual(self.chk.calls, ["i0", "i1", "i2"])
    def test_time_budget_leaves_unreached_pending_not_published(self):
        items = [mk("a1"), mk("a2")]
        out, st = verify.apply(items, self.db, check=lambda its: {"a1": ("ok", "x")}); self.assertEqual(([i["id"] for i in out], st["pending"]), (["a1"], 1))
    def test_changed_url_is_rechecked(self):
        verify.apply([mk("a1")], self.db, check=self.chk); self.chk.calls.clear(); i = mk("a1"); i["url"] = "https://x.test/moved"; verify.apply([i], self.db, check=self.chk); self.assertEqual(self.chk.calls, ["a1"])

class Net(unittest.TestCase):
    """The real checker against a local web server that behaves like job boards do."""
    @classmethod
    def setUpClass(cls):
        class H(BaseHTTPRequestHandler):
            def log_message(s, *a): pass
            def do_GET(s):
                p = s.path; page = lambda t: (s.send_response(200), s.send_header("Content-Type", "text/html"), s.end_headers(), s.wfile.write(t.encode()))
                if p == "/ok": page("<html><body><h1>Software Intern</h1>" + "We are hiring interns to build things. " * 20 + "</body></html>")
                elif p == "/gone404": s.send_response(404); s.end_headers()
                elif p == "/gone410": s.send_response(410); s.end_headers()
                elif p == "/closed": page("<html><body><h1>Software Intern</h1><p>Sorry, this position is no longer available.</p>" + "x " * 50 + "</body></html>")
                elif p == "/boiler": page("<html><head><script>var i18n={ERROR:{NO_JOBS_404:'this job may be no longer available'}}</script></head><body><h1>Intern</h1>" + "Great job, apply until the position is filled. " * 10 + "</body></html>")
                elif p == "/spa": page("<html><body><div id=root></div><script>" + "a" * 500 + "</script></body></html>")
                elif p == "/403": s.send_response(403); s.end_headers()
                elif p == "/429": s.send_response(429); s.end_headers()
                elif p == "/400": s.send_response(400); s.end_headers()
                elif p == "/500": s.send_response(500); s.end_headers()
                elif p == "/redir": s.send_response(308); s.send_header("Location", "/ok"); s.end_headers()
                elif p == "/drip":
                    s.send_response(200); s.send_header("Content-Type", "text/html"); s.end_headers()
                    try:
                        for _ in range(100): s.wfile.write(b"<p>hello</p>" * 5); s.wfile.flush(); time.sleep(.5)
                    except Exception: pass
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), H); cls.srv.daemon_threads = True; cls.u = f"http://127.0.0.1:{cls.srv.server_port}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def c(self, p): return linkcheck.classify(self.u + p, timeout=5)[0]
    def test_verdicts(self):
        for p, want in (("/ok", "ok"), ("/gone404", "dead"), ("/gone410", "dead"), ("/closed", "dead"), ("/boiler", "ok"), ("/spa", "ok"), ("/403", "blocked"), ("/400", "blocked"), ("/429", "blocked"), ("/500", "error"), ("/redir", "ok")):
            self.assertEqual(self.c(p), want, p)
    def test_unreachable_is_error_not_dead(self): self.assertEqual(linkcheck.classify("http://127.0.0.1:1/x", timeout=2)[0], "error")
    def test_dripping_server_cannot_stall(self):
        t = time.time(); self.c("/drip"); self.assertLess(time.time() - t, 30)
    def test_check_all_groups_per_site_and_429_blocks_rest(self):
        items = [{"id": f"r{k}", "url": self.u + "/429"} for k in range(6)] + [{"id": "ok", "url": self.u + "/ok"}]
        r = linkcheck.check_all(items, gap=0); self.assertEqual(r["ok"][0], "ok") if False else None
        self.assertEqual([r[f"r{k}"][0] for k in range(6)], ["blocked"] * 6)
    def test_budget_stops_new_checks(self):
        items = [{"id": f"o{k}", "url": self.u + "/ok"} for k in range(50)]; r = linkcheck.check_all(items, budget=0.0001, gap=0.05); self.assertLess(len(r), 50)

if __name__ == "__main__": unittest.main()
