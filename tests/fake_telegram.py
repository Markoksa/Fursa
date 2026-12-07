"""A tiny fake of the Telegram Bot API (getUpdates, sendMessage) for tests."""
import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

class Fake:
    def __init__(self, token="TEST"):
        self.token, self.updates, self.sent, self.next_id, self.block = token, [], [], 1, set(); self.edits, self.markups, self.answers = [], [], []
        fake = self
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
                if not self.path.startswith(f"/bot{fake.token}/"): return self.reply({"ok": False, "description": "Unauthorized"}, 401)
                m = self.path.rsplit("/", 1)[1]
                if m == "getUpdates":
                    off = body.get("offset", 0); return self.reply({"ok": True, "result": [u for u in fake.updates if u["update_id"] >= off]})
                if m == "sendMessage":
                    if body["chat_id"] in fake.block: return self.reply({"ok": False, "description": "Forbidden: bot was blocked by the user"}, 403)
                    fake.sent.append(body); return self.reply({"ok": True, "result": {"message_id": len(fake.sent)}})
                if m == "editMessageText": fake.edits.append(body); return self.reply({"ok": True, "result": True})
                if m == "editMessageReplyMarkup": fake.markups.append(body); return self.reply({"ok": True, "result": True})
                if m == "answerCallbackQuery": fake.answers.append(body); return self.reply({"ok": True, "result": True})
                self.reply({"ok": False}, 404)
            def reply(self, o, code=200):
                b = json.dumps(o).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        self.srv = HTTPServer(("127.0.0.1", 0), H); self.base = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def say(self, chat, text, lang="en"):
        self.updates.append({"update_id": self.next_id, "message": {"chat": {"id": chat}, "text": text, "from": {"language_code": lang}}}); self.next_id += 1
    def tap(self, chat, data, mid=1, lang="en"):
        self.updates.append({"update_id": self.next_id, "callback_query": {"id": f"cb{self.next_id}", "data": data, "from": {"language_code": lang}, "message": {"message_id": mid, "chat": {"id": chat}}}}); self.next_id += 1
    def texts(self, chat=None): return [m["text"] for m in self.sent if chat is None or m["chat_id"] == chat]
    def close(self): self.srv.shutdown()
