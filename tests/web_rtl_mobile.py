"""Real Chrome: Arabic RTL + mobile + desktop layout, no horizontal overflow, verify chip, XSS payload rendered inert, Arabic account modal."""
import os, sys, tempfile, threading, time, json, shutil
sys.path.insert(0, os.path.dirname(__file__)); ROOT = os.path.join(os.path.dirname(__file__), ".."); sys.path.insert(0, ROOT)
from cdp import Browser
from fursa import bot, server
d = tempfile.mkdtemp(); dbp = os.path.join(d, "w.db"); bot.DB(dbp)
data = json.load(open(os.path.join(ROOT, "site", "data.json")))
x = dict(data["items"][0]); x.update(id="xss1", title='<img src=x onerror="window.PWNED=1">Evil', org='"><script>window.PWNED=1</script>', v="link", verified="2026-12-07", url="https://example.com/a")
data["items"] = [x] + data["items"]; dp = os.path.join(d, "data.json"); json.dump(data, open(dp, "w"))
os.environ.update(FURSA_REQUIRE_VERIFY="0")
cls, H = server.make(dbp, dp, bot_name="unban_swift_bot"); srv = cls(("127.0.0.1", 0), H); port = srv.server_port; threading.Thread(target=srv.serve_forever, daemon=True).start()
SH = os.path.join(ROOT, "shots"); res = []
def ok(n, c): res.append(bool(c)); print(("PASS " if c else "FAIL ") + n, flush=True)
for name, w, h, mob in (("mobile", 390, 844, True), ("small", 320, 640, True), ("desktop", 1280, 800, False)):
    for lang in ("ar", "en"):
        br = Browser(w, h, mobile=mob)
        try:
            base = f"http://127.0.0.1:{port}/"; br.go(base); br.js(f"localStorage.lang='{lang}'"); br.go(base); time.sleep(1)
            br.js('DATA.unshift('+json.dumps(x)+');render()'); br.js("(()=>{const e=document.querySelector('#q');e.value='Evil';e.dispatchEvent(new Event('input',{bubbles:true}))})()"); time.sleep(.5)
            ok(f"{name}/{lang}: hostile listing is actually on screen", br.js("document.body.innerText.includes('<img src=x')"))
            ok(f"{name}/{lang}: dir matches language", br.js("document.documentElement.dir") == ("rtl" if lang == "ar" else "ltr"))
            ok(f"{name}/{lang}: no horizontal overflow", br.js("document.documentElement.scrollWidth <= window.innerWidth + 1"))
            ok(f"{name}/{lang}: hostile card rendered", br.js("document.querySelectorAll('.card').length") >= 1)
            ok(f"{name}/{lang}: XSS payload inert", br.js("window.PWNED") in (None, False) and br.js("!document.querySelector('img[src=x]')"))
            ok(f"{name}/{lang}: verified chip shows 12/07", br.js("document.body.innerText.includes('✓ 12/07')"))
            ok(f"{name}/{lang}: all card links http(s)", br.js("[...document.querySelectorAll('a[href]')].every(a=>/^(https?:|\\/|#|mailto:|tel:)/.test(a.getAttribute('href')))"))
            ok(f"{name}/{lang}: external links safe rel", br.js("[...document.querySelectorAll('a[target=_blank]')].every(a=>/noopener/.test(a.rel))"))
            br.js("document.querySelector('#acct').click()"); time.sleep(.5)
            ok(f"{name}/{lang}: account modal opens", br.js("!!document.querySelector('#ad') && document.querySelector('#ad').innerText.length>5"))
            if lang == "ar": ok(f"{name}/ar: account modal Arabic", br.js("/[\\u0600-\\u06ff]/.test(document.querySelector('#ad').innerText)"))
            ok(f"{name}/{lang}: modal inside viewport", br.js("(()=>{const r=document.querySelector('#ad').getBoundingClientRect();return r.left>=-1&&r.right<=window.innerWidth+1})()"))
            if name != "small": br.shot(os.path.join(SH, f"web-{name}-{lang}.png"))
        finally: br.close() if hasattr(br, "close") else None
print(f"{sum(res)}/{len(res)}"); sys.exit(0 if all(res) else 1)
