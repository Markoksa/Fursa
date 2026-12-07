"""Minimal Chrome DevTools driver (websocket-client) so tests can click and type in a real browser."""
import base64, json, shutil, subprocess, tempfile, time, urllib.request, websocket

class Browser:
    def __init__(self, w=1280, h=900, mobile=False):
        self.dir = tempfile.mkdtemp(); port = 9222 + (int(time.time() * 1000) % 500)
        self.p = subprocess.Popen([shutil.which("google-chrome"), "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}", f"--user-data-dir={self.dir}", f"--window-size={w},{h}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try: tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json")); break
            except Exception: time.sleep(.25)
        self.ws = websocket.create_connection([t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"], timeout=30); self.i = 0
        self.cmd("Page.enable"); self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2 if mobile else 1, mobile=mobile)
    def cmd(self, method, **params):
        self.i += 1; self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            r = json.loads(self.ws.recv())
            if r.get("id") == self.i: return r.get("result", r)
    def go(self, url): self.cmd("Page.navigate", url=url); time.sleep(1.5)
    def js(self, expr):
        r = self.cmd("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True); return r.get("result", {}).get("value")
    def wait(self, expr, t=15):
        end = time.time() + t
        while time.time() < end:
            if self.js(expr): return True
            time.sleep(.25)
        return False
    def shot(self, path):
        open(path, "wb").write(base64.b64decode(self.cmd("Page.captureScreenshot", format="png")["data"]))
    def close(self):
        try: self.ws.close()
        finally: self.p.terminate(); shutil.rmtree(self.dir, ignore_errors=True)
