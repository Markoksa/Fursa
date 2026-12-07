import os, sys, unittest
import os; os.environ["FURSA_REQUIRE_LINK"] = "0"   # these tests cover the standalone (ungated) mode
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fake_telegram import Fake
from fursa import bot

def it(id, type="internship", eligible=("*",), **kw):
    d = {"id": id, "title": f"T {id}", "org": "Org", "type": type, "url": f"https://x.test/{id}", "source": "s", "summary": kw.pop("summary", ""),
         "location": "", "remote": False, "eligible": list(eligible), "tags": [], "posted": kw.pop("posted", "2026-12-01"), "deadline": None, "prize": None}
    d.update(kw); return d

class T(unittest.TestCase):
    def setUp(self):
        self.f = Fake(); self.tg = bot.Telegram("TEST", self.f.base); self.db = bot.DB()
        self.data = {"items": [it("a", eligible=["EG"]), it("b", eligible=["US"]), it("c", "scholarship", ["*"], summary="python grant"), it("d", "job", ["EG"], remote=True)]}
    def tearDown(self): self.f.close()
    def run_cmds(self, *cmds, chat=1, lang="en"):
        for c in cmds: self.f.say(chat, c, lang)
        bot.poll_once(self.db, self.tg, self.data)
    def test_start_welcome(self):
        self.run_cmds("/start"); self.assertIn("Welcome to Fursa", self.f.texts()[0])
    def test_arabic_user_gets_arabic(self):
        self.run_cmds("/start", lang="ar"); self.assertIn("أهلا", self.f.texts()[0])
    def test_country_by_name_code_arabic(self):
        for arg in ("Egypt", "eg", "مصر"):
            self.db = bot.DB(); self.f.sent.clear(); self.run_cmds("/country " + arg); self.assertEqual(self.db.sub(1)["country"], "EG", arg)
    def test_unknown_country(self):
        self.run_cmds("/country Atlantis"); self.assertIn("Supported", self.f.texts()[0]); self.assertIsNone(self.db.sub(1)["country"])
    def test_latest_needs_country(self):
        self.run_cmds("/latest"); self.assertIn("country first", self.f.texts()[0])
    def test_latest_filters_by_country(self):
        self.run_cmds("/country Egypt"); self.f.sent.clear()
        bot.poll_once(self.db, self.tg, self.data); self.f.say(1, "/latest"); bot.poll_once(self.db, self.tg, self.data)
        t = " ".join(self.f.texts()); self.assertIn("T a", t); self.assertIn("T c", t); self.assertIn("T d", t); self.assertNotIn("T b", t)
    def test_types_and_keywords_and_remote(self):
        self.run_cmds("/country EG", "/types scholarship"); self.f.sent.clear(); self.f.say(1, "/latest"); bot.poll_once(self.db, self.tg, self.data)
        self.assertEqual(len(self.f.texts()), 1); self.assertIn("T c", self.f.texts()[0])
        self.f.sent.clear(); self.run_cmds("/types all", "/keywords python"); self.f.say(1, "/latest"); bot.poll_once(self.db, self.tg, self.data); self.assertIn("T c", self.f.texts()[-1])
        self.f.sent.clear(); self.run_cmds("/keywords -", "/remote on"); self.f.say(1, "/latest"); bot.poll_once(self.db, self.tg, self.data); self.assertIn("T d", self.f.texts()[-1]); self.assertEqual(len([t for t in self.f.texts() if t.startswith("<b>")]), 1)
    def test_types_arabic_aliases(self):
        self.run_cmds("/country EG", "/types منح تدريب"); self.assertEqual(self.db.sub(1)["types"], "scholarship,internship")
    def test_bad_type(self):
        self.run_cmds("/country EG", "/types pizza"); self.assertIn("Choose from", self.f.texts()[-1])
    def test_baseline_then_only_new_alerts(self):
        self.run_cmds("/country EG")
        self.assertEqual(bot.notify(self.db, self.tg, self.data), 0)               # existing items are baseline, no flood
        self.data["items"].append(it("e", eligible=["EG"], posted="2026-12-06")); self.data["items"].append(it("f", eligible=["US"]))
        self.f.sent.clear(); self.assertEqual(bot.notify(self.db, self.tg, self.data), 1)
        self.assertIn("T e", self.f.texts()[0]); self.assertEqual(bot.notify(self.db, self.tg, self.data), 0)   # no duplicates
    def test_settings_change_does_not_resend_old(self):
        self.run_cmds("/country EG", "/country US"); self.assertEqual(bot.notify(self.db, self.tg, self.data), 0)
    def test_pause_then_resume_gets_missed(self):
        self.run_cmds("/country EG", "/pause"); self.data["items"].append(it("e", eligible=["EG"]))
        self.assertEqual(bot.notify(self.db, self.tg, self.data), 0); self.run_cmds("/resume"); self.f.sent.clear()
        self.assertEqual(bot.notify(self.db, self.tg, self.data), 1)
    def test_per_user_cap_and_more_message(self):
        self.run_cmds("/country EG")
        for n in range(8): self.data["items"].append(it(f"n{n}", eligible=["EG"]))
        self.f.sent.clear(); self.assertEqual(bot.notify(self.db, self.tg, self.data, per_user=5), 5); self.assertTrue(self.f.texts()[-1].startswith("+3"))
        self.assertEqual(bot.notify(self.db, self.tg, self.data), 0)
    def test_two_users_are_independent(self):
        self.run_cmds("/country EG", chat=1); self.run_cmds("/country US", chat=2); self.data["items"] += [it("e", eligible=["EG"]), it("g", eligible=["US"])]
        self.f.sent.clear(); bot.notify(self.db, self.tg, self.data)
        self.assertTrue(any("T e" in t for t in self.f.texts(1))); self.assertFalse(any("T g" in t for t in self.f.texts(1)))
        self.assertTrue(any("T g" in t for t in self.f.texts(2))); self.assertFalse(any("T e" in t for t in self.f.texts(2)))
    def test_blocked_user_is_deactivated(self):
        self.run_cmds("/country EG"); self.data["items"].append(it("e", eligible=["EG"])); self.f.block.add(1)
        bot.notify(self.db, self.tg, self.data); self.assertEqual(self.db.sub(1)["active"], 0)
    def test_html_escaped(self):
        self.run_cmds("/country EG"); self.data["items"].append(it("e", eligible=["EG"], title="A <b>&</b> B")); self.f.sent.clear(); bot.notify(self.db, self.tg, self.data)
        self.assertIn("A &lt;b&gt;&amp;&lt;/b&gt; B", self.f.texts()[0])
    def test_status_and_lang(self):
        self.run_cmds("/country EG", "/lang ar", "/status"); self.assertIn("البلد", self.f.texts()[-1])
    def test_offset_advances_no_replay(self):
        self.run_cmds("/start"); n = len(self.f.sent); bot.poll_once(self.db, self.tg, self.data); self.assertEqual(len(self.f.sent), n)
    def test_unknown_command(self):
        self.run_cmds("/nope"); self.assertIn("/help", self.f.texts()[0])
    def test_bad_token(self):
        r = bot.Telegram("WRONG", self.f.base).send(1, "x"); self.assertFalse(r["ok"]); self.assertEqual(r["http"], 401)
    def test_expired_not_alerted(self):
        self.run_cmds("/country EG"); self.data["items"].append(it("old", eligible=["EG"], deadline="2020-01-01")); self.f.sent.clear()
        self.assertEqual(bot.notify(self.db, self.tg, self.data), 0)
    def test_attribution_source_name_and_exact_listing_link(self):
        self.run_cmds("/country EG")
        for n, (src, url) in enumerate([("Remote OK", "https://remoteOK.com/remote-jobs/abc-1"), ("Remotive", "https://remotive.com/remote-jobs/x/y-2")]):
            self.data["items"].append(it(f"z{n}", "job", ["*"], source=src, url=url, remote=True))
        self.f.sent.clear(); bot.notify(self.db, self.tg, self.data)
        t = "\n".join(self.f.texts())
        for src, url in [("Remote OK", "https://remoteOK.com/remote-jobs/abc-1"), ("Remotive", "https://remotive.com/remote-jobs/x/y-2")]:
            self.assertIn(f'<a href="{url}">{src}</a>', t)
        self.assertNotIn("nofollow", t.lower()); self.assertNotIn("real-time", t.lower())
if __name__ == "__main__": unittest.main()
