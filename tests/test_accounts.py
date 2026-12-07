"""Accounts, Telegram linking, buttons, reminders, digests and anti-spam. Real HTTP server + fake Telegram API."""
import http.client, json, os, re, sys, tempfile, threading, time, unittest
sys.path.insert(0, os.path.dirname(__file__)); ROOT = os.path.join(os.path.dirname(__file__), ".."); sys.path.insert(0, ROOT)
from fake_telegram import Fake
from fursa import bot, server
from datetime import datetime, timedelta, timezone

def it(id, type="internship", eligible=("*",), **kw):
    d = {"id": id, "title": f"T {id}", "org": "Org", "type": type, "url": f"https://x.test/{id}", "source": "src", "summary": kw.pop("summary", ""),
         "location": "", "remote": False, "eligible": list(eligible), "tags": [], "posted": kw.pop("posted", "2026-12-01"), "deadline": None, "prize": None}
    d.update(kw); return d

class Client:
    def __init__(self, port): self.port, self.cookie = port, None
    def req(self, method, path, body=None, csrf=True, raw=False):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20); h = {"Content-Type": "application/json"}
        if csrf: h["X-Fursa"] = "1"
        if self.cookie: h["Cookie"] = self.cookie
        c.request(method, path, json.dumps(body) if body is not None else None, h); r = c.getresponse(); data = r.read()
        for k, v in r.getheaders():
            if k.lower() == "set-cookie": self.cookie = v.split(";")[0] if not v.split(";")[0].endswith("=") else None; self.setcookie = v
        c.close()
        return r.status, (data if raw else (json.loads(data) if data else None))

class Base(unittest.TestCase):
    def setUp(self):
        os.environ["FURSA_REQUIRE_LINK"] = "0"; os.environ["FURSA_REQUIRE_VERIFY"] = "0"
        self.dir = tempfile.mkdtemp(); self.dbp = os.path.join(self.dir, "t.db"); self.dp = os.path.join(self.dir, "data.json")
        self.today = datetime.now(timezone.utc).strftime("%Y-%m-%d"); soon = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d")
        self.data = {"items": [it("a", eligible=["EG"], posted=self.today), it("b", eligible=["US"]), it("c", "scholarship", ["*"], summary="python grant"), it("d", "job", ["EG"], remote=True), it("e", "hackathon", ["*"], deadline=soon)]}
        json.dump(self.data, open(self.dp, "w")); bot.DB(self.dbp)
        cls, H = server.make(self.dbp, self.dp, bot_name="testbot"); self.srv = cls(("127.0.0.1", 0), H); self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.f = Fake(); self.tg = bot.Telegram("TEST", self.f.base)
    def tearDown(self): self.srv.shutdown(); self.srv.server_close(); self.f.close()
    def db(self): return bot.DB(self.dbp)
    def poll(self): return bot.poll_once(self.db(), self.tg, self.data)
    def signup(self, email="a@x.com", pw="correct horse"):
        c = Client(self.port); s, o = c.req("POST", "/api/signup", {"email": email, "password": pw}); self.assertEqual(s, 201, o); return c
    def link(self, c, chat):
        s, o = c.req("POST", "/api/link-token"); self.assertEqual(s, 200, o); tok = o["url"].split("start=link_")[1]
        self.f.say(chat, "/start link_" + tok); self.poll(); return tok

class Auth(Base):
    def test_signup_login_logout_me(self):
        c = self.signup(); s, o = c.req("GET", "/api/me"); self.assertEqual(o["user"]["email"], "a@x.com")
        c.req("POST", "/api/logout"); s, o = c.req("GET", "/api/me"); self.assertIsNone(o["user"])
        s, o = c.req("POST", "/api/login", {"email": "A@x.com", "password": "correct horse"}); self.assertEqual(s, 200)
        s, o = c.req("GET", "/api/me"); self.assertEqual(o["user"]["email"], "a@x.com")
    def test_password_is_hashed_not_stored(self):
        self.signup(pw="s3cret-pass-word"); raw = open(self.dbp, "rb").read(); self.assertNotIn(b"s3cret-pass-word", raw)
        pw = self.db().c.execute("SELECT pw FROM users").fetchone()[0]; self.assertTrue(pw.startswith("scrypt$")); self.assertTrue(server.check_pw("s3cret-pass-word", pw)); self.assertFalse(server.check_pw("nope", pw))
    def test_two_hashes_of_same_password_differ(self): self.assertNotEqual(server.hash_pw("same-password"), server.hash_pw("same-password"))
    def test_session_token_not_stored_in_clear(self):
        c = self.signup(); tok = c.cookie.split("=")[1]; self.assertNotIn(tok.encode(), open(self.dbp, "rb").read())
    def test_cookie_flags(self):
        c = self.signup(); self.assertIn("HttpOnly", c.setcookie); self.assertIn("SameSite=Lax", c.setcookie)
    def test_validation_and_duplicates(self):
        c = Client(self.port)
        self.assertEqual(c.req("POST", "/api/signup", {"email": "nope", "password": "longenough1"})[0], 400)
        self.assertEqual(c.req("POST", "/api/signup", {"email": "b@x.com", "password": "short"})[0], 400)
        self.signup("dup@x.com"); self.assertEqual(Client(self.port).req("POST", "/api/signup", {"email": "DUP@x.com", "password": "longenough1"})[0], 409)
    def test_wrong_password_and_unknown_user_same_error(self):
        self.signup(); c = Client(self.port)
        a = c.req("POST", "/api/login", {"email": "a@x.com", "password": "wrong-wrong"}); b = c.req("POST", "/api/login", {"email": "zz@x.com", "password": "wrong-wrong"})
        self.assertEqual(a, b); self.assertEqual(a[0], 401)
    def test_login_throttle(self):
        self.signup(); c = Client(self.port)
        codes = [c.req("POST", "/api/login", {"email": "a@x.com", "password": "bad-bad-bad"})[0] for _ in range(10)]
        self.assertEqual(codes[:8], [401] * 8); self.assertEqual(codes[8], 429)
        self.assertEqual(c.req("POST", "/api/login", {"email": "a@x.com", "password": "correct horse"})[0], 429)   # even the right password waits
    def test_csrf_header_required(self):
        c = self.signup(); self.assertEqual(c.req("PUT", "/api/prefs", {"country": "US"}, csrf=False)[0], 403)
        self.assertEqual(Client(self.port).req("POST", "/api/signup", {"email": "q@x.com", "password": "longenough1"}, csrf=False)[0], 403)
    def test_endpoints_need_login(self):
        c = Client(self.port)
        for m, p in (("PUT", "/api/prefs"), ("POST", "/api/saved"), ("POST", "/api/link-token"), ("DELETE", "/api/telegram")): self.assertEqual(c.req(m, p, {})[0], 401, p)
    def test_prefs_validated(self):
        c = self.signup()
        self.assertEqual(c.req("PUT", "/api/prefs", {"country": "XX"})[0], 400); self.assertEqual(c.req("PUT", "/api/prefs", {"types": ["bogus"]})[0], 400)
        s, o = c.req("PUT", "/api/prefs", {"country": "EG", "types": ["job"], "keywords": "python, react", "remote": True, "mode": "digest"}); self.assertEqual(s, 200)
        self.assertEqual(o["user"]["country"], "EG"); self.assertEqual(o["user"]["keywords"], ["python", "react"]); self.assertEqual(o["user"]["mode"], "digest")
    def test_users_cannot_see_each_other(self):
        a = self.signup("a@x.com"); b = self.signup("b@x.com"); a.req("PUT", "/api/prefs", {"country": "US"}); a.req("POST", "/api/saved", {"id": "a"})
        s, o = b.req("GET", "/api/me"); self.assertIsNone(o["user"]["country"]); self.assertEqual(o["user"]["saved"], [])
    def test_saved_sync(self):
        c = self.signup(); c.req("POST", "/api/saved", {"id": "a"}); s, o = c.req("POST", "/api/saved", {"id": "c"}); self.assertEqual(set(o["saved"]), {"a", "c"})
        s, o = c.req("DELETE", "/api/saved", {"id": "a"}); self.assertEqual(o["saved"], ["c"])
    def test_static_and_traversal(self):
        c = Client(self.port); s, body = c.req("GET", "/", raw=True); self.assertEqual(s, 200); self.assertIn(b"Fursa", body)
        self.assertEqual(c.req("GET", "/../fursa/server.py")[0], 404); self.assertEqual(c.req("GET", "/%2e%2e/fursa/server.py")[0], 404)
        s, body = c.req("GET", "/data.json", raw=True); self.assertEqual(s, 200)

class Linking(Base):
    def test_full_link_flow_and_settings_come_from_account(self):
        c = self.signup(); c.req("PUT", "/api/prefs", {"country": "EG", "types": ["job"], "lang": "ar"})
        self.link(c, 100)
        self.assertEqual(c.req("GET", "/api/me")[1]["user"]["telegram"], True)
        self.assertIn("اتربطت", self.f.texts(100)[-1]); self.assertTrue(self.f.sent[-1]["reply_markup"]["inline_keyboard"])
        self.f.sent.clear(); self.f.say(100, "/latest"); self.poll(); t = " ".join(self.f.texts(100)); self.assertIn("T d", t); self.assertNotIn("T a", t)   # only the account's types (job)
        c.req("PUT", "/api/prefs", {"types": ["internship"]}); self.f.sent.clear(); self.f.say(100, "/latest"); self.poll(); t = " ".join(self.f.texts(100)); self.assertIn("T a", t); self.assertNotIn("T d", t)
    def test_bot_changes_reach_the_account(self):
        c = self.signup(); self.link(c, 100); self.f.say(100, "/country Egypt"); self.f.say(100, "/keywords python"); self.poll()
        u = c.req("GET", "/api/me")[1]["user"]; self.assertEqual(u["country"], "EG"); self.assertEqual(u["keywords"], ["python"])
    def test_token_is_single_use(self):
        c = self.signup(); tok = self.link(c, 100); self.f.sent.clear(); self.f.say(200, "/start link_" + tok); self.poll()
        self.assertIn("invalid", self.f.texts(200)[0]); self.assertIsNone(self.db().user_of_chat(200))
    def test_token_expires(self):
        c = self.signup(); s, o = c.req("POST", "/api/link-token"); tok = o["url"].split("link_")[1]
        d = self.db(); d.c.execute("UPDATE link_tokens SET expires=?", (bot.now() - 1,)); d.c.commit()
        self.f.say(100, "/start link_" + tok); self.poll(); self.assertIn("expired", self.f.texts(100)[0]); self.assertIsNone(self.db().user_of_chat(100))
    def test_garbage_token(self):
        self.f.say(100, "/start link_notatoken"); self.poll(); self.assertIn("invalid", self.f.texts(100)[0])
    def test_token_hashed_at_rest(self):
        c = self.signup(); s, o = c.req("POST", "/api/link-token"); tok = o["url"].split("link_")[1]; self.assertNotIn(tok.encode(), open(self.dbp, "rb").read())
    def test_one_telegram_per_account(self):
        c = self.signup(); self.link(c, 100)
        self.assertEqual(c.req("POST", "/api/link-token")[0], 409)       # website refuses a second link
        d = self.db(); tok = d.make_link_token(1); self.f.sent.clear(); self.f.say(200, "/start link_" + tok); self.poll()
        self.assertIn("already linked", self.f.texts(200)[0]); self.assertEqual(self.db().user_of_chat(100)["id"], 1); self.assertIsNone(self.db().user_of_chat(200))
    def test_one_account_per_telegram(self):
        a = self.signup("a@x.com"); b = self.signup("b@x.com"); self.link(a, 100)
        s, o = b.req("POST", "/api/link-token"); tok = o["url"].split("link_")[1]; self.f.sent.clear(); self.f.say(100, "/start link_" + tok); self.poll()
        self.assertIn("already linked", self.f.texts(100)[0]); self.assertFalse(b.req("GET", "/api/me")[1]["user"]["telegram"])
    def test_unlink_from_site_then_relink_other_chat(self):
        c = self.signup(); self.link(c, 100); self.assertEqual(c.req("DELETE", "/api/telegram")[0], 200)
        self.assertFalse(c.req("GET", "/api/me")[1]["user"]["telegram"]); self.link(c, 200); self.assertEqual(self.db().user_of_chat(200)["id"], 1)
        self.assertIsNone(self.db().user_of_chat(100))
    def test_unlink_from_bot(self):
        c = self.signup(); self.link(c, 100); self.f.say(100, "/unlink"); self.poll(); self.assertFalse(c.req("GET", "/api/me")[1]["user"]["telegram"])
    def test_alerts_go_to_the_right_chat_with_each_accounts_filters(self):
        a = self.signup("a@x.com"); b = self.signup("b@x.com")
        a.req("PUT", "/api/prefs", {"country": "EG", "types": ["internship"]}); b.req("PUT", "/api/prefs", {"country": "US", "types": ["internship"]})
        self.link(a, 100); self.link(b, 200)
        d2 = {"items": self.data["items"] + [it("NEW-EG", eligible=["EG"]), it("NEW-US", eligible=["US"])]}; self.f.sent.clear()
        bot.notify(self.db(), self.tg, d2); self.assertIn("NEW-EG", " ".join(self.f.texts(100))); self.assertNotIn("NEW-US", " ".join(self.f.texts(100)))
        self.assertIn("NEW-US", " ".join(self.f.texts(200))); self.assertNotIn("NEW-EG", " ".join(self.f.texts(200)))
    def test_saved_items_shared_between_site_and_bot(self):
        c = self.signup(); c.req("PUT", "/api/prefs", {"country": "EG"}); self.link(c, 100)
        c.req("POST", "/api/saved", {"id": "c"}); self.f.sent.clear(); self.f.say(100, "/saved"); self.poll(); self.assertIn("T c", " ".join(self.f.texts(100)))
        self.f.tap(100, "s:" + bot.ihash("a")); self.poll(); self.assertIn("a", c.req("GET", "/api/me")[1]["user"]["saved"])
    def test_unlinked_chat_still_works_standalone(self):
        self.f.say(300, "/country Egypt"); self.poll(); self.assertEqual(self.db().sub(300)["country"], "EG")

class Buttons(Base):
    def test_start_has_menu_buttons(self):
        self.f.say(1, "/start"); self.poll(); kb = self.f.sent[0]["reply_markup"]["inline_keyboard"]; self.assertGreaterEqual(sum(len(r) for r in kb), 14)   # first run: country picker
        self.assertTrue(all("callback_data" in b for r in kb for b in r))
        self.assertTrue(all(len(b["callback_data"].encode()) <= 64 for r in kb for b in r))
    def test_country_picker_sets_country(self):
        self.f.say(1, "/start"); self.f.tap(1, "cc"); self.poll(); kb = self.f.edits[-1]["reply_markup"]["inline_keyboard"]; self.assertGreaterEqual(sum(len(r) for r in kb), 14)
        self.f.tap(1, "c:EG"); self.poll(); self.assertEqual(self.db().sub(1)["country"], "EG"); self.assertTrue(self.f.answers)
    def test_types_toggle(self):
        self.f.say(1, "/start"); self.f.tap(1, "t:job"); self.f.tap(1, "t:scholarship"); self.poll(); self.assertEqual(self.db().sub(1)["types"], "job,scholarship")
        self.f.tap(1, "t:job"); self.poll(); self.assertEqual(self.db().sub(1)["types"], "scholarship"); self.f.tap(1, "t:*"); self.poll(); self.assertEqual(self.db().sub(1)["types"], "")
    def test_toggles_and_language(self):
        self.f.say(1, "/start"); [self.f.tap(1, d) for d in ("rm", "al", "md", "rd", "lg")]; self.poll(); s = self.db().sub(1)
        self.assertEqual((s["remote"], s["active"], s["mode"], s["remind"], s["lang"]), (1, 0, "digest", 0, "ar"))
    def test_alert_card_has_open_and_save_buttons(self):
        self.f.say(1, "/country EG"); self.poll(); d2 = {"items": self.data["items"] + [it("NEW1")]}; self.f.sent.clear(); bot.notify(self.db(), self.tg, d2)
        kb = self.f.sent[0]["reply_markup"]["inline_keyboard"][0]; self.assertTrue(kb[0]["url"].startswith("https://x.test/")); self.assertTrue(kb[1]["callback_data"].startswith("s:"))
    def test_save_button_toggles_and_updates_label(self):
        self.f.say(1, "/start"); self.f.tap(1, "s:" + bot.ihash("c")); self.poll(); self.assertEqual(self.db().saved("c1"), ["c"])
        self.assertIn("✅", json.dumps(self.f.markups[-1], ensure_ascii=False)); self.f.tap(1, "s:" + bot.ihash("c")); self.poll(); self.assertEqual(self.db().saved("c1"), [])
    def test_bad_callbacks_are_ignored(self):
        self.f.say(1, "/start"); [self.f.tap(1, d) for d in ("c:ZZ", "t:evil", "s:nothere", "zzz", "")]; self.poll(); self.assertEqual(len(self.f.answers), 5)
    def test_arabic_buttons(self):
        self.f.say(1, "/menu", "ar"); self.poll(); self.assertIn("الإعدادات", json.dumps(self.f.sent[0]["reply_markup"], ensure_ascii=False))

class Extras(Base):
    def test_deadline_reminder_once(self):
        self.f.say(1, "/country EG"); self.f.tap(1, "s:" + bot.ihash("e")); self.poll(); self.f.sent.clear()
        self.assertEqual(bot.remind(self.db(), self.tg, self.data), 1); self.assertIn("Deadline in 2 day", self.f.texts(1)[0]); self.assertEqual(bot.remind(self.db(), self.tg, self.data), 0)
    def test_reminder_respects_off_and_far_deadlines(self):
        self.f.say(1, "/country EG"); self.f.tap(1, "s:" + bot.ihash("e")); self.f.tap(1, "rd"); self.poll(); self.assertEqual(bot.remind(self.db(), self.tg, self.data), 0)
        self.f.tap(1, "rd"); self.poll(); self.assertEqual(bot.remind(self.db(), self.tg, self.data, days=1), 0)
    def test_reminder_for_linked_account(self):
        c = self.signup(); self.link(c, 100); c.req("POST", "/api/saved", {"id": "e"}); self.f.sent.clear(); self.assertEqual(bot.remind(self.db(), self.tg, self.data), 1)
    def test_digest_single_message_and_throttle(self):
        self.f.say(1, "/country EG"); self.f.say(1, "/digest on"); self.poll()
        d2 = {"items": self.data["items"] + [it(f"N{i}") for i in range(12)]}; self.f.sent.clear()
        self.assertEqual(bot.notify(self.db(), self.tg, d2), 1); self.assertEqual(len(self.f.sent), 1); self.assertIn("digest", self.f.texts(1)[0].lower()); self.assertIn("src", self.f.texts(1)[0])
        d3 = {"items": d2["items"] + [it("LATER")]}; self.assertEqual(bot.notify(self.db(), self.tg, d3), 0)    # within 20h
    def test_instant_per_run_cap_and_daily_cap(self):
        self.f.say(1, "/country EG"); self.poll(); d2 = {"items": self.data["items"] + [it(f"N{i}") for i in range(30)]}; self.f.sent.clear()
        bot.notify(self.db(), self.tg, d2); self.assertEqual(len([t for t in self.f.texts(1) if t.startswith("<b>")]), 5); self.assertTrue(any(t.startswith("+") for t in self.f.texts(1)))
        d = self.db(); d.c.execute("UPDATE sent SET ts=? WHERE ts>0", (bot.now(),)); d.mark(1, [f"x{i}" for i in range(20)], bot.now())
        d3 = {"items": d2["items"] + [it("Z1")]}; self.f.sent.clear(); self.assertEqual(bot.notify(self.db(), self.tg, d3), 0)
    def test_rate_limit_drops_flood(self):
        for _ in range(40): self.f.say(1, "/help")
        self.poll(); n = len(self.f.texts(1)); self.assertEqual(n, 26); self.assertIn("Slow down", self.f.texts(1)[-1])   # 25 answered + one notice
    def test_smart_ranking_prefers_keyword_and_country_specific(self):
        self.f.say(1, "/country EG"); self.f.say(1, "/keywords python"); self.poll(); s = self.db().sub(1)
        top = bot.current(self.data, s)[0]; self.assertEqual(top["id"], "c")
        self.f.say(2, "/country EG"); self.poll(); s = self.db().sub(2); order = [i["id"] for i in bot.current(self.data, s)]; self.assertLess(order.index("a"), order.index("c"))
    def test_blocked_user_deactivated(self):
        self.f.say(1, "/country EG"); self.poll(); self.f.block.add(1); d2 = {"items": self.data["items"] + [it("N1")]}; bot.notify(self.db(), self.tg, d2); self.assertEqual(self.db().sub(1)["active"], 0)

class Design(Base):
    def test_onboarding_start_country_types_done(self):
        self.f.say(1, "/start"); self.f.tap(1, "c:EG"); self.f.tap(1, "t:internship"); self.f.tap(1, "m"); self.poll()
        self.assertIn("Welcome to Fursa", self.f.texts(1)[0]); s = self.db().sub(1); self.assertEqual((s["country"], s["types"]), ("EG", "internship"))
        self.assertIn("Fursa", self.f.edits[-1]["text"]); k = self.f.edits[-1]["reply_markup"]["inline_keyboard"]; self.assertEqual(sum(len(r) for r in k), 3)   # main menu: 3 buttons
    def test_main_menu_is_small_and_settings_holds_the_rest(self):
        self.f.say(1, "/country EG"); self.f.say(1, "/menu"); self.f.tap(1, "st"); self.poll()
        self.assertEqual(sum(len(r) for r in self.f.sent[-1]["reply_markup"]["inline_keyboard"]), 3); self.assertIn("Settings", self.f.edits[-1]["text"]); self.assertLessEqual(sum(len(r) for r in self.f.edits[-1]["reply_markup"]["inline_keyboard"]), 8)
    def test_arabic_card_one_fact_per_line_and_rtl(self):
        dl = (datetime.now(timezone.utc) + timedelta(days=5)).strftime("%Y-%m-%d")
        i = it("x", "scholarship", ["*"], location="Region or country specific", source="Opportunities for Youth", deadline=dl, prize="$1,000")
        t = bot.fmt(i, "ar"); self.assertNotIn("Region or country", t); self.assertIn("باقي 5 أيام", t); self.assertIn("المصدر: <a", t); self.assertIn("النوع: منحة", t); self.assertIn("الجايزة: 1,000 USD", t)
        lines = t.split("\n"); self.assertTrue(all(l.startswith("\u200f") for l in lines if l)); self.assertNotIn("المكان", t)
        self.assertEqual(len(re.findall("[\U0001F300-\U0001FAFF]", t)), 0)       # no emoji in cards
        self.assertIn('href="https://x.test/x"', t)
    def test_unknown_values_are_hidden(self):
        t = bot.fmt(it("x", "hackathon", prize=None, location="Worldwide"), "ar"); self.assertNotIn("الجايزة", t); self.assertNotIn("آخر ميعاد", t); self.assertNotIn("المكان", t)
    def test_english_card(self):
        t = bot.fmt(it("x", "job", remote=True, location="Worldwide", source="Remote OK", prize="$80,000 - $120,000"), "en"); self.assertIn("Where: Remote", t); self.assertNotIn("Worldwide", t); self.assertIn("Salary: 80,000 - 120,000 USD", t); self.assertIn("Source: <a", t)
    def test_zero_prize_is_dropped(self):
        from fursa.sources import clean_prize
        self.assertIsNone(clean_prize("$ 0")); self.assertIsNone(clean_prize("")); self.assertIsNone(clean_prize("0")); self.assertEqual(clean_prize("$ 150"), "$150"); self.assertEqual(clean_prize("$ 35,000"), "$35,000")
    def test_latest_is_one_scan_list_and_number_opens_card(self):
        self.data["items"] += [it(f"N{i}", eligible=["EG"]) for i in range(12)]
        self.f.say(1, "/country EG"); self.poll(); self.f.sent.clear(); self.f.say(1, "/latest"); self.poll()
        self.assertEqual(len(self.f.sent), 1); kb = self.f.sent[0]["reply_markup"]["inline_keyboard"]; self.assertEqual(len(kb[0]), 5); self.assertEqual(self.f.sent[0]["text"].count("①②③④⑤"[0]), 1)
        self.f.tap(1, "pg:l:1"); self.poll(); self.assertIn("6-10", self.f.edits[-1]["text"])
        self.f.sent.clear(); self.f.tap(1, self.f.edits[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]); self.poll()
        self.assertEqual(len(self.f.sent), 1); self.assertIn("النوع" if False else "Type:", self.f.sent[0]["text"]); self.assertIn("callback_data", json.dumps(self.f.sent[0]["reply_markup"]))
    def test_callback_data_fits_telegram_limit(self):
        self.data["items"] += [it(f"N{i}" * 20, eligible=["EG"]) for i in range(6)]; self.f.say(1, "/country EG"); self.poll(); self.f.sent.clear(); self.f.say(1, "/latest"); self.poll()
        for r in self.f.sent[0]["reply_markup"]["inline_keyboard"]:
            for b in r: self.assertLessEqual(len(b.get("callback_data", "").encode()), 64)
    def test_saved_list_view(self):
        self.f.say(1, "/country EG"); self.f.tap(1, "s:" + bot.ihash("c")); self.f.say(1, "/saved"); self.poll(); self.assertIn("T c", self.f.sent[-1]["text"]); self.assertIn("✅ ①", json.dumps(self.f.sent[-1]["reply_markup"], ensure_ascii=False))

class FirstTimeUser(Base):
    """Walk every screen like a new user. Every tap must visibly do something: a screen change or a toast, never silence."""
    def test_walkthrough_every_tap_answers(self):
        f = self.f; f.say(9, "/start", "ar"); self.poll()
        first = f.sent[0]; self.assertIn("اختار بلدك", first["text"]); self.assertGreaterEqual(sum(len(r) for r in first["reply_markup"]["inline_keyboard"]), 14)
        steps = ["c:EG", "t:internship", "t:job", "t:job", "t:*", "t:scholarship", "ok", "st", "al", "al", "md", "md", "rm", "rm", "lg", "lg", "tt", "c:EG" if False else "cc", "c:SA", "ok", "lt", "pg:l:0", "noop", "sv", "m", "st", "lk", "m"]
        for d in steps:
            n_a, n_e, n_s = len(f.answers), len(f.edits), len(f.sent); f.tap(9, d); self.poll()
            self.assertEqual(len(f.answers), n_a + 1, d)                                              # Telegram spinner always cleared
            if d not in ("noop",): self.assertTrue(len(f.edits) > n_e or len(f.sent) > n_s, "tap did nothing visible: " + d)
        toasts = [a.get("text") for a in f.answers]
        self.assertIn("اتضاف: تدريب", toasts); self.assertIn("اتشال: وظيفة مبتدئين", toasts); self.assertIn("التنبيهات اتوقفت", toasts); self.assertIn("هيوصلك ملخص واحد في اليوم", toasts)
        self.assertTrue(any("فرصة مناسبة دلوقتي" in (t or "") for t in toasts))
        done = [e for e in f.edits if "اتحفظ." in e["text"]]; self.assertTrue(done and "فرصة مناسبة" in done[0]["text"])      # Done screen confirms and gives a count
        self.assertEqual(self.db().sub(9)["country"], "SA")
    def test_empty_results_explain_what_to_do(self):
        self.f.say(1, "/country EG"); self.f.say(1, "/types hackathon"); self.f.say(1, "/keywords zzzzqqq"); self.f.say(1, "/latest"); self.poll(); self.assertIn("Nothing new matches", self.f.texts(1)[-1])
    def test_save_gives_confirmation_toast(self):
        self.f.say(1, "/start"); self.f.tap(1, "s:" + bot.ihash("c")); self.poll(); self.assertIn("Saved", self.f.answers[-1]["text"]); self.f.tap(1, "s:" + bot.ihash("c")); self.poll(); self.assertIn("Removed", self.f.answers[-1]["text"])
def kbhash(cd): return cd.split(":")[-1]
if __name__ == "__main__": unittest.main()
