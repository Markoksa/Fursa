from datetime import datetime, timezone
from . import countries as C

def blob(i):
    return " ".join([i.get("title") or "", i.get("org") or "", i.get("location") or "", " ".join(i.get("tags") or []), i.get("summary") or ""]).lower()

def matches(item, *, country=None, types=None, keywords=None, remote_only=False, today=None):
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if item.get("deadline") and item["deadline"] < today: return False
    if types and item["type"] not in types: return False
    if remote_only and not item.get("remote"): return False
    if country and not C.eligible_for(item, country): return False
    if keywords:
        b = blob(item)
        if not any(k.lower() in b for k in keywords): return False
    return True
