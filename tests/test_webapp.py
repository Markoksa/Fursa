"""Real browser end to end: sign up on the page, set filters, connect Telegram (fake Bot API), see it flip to connected."""
import json, os, shutil, sys, tempfile, threading, time, unittest
sys.path.insert(0, os.path.dirname(__file__)); ROOT = os.path.join(os.path.dirname(__file__), ".."); sys.path.insert(0, ROOT)
os.environ["FURSA_REQUIRE_VERIFY"] = "0"; os.environ["FURSA_REQUIRE_LINK"] = "0"
from fake_telegram import Fake
from cdp import Browser
from fursa import bot, server

SHOTS = os.environ.get("SHOTS", "")
@unittest.skipUnless(shutil.which("google-chrome"), "no chrome")
class Web(unittest.TestCase):
    def test_signup_filters_link_telegram_in_browser(self):
        d = tempfile.mkdtemp(); dbp = os.path.join(d, "t.db"); bot.DB(dbp)
        cls, H = server.make(dbp, bot_name="testbot"); srv = cls(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        f = Fake(); tg = bot.Telegram("TEST", f.base); data = json.load(open(os.path.join(ROOT, "site", "data.json"), encoding="utf-8")); b = Browser()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/"
            b.go(url + "?still"); self.assertTrue(b.wait("document.querySelectorAll('.card').length>10")); self.assertTrue(b.wait("!!document.querySelector('#acct')"))
            self.assertEqual(b.js("document.querySelector('#acct').textContent"), "Sign in")
            b.js("document.querySelector('#acct').click()"); self.assertTrue(b.wait("document.querySelector('#am').classList.contains('open')"))
            if SHOTS: b.shot(SHOTS + "/web-login.png")
            b.js("document.querySelector('[data-m=signup]').click()")
            b.js("document.querySelector('#ae').value='hossam@example.com';document.querySelector('#ap').value='correct horse battery';document.querySelector('#go').click()")
            self.assertTrue(b.wait("!!document.querySelector('#pc')"), "account panel did not appear")
            b.js("var s=document.querySelector('#pc');s.value='EG';s.dispatchEvent(new Event('change'))")
            self.assertTrue(b.wait("document.querySelector('#pc').value=='EG'")); time.sleep(.6)
            b.js("document.querySelector('#ad [data-t=internship]').click()"); self.assertTrue(b.wait("document.querySelector('#ad [data-t=internship]').classList.contains('on')"))
            b.js("var k=document.querySelector('#pk');k.value='python';k.dispatchEvent(new Event('change'))"); time.sleep(.6)
            u = bot.DB(dbp).c.execute("select * from users").fetchone(); self.assertEqual((u["country"], u["types"], u["keywords"]), ("EG", "internship", "python"))
            self.assertNotEqual(u["pw"], "correct horse battery")
            b.js("document.querySelector('#tc').click()"); self.assertTrue(b.wait("!!document.querySelector('#tl')"))
            href = b.js("document.querySelector('#tl').href"); self.assertTrue(href.startswith("https://t.me/testbot?start=link_"))
            if SHOTS: b.shot(SHOTS + "/web-account-link.png")
            f.say(555, "/start link_" + href.split("link_")[1]); bot.poll_once(bot.DB(dbp), tg, data)          # what Telegram does when he taps Start
            self.assertTrue(b.wait("document.body.innerText.includes('Telegram connected')", 12), "page never showed connected")
            if SHOTS: b.shot(SHOTS + "/web-account-connected.png")
            self.assertEqual(bot.DB(dbp).user_of_chat(555)["email"], "hossam@example.com")
            self.assertIn("Linked", f.texts(555)[-1])
            # site star -> server -> bot
            b.js("document.querySelector('#cl').click()"); b.js("document.querySelector('.save').click()")
            self.assertTrue(b.wait("true")); time.sleep(.8); self.assertEqual(len(bot.DB(dbp).saved("u1")), 1)
            # reload keeps the session and the filters
            b.go(url + "?still"); self.assertTrue(b.wait("document.querySelector('#acct') && document.querySelector('#acct').textContent.includes('hossam')"))
            self.assertTrue(b.wait("document.querySelector('#country').value=='EG'"))
            if SHOTS: b.shot(SHOTS + "/web-home-signed-in.png")
            # sign out
            b.js("document.querySelector('#acct').click()"); b.js("document.querySelector('#lo').click()"); self.assertTrue(b.wait("document.querySelector('#acct').textContent=='Sign in'"))
        finally: b.close(); srv.shutdown(); f.close()
    def test_static_hosting_hides_account_button(self):
        import functools; from http.server import HTTPServer, SimpleHTTPRequestHandler
        class Q(SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        srv = HTTPServer(("127.0.0.1", 0), type("H", (Q,), {"__init__": lambda s, *a, **k: Q.__init__(s, *a, directory=os.path.join(ROOT, "site"), **k)})); threading.Thread(target=srv.serve_forever, daemon=True).start()
        b = Browser()
        try:
            b.go(f"http://127.0.0.1:{srv.server_port}/?still"); self.assertTrue(b.wait("document.querySelectorAll('.card').length>10")); time.sleep(1)
            self.assertFalse(b.js("!!document.querySelector('#acct')"))
        finally: b.close(); srv.shutdown()
if __name__ == "__main__": unittest.main()
