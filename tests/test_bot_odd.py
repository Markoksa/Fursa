"""Bot against odd, hostile and broken Telegram updates. A swallowed handler error counts as a failure."""
import contextlib, io, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
from test_accounts import Base, it
from fursa import bot

class Odd(Base):
    def run_updates(self, ups, gate="0"):
        os.environ["FURSA_REQUIRE_LINK"] = gate
        for u in ups: u.setdefault("update_id", self.f.next_id); self.f.next_id = max(self.f.next_id, u["update_id"]) + 1; self.f.updates.append(u)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): n = bot.poll_once(self.db(), self.tg, self.data)
        self.assertNotIn("handler error", buf.getvalue()); return n
    def msg(self, chat, text=None, **kw):
        m = {"chat": {"id": chat, "type": kw.pop("ctype", "private")}, "from": {"id": chat, "language_code": kw.pop("lang", "en")}}
        if text is not None: m["text"] = text
        m.update(kw); return {"message": m}
    def cb(self, chat, data, mid=1, **kw):
        c = {"id": f"c{self.f.next_id}", "from": {"id": chat, "language_code": "en"}, "message": {"message_id": mid, "chat": {"id": chat}}}
        if data is not None: c["data"] = data
        c.update(kw); return {"callback_query": c}

    def test_structurally_odd_updates(self):
        ups = [{}, {"edited_message": {"chat": {"id": 1}, "text": "x"}}, {"channel_post": {"chat": {"id": -100}, "text": "hi"}}, self.msg(1), self.msg(1, ""), self.msg(1, None, photo=[{"file_id": "x"}]),
               self.msg(1, None, sticker={"file_id": "y"}), {"message": {"text": "no chat"}}, {"message": {"chat": {}, "text": "/start"}}, {"message": {"chat": {"id": "notint"}, "text": "/start"}},
               {"callback_query": {"id": "a"}}, {"callback_query": {"id": "b", "data": "x"}}, {"callback_query": {"id": "c", "data": "x", "message": {}}}, {"inline_query": {"id": "q", "query": "x"}},
               self.msg(-5, "/start", ctype="group"), self.msg(2, "/start", lang=None), {"message": {"chat": {"id": 3}, "from": None, "text": "/start"}}]
        for g in ("0", "1"): self.run_updates(ups, g)
        self.f.say(9, "/start"); self.run_updates([], "0"); self.assertTrue(self.f.texts(9))               # still alive afterwards
    def test_odd_text_inputs_every_command(self):
        weird = ["", " ", "x" * 50000, "\x00\x00", "<b>x</b>", "'; DROP TABLE subs;--", "🔥" * 500, "\u202eRTL\u202c", "مصر" * 300, "a b c " * 3000, "%s %d {0} {x}", "../../etc/passwd", "\n\n\n"]
        cmds = ["/start", "/country", "/types", "/keywords", "/remote", "/latest", "/saved", "/digest", "/status", "/pause", "/resume", "/lang", "/unlink", "/menu", "/help", "/nonsense", "/start@unban_swift_bot", "/COUNTRY"]
        ups = [self.msg(7, f"{c} {w}") for c in cmds for w in weird] + [self.msg(7, w) for w in weird]
        self.run_updates(ups)
        self.assertEqual(self.db().c.execute("SELECT count(*) FROM subs").fetchone()[0], 1); self.assertLessEqual(len(self.db().sub(7)["keywords"]), 400)       # stored text stays bounded
    def test_garbage_callbacks(self):
        data = ["", "x", ":" * 300, "dt:", "dt:zzzz", "dt:" + "9" * 400, "s:", "s:nope", "sl:0", "sl:abc", "pg:", "pg:latest", "pg:latest:abc", "pg:latest:-5", "pg:latest:99999", "pg:saved:3", "pg:???:1",
                "set:country:ZZ", "set:types:nope", "set:lang:fr", "c:ZZ", "c:", "t:", "t:nope", "m:", "m:nope", "noop", "a:b:c:d:e:f", "\x00", "🔥", "link", "unlink", "digest:maybe", "remote:1"]
        self.f.say(8, "/start"); self.run_updates([])
        for g in ("0", "1"): self.run_updates([self.cb(8, d) for d in data] + [self.cb(8, None), self.cb(8, "dt:abc", mid=None), self.cb(99, "dt:abc")], g)
    def test_blocked_user_deactivated_not_crash(self):
        d = self.db(); d.sub(11); d.set(11, country="EG", types="internship"); self.f.block.add(11); buf = io.StringIO()
        with contextlib.redirect_stdout(buf): bot.notify(d, self.tg, self.data)
        self.assertEqual(self.db().sub(11)["active"], 0)
    def test_notify_survives_one_bad_listing(self):
        bad = it("bad"); bad.pop("org"); bad["title"] = None; d = self.db(); d.sub(12); d.set(12, country="EG", types="internship")
        try: bot.notify(d, self.tg, {"items": [bad] + self.data["items"]})
        except Exception as e: self.fail(f"notify crashed on malformed listing: {type(e).__name__}: {e}")
    def test_many_updates_in_one_poll_all_processed_in_order(self):
        for k in range(300): self.f.say(20 + k % 50, "/start")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): n = bot.poll_once(self.db(), self.tg, self.data)
        self.assertEqual(n, 300); self.assertNotIn("handler error", buf.getvalue()); self.assertEqual(int(self.db().meta("offset", 0)), 301)
    def test_poll_offset_advances_even_when_handler_fails(self):
        orig = bot.handle
        def boom(*a, **k): raise RuntimeError("x")
        bot.handle = boom
        try:
            self.f.say(30, "/start")
            with contextlib.redirect_stdout(io.StringIO()): bot.poll_once(self.db(), self.tg, self.data)
        finally: bot.handle = orig
        self.assertEqual(int(self.db().meta("offset", 0)), 2)               # a poison update is skipped, not retried forever
    def test_gate_message_language_follows_user(self):
        os.environ["FURSA_REQUIRE_LINK"] = "1"; self.f.say(40, "/start", "ar"); self.f.say(41, "/start", "en"); self.poll()
        self.assertTrue(any("\u0600" <= ch <= "\u06ff" for ch in "".join(self.f.texts(40)))); self.assertFalse(any("\u0600" <= ch <= "\u06ff" for ch in "".join(self.f.texts(41))))

if __name__ == "__main__": unittest.main()
