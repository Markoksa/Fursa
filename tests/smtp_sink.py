"""Tiny SMTP server for tests: accepts mail on 127.0.0.1 and keeps it in .box (no auth, no TLS)."""
import socketserver, threading, email
from email import policy

class Sink:
    def __init__(self):
        box = self.box = []
        class H(socketserver.StreamRequestHandler):
            def w(self, s): self.wfile.write((s + "\r\n").encode())
            def handle(self):
                self.w("220 sink"); rcpt = []
                while True:
                    l = self.rfile.readline().decode(errors="replace").strip()
                    if not l: return
                    u = l.upper()
                    if u.startswith("EHLO") or u.startswith("HELO"): self.w("250 sink")
                    elif u.startswith("MAIL"): self.w("250 ok"); rcpt = []
                    elif u.startswith("RCPT"): rcpt.append(l.split(":", 1)[1].strip().strip("<>")); self.w("250 ok")
                    elif u == "DATA":
                        self.w("354 go"); lines = []
                        while True:
                            x = self.rfile.readline().decode(errors="replace")
                            if x in (".\r\n", ".\n"): break
                            lines.append(x[1:] if x.startswith("..") else x)
                        m = email.message_from_string("".join(lines), policy=policy.default)
                        box.append({"to": m["To"], "from": m["From"], "subject": m["Subject"], "body": m.get_content()}); self.w("250 queued")
                    elif u == "QUIT": self.w("221 bye"); return
                    else: self.w("250 ok")
        class S(socketserver.ThreadingTCPServer): allow_reuse_address = True; daemon_threads = True
        self.srv = S(("127.0.0.1", 0), H); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def close(self): self.srv.shutdown(); self.srv.server_close()
