"""Fursa web server: the static site plus a small account API. Standard library only.

  FURSA_DB=state/fursa_bot.db FURSA_BOT=unban_swift_bot python -m fursa.server 8080
Put it behind HTTPS (Caddy/nginx/Cloudflare) and set FURSA_SECURE=1 so the session cookie is Secure.

Security: passwords hashed with scrypt + per-user salt, sessions are random tokens stored only as SHA-256,
HttpOnly + SameSite=Lax cookie, state-changing calls need a custom header (blocks cross-site forms),
login/signup are throttled, Telegram link tokens are random, hashed at rest, single use, 10 minutes.
"""
import hashlib, hmac, json, os, re, secrets, sys, threading, mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from . import bot, mailer, countries as C

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
SESSION_DAYS = 30
COOKIE = "fursa_s"
_DUMMY = None

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${h.hex()}"

def check_pw(pw, stored):
    try:
        _, n, r, p, salt, h = stored.split("$")
        c = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(c.hex(), h)
    except Exception: return False

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

class Err(Exception):
    def __init__(self, code, msg): self.code, self.msg = code, msg

def throttled(db, key, limit, window):
    t = bot.now(); db.c.execute("DELETE FROM throttle WHERE ts<?", (t - 86400,))
    return db.c.execute("SELECT count(*) FROM throttle WHERE k=? AND ts>?", (key, t - window)).fetchone()[0] >= limit

def record(db, key): db.c.execute("INSERT INTO throttle VALUES(?,?)", (key, bot.now())); db.c.commit()

def require_verify(): return os.environ.get("FURSA_REQUIRE_VERIFY", "1") != "0"

def public_user(db, u, data_ids=None):
    return {"email": u["email"], "country": u["country"], "types": [x for x in u["types"].split(",") if x], "keywords": [x for x in u["keywords"].split(",") if x],
            "remote": bool(u["remote"]), "lang": u["lang"], "active": bool(u["active"]), "mode": u["mode"], "remind": bool(u["remind"]), "telegram": bool(u["tg_chat_id"]), "verified": bool(u["verified"]),
            "saved": db.saved(f"u{u['id']}")}

def make(db_path, data_path=None, bot_name=None, secure=False, trusted_proxy=False, signup_per_ip=10, login_per_ip=15):
    data_path = data_path or os.path.join(ROOT, "data.json")
    bot_name = bot_name or os.environ.get("FURSA_BOT", "")
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        server_version = "Fursa"
        def log_message(self, *a): pass
        # ---- helpers
        def ip(self):
            if trusted_proxy and self.headers.get("X-Forwarded-For"): return self.headers["X-Forwarded-For"].split(",")[-1].strip()
            return self.client_address[0]
        def out(self, code, obj=None, headers=(), raw=None, ctype="application/json"):
            body = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else "")); self.send_header("Content-Length", str(len(body)))
            for k, v in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "same-origin"), ("Cache-Control", "no-store" if raw is None else "no-cache"), ("Content-Security-Policy", "frame-ancestors 'none'")) + ((("Strict-Transport-Security", "max-age=31536000"),) if secure else ()): self.send_header(k, v)
            for k, v in headers: self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)
        def body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20000: raise Err(413, "too_large")
            try: o = json.loads(self.rfile.read(n) or b"{}")
            except ValueError: raise Err(400, "bad_json")
            if not isinstance(o, dict): raise Err(400, "bad_json")
            return o
        def user(self, db):
            ck = self.headers.get("Cookie", ""); m = re.search(COOKIE + r"=([\w\-]+)", ck)
            if not m: return None
            r = db.c.execute("SELECT * FROM sessions WHERE h=?", (sha(m.group(1)),)).fetchone()
            if not r or r["expires"] < bot.now(): return None
            return db.c.execute("SELECT * FROM users WHERE id=?", (r["user_id"],)).fetchone()
        def start_session(self, db, uid):
            tok = secrets.token_urlsafe(32)
            db.c.execute("INSERT INTO sessions VALUES(?,?,?)", (sha(tok), uid, bot.now() + SESSION_DAYS * 86400)); db.c.commit()
            return [("Set-Cookie", f"{COOKIE}={tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_DAYS * 86400}" + ("; Secure" if secure else ""))]
        # ---- routing
        def do_GET(self): self.route("GET")
        def do_POST(self): self.route("POST")
        def do_PUT(self): self.route("PUT")
        def do_DELETE(self): self.route("DELETE")
        def route(self, method):
            path = urlparse(self.path).path
            if not path.startswith("/api/"):
                if method != "GET": return self.out(405, {"error": "method"})
                return self.static(path)
            if method != "GET" and self.headers.get("X-Fursa") != "1": return self.out(403, {"error": "csrf"})
            try:
                db = bot.DB(db_path)          # one SQLite connection per request (WAL, 30 s busy timeout); no global lock, so password hashing runs in parallel
                try: code, obj, hdr = self.api(db, method, path)
                finally: db.c.close()
                self.out(code, obj, hdr)
            except Err as e: self.out(e.code, {"error": e.msg})
            except (BrokenPipeError, ConnectionResetError): pass                  # the client left; nothing to answer
            except Exception as e: print("api error", type(e).__name__, e); self.out(500, {"error": "server"})
        def static(self, path):
            path = "/index.html" if path in ("", "/") else path
            if path in ("/privacy", "/terms"): path += ".html"
            f = os.path.normpath(os.path.join(ROOT, path.lstrip("/")))
            if not f.startswith(os.path.normpath(ROOT) + os.sep) or not os.path.isfile(f): return self.out(404, {"error": "not_found"})
            raw = open(f, "rb").read()
            if f.endswith(("privacy.html", "terms.html")):
                con, op = os.environ.get("FURSA_CONTACT"), os.environ.get("FURSA_OPERATOR")
                raw = "\n".join(l.replace("{{CONTACT}}", con or ("عنوان التواصل هيتضاف قريبا" if 'lang="ar"' in l else "contact address to be added")).replace("{{OPERATOR}}", op or ("فريق فرصة" if 'lang="ar"' in l else "the Fursa team")) for l in raw.decode().split("\n")).encode()
            self.out(200, raw=raw, ctype=mimetypes.guess_type(f)[0] or "application/octet-stream")
        def api(self, db, method, path):
            u = self.user(db); ip = self.ip()
            if path == "/api/config" and method == "GET": return 200, {"auth": True, "bot": bot_name, "mail": mailer.configured()}, []
            if path == "/api/me" and method == "GET":
                return (200, {"user": public_user(db, u), "bot": bot_name, "verify": require_verify()}, []) if u else (200, {"user": None, "bot": bot_name, "verify": require_verify()}, [])
            if path == "/api/signup" and method == "POST":
                b = self.body(); email = str(b.get("email", "")).strip().lower(); pw = str(b.get("password", ""))
                if not EMAIL.match(email): raise Err(400, "bad_email")
                if not 8 <= len(pw) <= 200: raise Err(400, "weak_password")
                if throttled(db, "signup:" + ip, signup_per_ip, 3600): raise Err(429, "slow_down")
                record(db, "signup:" + ip)
                try: cur = db.c.execute("INSERT INTO users(email,pw,created,lang) VALUES(?,?,?,?)", (email, hash_pw(pw), bot.now(), "ar" if b.get("lang") == "ar" else "en"))
                except Exception: raise Err(409, "email_taken")
                db.c.commit(); hdr = self.start_session(db, cur.lastrowid)
                mailer.send("verify", email, db.make_email_token(cur.lastrowid, "verify", 86400), "ar" if b.get("lang") == "ar" else "en")
                return 201, {"user": public_user(db, db.c.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())}, hdr
            if path == "/api/login" and method == "POST":
                b = self.body(); email = str(b.get("email", "")).strip().lower(); pw = str(b.get("password", ""))[:200]
                k1, k2 = "login:" + ip, "loginu:" + email
                if throttled(db, k1, login_per_ip, 900) or throttled(db, k2, 8, 900): raise Err(429, "slow_down")
                r = db.c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                global _DUMMY; _DUMMY = _DUMMY or hash_pw("dummy")
                ok = check_pw(pw, r["pw"] if r else _DUMMY) and r
                if not ok: record(db, k1); record(db, k2); raise Err(401, "bad_login")
                return 200, {"user": public_user(db, r)}, self.start_session(db, r["id"])
            if path == "/api/logout" and method == "POST":
                m = re.search(COOKIE + r"=([\w\-]+)", self.headers.get("Cookie", ""))
                if m: db.c.execute("DELETE FROM sessions WHERE h=?", (sha(m.group(1)),)); db.c.commit()
                return 200, {"ok": True}, [("Set-Cookie", f"{COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")]
            if path == "/api/verify" and method == "POST":
                if throttled(db, "verify:" + ip, 30, 900): raise Err(429, "slow_down")
                record(db, "verify:" + ip)
                uid = db.use_email_token(str(self.body().get("token", ""))[:100], "verify")
                if not uid: raise Err(400, "bad_token")
                db.c.execute("UPDATE users SET verified=1 WHERE id=?", (uid,)); db.c.commit(); return 200, {"ok": True}, []
            if path == "/api/forgot" and method == "POST":
                email = str(self.body().get("email", "")).strip().lower()
                if throttled(db, "forgot:" + ip, 10, 3600) or throttled(db, "forgotu:" + email, 3, 3600): raise Err(429, "slow_down")
                record(db, "forgot:" + ip); record(db, "forgotu:" + email)
                r = db.c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                if r: mailer.send("reset", email, db.make_email_token(r["id"], "reset", 3600), r["lang"])
                return 200, {"ok": True}, []          # same answer whether or not the email has an account
            if path == "/api/reset" and method == "POST":
                b = self.body(); pw = str(b.get("password", ""))
                if throttled(db, "reset:" + ip, 20, 900): raise Err(429, "slow_down")
                record(db, "reset:" + ip)
                if not 8 <= len(pw) <= 200: raise Err(400, "weak_password")
                uid = db.use_email_token(str(b.get("token", ""))[:100], "reset")
                if not uid: raise Err(400, "bad_token")
                db.c.execute("UPDATE users SET pw=?, verified=1 WHERE id=?", (hash_pw(pw), uid))      # the reset link proves they own the mailbox
                db.c.execute("DELETE FROM sessions WHERE user_id=?", (uid,)); db.c.execute("DELETE FROM email_tokens WHERE user_id=?", (uid,))
                db.c.execute("DELETE FROM throttle WHERE k=(SELECT 'loginu:' || email FROM users WHERE id=?)", (uid,)); db.c.commit()
                return 200, {"ok": True}, []
            if not u: raise Err(401, "login_required")
            uid = u["id"]
            if path == "/api/resend" and method == "POST":
                if u["verified"]: return 200, {"ok": True, "verified": True}, []
                if throttled(db, f"resend:{uid}", 3, 3600): raise Err(429, "slow_down")
                record(db, f"resend:{uid}"); mailer.send("verify", u["email"], db.make_email_token(uid, "verify", 86400), u["lang"]); return 200, {"ok": True}, []
            if path == "/api/password" and method == "POST":
                b = self.body(); k = "loginu:" + u["email"]
                if throttled(db, k, 8, 900): raise Err(429, "slow_down")
                if not check_pw(str(b.get("old", ""))[:200], u["pw"]): record(db, k); raise Err(401, "bad_login")
                new = str(b.get("new", ""))
                if not 8 <= len(new) <= 200: raise Err(400, "weak_password")
                m = re.search(COOKIE + r"=([\w\-]+)", self.headers.get("Cookie", ""))
                db.c.execute("UPDATE users SET pw=? WHERE id=?", (hash_pw(new), uid)); db.c.execute("DELETE FROM sessions WHERE user_id=? AND h<>?", (uid, sha(m.group(1)) if m else "")); db.c.commit()
                return 200, {"ok": True}, []
            if path == "/api/account" and method == "DELETE":
                k = "loginu:" + u["email"]
                if throttled(db, k, 8, 900): raise Err(429, "slow_down")
                if not check_pw(str(self.body().get("password", ""))[:200], u["pw"]): record(db, k); raise Err(401, "bad_login")
                db.delete_user(uid)
                return 200, {"ok": True}, [("Set-Cookie", f"{COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")]
            if path == "/api/prefs" and method == "PUT":
                b = self.body(); kw = {}
                if "country" in b:
                    if b["country"] in (None, ""): kw["country"] = None
                    elif isinstance(b["country"], str) and b["country"] in C.COUNTRIES: kw["country"] = b["country"]
                    else: raise Err(400, "bad_country")
                if "types" in b:
                    if not isinstance(b["types"], list) or any(t not in bot.TYPES for t in b["types"]): raise Err(400, "bad_types")
                    kw["types"] = ",".join(dict.fromkeys(b["types"]))
                if "keywords" in b:
                    ks = b["keywords"] if isinstance(b["keywords"], list) else re.split(r"[\s,،]+", str(b["keywords"]))
                    kw["keywords"] = ",".join([str(k)[:30] for k in ks if str(k).strip()][:10])
                for k in ("remote", "active", "remind"):
                    if k in b: kw[k] = 1 if b[k] else 0
                if "mode" in b:
                    if b["mode"] not in ("instant", "digest"): raise Err(400, "bad_mode")
                    kw["mode"] = b["mode"]
                if "lang" in b:
                    if b["lang"] not in ("en", "ar"): raise Err(400, "bad_lang")
                    kw["lang"] = b["lang"]
                for k, v in kw.items(): db.c.execute(f"UPDATE users SET {k}=? WHERE id=?", (v, uid))
                db.c.commit()
                u = db.c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
                if u["tg_chat_id"] and set(kw) & {"country", "types", "keywords", "remote"}:   # no flood of old listings after a filter change
                    try: bot.baseline(db, json.load(open(data_path, encoding="utf-8")), u["tg_chat_id"])
                    except OSError: pass
                return 200, {"user": public_user(db, u)}, []
            if path == "/api/saved" and method in ("POST", "DELETE"):
                iid = str(self.body().get("id", ""))[:300]
                if not iid: raise Err(400, "bad_id")
                db.set_saved(f"u{uid}", iid, method == "POST"); return 200, {"saved": db.saved(f"u{uid}")}, []
            if path == "/api/link-token" and method == "POST":
                if u["tg_chat_id"]: raise Err(409, "already_linked")
                if require_verify() and not u["verified"]: raise Err(403, "email_unverified")
                if not bot_name: raise Err(503, "no_bot")
                if throttled(db, f"link:{uid}", 10, 3600): raise Err(429, "slow_down")
                record(db, f"link:{uid}"); tok = db.make_link_token(uid)
                return 200, {"url": f"https://t.me/{bot_name}?start=link_{tok}", "expires_in": bot.LINK_TTL}, []
            if path == "/api/telegram" and method == "DELETE":
                db.unlink(user_id=uid); return 200, {"ok": True}, []
            raise Err(404, "not_found")
    class Srv(ThreadingHTTPServer):
        request_queue_size = 256
        daemon_threads = True
    return Srv, H

def serve(port, db_path, **kw):
    cls, H = make(db_path, **kw); srv = cls(("127.0.0.1" if not os.environ.get("FURSA_PUBLIC") else "0.0.0.0", port), H); return srv

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    bot.DB(os.environ.get("FURSA_DB", "fursa_bot.db"))   # create/migrate tables
    srv = serve(port, os.environ.get("FURSA_DB", "fursa_bot.db"), secure=bool(os.environ.get("FURSA_SECURE")), trusted_proxy=bool(os.environ.get("FURSA_PROXY")))
    print("listening on", srv.server_address); srv.serve_forever()
