"""Decide which listings are real before anyone sees them. Runs inside every refresh.

For each listing the refresh knows two things: (1) is it still in the source's own live feed, (2) does its apply link open.
  v="link"       the apply link opened and the page does not say the job is closed     -> shown, alerts allowed
  v="feed"       the link blocks robots (403/429) or needs JavaScript, but the source's own feed still lists it as open
                 (job-board APIs, Devpost, Simplify "active" flag)                      -> shown, alerts allowed
  v="unchecked"  link cannot be checked and the source gives no open/closed flag (RSS/curated) -> shown, no alert
  dropped        404/410, page says closed/expired, or the link keeps failing (3 refreshes in a row)
New listings are always checked in the refresh that finds them. Listings already checked are re-checked every
RECHECK_DAYS (oldest first, at most MAX_RECHECK per refresh). Listings that fail or could not be checked are retried each refresh.
Each listing carries "verified": the date it last passed. Past-deadline listings are already dropped by pipeline.finalize.
"""
import sqlite3, time
from datetime import datetime, timezone
from . import linkcheck

FEED_IS_OPEN_LIST = {"Greenhouse boards", "Lever boards", "Remotive", "Himalayas", "Arbeitnow", "Remote OK", "Jobicy", "Working Nomads", "We Work Remotely", "Devpost", "SimplifyJobs"}
RECHECK_DAYS = 3; MAX_RECHECK = 400; MAX_FAILS = 3; BUDGET_S = 900

def _db(path):
    c = sqlite3.connect(path, timeout=30); c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS verify(item_id TEXT PRIMARY KEY, url TEXT, status TEXT, detail TEXT, checked INTEGER, first_seen INTEGER, fails INTEGER DEFAULT 0)"); return c

def apply(items, db_path, now=None, check=None, recheck_days=RECHECK_DAYS, max_recheck=MAX_RECHECK, budget=None):
    """-> (items to publish, stats). `check(list_of_items) -> {id: (verdict, detail)}` is injectable for tests."""
    now = int(now or time.time()); check = check or linkcheck.check_all
    c = _db(db_path); rows = {r["item_id"]: r for r in c.execute("SELECT * FROM verify")}
    todo = []; stale = []
    for i in items:
        r = rows.get(i["id"])
        if r is None or r["url"] != i["url"]: todo.append(i)                                  # new listing (or its link changed)
        elif r["status"] in ("error", "unchecked_blocked") or r["fails"]: todo.append(i)       # retry the ones we could not confirm
        elif now - r["checked"] >= recheck_days * 86400: stale.append((r["checked"], i))
    stale.sort(key=lambda x: x[0]); todo += [i for _, i in stale[:max_recheck]]
    res = (check(todo) if check else linkcheck.check_all(todo, budget=budget if budget is not None else BUDGET_S)) if todo else {}
    stats = {"listings": len(items), "checked": len(todo), "new": sum(1 for i in items if i["id"] not in rows), "dropped_dead": 0, "dropped_failing": 0, "unchecked": 0, "by_verdict": {}}
    for i in todo:
        if i["id"] not in res: continue          # not reached before the time budget ran out: stays pending for the next refresh
        verdict, detail = res[i["id"]]; r = rows.get(i["id"]); fails = (r["fails"] if r and r["url"] == i["url"] else 0)
        fails = fails + 1 if verdict == "error" else 0
        c.execute("INSERT INTO verify(item_id,url,status,detail,checked,first_seen,fails) VALUES(?,?,?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET url=excluded.url,status=excluded.status,detail=excluded.detail,checked=excluded.checked,fails=excluded.fails",
                  (i["id"], i["url"], "unchecked_blocked" if verdict == "blocked" else verdict, detail, now, r["first_seen"] if r else now, fails))
        stats["by_verdict"][verdict] = stats["by_verdict"].get(verdict, 0) + 1
    c.commit(); rows = {r["item_id"]: r for r in c.execute("SELECT * FROM verify")}
    out = []
    for i in items:
        r = rows.get(i["id"])
        if r is None: stats["pending"] = stats.get("pending", 0) + 1; continue        # never checked yet: not shown, not alerted
        st = r["status"]; i = dict(i)
        if st == "dead": stats["dropped_dead"] += 1; continue
        feed = i["source"] in FEED_IS_OPEN_LIST
        if st == "error" and r["fails"] >= MAX_FAILS and not feed: stats["dropped_failing"] += 1; continue      # a feed that still lists it is stronger evidence than our failed fetch
        if st == "ok": i["v"] = "link"; i["verified"] = datetime.fromtimestamp(r["checked"], timezone.utc).strftime("%Y-%m-%d")
        elif feed: i["v"] = "feed"; i["verified"] = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")      # feed lists it as open right now
        elif st == "unchecked_blocked": i["v"] = "unchecked"; stats["unchecked"] += 1
        else: continue                                                                      # first failure on a feed-less source: hold back until the next refresh
        out.append(i)
    live = {i["id"] for i in items}
    c.executemany("DELETE FROM verify WHERE item_id=?", [(k,) for k in rows if k not in live]); c.commit(); c.close()
    stats["published"] = len(out); return out, stats
