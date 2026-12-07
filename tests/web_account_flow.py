"""Real Chrome: sign up, verify by mailed link, forgot/reset, connect button gating, delete account, legal pages. Saves screenshots."""
import os, re, sys, tempfile, threading, time, json
sys.path.insert(0, os.path.dirname(__file__)); ROOT = os.path.join(os.path.dirname(__file__), ".."); sys.path.insert(0, ROOT)
from cdp import Browser
from smtp_sink import Sink
from fursa import bot, server
sink = Sink(); d = tempfile.mkdtemp(); dbp = os.path.join(d, "w.db"); bot.DB(dbp)
os.environ.update(FURSA_REQUIRE_VERIFY="1", FURSA_SMTP_HOST="127.0.0.1", FURSA_SMTP_PORT=str(sink.port), FURSA_SMTP_INSECURE="1", FURSA_CONTACT="hello@fursa.test")
cls, H = server.make(dbp, os.path.join(ROOT, "site", "data.json"), bot_name="unban_swift_bot"); srv = cls(("127.0.0.1", 0), H); port = srv.server_port
os.environ["FURSA_SITE_URL"] = f"http://127.0.0.1:{port}"; threading.Thread(target=srv.serve_forever, daemon=True).start()
SH = os.path.join(ROOT, "shots"); os.makedirs(SH, exist_ok=True); res = []
def ok(n, c): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n, flush=True)
def mail(i, t=10):
    e = time.time() + t
    while time.time() < e and len(sink.box) <= i: time.sleep(.1)
    return sink.box[i]["body"]
def setv(b, sel, v): b.js(f"(()=>{{const e=document.querySelector('{sel}');e.value={json.dumps(v)};e.dispatchEvent(new Event('input',{{bubbles:true}}))}})()")
br = Browser(430, 900, mobile=True)
try:
    base = f"http://127.0.0.1:{port}/"; br.go(base); br.js("localStorage.lang='en'"); br.go(base)
    br.js("document.querySelector('#acct').click()"); time.sleep(.5)
    br.js("document.querySelector('[data-m=signup]').click()"); time.sleep(.3)
    ok("signup form shows terms+privacy links", br.js("document.querySelectorAll('#ad a[href=\"/terms\"],#ad a[href=\"/privacy\"]').length") == 2)
    setv(br, "#ae", "hossam@test.dev"); setv(br, "#ap", "my long password"); br.js("document.querySelector('#go').click()"); time.sleep(1.5)
    ok("signed in after signup", "hossam@test.dev" in (br.js("document.querySelector('#ad').innerText") or ""))
    ok("unverified notice + resend shown", br.js("!!document.querySelector('#rv')"))
    ok("connect telegram disabled before verify", br.js("document.querySelector('#tc').disabled") is True)
    br.shot(os.path.join(SH, "web-unverified.png"))
    link = re.search(r"(http\S+#verify=[\w\-]+)", mail(0)).group(1)
    br.go(link); time.sleep(2)
    ok("verify link confirms and shows message", "Email confirmed" in (br.js("document.querySelector('#ad').innerText") or ""))
    ok("hash removed from URL", "#" not in br.js("location.href"))
    ok("connect enabled after verify", br.js("document.querySelector('#tc').disabled") is False)
    br.shot(os.path.join(SH, "web-verified.png"))
    br.js("document.querySelector('#lo').click()"); time.sleep(.8)
    br.js("document.querySelector('[data-m=login]').click()"); time.sleep(.3); br.shot(os.path.join(SH, "web-login.png"))
    br.js("document.querySelector('#fg').click()"); time.sleep(.3); setv(br, "#ae", "hossam@test.dev"); br.js("document.querySelector('#go').click()"); time.sleep(1.5)
    ok("forgot shows neutral confirmation", "reset link is on its way" in (br.js("document.querySelector('#ad').innerText") or ""))
    rl = re.search(r"(http\S+#reset=[\w\-]+)", mail(1)).group(1); br.go(rl); time.sleep(2)
    ok("reset link opens new-password form", br.js("!!document.querySelector('#ap') && !document.querySelector('#ae')"))
    br.shot(os.path.join(SH, "web-reset.png"))
    setv(br, "#ap", "brand new password"); br.js("document.querySelector('#go').click()"); time.sleep(1.5)
    ok("reset done -> sign in note", "Password changed" in (br.js("document.querySelector('#ad').innerText") or ""))
    setv(br, "#ae", "hossam@test.dev"); setv(br, "#ap", "my long password"); br.js("document.querySelector('#go').click()"); time.sleep(1.2)
    ok("old password rejected", "Wrong email or password" in (br.js("document.querySelector('#er').innerText") or ""))
    setv(br, "#ap", "brand new password"); br.js("document.querySelector('#go').click()"); time.sleep(1.5)
    ok("new password signs in", "hossam@test.dev" in (br.js("document.querySelector('#ad').innerText") or ""))
    br.js("document.querySelector('#dl').click()"); time.sleep(.4); setv(br, "#dp", "wrong"); br.js("document.querySelector('#dc').click()"); time.sleep(1)
    ok("delete with wrong password refused", "Wrong email or password" in (br.js("document.querySelector('#er').innerText") or ""))
    br.shot(os.path.join(SH, "web-delete.png"))
    setv(br, "#dp", "brand new password"); br.js("document.querySelector('#dc').click()"); time.sleep(1.5)
    ok("account deleted, back to sign-in", br.js("!!document.querySelector('[data-m=login]')"))
    n = bot.DB(dbp).c.execute("SELECT count(*) FROM users").fetchone()[0]; ok("0 users left in DB", n == 0)
    br.go(base + "privacy"); time.sleep(.8); ok("privacy page shows contact", "hello@fursa.test" in br.js("document.body.innerText")); br.shot(os.path.join(SH, "web-privacy-en.png"))
    br.js("document.getElementById('lg').click()"); time.sleep(.4); ok("privacy switches to Arabic RTL", br.js("document.documentElement.dir") == "rtl"); br.shot(os.path.join(SH, "web-privacy-ar.png"))
    br.go(base + "terms"); time.sleep(.8); ok("terms page loads", "الشروط" in br.js("document.body.innerText") or "Terms" in br.js("document.body.innerText"))
    br.go(base); time.sleep(1); ok("footer links to legal pages", br.js("document.querySelectorAll('footer a[href=\"/privacy\"],footer a[href=\"/terms\"]').length") == 2)
finally:
    br.close(); srv.shutdown(); sink.close()
bad = [n for n, c in res if not c]; print(len(res), "checks,", len(bad), "failed", bad); sys.exit(1 if bad else 0)
