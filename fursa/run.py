"""One process that keeps everything fresh: web server + Telegram bot + scheduled data refresh.

  TELEGRAM_BOT_TOKEN_FILE=... FURSA_BOT=<bot username> FURSA_DB=state/fursa.db python -m fursa.run 8080
Every FURSA_REFRESH_HOURS (default 6) it re-fetches all sources, rewrites site/data.json, then sends new matches
and deadline reminders. Open pages pick up the new data on their own (they re-check every 20 minutes).
"""
import json, os, sys, threading, time, traceback
from . import bot, pipeline, server

def refresh_once(db_path, data_path, tg=None, pause=0.05, check=None):
    data, report = pipeline.build(path=data_path, verify_db=db_path, check=check)
    out = {"verify": report.get("verify"), "items": len(data["items"]), "sources_ok": sum(1 for v in report.values() if isinstance(v, int))}
    if tg:
        db = bot.DB(db_path); out["alerts"] = bot.notify(db, tg, data, pause=pause); out["reminders"] = bot.remind(db, tg, data)
    return out

def main(argv):
    port = int(argv[0]) if argv else 8080; db_path = os.environ.get("FURSA_DB", "fursa.db"); data_path = os.path.join(server.ROOT, "data.json")
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or (open(os.environ["TELEGRAM_BOT_TOKEN_FILE"]).read().strip() if os.environ.get("TELEGRAM_BOT_TOKEN_FILE") else None)
    tg = bot.Telegram(token) if token else None; bot.DB(db_path)
    hours = float(os.environ.get("FURSA_REFRESH_HOURS", "6"))
    def refresher():
        try: age = (time.time() - os.path.getmtime(data_path)) / 3600
        except OSError: age = 1e9
        first = 0 if age >= hours else (hours - age) * 3600        # stale data refreshes right at start
        while True:
            time.sleep(first); first = hours * 3600
            try: print("refresh", refresh_once(db_path, data_path, tg), flush=True)
            except Exception: traceback.print_exc()
    def poller():
        while True:
            try: bot.poll_once(bot.DB(db_path), tg, bot.load(data_path), timeout=25)
            except Exception as e: print("poll error", type(e).__name__, flush=True); time.sleep(5)
    threading.Thread(target=refresher, daemon=True).start()
    if tg: threading.Thread(target=poller, daemon=True).start()
    from . import mailer
    if not mailer.configured(): print("WARNING: FURSA_SMTP_HOST is not set, so verification and reset emails are NOT sent. New users cannot link Telegram.", flush=True)
    if not os.environ.get("FURSA_SITE_URL"): print("WARNING: FURSA_SITE_URL is not set (links in emails and the bot's site button need it).", flush=True)
    if os.environ.get("FURSA_REQUIRE_LINK", "1") != "1": print("NOTE: the Telegram link gate is OFF (FURSA_REQUIRE_LINK).", flush=True)
    srv = server.serve(port, db_path, secure=bool(os.environ.get("FURSA_SECURE")), trusted_proxy=bool(os.environ.get("FURSA_PROXY")))
    print("listening on", srv.server_address, "bot:", bool(tg), "refresh every", hours, "h", flush=True); srv.serve_forever()

if __name__ == "__main__": main(sys.argv[1:])
