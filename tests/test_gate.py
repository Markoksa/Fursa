"""Gate: nobody can use the bot until their Telegram is linked to a site account. Only the link flow works."""
import json, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from test_accounts import Base, it, Client
from fursa import bot

class Gate(Base):
    def setUp(self): super().setUp(); os.environ["FURSA_REQUIRE_LINK"] = "1"
    def tearDown(self): os.environ["FURSA_REQUIRE_LINK"] = "0"; super().tearDown()
    def test_unlinked_start_is_told_to_register_and_gets_no_menu(self):
        self.f.say(7, "/start", "ar"); self.poll(); self.assertEqual(len(self.f.sent), 1); t = self.f.texts(7)[0]
        self.assertIn("لازم تسجل", t); self.assertNotIn("reply_markup", self.f.sent[0])
        self.f.sent.clear(); self.f.say(7, "/start", "en"); self.f.say(8, "/start", "en"); self.poll(); self.assertIn("create your account on the Fursa website", self.f.texts(8)[0])
    def test_every_command_is_blocked_and_creates_no_state(self):
        for c in ("/country Egypt", "/latest", "/types job", "/keywords x", "/status", "/menu", "/saved", "/digest on", "/lang ar", "/resume", "hello"): self.f.say(7, c)
        self.poll(); self.assertTrue(all("create your account" in t for t in self.f.texts(7)))
        d = self.db(); self.assertEqual(d.c.execute("select count(*) from subs").fetchone()[0], 0); self.assertEqual(d.c.execute("select count(*) from saved").fetchone()[0], 0)
    def test_button_taps_are_blocked(self):
        for c in ("c:EG", "t:job", "lt", "sv", "s:" + bot.ihash("a"), "al"): self.f.tap(7, c)
        self.poll(); self.assertEqual(len(self.f.answers), 6); self.assertTrue(all("Register" in a["text"] for a in self.f.answers)); self.assertEqual(self.db().c.execute("select count(*) from subs").fetchone()[0], 0)
    def test_unlinked_chat_gets_no_alerts_or_reminders(self):
        d = self.db(); d.c.execute("INSERT INTO subs(chat_id,country,lang) VALUES(7,'EG','en')"); d.c.commit()
        d2 = {"items": self.data["items"] + [it("NEW")]}; self.assertEqual(bot.notify(self.db(), self.tg, d2), 0); self.assertEqual(bot.remind(self.db(), self.tg, d2), 0); self.assertEqual(self.f.sent, [])
    def test_link_flow_still_works_then_bot_unlocks(self):
        c = self.signup(); c.req("PUT", "/api/prefs", {"country": "EG"}); self.f.say(7, "/start"); self.poll(); self.assertIn("create your account", self.f.texts(7)[0])
        self.link(c, 7); self.assertIn("Linked", self.f.texts(7)[-1]); self.f.sent.clear(); self.f.say(7, "/latest"); self.poll(); self.assertIn("T a", self.f.texts(7)[-1])
    def test_bad_token_from_unlinked_chat_gets_error_not_menu(self):
        self.f.say(7, "/start link_bogus"); self.poll(); self.assertIn("invalid", self.f.texts(7)[0]); self.assertNotIn("reply_markup", self.f.sent[0])
    def test_unlink_locks_the_chat_again(self):
        c = self.signup(); self.link(c, 7); c.req("DELETE", "/api/telegram"); self.f.sent.clear(); self.f.say(7, "/latest"); self.poll(); self.assertIn("create your account", self.f.texts(7)[0])
        self.assertEqual(bot.notify(self.db(), self.tg, {"items": self.data["items"] + [it("N2")]}), 0)
    def test_existing_standalone_chat_is_locked_by_the_gate(self):
        d = self.db(); d.c.execute("INSERT INTO subs(chat_id,country,lang) VALUES(1234567890,'EG','ar')"); d.c.commit()
        self.f.say(1234567890, "/latest", "ar"); self.poll(); self.assertIn("لازم تسجل", self.f.texts(1234567890)[0])
if __name__ == "__main__": unittest.main()
