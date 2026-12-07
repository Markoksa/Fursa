"""Telegram alerts for Fursa. Standard library only.

  export TELEGRAM_BOT_TOKEN=123:abc          # from @BotFather
  python -m fursa.bot poll                   # answer commands, forever
  python -m fursa.bot notify                 # send new matches (run after fetch)
Commands: /start /country /types /keywords /remote /latest /status /pause /resume /lang
"""
import hashlib, html, json, os, re, secrets, sqlite3, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
from . import countries as C
from .match import matches, blob

TYPES = ["internship", "scholarship", "hackathon", "job", "certificate"]
TYPE_ALIASES = {"internships": "internship", "intern": "internship", "scholarships": "scholarship", "hackathons": "hackathon", "jobs": "job",
                "certificates": "certificate", "certs": "certificate", "cert": "certificate",
                "تدريب": "internship", "تدريبات": "internship", "منحة": "scholarship", "منح": "scholarship", "هاكاثون": "hackathon", "هاكاثونات": "hackathon",
                "وظيفة": "job", "وظائف": "job", "شهادة": "certificate", "شهادات": "certificate"}
TLABEL = {"en": {"internship": "Internship", "scholarship": "Scholarship", "hackathon": "Hackathon", "job": "Junior job", "certificate": "Free certificate"},
          "ar": {"internship": "تدريب", "scholarship": "منحة", "hackathon": "هاكاثون", "job": "وظيفة مبتدئين", "certificate": "شهادة مجانية"}}
MSG = {
 "en": {"welcome": "Welcome to Fursa. I send you new internships, scholarships, hackathons, junior jobs and free certificates that you can apply to.\n\nStep 1: set your country, for example /country Egypt\nThen optionally: /types internship scholarship, /keywords python react, /remote on\nSend /help for all commands.",
        "help": "/country Egypt - your country (EG, SA, AE, MA, NG, KE, ZA, IN, PK, TR, DE, GB, US, CA)\n/types internship scholarship - only these types (/types all to reset)\n/keywords python react - only listings mentioning any of these (/keywords - to clear)\n/remote on|off - remote only\n/latest - the 5 newest matches now\n/status - your settings\n/pause, /resume - stop or restart alerts\n/lang ar|en - language",
        "country_ok": "Country set to {c}. You will get new matches only. Send /latest to see current ones.", "country_bad": "I don't know that country yet. Supported: {l}",
        "country_need": "Set your country first, for example /country Egypt", "types_ok": "Types: {t}", "types_bad": "Choose from: internship, scholarship, hackathon, job, certificate",
        "kw_ok": "Keywords: {k}", "kw_clear": "Keywords cleared.", "remote_ok": "Remote only: {v}", "paused": "Alerts paused. /resume to restart.", "resumed": "Alerts on.",
        "none": "Nothing new matches your settings right now.", "lang_ok": "Language: English", "unknown": "I did not get that. Send /help.",
        "status": "Country: {c}\nTypes: {t}\nKeywords: {k}\nRemote only: {r}\nAlerts: {a}", "on": "on", "off": "off", "all": "all", "none_kw": "none",
        "deadline": "Deadline", "open": "Open on"},
 "ar": {"welcome": "أهلا في فرصة. هبعتلك تدريبات ومنح وهاكاثونات ووظائف مبتدئين وشهادات مجانية جديدة تقدر تقدم عليها.\n\nأولا حدد بلدك، مثلا: /country مصر\nوبعدين لو حبيت: /types تدريب منحة ، /keywords python react ، /remote on\nابعت /help لكل الأوامر.",
        "help": "/country مصر - بلدك (EG, SA, AE, MA, NG, KE, ZA, IN, PK, TR, DE, GB, US, CA)\n/types تدريب منحة - أنواع معينة (/types all للكل)\n/keywords python react - كلمات لازم تظهر (/keywords - للمسح)\n/remote on|off - ريموت فقط\n/latest - أحدث 5 مناسبين دلوقتي\n/status - إعداداتك\n/pause و /resume - إيقاف أو تشغيل التنبيهات\n/lang ar|en - اللغة",
        "country_ok": "تم ضبط البلد: {c}. هتوصلك الفرص الجديدة بس. ابعت /latest عشان تشوف الحالية.", "country_bad": "مش عارف البلد دي لسه. المتاح: {l}",
        "country_need": "حدد بلدك الأول، مثلا /country مصر", "types_ok": "الأنواع: {t}", "types_bad": "اختار من: تدريب، منحة، هاكاثون، وظيفة، شهادة",
        "kw_ok": "الكلمات: {k}", "kw_clear": "اتمسحت الكلمات.", "remote_ok": "ريموت فقط: {v}", "paused": "اتوقفت التنبيهات. /resume للتشغيل.", "resumed": "التنبيهات شغالة.",
        "none": "مفيش جديد مناسب دلوقتي.", "lang_ok": "اللغة: العربية", "unknown": "ماوصلتش. ابعت /help.",
        "status": "البلد: {c}\nالأنواع: {t}\nالكلمات: {k}\nريموت فقط: {r}\nالتنبيهات: {a}", "on": "شغالة", "off": "واقفة", "all": "الكل", "none_kw": "مفيش",
        "deadline": "آخر ميعاد", "open": "افتح على"},
}

MSG["en"].update({"b_open": "Open ↗", "b_save": "⭐ Save", "b_saved": "✅ Saved", "b_menu": "Menu", "b_country": "Country", "b_types": "Types", "b_latest": "Latest", "b_savedlist": "Saved", "b_alerts": "Alerts", "b_remote": "Remote only",
  "b_back": "‹ Back", "b_alltypes": "All types", "b_link": "Link account", "b_unlink": "Unlink account", "acct": "Account", "mode_l": "Delivery", "mode_instant": "Instant alerts", "mode_digest": "Daily digest", "remind_l": "Deadline reminders",
  "mode_ok": "Delivery: {v}", "pick_country": "Choose your country:", "pick_types": "Choose the types you want (tap to toggle):", "slow": "Slow down a little, too many messages. Try again in a minute.",
  "saved_on": "Saved", "saved_off": "Removed", "gone": "That listing is no longer available.", "saved_none": "No saved listings yet. Tap Save on any alert.", "saved_head": "Your saved listings ({n}):",
  "more": "more, send /latest", "digest_head": "Your Fursa digest: {n} new matches", "digest_more": "+{n} more, send /latest", "remind_msg": "Deadline in {n} day(s) for a listing you saved:",
  "linked": "Linked to your Fursa account {e}. Your country, filters and alerts now come from the website account.", "unlinked": "Unlinked. This chat keeps no alerts until you set a country.", "not_linked": "This chat is not linked to an account.",
  "link_bad": "That link code is invalid, already used or expired. Create a new one on the website.", "link_chat_taken": "This Telegram account is already linked to a Fursa account. Unlink it first (/unlink).",
  "link_user_taken": "That Fursa account is already linked to another Telegram account. Unlink it on the website first.", "link_how": "To link: sign in on the Fursa website, open Account, press Connect Telegram and tap the button it shows."})
MSG["ar"].update({"b_open": "افتح ↗", "b_save": "⭐ احفظ", "b_saved": "✅ محفوظ", "b_menu": "القائمة", "b_country": "البلد", "b_types": "الأنواع", "b_latest": "الأحدث", "b_savedlist": "المحفوظ", "b_alerts": "التنبيهات", "b_remote": "ريموت فقط",
  "b_back": "‹ رجوع", "b_alltypes": "كل الأنواع", "b_link": "ربط حساب", "b_unlink": "فك الربط", "acct": "الحساب", "mode_l": "طريقة الإرسال", "mode_instant": "تنبيه فوري", "mode_digest": "ملخص يومي", "remind_l": "تذكير بالمواعيد",
  "mode_ok": "طريقة الإرسال: {v}", "pick_country": "اختار بلدك:", "pick_types": "اختار الأنواع اللي عايزها (اضغط للتبديل):", "slow": "براحة شوية، رسايل كتير. جرب كمان دقيقة.",
  "saved_on": "اتحفظت", "saved_off": "اتشالت", "gone": "الفرصة دي مبقتش متاحة.", "saved_none": "مفيش محفوظات لسه. اضغط احفظ على أي تنبيه.", "saved_head": "المحفوظات ({n}):",
  "more": "كمان، ابعت /latest", "digest_head": "ملخص فرصة: {n} فرصة جديدة مناسبة", "digest_more": "+{n} كمان، ابعت /latest", "remind_msg": "فاضل {n} يوم على آخر ميعاد لفرصة حفظتها:",
  "linked": "اتربطت بحسابك على فرصة {e}. بلدك وفلاترك وتنبيهاتك دلوقتي من حساب الموقع.", "unlinked": "اتفك الربط. الشات ده مفيهوش تنبيهات لحد ما تحدد بلد.", "not_linked": "الشات ده مش مربوط بحساب.",
  "link_bad": "كود الربط ده غلط أو اتستخدم أو انتهى. اعمل كود جديد من الموقع.", "link_chat_taken": "حساب تيليجرام ده مربوط بحساب فرصة بالفعل. فك الربط الأول (/unlink).",
  "link_user_taken": "حساب فرصة ده مربوط بحساب تيليجرام تاني. فك الربط من الموقع الأول.", "link_how": "للربط: ادخل حسابك على موقع فرصة، افتح الحساب، اضغط ربط تيليجرام، وبعدين اضغط الزرار اللي هيظهر."})

MSG["en"].update({"via": "via", "remote_w": "Remote", "closes_today": "closes today", "days_left": "{n} days left", "kw_l": "Keywords", "b_country": "Country", "b_settings": "Settings", "b_done": "Done ✓",
  "menu_title": "Fursa", "settings_title": "Settings", "paused_s": "Alerts paused", "kw_hint": "Want keyword filters? Send: /keywords python react",
  "welcome": "Welcome to Fursa{n} 👋\nI find internships, scholarships, hackathons, junior jobs and free certificates you can actually apply to from your country.\n\nPick your country to start:",
  "welcome_back": "Welcome back{n} 👋", "pick_country": "Pick your country:", "pick_types": "Which types do you want? Leave all unticked for everything, then tap Done.",
  "mode_instant": "Instant alerts", "mode_digest": "Daily digest", "b_alerts": "Alerts", "b_remote": "Remote only", "b_latest": "Latest", "b_savedlist": "Saved",
  "country_ok": "Country set to {c}.", "none": "Nothing new matches your settings right now.", "saved_none": "Nothing saved yet. Tap ⭐ on any listing."})
MSG["ar"].update({"via": "المصدر:", "remote_w": "ريموت", "closes_today": "بتقفل النهاردة", "days_left": "باقي {n} يوم", "kw_l": "كلمات", "b_country": "البلد", "b_settings": "الإعدادات", "b_done": "تم ✓",
  "menu_title": "فرصة", "settings_title": "الإعدادات", "paused_s": "التنبيهات واقفة", "kw_hint": "عايز تفلتر بكلمات؟ ابعت: /keywords python react",
  "welcome": "أهلا{n} 👋\nأنا فرصة. بجيبلك تدريبات ومنح وهاكاثونات ووظايف مبتدئين وشهادات مجانية تقدر تقدم عليها من بلدك.\n\nاختار بلدك عشان نبدأ:",
  "welcome_back": "أهلا بيك تاني{n} 👋", "pick_country": "اختار بلدك:", "pick_types": "عايز أنهي أنواع؟ سيبها كلها من غير اختيار للكل، وبعدين اضغط تم.",
  "mode_instant": "تنبيه فوري", "mode_digest": "ملخص يومي", "b_alerts": "التنبيهات", "b_remote": "ريموت فقط", "b_latest": "الأحدث", "b_savedlist": "المحفوظ",
  "country_ok": "تم ضبط البلد: {c}.", "none": "مفيش جديد مناسب دلوقتي.", "saved_none": "مفيش محفوظات لسه. اضغط ⭐ على أي فرصة."})

MSG["en"].update({"l_type": "Type", "l_org": "By", "l_place": "Where", "l_prize": "Prize", "l_salary": "Salary", "l_deadline": "Deadline", "l_source": "Source", "l_checked": "Checked", "list_sub": "{a}-{b} of {n}", "saved_tag": "saved", "b_web": "Open Fursa", "b_menu": "☰ Menu"})
MSG["ar"].update({"l_type": "النوع", "l_org": "الجهة", "l_place": "المكان", "l_prize": "الجايزة", "l_salary": "المرتب", "l_deadline": "آخر ميعاد", "l_source": "المصدر", "l_checked": "آخر فحص", "list_sub": "{a}-{b} من {n}", "saved_tag": "محفوظة", "b_web": "افتح فرصة", "b_menu": "☰ القائمة"})

MSG["en"].update({"selected": "Selected", "t_country": "{c} · {n} matches now", "t_on": "Added: {t}", "t_off": "Removed: {t}", "t_alltypes": "All types", "t_remote_on": "Remote only · {n} matches", "t_remote_off": "Remote filter off · {n} matches",
  "t_alerts_on": "Alerts are on", "t_alerts_off": "Alerts paused", "t_instant": "You get each new match right away", "t_digest": "You get one digest a day", "t_link": "Steps sent below", "t_details": "Full details below",
  "t_ready": "Saved. {n} listings match now. New ones will be sent here.", "saved_on": "Saved. I will remind you before it closes", "saved_off": "Removed from saved", "lang_ok": "Language: English"})
MSG["ar"].update({"selected": "المختار", "t_country": "{c} · {n} فرصة مناسبة دلوقتي", "t_on": "اتضاف: {t}", "t_off": "اتشال: {t}", "t_alltypes": "كل الأنواع", "t_remote_on": "ريموت فقط · {n} فرصة", "t_remote_off": "فلتر الريموت اتقفل · {n} فرصة",
  "t_alerts_on": "التنبيهات شغالة", "t_alerts_off": "التنبيهات اتوقفت", "t_instant": "هيوصلك كل جديد فورًا", "t_digest": "هيوصلك ملخص واحد في اليوم", "t_link": "الخطوات في الرسالة اللي تحت", "t_details": "التفاصيل تحت",
  "t_ready": "اتحفظ. فيه {n} فرصة مناسبة دلوقتي، والجديد هيوصلك هنا.", "saved_on": "اتحفظت. هفكرك قبل ما تقفل", "saved_off": "اتشالت من المحفوظات", "lang_ok": "اللغة: العربية"})

MSG["en"]["list_hint"] = "Tap a number below to open that listing's details"
MSG["ar"]["list_hint"] = "اضغط على رقم تحت عشان تشوف تفاصيل الفرصة"

MSG["en"].update({"gate": "To use Fursa, create your account on the Fursa website first, then press Connect Telegram on your account page and tap Start in the link it gives you. Until your account is linked I can't show or send you anything.", "gate_toast": "Register on the website first", "b_site": "Open the Fursa website"})
MSG["ar"].update({"gate": "عشان تستخدم فرصة لازم تسجل حساب على موقعنا الأول، وبعدين تضغط «ربط تيليجرام» من صفحة حسابك وتفتح الرابط اللي هيظهرلك وتدوس Start. لحد ما حسابك يتربط مش هقدر أعرضلك أو أبعتلك أي حاجة.", "gate_toast": "سجل على الموقع الأول", "b_site": "افتح موقع فرصة"})

# ------------------------------------------------------------------ Telegram client
class Telegram:
    def __init__(self, token, base="https://api.telegram.org"):
        self.url = f"{base}/bot{token}/"
    def call(self, method, **params):
        req = urllib.request.Request(self.url + method, data=json.dumps(params).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r: res = json.loads(r.read())
        except urllib.error.HTTPError as e:
            res = json.loads(e.read() or b"{}"); res.setdefault("ok", False); res["http"] = e.code
        return res
    def send(self, chat_id, text, kb=None):
        p = dict(chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview=True)
        if kb: p["reply_markup"] = {"inline_keyboard": kb}
        return self.call("sendMessage", **p)
    def edit(self, chat_id, message_id, text, kb=None):
        p = dict(chat_id=chat_id, message_id=message_id, text=text, parse_mode="HTML", disable_web_page_preview=True)
        if kb: p["reply_markup"] = {"inline_keyboard": kb}
        return self.call("editMessageText", **p)
    def answer(self, cb_id, text=""): return self.call("answerCallbackQuery", callback_query_id=cb_id, text=text)

# ------------------------------------------------------------------ storage
PREF_COLS = ("country", "types", "keywords", "remote", "lang", "active", "mode", "remind")
LINK_TTL = 600
def now(): return int(time.time())

class DB:
    """One SQLite file shared by the web server and the bot. A Telegram chat is either
    standalone (row in subs) or linked to a site account (users.tg_chat_id); linked chats
    always use the account's settings."""
    def __init__(self, path=":memory:"):
        self.c = sqlite3.connect(path, timeout=30); self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA busy_timeout=30000")
        if path != ":memory:": self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript("""CREATE TABLE IF NOT EXISTS subs(chat_id INTEGER PRIMARY KEY, country TEXT, types TEXT DEFAULT '', keywords TEXT DEFAULT '', remote INTEGER DEFAULT 0, lang TEXT DEFAULT 'en', active INTEGER DEFAULT 1, mode TEXT DEFAULT 'instant', remind INTEGER DEFAULT 1, last_digest INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sent(chat_id INTEGER, item_id TEXT, ts INTEGER DEFAULT 0, PRIMARY KEY(chat_id,item_id));
        CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, created INTEGER, country TEXT, types TEXT DEFAULT '', keywords TEXT DEFAULT '', remote INTEGER DEFAULT 0, lang TEXT DEFAULT 'en', active INTEGER DEFAULT 1, mode TEXT DEFAULT 'instant', remind INTEGER DEFAULT 1, last_digest INTEGER DEFAULT 0, tg_chat_id INTEGER UNIQUE, verified INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS email_tokens(h TEXT PRIMARY KEY, user_id INTEGER, kind TEXT, expires INTEGER);
        CREATE TABLE IF NOT EXISTS sessions(h TEXT PRIMARY KEY, user_id INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS link_tokens(h TEXT PRIMARY KEY, user_id INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS saved(owner TEXT, item_id TEXT, ts INTEGER, PRIMARY KEY(owner,item_id));
        CREATE TABLE IF NOT EXISTS reminded(owner TEXT, item_id TEXT, PRIMARY KEY(owner,item_id));
        CREATE TABLE IF NOT EXISTS throttle(k TEXT, ts INTEGER);
        CREATE TABLE IF NOT EXISTS rl(chat_id INTEGER, minute INTEGER, n INTEGER, PRIMARY KEY(chat_id,minute));""")
        for t, cols in (("subs", ["mode TEXT DEFAULT 'instant'", "remind INTEGER DEFAULT 1", "last_digest INTEGER DEFAULT 0"]), ("sent", ["ts INTEGER DEFAULT 0"]), ("users", ["verified INTEGER DEFAULT 0"])):
            have = {r[1] for r in self.c.execute(f"PRAGMA table_info({t})")}
            for col in cols:
                if col.split()[0] not in have: self.c.execute(f"ALTER TABLE {t} ADD COLUMN {col}")
        self.c.commit()
    # --- preferences (linked chat -> account row, else standalone row)
    def user_of_chat(self, chat_id): return self.c.execute("SELECT * FROM users WHERE tg_chat_id=?", (chat_id,)).fetchone()
    def sub(self, chat_id, lang="en"):
        u = self.user_of_chat(chat_id)
        if u:
            d = {k: u[k] for k in PREF_COLS + ("last_digest",)}; d.update(chat_id=chat_id, user_id=u["id"], email=u["email"]); return d
        r = self.c.execute("SELECT * FROM subs WHERE chat_id=?", (chat_id,)).fetchone()
        if not r:
            self.c.execute("INSERT INTO subs(chat_id,lang) VALUES(?,?)", (chat_id, lang)); self.c.commit()
            r = self.c.execute("SELECT * FROM subs WHERE chat_id=?", (chat_id,)).fetchone()
        d = dict(r); d["user_id"] = None; d["email"] = None; return d
    def set(self, chat_id, **kw):
        u = self.user_of_chat(chat_id); tbl, key, val = ("users", "tg_chat_id", chat_id) if u else ("subs", "chat_id", chat_id)
        for k, v in kw.items():
            assert k in PREF_COLS + ("last_digest",)
            self.c.execute(f"UPDATE {tbl} SET {k}=? WHERE {key}=?", (v, val))
        self.c.commit()
    def owner(self, chat_id):
        u = self.user_of_chat(chat_id); return f"u{u['id']}" if u else f"c{chat_id}"
    def mark(self, chat_id, ids, ts=0):
        self.c.executemany("INSERT OR IGNORE INTO sent(chat_id,item_id,ts) VALUES(?,?,?)", [(chat_id, i, ts) for i in ids]); self.c.commit()
    def seen(self, chat_id): return {r[0] for r in self.c.execute("SELECT item_id FROM sent WHERE chat_id=?", (chat_id,))}
    def sent_today(self, chat_id): return self.c.execute("SELECT count(*) FROM sent WHERE chat_id=? AND ts>?", (chat_id, now() - 86400)).fetchone()[0]
    def active(self):
        a = [] if require_link() else [dict(r, user_id=None) for r in self.c.execute("SELECT * FROM subs WHERE active=1 AND country IS NOT NULL AND chat_id NOT IN (SELECT tg_chat_id FROM users WHERE tg_chat_id IS NOT NULL)")]
        for u in self.c.execute("SELECT * FROM users WHERE active=1 AND country IS NOT NULL AND tg_chat_id IS NOT NULL"):
            d = {k: u[k] for k in PREF_COLS + ("last_digest",)}; d.update(chat_id=u["tg_chat_id"], user_id=u["id"]); a.append(d)
        return a
    def meta(self, k, d=None):
        r = self.c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone(); return r[0] if r else d
    def setmeta(self, k, v): self.c.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v))); self.c.commit()
    # --- saved items
    def toggle_saved(self, owner, item_id):
        if self.c.execute("SELECT 1 FROM saved WHERE owner=? AND item_id=?", (owner, item_id)).fetchone():
            self.c.execute("DELETE FROM saved WHERE owner=? AND item_id=?", (owner, item_id)); self.c.commit(); return False
        self.c.execute("INSERT INTO saved VALUES(?,?,?)", (owner, item_id, now())); self.c.commit(); return True
    def set_saved(self, owner, item_id, on):
        if on: self.c.execute("INSERT OR IGNORE INTO saved VALUES(?,?,?)", (owner, item_id, now()))
        else: self.c.execute("DELETE FROM saved WHERE owner=? AND item_id=?", (owner, item_id))
        self.c.commit()
    def saved(self, owner): return [r[0] for r in self.c.execute("SELECT item_id FROM saved WHERE owner=? ORDER BY ts DESC", (owner,))]
    # --- account linking (one site account <-> one Telegram account)
    def make_link_token(self, user_id):
        tok = secrets.token_urlsafe(24)
        self.c.execute("DELETE FROM link_tokens WHERE user_id=? OR expires<?", (user_id, now()))
        self.c.execute("INSERT INTO link_tokens VALUES(?,?,?)", (hashlib.sha256(tok.encode()).hexdigest(), user_id, now() + LINK_TTL)); self.c.commit(); return tok
    def consume_link(self, tok, chat_id):
        """-> 'ok' | 'bad' (unknown, used or expired) | 'chat_taken' | 'user_taken'.
        Atomic: the DELETE of the token row is the single point of truth, so two chats racing for one token cannot both win."""
        h = hashlib.sha256((tok or "").encode()).hexdigest()
        r = self.c.execute("SELECT * FROM link_tokens WHERE h=?", (h,)).fetchone()
        if not r or r["expires"] < now(): return "bad"
        if self.c.execute("DELETE FROM link_tokens WHERE h=?", (h,)).rowcount != 1: self.c.rollback(); return "bad"   # single use, even if the link then fails
        u = self.c.execute("SELECT * FROM users WHERE id=?", (r["user_id"],)).fetchone()
        if not u: self.c.commit(); return "bad"
        if self.user_of_chat(chat_id): self.c.commit(); return "chat_taken"
        try:
            n = self.c.execute("UPDATE users SET tg_chat_id=? WHERE id=? AND tg_chat_id IS NULL", (chat_id, u["id"])).rowcount
        except sqlite3.IntegrityError: self.c.rollback(); return "chat_taken"     # UNIQUE(tg_chat_id): another account got there first
        if n != 1: self.c.commit(); return "user_taken"
        self.c.execute("INSERT OR IGNORE INTO saved SELECT ?, item_id, ts FROM saved WHERE owner=?", (f"u{u['id']}", f"c{chat_id}"))
        self.c.execute("DELETE FROM subs WHERE chat_id=?", (chat_id,)); self.c.commit(); return "ok"
    def make_email_token(self, uid, kind, ttl):
        tok = secrets.token_urlsafe(32); h = hashlib.sha256(tok.encode()).hexdigest()
        self.c.execute("DELETE FROM email_tokens WHERE user_id=? AND kind=?", (uid, kind))     # newest link only
        self.c.execute("INSERT INTO email_tokens VALUES(?,?,?,?)", (h, uid, kind, now() + ttl)); self.c.commit(); return tok
    def use_email_token(self, tok, kind):
        """Single use: the DELETE decides the winner when two requests race. -> user id or None."""
        h = hashlib.sha256(tok.encode()).hexdigest()
        r = self.c.execute("SELECT * FROM email_tokens WHERE h=? AND kind=?", (h, kind)).fetchone()
        if not r or self.c.execute("DELETE FROM email_tokens WHERE h=?", (h,)).rowcount != 1: self.c.commit(); return None
        self.c.commit(); return r["user_id"] if r["expires"] >= now() else None
    def delete_user(self, uid):
        """Erase an account and everything tied to it. The Telegram chat goes back to 'unlinked' (gated)."""
        r = self.c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not r: return False
        o = f"u{uid}"; cid = r["tg_chat_id"]
        for q, a in (("DELETE FROM sessions WHERE user_id=?", uid), ("DELETE FROM link_tokens WHERE user_id=?", uid), ("DELETE FROM email_tokens WHERE user_id=?", uid),
                     ("DELETE FROM saved WHERE owner=?", o), ("DELETE FROM reminded WHERE owner=?", o), ("DELETE FROM users WHERE id=?", uid)): self.c.execute(q, (a,))
        if cid:
            for t in ("sent", "subs"): self.c.execute(f"DELETE FROM {t} WHERE chat_id=?", (cid,))
        self.c.execute("DELETE FROM throttle WHERE k IN (?,?)", (f"loginu:{r['email']}", f"link:{uid}")); self.c.commit(); return cid or True
    def unlink(self, chat_id=None, user_id=None):
        if user_id: r = self.c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        else: r = self.user_of_chat(chat_id)
        if not r or not r["tg_chat_id"]: return False
        cid = r["tg_chat_id"]
        self.c.execute("INSERT OR IGNORE INTO subs(chat_id,lang,active) VALUES(?,?,0)", (cid, r["lang"]))   # chat keeps a paused, empty profile
        self.c.execute("UPDATE users SET tg_chat_id=NULL WHERE id=?", (r["id"],)); self.c.commit(); return True
    def hit(self, chat_id, limit=25):
        """Anti-spam: count this message in the current minute. -> 0 allowed, 1 first over the limit, 2 further over."""
        m = now() // 60
        self.c.execute("DELETE FROM rl WHERE minute<?", (m - 5,))
        self.c.execute("INSERT INTO rl VALUES(?,?,1) ON CONFLICT(chat_id,minute) DO UPDATE SET n=n+1", (chat_id, m)); self.c.commit()
        n = self.c.execute("SELECT n FROM rl WHERE chat_id=? AND minute=?", (chat_id, m)).fetchone()[0]
        return 0 if n <= limit else (1 if n == limit + 1 else 2)

# ------------------------------------------------------------------ logic
def parse_country(text):
    t = (text or "").strip().lower()
    for code, (en, ar, aliases) in C.COUNTRIES.items():
        if t in (code.lower(), en.lower(), ar, *aliases[:1]) or t == en.lower().replace("united kingdom", "uk"): return code
    extra = {"السعودية": "SA", "الامارات": "AE", "الإمارات": "AE", "امريكا": "US", "أمريكا": "US", "بريطانيا": "GB", "uk": "GB", "usa": "US", "america": "US"}
    return extra.get(t)

def sub_filter(s):
    return dict(country=s["country"], types=[x for x in s["types"].split(",") if x], keywords=[x for x in s["keywords"].split(",") if x], remote_only=bool(s["remote"]))

def ihash(item_id): return hashlib.sha1(item_id.encode()).hexdigest()[:10]


EMOJI = {"internship": "💼", "scholarship": "🎓", "hackathon": "💻", "job": "🧑‍💻", "certificate": "📜"}
VAGUE = ("check listing", "see listing", "region or country specific", "open to all", "international", "worldwide", "online", "")
RLM = "\u200f"

def days_left(item, today=None):
    if not item.get("deadline"): return None
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return (datetime.strptime(item["deadline"], "%Y-%m-%d") - datetime.strptime(today, "%Y-%m-%d")).days


MONTHS = {'ar': ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'], 'en': ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']}

def when(item, lang):
    d = days_left(item)
    if d is None: return None
    dt = datetime.strptime(item["deadline"], "%Y-%m-%d"); date = f"{dt.day} {MONTHS[lang][dt.month - 1]}"
    return date + " · " + left_text(d, lang)

def left_text(d, lang):
    if d <= 0: return MSG[lang]["closes_today"]
    if lang == "ar": return "باقي يوم" if d == 1 else "باقي يومين" if d == 2 else f"باقي {d} أيام" if d <= 10 else f"باقي {d} يوم"
    return f"{d} day left" if d == 1 else f"{d} days left"

def prize_text(v):
    v = str(v or "").strip()
    if v.count("$") and not re.search(r"[€£]", v): return v.replace("$", "").strip() + " USD"
    return v

def meta_line(item, lang):
    """One short line for lists: type, place, time left. No icons, no numbers that can flip direction."""
    m = MSG[lang]; bits = [TLABEL[lang][item["type"]]]
    loc = (item.get("location") or "").strip()
    if item.get("remote"): bits.append(m["remote_w"])
    elif loc.lower() not in VAGUE: bits.append(loc)
    d = days_left(item)
    if d is not None: bits.append(left_text(d, lang))
    return " · ".join(bits)


def fmt(item, lang):
    """Alert card: bold title, then one labelled fact per line. Unknown values are left out. In Arabic every line
    starts with a right-to-left mark so English titles and names do not flip the direction."""
    m = MSG[lang]; e = html.escape; r = RLM if lang == "ar" else ""
    rows = [(m["l_type"], TLABEL[lang][item["type"]]), (m["l_org"], e(item["org"]))]
    loc = (item.get("location") or "").strip()
    if item.get("remote"): rows.append((m["l_place"], m["remote_w"]))
    elif loc.lower() not in VAGUE: rows.append((m["l_place"], e(loc)))
    if item.get("prize"): rows.append((m["l_salary"] if item["type"] == "job" else m["l_prize"], e(prize_text(item["prize"]))))
    w = when(item, lang)
    if w: rows.append((m["l_deadline"], w))
    rows.append((m["l_source"], f'<a href="{e(item["url"], quote=True)}">{e(item["source"])}</a>'))
    if item.get("verified"): rows.append((m["l_checked"], item["verified"]))
    return f'{r}<b>{e(short(item["title"]))}</b>\n\n' + "\n".join(f"{r}{k}: {v}" for k, v in rows)

def card_kb(item, lang, saved=False):
    m = MSG[lang]
    return [[{"text": m["b_open"], "url": item["url"]}, {"text": m["b_saved"] if saved else m["b_save"], "callback_data": "s:" + ihash(item["id"])}]]

PAGE = 5
def short(t, n=90):
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0].rstrip(" ,:;-(") + "…"


CIRCLED = "①②③④⑤"
def list_view(items, lang, kind, page, title, saved):
    """Scan list: five listings, a title link and one short line each. Tap a number for the full card."""
    m = MSG[lang]; e = html.escape; r = RLM if lang == "ar" else ""
    pages = max(1, -(-len(items) // PAGE)); page = min(max(page, 0), pages - 1); chunk = items[page * PAGE:(page + 1) * PAGE]
    lines = [f"{r}<b>{title}</b>", f'{r}{m["list_sub"].format(a=page * PAGE + 1, b=page * PAGE + len(chunk), n=len(items))}', ""]
    for n, i in enumerate(chunk):
        lines.append(f'{r}{CIRCLED[n]} <a href="{e(i["url"], quote=True)}">{e(short(i["title"], 70))}</a>\n{r}{e(meta_line(i, lang))}{" · " + m["saved_tag"] if i["id"] in saved else ""}\n')
    lines.append(f'{r}👇 {m["list_hint"]}')
    kb = [[{"text": ("✅ " if i["id"] in saved else "") + CIRCLED[n - 1], "callback_data": f'dt:{ihash(i["id"])}'} for n, i in enumerate(chunk, 1)]]
    nav = []
    if page > 0: nav.append({"text": "‹", "callback_data": f"pg:{kind}:{page - 1}"})
    nav.append({"text": f"{page + 1}/{pages}", "callback_data": "noop"})
    if page < pages - 1: nav.append({"text": "›", "callback_data": f"pg:{kind}:{page + 1}"})
    kb += [nav, [{"text": m["b_menu"], "callback_data": "m"}]]
    return "\n".join(lines).rstrip(), kb

def card_kb(item, lang, saved=False):
    m = MSG[lang]
    return [[{"text": m["b_open"], "url": item["url"]}, {"text": m["b_saved"] if saved else m["b_save"], "callback_data": "s:" + ihash(item["id"])}]]

def score(item, s, today=None):
    """Smart ranking: keyword hits, preferred types, country-specific listings, an approaching deadline, freshness."""
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    f = sub_filter(s); b = blob(item); sc = 0.0
    sc += 3 * sum(1 for k in f["keywords"] if k.lower() in b)
    if f["types"] and item["type"] in f["types"]: sc += 1
    if "*" not in item.get("eligible", []) and s["country"] in item.get("eligible", []): sc += 2
    if item.get("deadline"):
        d = (datetime.strptime(item["deadline"], "%Y-%m-%d") - datetime.strptime(today, "%Y-%m-%d")).days
        if 0 <= d <= 14: sc += 1.5
    if item.get("posted"):
        try: sc += max(0, 3 - (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(item["posted"][:10], "%Y-%m-%d")).days / 10)
        except ValueError: pass
    return sc

def current(data, s):
    f = sub_filter(s)
    its = [i for i in data["items"] if all(isinstance(i.get(k), str) and i.get(k) for k in ("id", "title", "org", "url", "type")) and i["type"] in TLABEL["en"] and matches(i, **f)]
    its.sort(key=lambda i: (score(i, s), i.get("posted") or ""), reverse=True)
    return its

def baseline(db, data, chat_id):
    s = db.sub(chat_id); db.mark(chat_id, [i["id"] for i in current(data, s)])

def flag(code): return "".join(chr(0x1F1E6 + ord(ch) - 65) for ch in code)

def masked(email):
    n, _, d = (email or "").partition("@"); return (n[:2] + "***@" + d) if d else "***"


def summary(s, lang):
    m = MSG[lang]; r = RLM if lang == "ar" else ""
    c = (flag(s["country"]) + " " + C.COUNTRIES[s["country"]][0 if lang == "en" else 1]) if s["country"] else "—"
    ty = ", ".join(TLABEL[lang][t] for t in s["types"].split(",") if t) or m["all"]
    lines = [f'{r}📍 {m["b_country"]}: {c}', f'{r}🏷 {m["b_types"]}: {ty}']
    if s["keywords"]: lines.append(f'{r}🔎 {m["kw_l"]}: {html.escape(s["keywords"].replace(",", ", "))}')
    if s["remote"]: lines.append(f'{r}🏠 {m["b_remote"]}')
    lines.append(f'{r}{"🔔" if s["active"] else "🔕"} {m["mode_" + s["mode"]] if s["active"] else m["paused_s"]}')
    if s.get("email"): lines.append(f'{r}👤 {html.escape(masked(s["email"]))}')
    return "\n".join(lines)

def menu_text(s, lang):
    return f'<b>{MSG[lang]["menu_title"]}</b>\n\n' + summary(s, lang)

def settings_text(s, lang):
    return f'<b>{MSG[lang]["settings_title"]}</b>\n\n' + summary(s, lang) + ("\n\n" + MSG[lang]["kw_hint"])


def menu_kb(s, lang):
    m = MSG[lang]
    rows = [[{"text": "🔥 " + m["b_latest"], "callback_data": "lt"}, {"text": "⭐ " + m["b_savedlist"], "callback_data": "sv"}],
            [{"text": "⚙️ " + m["b_settings"], "callback_data": "st"}]]
    if os.environ.get("FURSA_WEBAPP_URL", "").startswith("https://"): rows.insert(0, [{"text": "🌐 " + m["b_web"], "web_app": {"url": os.environ["FURSA_WEBAPP_URL"]}}])   # Telegram Mini App: opens the site inside Telegram
    return rows

def settings_kb(s, lang):
    m = MSG[lang]; on = lambda v: "✅" if v else "▫️"
    return [[{"text": "📍 " + m["b_country"], "callback_data": "cc"}, {"text": "🏷 " + m["b_types"], "callback_data": "tt"}],
            [{"text": ("🔔 " if s["active"] else "🔕 ") + m["b_alerts"], "callback_data": "al"}, {"text": f'{on(s["mode"] == "digest")} ' + m["mode_digest"], "callback_data": "md"}],
            [{"text": f'{on(s["remote"])} ' + m["b_remote"], "callback_data": "rm"}, {"text": "🌐 " + ("العربية" if lang == "en" else "English"), "callback_data": "lg"}],
            [{"text": ("🔓 " + m["b_unlink"]) if s.get("user_id") else ("🔗 " + m["b_link"]), "callback_data": "ul" if s.get("user_id") else "lk"}, {"text": m["b_back"], "callback_data": "m"}]]


def country_kb(lang, cur):
    cs = list(C.COUNTRIES); rows = []
    for i in range(0, len(cs), 2):
        rows.append([{"text": flag(c) + " " + C.COUNTRIES[c][0 if lang == "en" else 1] + (" ✓" if c == cur else ""), "callback_data": "c:" + c} for c in cs[i:i + 2]])
    return rows

def types_kb(lang, s):
    on = [x for x in s["types"].split(",") if x]
    rows = [[{"text": ("✅ " if t in on else "▫️ ") + EMOJI[t] + " " + TLABEL[lang][t], "callback_data": "t:" + t}] for t in TYPES]
    return rows + [[{"text": MSG[lang]["b_alltypes"], "callback_data": "t:*"}, {"text": MSG[lang]["b_done"], "callback_data": "ok"}]]


def show_list(db, tg, data, chat, lang, kind, page=0, edit=None):
    m = MSG[lang]; s = db.sub(chat)
    if kind == "l":
        if not s["country"]: return tg.send(chat, m["country_need"], country_kb(lang, None))
        items = current(data, s); title = "🔥 " + m["b_latest"]
    else:
        by = {i["id"]: i for i in data["items"]}; items = [by[x] for x in db.saved(db.owner(chat)) if x in by]; title = "⭐ " + m["b_savedlist"]
    if not items: return tg.send(chat, m["none"] if kind == "l" else m["saved_none"])
    text, kb = list_view(items, lang, kind, page, title, set(db.saved(db.owner(chat))))
    return tg.edit(chat, edit, text, kb) if edit else tg.send(chat, text, kb)

def link_result(db, tg, data, chat, res, lang):
    m = MSG[lang]
    if res == "ok":
        baseline(db, data, chat); s = db.sub(chat); lang = s["lang"]
        tg.send(chat, MSG[lang]["linked"].format(e=html.escape(masked(s["email"]))) + "\n\n" + menu_text(s, lang), menu_kb(s, lang))
    else: tg.send(chat, m["link_" + res])

def handle(db, tg, data, update):
    cb = update.get("callback_query")
    if cb: return handle_cb(db, tg, data, cb)
    msg = update.get("message") or {}
    text = (msg.get("text") or "").strip(); chat = (msg.get("chat") or {}).get("id")
    if not isinstance(chat, int) or isinstance(chat, bool) or not text: return
    if (msg.get("chat") or {}).get("type", "private") != "private": return          # groups and channels are not supported
    lang0 = "ar" if ((msg.get("from") or {}).get("language_code") or "").startswith("ar") else "en"
    linked = db.user_of_chat(chat)
    if require_link() and not linked:      # nobody uses the bot before registering on the site
        spam = db.hit(chat)
        if spam: return tg.send(chat, MSG[lang0]["slow"]) if spam == 1 else None
        cmd, _, arg = text.partition(" "); cmd = cmd.split("@")[0].lower(); arg = arg.strip()
        if cmd == "/start" and arg.startswith("link_"): return link_result(db, tg, data, chat, db.consume_link(arg[5:], chat), lang0)
        return gate(db, tg, chat, lang0)
    s = db.sub(chat, lang0); lang = s["lang"]; m = MSG[lang]
    spam = db.hit(chat)
    if spam: return tg.send(chat, m["slow"]) if spam == 1 else None
    cmd, _, arg = text.partition(" "); cmd = cmd.split("@")[0].lower(); arg = arg.strip()
    if not cmd.startswith("/"): return tg.send(chat, m["unknown"], [[{"text": "☰ " + m["b_menu"], "callback_data": "m"}]])
    def changed():  # a settings change resets the baseline so only genuinely new items alert
        baseline(db, data, chat)
    if cmd == "/start" and arg.startswith("link_"): return link_result(db, tg, data, chat, db.consume_link(arg[5:], chat), lang)
    if cmd == "/start":
        name = html.escape((msg.get("from") or {}).get("first_name") or ""); name = (("، " if lang == "ar" else ", ") + name) if name else ""
        if s["country"]: tg.send(chat, m["welcome_back"].format(n=name) + "\n\n" + summary(s, lang), menu_kb(s, lang))
        else: tg.send(chat, m["welcome"].format(n=name), country_kb(lang, None))
    elif cmd == "/menu": tg.send(chat, menu_text(s, lang), menu_kb(s, lang))
    elif cmd == "/link":
        if s.get("user_id"): tg.send(chat, m["link_chat_taken"])
        else: tg.send(chat, m["link_how"])
    elif cmd == "/unlink": tg.send(chat, m["unlinked"] if db.unlink(chat_id=chat) else m["not_linked"])
    elif cmd == "/saved": show_saved(db, tg, data, chat, lang)
    elif cmd == "/help": tg.send(chat, m["help"])
    elif cmd == "/country":
        code = parse_country(arg)
        if not arg: tg.send(chat, m["pick_country"], country_kb(lang, s["country"]))
        elif not code: tg.send(chat, m["country_bad"].format(l=", ".join(f"{v[0]} ({k})" for k, v in C.COUNTRIES.items())), country_kb(lang, s["country"]))
        else:
            db.set(chat, country=code, active=1); changed(); tg.send(chat, m["country_ok"].format(c=C.COUNTRIES[code][0 if lang == "en" else 1]))
    elif cmd == "/types":
        words = re.split(r"[\s,،]+", arg.lower())
        if not arg: tg.send(chat, m["pick_types"], types_kb(lang, s))
        elif arg.lower() in ("all", "الكل"): db.set(chat, types=""); changed(); tg.send(chat, m["types_ok"].format(t=m["all"]))
        else:
            ts = [TYPE_ALIASES.get(w, w) for w in words if w]
            if any(t not in TYPES for t in ts): tg.send(chat, m["types_bad"])
            else: db.set(chat, types=",".join(dict.fromkeys(ts))); changed(); tg.send(chat, m["types_ok"].format(t=", ".join(TLABEL[lang][t] for t in dict.fromkeys(ts))))
    elif cmd == "/keywords":
        if arg in ("-", "", "clear"): db.set(chat, keywords=""); changed(); tg.send(chat, m["kw_clear"])
        else:
            ks = [w[:30] for w in re.split(r"[\s,،]+", arg) if w][:10]; db.set(chat, keywords=",".join(ks)); changed(); tg.send(chat, m["kw_ok"].format(k=", ".join(ks)))
    elif cmd == "/remote":
        v = arg.lower() in ("on", "yes", "1", "true", "تشغيل", "ايوه"); db.set(chat, remote=int(v)); changed(); tg.send(chat, m["remote_ok"].format(v=m["on"] if v else m["off"]))
    elif cmd == "/digest":
        v = "digest" if arg.lower() in ("on", "yes", "1", "daily") else "instant"; db.set(chat, mode=v); tg.send(chat, m["mode_ok"].format(v=m["mode_" + v]))
    elif cmd == "/lang":
        nl = "ar" if arg.lower().startswith("ar") else "en"; db.set(chat, lang=nl); tg.send(chat, MSG[nl]["lang_ok"])
    elif cmd == "/pause": db.set(chat, active=0); tg.send(chat, m["paused"])
    elif cmd == "/resume": db.set(chat, active=1); tg.send(chat, m["resumed"])
    elif cmd == "/status": tg.send(chat, settings_text(db.sub(chat), lang), settings_kb(db.sub(chat), lang))
    elif cmd == "/latest": show_list(db, tg, data, chat, lang, "l")
    else: tg.send(chat, m["unknown"])


def show_saved(db, tg, data, chat, lang): return show_list(db, tg, data, chat, lang, "v")


def types_text(lang, s, banner=""):
    m = MSG[lang]; r = RLM if lang == "ar" else ""
    cur = ", ".join(TLABEL[lang][t] for t in s["types"].split(",") if t) or m["all"]
    return (f"{r}✅ {banner}\n\n" if banner else "") + f'{r}{m["pick_types"]}\n\n{r}{m["selected"]}: <b>{cur}</b>'

def count_for(data, s): return len(current(data, s)) if s["country"] else 0

def handle_cb(db, tg, data, cb):
    msg = cb.get("message") or {}; chat = (msg.get("chat") or {}).get("id"); mid = msg.get("message_id"); d = cb.get("data") or ""
    if not isinstance(chat, int) or isinstance(chat, bool) or not isinstance(d, str): return
    lang0 = "ar" if ((cb.get("from") or {}).get("language_code") or "").startswith("ar") else "en"
    if require_link() and not db.user_of_chat(chat):
        if not db.hit(chat, 40): gate(db, tg, chat, lang0)
        return tg.answer(cb["id"], MSG[lang0]["gate_toast"])
    s = db.sub(chat, lang0); lang = s["lang"]; m = MSG[lang]; r = RLM if lang == "ar" else ""
    spam = db.hit(chat, 40)
    if spam: return tg.answer(cb["id"], m["slow"])
    def go(kind, banner=""):   # redraw this message as a menu screen, with a confirmation line on top
        s2 = db.sub(chat); l2 = s2["lang"]; b = (f"{RLM if l2 == 'ar' else ''}✅ {banner}\n\n" if banner else "")
        if kind == "m": tg.edit(chat, mid, b + menu_text(s2, l2), menu_kb(s2, l2))
        else: tg.edit(chat, mid, b + settings_text(s2, l2), settings_kb(s2, l2))
    def cname(code): return C.COUNTRIES[code][0 if lang == "en" else 1]
    note = ""
    if d == "m": go("m")
    elif d == "ok": go("m", m["t_ready"].format(n=count_for(data, s)) if s["country"] else "")
    elif d == "st": go("st")
    elif d == "noop": pass
    elif d == "cc": tg.edit(chat, mid, m["pick_country"], country_kb(lang, s["country"]) + [[{"text": m["b_back"], "callback_data": "st"}]])
    elif d.startswith("c:") and d[2:] in C.COUNTRIES:
        db.set(chat, country=d[2:], active=1); baseline(db, data, chat); s2 = db.sub(chat); n = count_for(data, s2)
        note = m["t_country"].format(c=cname(d[2:]), n=n); tg.edit(chat, mid, types_text(lang, s2, m["country_ok"].format(c=flag(d[2:]) + " " + cname(d[2:])) ), types_kb(lang, s2))
    elif d == "tt": tg.edit(chat, mid, types_text(lang, s), types_kb(lang, s))
    elif d.startswith("t:"):
        cur = [x for x in s["types"].split(",") if x]; t = d[2:]
        if t == "*": cur = []; note = m["t_alltypes"]
        elif t in TYPES:
            on = t not in cur; cur = cur + [t] if on else [x for x in cur if x != t]; note = (m["t_on"] if on else m["t_off"]).format(t=TLABEL[lang][t])
        db.set(chat, types=",".join(cur)); baseline(db, data, chat); s2 = db.sub(chat); tg.edit(chat, mid, types_text(lang, s2), types_kb(lang, s2))
    elif d == "rm":
        db.set(chat, remote=1 - int(s["remote"])); baseline(db, data, chat); s2 = db.sub(chat); note = (m["t_remote_on"] if s2["remote"] else m["t_remote_off"]).format(n=count_for(data, s2)); go("st", note)
    elif d == "al":
        db.set(chat, active=1 - int(s["active"])); note = m["t_alerts_on"] if not s["active"] else m["t_alerts_off"]; go("st", note)
    elif d == "md":
        nm = "digest" if s["mode"] == "instant" else "instant"; db.set(chat, mode=nm); note = m["t_" + nm]; go("st", note)
    elif d == "rd": db.set(chat, remind=1 - int(s["remind"])); go("st")
    elif d == "lg": nl = "ar" if lang == "en" else "en"; db.set(chat, lang=nl); note = MSG[nl]["lang_ok"]; go("st", note)
    elif d == "lk": tg.send(chat, m["link_how"]); note = m["t_link"]
    elif d == "ul": note = m["unlinked"] if db.unlink(chat_id=chat) else m["not_linked"]; go("st", note)
    elif d == "lt": show_list(db, tg, data, chat, lang, "l")
    elif d == "sv": show_list(db, tg, data, chat, lang, "v")
    elif d.startswith("pg:"):
        parts = d.split(":")
        if len(parts) == 3 and parts[1] in ("l", "v") and parts[2].lstrip("-").isdigit(): show_list(db, tg, data, chat, lang, parts[1], int(parts[2]), edit=mid)
        else: note = m["gone"]
    elif d.startswith(("dt:", "sl:")):   # sl: = buttons of lists sent by an earlier version
        by = {ihash(i["id"]): i for i in data["items"]}; it = by.get(d.rsplit(":", 1)[1])
        if it: tg.send(chat, fmt(it, lang), card_kb(it, lang, it["id"] in set(db.saved(db.owner(chat))))); note = m["t_details"]
        else: note = m["gone"]
    elif d.startswith("s:"):
        by = {ihash(i["id"]): i for i in data["items"]}; it = by.get(d[2:])
        if it:
            on = db.toggle_saved(db.owner(chat), it["id"]); note = m["saved_on"] if on else m["saved_off"]
            tg.call("editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup={"inline_keyboard": card_kb(it, lang, on)})
        else: note = m["gone"]
    tg.answer(cb["id"], note)

def alert_item(db, tg, s, i):
    return tg.send(s["chat_id"], fmt(i, s["lang"]), card_kb(i, s["lang"], i["id"] in set(db.saved(db.owner(s["chat_id"])))))

def require_link(): return os.environ.get("FURSA_REQUIRE_LINK", "1") != "0"

def gate(db, tg, chat, lang):
    m = MSG[lang]; url = os.environ.get("FURSA_SITE_URL", "")
    kb = [[{"text": m["b_site"], "url": url}]] if url.startswith("https://") else None
    return tg.send(chat, m["gate"], kb)

DAILY_CAP = 20
def notify(db, tg, data, per_user=5, pause=0):
    """Instant subscribers get each new match (at most per_user per run, DAILY_CAP per day);
    digest subscribers get one summary at most every 20 hours."""
    sent = 0
    for s in db.active():
        chat = s["chat_id"]; seen = db.seen(chat); lang = s["lang"]; m = MSG[lang]
        new = [i for i in current(data, s) if i.get("id") and i["id"] not in seen and i.get("v") != "unchecked"]       # only listings that passed verification trigger an alert
        if not new: continue
        if s["mode"] == "digest":
            if now() - (s["last_digest"] or 0) < 20 * 3600: continue
            top = new[:8]
            body = m["digest_head"].format(n=len(new)) + "\n\n" + "\n".join(f'• <a href="{html.escape(i["url"], quote=True)}">{html.escape(i["title"])}</a>\n  {html.escape(i["org"])} · {TLABEL[lang][i["type"]]} · {html.escape(i["source"])}' for i in top)
            if len(new) > len(top): body += "\n\n" + m["digest_more"].format(n=len(new) - len(top))
            r = tg.send(chat, body)
            if r.get("ok"): db.mark(chat, [i["id"] for i in new], now()); db.set(chat, last_digest=now()); sent += 1
            elif r.get("http") in (403, 400): db.set(chat, active=0)
            continue
        room = max(0, DAILY_CAP - db.sent_today(chat))
        for i in new[:min(per_user, room)]:
            r = alert_item(db, tg, s, i); time.sleep(pause)
            if r.get("ok"): db.mark(chat, [i["id"]], now()); sent += 1
            elif r.get("http") in (403, 400): db.set(chat, active=0); break  # blocked the bot
        left = new[min(per_user, room):]
        if left and room > 0:
            tg.send(chat, f'+{len(left)} ' + m["more"]); db.mark(chat, [i["id"] for i in left], now())
    return sent

def remind(db, tg, data, days=3, today=None):
    """Deadline reminders: a saved listing closing within `days` days is sent once (to chats with reminders on)."""
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d"); by = {i["id"]: i for i in data["items"]}; sent = 0
    chats = {} if require_link() else {r["chat_id"]: r for r in db.c.execute("SELECT chat_id, lang, remind FROM subs WHERE active=1")}
    owners = {f"c{k}": (k, v) for k, v in chats.items()}
    for u in db.c.execute("SELECT id, tg_chat_id, lang, remind, active FROM users WHERE tg_chat_id IS NOT NULL AND active=1"): owners[f"u{u['id']}"] = (u["tg_chat_id"], u)
    for owner, (chat, p) in owners.items():
        if not p["remind"]: continue
        for iid in db.saved(owner):
            i = by.get(iid)
            if not i or not i.get("deadline"): continue
            left = (datetime.strptime(i["deadline"], "%Y-%m-%d") - datetime.strptime(today, "%Y-%m-%d")).days
            if not 0 <= left <= days or db.c.execute("SELECT 1 FROM reminded WHERE owner=? AND item_id=?", (owner, iid)).fetchone(): continue
            m = MSG[p["lang"]]
            r = tg.send(chat, m["remind_msg"].format(n=left) + "\n\n" + fmt(i, p["lang"]), card_kb(i, p["lang"], True))
            if r.get("ok"): db.c.execute("INSERT INTO reminded VALUES(?,?)", (owner, iid)); db.c.commit(); sent += 1
    return sent

def poll_once(db, tg, data, timeout=0):
    off = int(db.meta("offset", 0))
    res = tg.call("getUpdates", offset=off, timeout=timeout, allowed_updates=["message", "callback_query"])
    for u in res.get("result", []):
        try: handle(db, tg, data, u)
        except Exception as e: print("handler error", type(e).__name__)
        finally: db.setmeta("offset", u["update_id"] + 1)
    return len(res.get("result", []))

def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)

def main(argv):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token and os.environ.get("TELEGRAM_BOT_TOKEN_FILE"):
        with open(os.environ["TELEGRAM_BOT_TOKEN_FILE"]) as f: token = f.read().strip()
    if not token: sys.exit("Set TELEGRAM_BOT_TOKEN (from @BotFather)")
    data_path = os.environ.get("FURSA_DATA", os.path.join(os.path.dirname(__file__), "..", "site", "data.json"))
    db = DB(os.environ.get("FURSA_DB", "fursa_bot.db")); tg = Telegram(token)
    mode = argv[0] if argv else "poll"
    if mode == "notify": d = load(data_path); print("sent", notify(db, tg, d, pause=0.05), "reminders", remind(db, tg, d))
    elif mode == "poll":
        end = time.time() + float(argv[1]) if len(argv) > 1 else None   # `poll 90` = poll for 90 seconds, then exit
        while end is None or time.time() < end:
            try: poll_once(db, tg, load(data_path), timeout=25 if end is None else max(1, min(25, int(end - time.time()))))
            except Exception as e: print("poll error", type(e).__name__); time.sleep(5)
    elif mode == "commands":
        cmds = [("menu", "Open the menu"), ("country", "Set your country"), ("types", "Choose types"), ("keywords", "Filter by keywords"), ("remote", "Remote only on/off"), ("latest", "Latest matches"), ("saved", "Your saved listings"), ("digest", "Daily digest on/off"), ("status", "Your settings"), ("pause", "Pause alerts"), ("resume", "Resume alerts"), ("lang", "Language ar/en"), ("unlink", "Unlink site account")]
        print(tg.call("setMyCommands", commands=[{"command": c, "description": d} for c, d in cmds]).get("ok"))
    else: sys.exit("usage: python -m fursa.bot [poll|notify]")

if __name__ == "__main__": main(sys.argv[1:])
