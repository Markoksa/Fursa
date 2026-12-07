"""Load, concurrency and isolation test for the web server + Telegram bot together (real HTTP server, fake Telegram API,
real SQLite file, gate ON). Run: python tests/stress.py 300"""
import json, os, statistics, sys, tempfile, threading, time, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["FURSA_REQUIRE_LINK"] = "1"
from fake_telegram import Fake
from test_accounts import Client, it
from fursa import bot, server, countries as C

CODES = list(C.COUNTRIES)

def pct(xs, p): xs = sorted(xs); return round(xs[min(len(xs) - 1, int(len(xs) * p))] * 1000)

def run(N=200, workers=32, quiet=False):
    os.environ["FURSA_REQUIRE_LINK"] = "1"; os.environ["FURSA_REQUIRE_VERIFY"] = "0"
    R = {"users": N, "workers": workers}; errs = []
    d = tempfile.mkdtemp(); dbp = os.path.join(d, "s.db"); dp = os.path.join(d, "data.json"); bot.DB(dbp)
    items = [it(f"g{i}", ["internship", "job", "scholarship"][i % 3], ["*"]) for i in range(30)]
    for c in CODES: items += [it(f"{c}-intern", "internship", [c]), it(f"{c}-job", "job", [c]), it(f"{c}-kw", "internship", [c], summary="kwmark")]
    data = {"items": items}; json.dump(data, open(dp, "w"))
    cls, H = server.make(dbp, dp, bot_name="stressbot", signup_per_ip=10**6, login_per_ip=10**6); srv = cls(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); port = srv.server_port
    f = Fake(); tg = bot.Telegram("TEST", f.base)
    def timed(fn):
        t = time.time(); r = fn(); return r, time.time() - t
    def check(cond, msg):
        if not cond: errs.append(msg)

    # 1. signup + login + prefs + saves + link token for N users in parallel
    lat = {"signup": [], "login": [], "prefs": [], "save": [], "token": []}; users = {}
    def user(i):
        c = Client(port); email = f"user{i}@load.test"; code = CODES[i % len(CODES)]; typ = ["internship", "job"][i % 2]
        (s, o), t = timed(lambda: c.req("POST", "/api/signup", {"email": email, "password": f"pw-{i}-long-enough"})); lat["signup"].append(t); check(s == 201, f"signup {i} {s}")
        c.req("POST", "/api/logout"); (s, o), t = timed(lambda: c.req("POST", "/api/login", {"email": email, "password": f"pw-{i}-long-enough"})); lat["login"].append(t); check(s == 200, f"login {i} {s}")
        kw = "kwmark" if i % 5 == 0 else ""
        (s, o), t = timed(lambda: c.req("PUT", "/api/prefs", {"country": code, "types": [typ], "keywords": kw})); lat["prefs"].append(t); check(s == 200, f"prefs {i} {s}")
        (s, o), t = timed(lambda: c.req("POST", "/api/saved", {"id": f"{code}-{typ}"})); lat["save"].append(t); check(s == 200, f"save {i}")
        (s, o), t = timed(lambda: c.req("POST", "/api/link-token")); lat["token"].append(t); check(s == 200, f"token {i} {s}")
        users[i] = (c, code, typ, kw, o["url"].split("link_")[1] if s == 200 else None)
    t0 = time.time()
    with cf.ThreadPoolExecutor(workers) as ex: list(ex.map(user, range(N)))
    R["web_phase_s"] = round(time.time() - t0, 1); R["web_requests"] = 5 * N + N; R["web_req_per_s"] = round(R["web_requests"] / R["web_phase_s"])
    for k, v in lat.items(): R[f"{k}_ms_p50_p95"] = f"{pct(v, .5)}/{pct(v, .95)}"
    # 2. every user sees only their own account state
    def me(i):
        c, code, typ, kw, _ = users[i]; s, o = c.req("GET", "/api/me"); u = o["user"]
        check(u["email"] == f"user{i}@load.test" and u["country"] == code and u["types"] == [typ] and (u["keywords"] == ([kw] if kw else [])) and u["saved"] == [f"{code}-{typ}"], f"web isolation broken for {i}: {u}")
    with cf.ThreadPoolExecutor(workers) as ex: list(ex.map(me, range(N)))
    # 3. all N Telegram chats press Start with their link at once (one poll batch), plus strangers who never registered
    chat = lambda i: 1000 + i
    for i in range(N): f.say(chat(i), "/start link_" + users[i][4])
    for i in range(N // 4): f.say(50000 + i, "/start"); f.say(50000 + i, "/latest")        # strangers
    t0 = time.time()
    while bot.poll_once(bot.DB(dbp), tg, data): pass
    R["bot_link_phase_s"] = round(time.time() - t0, 1); R["bot_updates"] = N + N // 4 * 2; R["bot_updates_per_s"] = round(R["bot_updates"] / R["bot_link_phase_s"])
    db = bot.DB(dbp)
    check(db.c.execute("select count(*) from users where tg_chat_id is not null").fetchone()[0] == N, "not all linked")
    for i in range(N): check(db.user_of_chat(chat(i)) is not None and db.user_of_chat(chat(i))["email"] == f"user{i}@load.test", f"link mismatch {i}")
    check(all("Linked" in " ".join(f.texts(chat(i))) for i in range(N)), "missing linked confirmation")
    gated = [t for i in range(N // 4) for t in f.texts(50000 + i)]; check(len(gated) == N // 4 * 2 and all("create your account" in t for t in gated), "strangers not gated")
    check(db.c.execute("select count(*) from subs").fetchone()[0] == 0, "stranger rows created")
    # 4. tokens: reuse, wrong, expired, and a race for one token
    f.sent.clear(); f.say(90001, "/start link_" + users[0][4]); f.say(90002, "/start link_wrongwrongwrong"); bot.poll_once(bot.DB(dbp), tg, data)
    check("invalid" in f.texts(90001)[0] and "invalid" in f.texts(90002)[0], "reused/wrong token accepted")
    c0 = Client(port); c0.req("POST", "/api/signup", {"email": "racer@load.test", "password": "racer-password"}); s, o = c0.req("POST", "/api/link-token"); tok = o["url"].split("link_")[1]
    res = []; 
    def race(k): r = bot.DB(dbp).consume_link(tok, 70000 + k); res.append(r)
    with cf.ThreadPoolExecutor(30) as ex: list(ex.map(race, range(30)))
    R["token_race_30_chats"] = {k: res.count(k) for k in set(res)}; check(res.count("ok") == 1 and res.count("bad") == 29, f"token race: {R['token_race_30_chats']}")
    dbx = bot.DB(dbp); dbx.c.execute("UPDATE users SET tg_chat_id=NULL WHERE email='racer@load.test'"); dbx.c.commit()
    s, o = c0.req("POST", "/api/link-token"); tok2 = o["url"].split("link_")[1]; dbx.c.execute("UPDATE link_tokens SET expires=0"); dbx.c.commit()
    check(bot.DB(dbp).consume_link(tok2, 71000) == "bad", "expired token accepted")
    # 30 parallel signups with one email, 60 wrong passwords against one account
    codes = []
    def dup(k): codes.append(Client(port).req("POST", "/api/signup", {"email": "same@load.test", "password": "same-password-1"})[0])
    with cf.ThreadPoolExecutor(30) as ex: list(ex.map(dup, range(30)))
    R["same_email_30_parallel_signups"] = {str(k): codes.count(k) for k in set(codes)}; check(codes.count(201) == 1 and codes.count(409) + codes.count(429) == 29, f"dup signup {codes}")
    bad = []
    def guess(k): bad.append(Client(port).req("POST", "/api/login", {"email": "user1@load.test", "password": f"guess{k}-xxxxxx"})[0])
    with cf.ThreadPoolExecutor(30) as ex: list(ex.map(guess, range(60)))
    R["60_wrong_password_guesses"] = {str(k): bad.count(k) for k in set(bad)}; check(bad.count(401) <= 8 and bad.count(429) >= 52, f"no throttle {R['60_wrong_password_guesses']}")
    check(Client(port).req("POST", "/api/login", {"email": "user1@load.test", "password": "pw-1-long-enough"})[0] == 429, "owner not throttled while attacked (expected lockout window)")
    # 5. new listings arrive: every user gets only their own matches, in the right chat
    new = [it(f"new-{c}-{t}", t, [c]) for c in CODES for t in ("internship", "job")] + [it("new-global", "internship", ["*"], summary="kwmark")]
    data2 = {"items": items + new}; f.sent.clear(); t0 = time.time(); sent = bot.notify(bot.DB(dbp), tg, data2); R["notify_s"] = round(time.time() - t0, 1); R["alerts_sent"] = sent; R["alerts_per_s"] = round(sent / max(R["notify_s"], .01))
    for i in range(N):
        c, code, typ, kw, _ = users[i]; got = " ".join(f.texts(chat(i)))
        if kw: check(("T new-global" in got) == (typ == "internship") and f"T new-{code}-{typ}" not in got, f"{i} keyword filter wrong")        # keyword users only get keyword matches
        else: check(f"T new-{code}-{typ}" in got and "T new-global" not in got or (typ == "internship" and f"T new-{code}-{typ}" in got), f"{i} missed own alert")
        for oc in CODES:
            if oc != code: check(f"T new-{oc}-" not in got, f"{i} ({code}) got {oc}'s alert")
        other = "job" if typ == "internship" else "internship"; check(f"T new-{code}-{other}" not in got, f"{i} got a type it did not choose")
    check(not any(m["chat_id"] >= 50000 for m in f.sent), "alert went to a stranger")
    # 6. bot-side changes in parallel with web-side changes on the same DB (separate connections): no locks, no mixups
    errors = []; f.sent.clear()
    for i in range(0, N, 2): f.say(chat(i), "/country " + CODES[(i + 1) % len(CODES)]); f.say(chat(i), "/keywords bot%d" % i)
    def poller():
        try:
            while bot.poll_once(bot.DB(dbp), tg, data2): pass
        except Exception as e: errors.append(repr(e))
    def webchanger(i):
        try:
            c = users[i][0]; s, o = c.req("PUT", "/api/prefs", {"keywords": f"web{i}", "remote": True}); check(s == 200, f"web change {i} {s}")
        except Exception as e: errors.append(repr(e))
    t0 = time.time(); th = threading.Thread(target=poller); th.start()
    with cf.ThreadPoolExecutor(16) as ex: list(ex.map(webchanger, range(1, N, 2)))
    th.join(); R["mixed_bot_web_phase_s"] = round(time.time() - t0, 1); R["mixed_errors"] = len(errors); check(not errors, f"mixed errors {errors[:3]}")
    db = bot.DB(dbp)
    for i in range(N):
        u = db.user_of_chat(chat(i))
        if i % 2 == 0: check(u["country"] == CODES[(i + 1) % len(CODES)] and u["keywords"] == f"bot{i}" and u["email"] == f"user{i}@load.test", f"bot change landed wrong {i}")
        else: check(u["keywords"] == f"web{i}" and u["country"] == users[i][1], f"web change landed wrong {i}")
    # 7. sustained read load
    lat2 = []
    def hit(i): c = users[i % N][0]; t = time.time(); s, o = c.req("GET", "/api/me"); lat2.append(time.time() - t); check(s == 200 and o["user"]["email"] == f"user{i % N}@load.test", "me wrong under load")
    t0 = time.time()
    with cf.ThreadPoolExecutor(workers) as ex: list(ex.map(hit, range(2000)))
    R["read_2000_s"] = round(time.time() - t0, 1); R["read_req_per_s"] = round(2000 / (time.time() - t0)); R["read_ms_p50_p95"] = f"{pct(lat2, .5)}/{pct(lat2, .95)}"
    # 8. rate limit on one spamming chat while others are served
    f.sent.clear()
    for _ in range(200): f.say(chat(3), "/help")
    f.say(chat(4), "/status"); bot.poll_once(bot.DB(dbp), tg, data2)
    R["spam_200_msgs_answered"] = len(f.texts(chat(3))); check(R["spam_200_msgs_answered"] <= 27 and len(f.texts(chat(4))) == 1, "spam not limited / neighbour starved")
    R["errors"] = errs; srv.shutdown(); f.close(); return R

if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 200; r = run(N); print(json.dumps(r, indent=1, ensure_ascii=False)); sys.exit(1 if r["errors"] else 0)
