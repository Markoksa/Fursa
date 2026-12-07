"""Hostile and odd inputs: injection, XSS, auth bypass, path traversal, malformed requests, cross-user access."""
import http.client, json, os, sys, unittest, socket, time
sys.path.insert(0, os.path.dirname(__file__))
from test_accounts import Base, Client, it
from fursa import bot, server

def raw(port, data, read=True):
    s = socket.create_connection(("127.0.0.1", port), timeout=5); s.sendall(data)
    try: r = s.recv(65536) if read else b""
    except socket.timeout: r = b"TIMEOUT"
    s.close(); return r

class Sec(Base):
    def test_sql_injection_in_every_text_field(self):
        evil = "'); DROP TABLE users;-- "
        c = Client(self.port); self.assertEqual(c.req("POST", "/api/signup", {"email": f"a{evil}@x.com", "password": "long enough pw"})[0], 400)
        c = self.signup("ok@x.com"); c.req("PUT", "/api/prefs", {"keywords": evil + ", \"; DELETE FROM saved"}); c.req("POST", "/api/saved", {"id": evil})
        s, o = c.req("GET", "/api/me"); self.assertEqual(s, 200); self.assertIn(evil.strip(), o["user"]["saved"][0])
        self.assertEqual(Client(self.port).req("POST", "/api/login", {"email": "ok@x.com' OR '1'='1", "password": "x' OR '1'='1"})[0], 401)
        self.assertEqual(self.db().c.execute("SELECT count(*) FROM users").fetchone()[0], 1)
    def test_login_with_wrong_types_never_500(self):
        k = Client(self.port)
        for body in ({}, {"email": None, "password": None}, {"email": 5, "password": ["x"]}, {"email": {"a": 1}, "password": {"b": 2}}, {"email": "a" * 100000, "password": "b"}, {"email": "x@y.zz", "password": "p" * 100000}):
            s, _ = k.req("POST", "/api/login", body); self.assertIn(s, (400, 401, 413, 429), body.keys())
            s, _ = k.req("POST", "/api/signup", body); self.assertIn(s, (400, 413, 429))
    def test_prefs_odd_values_rejected_not_500(self):
        c = self.signup()
        for b in ({"country": ["EG"]}, {"country": {"a": 1}}, {"country": "ZZ"}, {"types": "internship"}, {"types": [["x"]]}, {"types": ["nope"]}, {"mode": 5}, {"lang": "fr"}, {"keywords": {"a": 1}}, {"remote": [1]}):
            s, o = c.req("PUT", "/api/prefs", b); self.assertIn(s, (200, 400), (b, s, o))
        self.assertEqual(c.req("GET", "/api/me")[0], 200)
    def test_prefs_cannot_set_other_columns(self):
        c = self.signup(); c.req("PUT", "/api/prefs", {"tg_chat_id": 999, "verified": 1, "id": 77, "email": "evil@x.com", "pw": "x", "created": 1})
        r = self.db().c.execute("SELECT id,email,tg_chat_id,verified FROM users").fetchone(); self.assertEqual((r["id"], r["email"], r["tg_chat_id"]), (1, "a@x.com", None))
    def test_cannot_touch_another_users_data(self):
        a = self.signup("a@x.com"); b = self.signup("b@x.com"); a.req("POST", "/api/saved", {"id": "secret-a"})
        self.assertEqual(b.req("GET", "/api/me")[1]["user"]["saved"], []); b.req("DELETE", "/api/saved", {"id": "secret-a"})
        self.assertEqual(a.req("GET", "/api/me")[1]["user"]["saved"], ["secret-a"])
    def test_forged_and_stolen_cookies(self):
        a = self.signup("a@x.com"); k = Client(self.port)
        for ck in ("fursa_s=AAAA", "fursa_s=" + "A" * 5000, "fursa_s=../../etc", "fursa_s=1", "fursa_s=' OR 1=1--", "other=" + a.cookie.split("=")[1]):
            k.cookie = ck; s, o = k.req("GET", "/api/me"); self.assertEqual(s, 200); self.assertIsNone(o["user"], ck)
        k.cookie = a.cookie; self.assertEqual(k.req("GET", "/api/me")[1]["user"]["email"], "a@x.com")     # the real one still works
        a.req("POST", "/api/logout"); self.assertIsNone(k.req("GET", "/api/me")[1]["user"])                  # and dies on logout (server side)
    def test_session_fixation_login_issues_new_token(self):
        self.signup("a@x.com"); k = Client(self.port); k.req("POST", "/api/login", {"email": "a@x.com", "password": "correct horse"}); t1 = k.cookie
        k2 = Client(self.port); k2.req("POST", "/api/login", {"email": "a@x.com", "password": "correct horse"}); self.assertNotEqual(t1, k2.cookie)
    def test_path_traversal_static(self):
        for p in ("/../fursa/server.py", "/..%2f..%2fetc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "/....//....//etc/passwd", "/state/fursa_bot.db", "/../state/fursa_bot.db", "//etc/passwd", "/site/../../fursa/bot.py", "/%00", "/index.html%00.png"):
            r = raw(self.port, f"GET {p} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode()); self.assertNotIn(b"import ", r, p); self.assertNotIn(b"root:", r, p); self.assertNotIn(b"SQLite", r, p)
    def test_only_site_files_are_served(self):
        k = Client(self.port)
        for p in ("/data.json", "/index.html", "/privacy", "/terms", "/"): self.assertEqual(k.req("GET", p, raw=True)[0], 200, p)
        for p in ("/server.py", "/fursa_bot.db", "/nope", "/api", "/api/", "/api/nope"): self.assertIn(k.req("GET", p, raw=True)[0], (401, 404), p)
    def test_malformed_http_does_not_kill_server(self):
        for junk in (b"\x00\x01\x02\r\n\r\n", b"GET\r\n\r\n", b"POST /api/login HTTP/1.1\r\nContent-Length: -5\r\n\r\n", b"POST /api/login HTTP/1.1\r\nContent-Length: abc\r\nX-Fursa: 1\r\n\r\n", b"POST /api/login HTTP/1.1\r\nContent-Length: 99999999\r\nX-Fursa: 1\r\n\r\n", b"A" * 100000 + b"\r\n\r\n", b"POST /api/signup HTTP/1.1\r\nContent-Length: 10\r\nX-Fursa: 1\r\n\r\n{bad json"):
            raw(self.port, junk)
        self.assertEqual(Client(self.port).req("GET", "/api/me")[0], 200)
    def test_slowloris_does_not_block_others(self):
        socks = []
        for _ in range(40):
            s = socket.create_connection(("127.0.0.1", self.port), timeout=5); s.sendall(b"GET /api/me HTTP/1.1\r\nHost: x\r\n"); socks.append(s)
        t = time.time(); self.assertEqual(Client(self.port).req("GET", "/api/me")[0], 200); self.assertLess(time.time() - t, 3)
        [s.close() for s in socks]
    def test_csrf_blocks_form_posts_and_wrong_header(self):
        c = self.signup()
        for m, p in (("POST", "/api/saved"), ("PUT", "/api/prefs"), ("DELETE", "/api/account"), ("POST", "/api/link-token"), ("DELETE", "/api/telegram"), ("POST", "/api/logout")): self.assertEqual(c.req(m, p, {}, csrf=False)[0], 403, p)
        r = raw(self.port, b"POST /api/saved HTTP/1.1\r\nHost: x\r\nX-Fursa: 0\r\nContent-Length: 2\r\n\r\n{}"); self.assertIn(b"403", r.split(b"\r\n")[0])
    def test_security_headers_and_cookie(self):
        c = self.signup(); conn = http.client.HTTPConnection("127.0.0.1", self.port); conn.request("GET", "/api/me"); r = conn.getresponse(); h = {k.lower(): v for k, v in r.getheaders()}
        self.assertEqual(h["x-content-type-options"], "nosniff"); self.assertEqual(h["x-frame-options"], "DENY"); self.assertEqual(h["cache-control"], "no-store")
    def test_email_case_and_unicode_dedupe(self):
        self.signup("Case@X.com"); self.assertEqual(Client(self.port).req("POST", "/api/signup", {"email": "case@x.COM", "password": "long enough pw"})[0], 409)
        self.assertEqual(Client(self.port).req("POST", "/api/signup", {"email": "tést@x.com", "password": "long enough pw"})[0], 201); self.assertEqual(Client(self.port).req("POST", "/api/signup", {"email": " spaced@x.com ", "password": "long enough pw"})[0], 201)
        self.assertEqual(Client(self.port).req("POST", "/api/login", {"email": "SPACED@x.com", "password": "long enough pw"})[0], 200)
    def test_passwords_with_unicode_spaces_and_nul(self):
        for pw in ("  leading spaces ok  ", "كلمة سر عربية طويلة", "emoji🔥🔥🔥🔥🔥🔥", "nul\x00byte-password"):
            e = f"u{abs(hash(pw)) % 99999}@x.com"; c = Client(self.port); s, o = c.req("POST", "/api/signup", {"email": e, "password": pw}); self.assertEqual(s, 201, pw)
            self.assertEqual(Client(self.port).req("POST", "/api/login", {"email": e, "password": pw})[0], 200); self.assertEqual(Client(self.port).req("POST", "/api/login", {"email": e, "password": pw + "x"})[0], 401)
    def test_link_token_cannot_be_guessed_or_cross_used(self):
        a = self.signup("a@x.com"); b = self.signup("b@x.com"); ta = a.req("POST", "/api/link-token")[1]["url"].split("link_")[1]
        for bad in ("", "x", "link_", ta[:-1] + ("A" if ta[-1] != "A" else "B"), "A" * 43, "' OR 1=1--", "%" * 50): self.f.say(900, "/start link_" + bad); self.poll()
        self.assertIsNone(self.db().user_of_chat(900)); self.f.say(901, "/start link_" + ta); self.poll(); self.assertEqual(self.db().user_of_chat(901)["email"], "a@x.com")
        self.assertTrue(b.req("POST", "/api/link-token")[0] == 200); self.assertIsNone(self.db().c.execute("SELECT tg_chat_id FROM users WHERE email='b@x.com'").fetchone()[0])

class Xss(Base):
    """Listing text comes from third parties: it must never become markup in Telegram or on the page."""
    EVIL = '<img src=x onerror=alert(1)><script>alert(2)</script>"\'&'
    def test_telegram_messages_escape_html(self):
        bad = it("x", title=self.EVIL, summary=self.EVIL, eligible=["EG"], posted=self.today); bad["org"] = self.EVIL; bad["location"] = self.EVIL; bad["tags"] = [self.EVIL]; bad["source"] = self.EVIL
        data = {"items": [bad]}; d = self.db(); d.sub(5); d.set(5, country="EG", types="internship", lang="en")
        bot.notify(d, self.tg, data); self.f.say(5, "/latest"); bot.poll_once(d, self.tg, data)
        for t in self.f.texts(5): self.assertNotIn("<img", t); self.assertNotIn("<script", t)
    def test_telegram_url_with_quotes_is_escaped(self):
        bad = it("y", eligible=["EG"], posted=self.today); bad["url"] = 'https://x.test/a"><b>boom</b>'; data = {"items": [bad]}; d = self.db(); d.sub(6); d.set(6, country="EG", types="internship")
        bot.notify(d, self.tg, data); [self.assertNotIn("<b>boom", t) for t in self.f.texts(6)]
    def test_site_escapes_listing_fields_in_real_chrome(self):
        import shutil, tempfile, threading; from cdp import Browser
        if not shutil.which("google-chrome"): self.skipTest("no chrome")
        bad = it("z", title=self.EVIL, summary=self.EVIL, eligible=["*"], posted=self.today); bad["org"] = self.EVIL; bad["location"] = self.EVIL; bad["tags"] = [self.EVIL[:20]]; bad["url"] = 'javascript:alert(3)'
        site = os.path.join(tempfile.mkdtemp(), "site"); shutil.copytree(os.path.join(os.path.dirname(__file__), "..", "site"), site); json.dump({"updated": "x", "countries": [], "items": [bad], "sources": []}, open(os.path.join(site, "data.json"), "w"))
        old = server.ROOT; server.ROOT = site
        try:
            cls, H = server.make(self.dbp, os.path.join(site, "data.json")); srv = cls(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
            b = Browser(430, 900, mobile=True)
            try:
                b.js("window.__x=0;window.alert=()=>{window.__x=1}"); b.go(f"http://127.0.0.1:{srv.server_port}/"); b.js("window.alert=()=>{window.__x=1}"); time.sleep(1.5)
                self.assertEqual(b.js("window.__x||0"), 0); self.assertEqual(b.js("document.querySelectorAll('#grid img[src=x], #grid script').length"), 0)
                self.assertFalse(b.js("[...document.querySelectorAll('#grid a.card')].some(a=>a.href.startsWith('javascript:'))"))
            finally: b.close(); srv.shutdown()
        finally: server.ROOT = old

if __name__ == "__main__": unittest.main()
