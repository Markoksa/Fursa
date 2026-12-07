"""Email verification, password reset, account deletion, legal pages. Real HTTP server + local SMTP sink + fake Telegram."""
import os, re, sys, time, unittest, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from test_accounts import Base, Client
from smtp_sink import Sink
from fursa import bot, server

def token(msg, kind): return re.search(r"#" + kind + r"=([\w\-]+)", msg["body"]).group(1)

class Mail(Base):
    def setUp(self):
        super().setUp(); self.sink = Sink()
        os.environ.update(FURSA_REQUIRE_VERIFY="1", FURSA_SMTP_HOST="127.0.0.1", FURSA_SMTP_PORT=str(self.sink.port), FURSA_SMTP_INSECURE="1", FURSA_SITE_URL="https://fursa.test", FURSA_MAIL_FROM="Fursa <noreply@fursa.test>")
        os.environ.pop("FURSA_SMTP_USER", None)
    def tearDown(self):
        super().tearDown(); self.sink.close()
        for k in ("FURSA_REQUIRE_VERIFY", "FURSA_SMTP_HOST", "FURSA_SMTP_PORT", "FURSA_SMTP_INSECURE", "FURSA_SITE_URL", "FURSA_MAIL_FROM", "FURSA_CONTACT"): os.environ.pop(k, None)
    def mails(self, n=1, to=None, t=8):
        end = time.time() + t
        while time.time() < end:
            m = [x for x in self.sink.box if to is None or x["to"] == to]
            if len(m) >= n: return m
            time.sleep(.05)
        return [x for x in self.sink.box if to is None or x["to"] == to]

    # ---- verification
    def test_signup_sends_verification_mail_and_unlocks_telegram(self):
        c = self.signup("v@x.com"); m = self.mails(1, "v@x.com")[0]
        self.assertIn("Confirm", m["subject"]); self.assertIn("https://fursa.test/#verify=", m["body"]); self.assertEqual(m["from"], "Fursa <noreply@fursa.test>")
        self.assertFalse(c.req("GET", "/api/me")[1]["user"]["verified"])
        s, o = c.req("POST", "/api/link-token"); self.assertEqual((s, o["error"]), (403, "email_unverified"))
        tok = token(m, "verify"); self.assertNotIn(tok.encode(), open(self.dbp, "rb").read())      # only the hash is stored
        self.assertEqual(Client(self.port).req("POST", "/api/verify", {"token": tok})[0], 200)       # works from another browser, no login needed
        self.assertTrue(c.req("GET", "/api/me")[1]["user"]["verified"])
        self.assertEqual(c.req("POST", "/api/link-token")[0], 200)
    def test_verify_token_single_use_garbage_expired(self):
        c = self.signup("v@x.com"); tok = token(self.mails(1)[0], "verify"); k = Client(self.port)
        self.assertEqual(k.req("POST", "/api/verify", {"token": "garbage"})[0], 400); self.assertEqual(k.req("POST", "/api/verify", {})[0], 400)
        self.assertEqual(k.req("POST", "/api/verify", {"token": tok})[0], 200); self.assertEqual(k.req("POST", "/api/verify", {"token": tok})[0], 400)
        c2 = self.signup("w@x.com"); tok2 = token(self.mails(1, "w@x.com")[0], "verify")
        d = self.db(); d.c.execute("UPDATE email_tokens SET expires=? WHERE user_id=2", (bot.now() - 5,)); d.c.commit()
        self.assertEqual(k.req("POST", "/api/verify", {"token": tok2})[0], 400); self.assertFalse(c2.req("GET", "/api/me")[1]["user"]["verified"])
    def test_verify_one_token_verifies_only_its_owner(self):
        a = self.signup("a@x.com"); b = self.signup("b@x.com"); ta = token(self.mails(1, "a@x.com")[0], "verify")
        Client(self.port).req("POST", "/api/verify", {"token": ta})
        self.assertTrue(a.req("GET", "/api/me")[1]["user"]["verified"]); self.assertFalse(b.req("GET", "/api/me")[1]["user"]["verified"])
    def test_verify_race_20_parallel_one_winner(self):
        self.signup("v@x.com"); tok = token(self.mails(1)[0], "verify")
        with cf.ThreadPoolExecutor(20) as ex: r = list(ex.map(lambda _: Client(self.port).req("POST", "/api/verify", {"token": tok})[0], range(20)))
        self.assertEqual((r.count(200), r.count(400)), (1, 19))
    def test_resend_replaces_old_link_and_is_throttled(self):
        c = self.signup("v@x.com"); old = token(self.mails(1)[0], "verify")
        self.assertEqual(c.req("POST", "/api/resend")[0], 200); new = token(self.mails(2)[1], "verify"); self.assertNotEqual(old, new)
        self.assertEqual(Client(self.port).req("POST", "/api/verify", {"token": old})[0], 400)       # newest link only
        self.assertEqual(Client(self.port).req("POST", "/api/verify", {"token": new})[0], 200)
        c3 = self.signup("z@x.com"); codes = [c3.req("POST", "/api/resend")[0] for _ in range(5)]; self.assertEqual(codes, [200, 200, 200, 429, 429])
    def test_arabic_user_gets_arabic_mail(self):
        c = Client(self.port); c.req("POST", "/api/signup", {"email": "ar@x.com", "password": "correct horse", "lang": "ar"})
        self.assertIn("أكد", self.mails(1, "ar@x.com")[0]["subject"])
    def test_verification_can_be_switched_off(self):
        os.environ["FURSA_REQUIRE_VERIFY"] = "0"; c = self.signup("v@x.com"); self.assertEqual(c.req("POST", "/api/link-token")[0], 200)

    # ---- password reset
    def test_forgot_same_answer_and_no_mail_for_unknown(self):
        self.signup("real@x.com"); self.mails(1); n = len(self.sink.box); k = Client(self.port)
        a = k.req("POST", "/api/forgot", {"email": "real@x.com"}); b = k.req("POST", "/api/forgot", {"email": "ghost@x.com"})
        self.assertEqual(a, b); time.sleep(.6); self.assertEqual(len(self.sink.box), n + 1); self.assertEqual(self.sink.box[-1]["to"], "real@x.com")
    def test_reset_flow(self):
        c = self.signup("r@x.com", "old password 1"); other = Client(self.port); other.req("POST", "/api/login", {"email": "r@x.com", "password": "old password 1"})
        self.mails(1); k = Client(self.port); k.req("POST", "/api/forgot", {"email": "r@x.com"}); m = self.mails(2)[1]; self.assertIn("Reset", m["subject"]); tok = token(m, "reset")
        self.assertEqual(k.req("POST", "/api/reset", {"token": tok, "password": "short"})[0], 400)                 # weak password does not burn the token
        self.assertEqual(k.req("POST", "/api/reset", {"token": "nope" * 8, "password": "new password 2"})[0], 400)
        self.assertEqual(k.req("POST", "/api/reset", {"token": tok, "password": "new password 2"})[0], 200)
        self.assertEqual(k.req("POST", "/api/reset", {"token": tok, "password": "other password 3"})[0], 400)    # single use
        self.assertIsNone(c.req("GET", "/api/me")[1]["user"]); self.assertIsNone(other.req("GET", "/api/me")[1]["user"])     # every old session ended
        self.assertEqual(Client(self.port).req("POST", "/api/login", {"email": "r@x.com", "password": "old password 1"})[0], 401)
        n = Client(self.port); self.assertEqual(n.req("POST", "/api/login", {"email": "r@x.com", "password": "new password 2"})[0], 200)
        self.assertTrue(n.req("GET", "/api/me")[1]["user"]["verified"])        # a reset proves mailbox ownership
    def test_reset_token_expired_and_wrong_kind(self):
        self.signup("r@x.com"); vt = token(self.mails(1)[0], "verify"); k = Client(self.port)
        self.assertEqual(k.req("POST", "/api/reset", {"token": vt, "password": "new password 2"})[0], 400)       # a verify link cannot reset a password
        k.req("POST", "/api/forgot", {"email": "r@x.com"}); tok = token(self.mails(2)[1], "reset")
        d = self.db(); d.c.execute("UPDATE email_tokens SET expires=? WHERE kind='reset'", (bot.now() - 1,)); d.c.commit()
        self.assertEqual(k.req("POST", "/api/reset", {"token": tok, "password": "new password 2"})[0], 400)
    def test_reset_race_one_winner(self):
        self.signup("r@x.com"); self.mails(1); Client(self.port).req("POST", "/api/forgot", {"email": "r@x.com"}); tok = token(self.mails(2)[1], "reset")
        with cf.ThreadPoolExecutor(15) as ex: r = list(ex.map(lambda i: Client(self.port).req("POST", "/api/reset", {"token": tok, "password": f"password number {i}"})[0], range(15)))
        self.assertEqual((r.count(200), r.count(400)), (1, 14))
    def test_forgot_throttle_per_email(self):
        self.signup("r@x.com"); k = Client(self.port); codes = [k.req("POST", "/api/forgot", {"email": "r@x.com"})[0] for _ in range(5)]; self.assertEqual(codes, [200, 200, 200, 429, 429])
    def test_reset_clears_login_lockout(self):
        self.signup("r@x.com"); k = Client(self.port)
        for _ in range(8): k.req("POST", "/api/login", {"email": "r@x.com", "password": "wrong wrong"})
        self.assertEqual(k.req("POST", "/api/login", {"email": "r@x.com", "password": "correct horse"})[0], 429)
        k.req("POST", "/api/forgot", {"email": "r@x.com"}); tok = token(self.mails(2)[1], "reset"); k.req("POST", "/api/reset", {"token": tok, "password": "new password 2"})
        self.assertEqual(k.req("POST", "/api/login", {"email": "r@x.com", "password": "new password 2"})[0], 200)
    def test_change_password_keeps_this_session_only(self):
        a = self.signup("c@x.com", "first password"); b = Client(self.port); b.req("POST", "/api/login", {"email": "c@x.com", "password": "first password"})
        self.assertEqual(a.req("POST", "/api/password", {"old": "bad", "new": "second password"})[0], 401)
        self.assertEqual(a.req("POST", "/api/password", {"old": "first password", "new": "second password"})[0], 200)
        self.assertIsNotNone(a.req("GET", "/api/me")[1]["user"]); self.assertIsNone(b.req("GET", "/api/me")[1]["user"])
    def test_new_endpoints_need_csrf_header(self):
        c = self.signup("c@x.com")
        for m, p in (("POST", "/api/forgot"), ("POST", "/api/reset"), ("POST", "/api/verify"), ("POST", "/api/resend"), ("DELETE", "/api/account"), ("POST", "/api/password")):
            self.assertEqual(c.req(m, p, {}, csrf=False)[0], 403, p)

    # ---- delete account
    def test_delete_account_erases_everything_and_ungates_nothing(self):
        os.environ["FURSA_REQUIRE_LINK"] = "1"; os.environ["FURSA_REQUIRE_VERIFY"] = "0"
        a = self.signup("a@x.com"); b = self.signup("b@x.com"); a.req("POST", "/api/saved", {"id": "a"}); b.req("POST", "/api/saved", {"id": "c"}); b.req("PUT", "/api/prefs", {"country": "EG", "types": ["internship"]})
        self.link(a, 111); self.link(b, 222); self.f.sent.clear()
        self.assertEqual(a.req("DELETE", "/api/account", {"password": "wrong password"})[0], 401); self.assertIsNotNone(a.req("GET", "/api/me")[1]["user"])
        self.assertEqual(a.req("DELETE", "/api/account", {})[0], 401)
        self.assertEqual(a.req("DELETE", "/api/account", {"password": "correct horse"})[0], 200)
        self.assertIsNone(a.req("GET", "/api/me")[1]["user"]); d = self.db().c
        self.assertEqual(d.execute("SELECT count(*) FROM users WHERE email='a@x.com'").fetchone()[0], 0)
        for t, col, v in (("sessions", "user_id", 1), ("saved", "owner", "u1"), ("link_tokens", "user_id", 1), ("email_tokens", "user_id", 1), ("sent", "chat_id", 111), ("subs", "chat_id", 111), ("reminded", "owner", "u1")):
            self.assertEqual(d.execute(f"SELECT count(*) FROM {t} WHERE {col}=?", (v,)).fetchone()[0], 0, t)
        self.assertEqual(Client(self.port).req("POST", "/api/login", {"email": "a@x.com", "password": "correct horse"})[0], 401)
        bm = b.req("GET", "/api/me")[1]["user"]; self.assertEqual((bm["saved"], bm["country"], bm["telegram"]), (["c"], "EG", True))   # the other user is untouched
        self.f.say(111, "/start"); self.poll(); self.assertTrue(any(m["chat_id"] == 111 for m in self.f.sent))                   # the old chat is a stranger again
        self.assertEqual(d.execute("SELECT count(*) FROM subs WHERE chat_id=111").fetchone()[0], 0)
        self.assertEqual(Client(self.port).req("POST", "/api/signup", {"email": "a@x.com", "password": "brand new pw"})[0], 201)    # email can be reused

    # ---- legal pages
    def test_legal_pages_bilingual_and_contact(self):
        os.environ["FURSA_CONTACT"] = "help@fursa.test"; k = Client(self.port)
        for p in ("/privacy", "/terms"):
            s, raw = k.req("GET", p, raw=True); h = raw.decode(); self.assertEqual(s, 200)
            self.assertIn('lang="ar"', h); self.assertIn('lang="en"', h); self.assertIn("help@fursa.test", h); self.assertNotIn("{{", h)
        self.assertIn("scrypt", k.req("GET", "/privacy", raw=True)[1].decode()); self.assertIn("الخصوصية", k.req("GET", "/privacy", raw=True)[1].decode())
        os.environ.pop("FURSA_CONTACT"); self.assertIn("contact address to be added", k.req("GET", "/terms", raw=True)[1].decode())
    def test_mail_not_configured_does_not_crash(self):
        os.environ.pop("FURSA_SMTP_HOST"); c = self.signup("n@x.com"); time.sleep(.3); self.assertIsNotNone(c.req("GET", "/api/me")[1]["user"])
    def test_mail_provider_down_does_not_break_signup(self):
        os.environ["FURSA_SMTP_PORT"] = "1"; c = self.signup("d@x.com"); time.sleep(.5); self.assertIsNotNone(c.req("GET", "/api/me")[1]["user"])
        self.assertEqual(c.req("POST", "/api/resend")[0], 200)

if __name__ == "__main__": unittest.main()
