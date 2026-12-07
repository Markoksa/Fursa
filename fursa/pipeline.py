import json, os, re, sys
from datetime import datetime, timezone
from collections import Counter
from . import sources, countries as C

def finalize(items, today=None):
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    seen, out = set(), []
    for i in items:
        if not re.match(r"https?://[^\s<>\"']+$", i.get("url") or ""): continue          # only plain web links: no javascript:, data:, file:
        if i["deadline"] and i["deadline"] < today: continue
        k = (i["title"].lower(), i["org"].lower())
        if k in seen: continue
        seen.add(k); out.append(i)
    return out

def build(path="site/data.json", only=None, verify_db=None, check=None, budget=None):
    items, report = sources.fetch_all(only)
    out = finalize(items)
    if verify_db:
        from . import verify
        out, report["verify"] = verify.apply(out, verify_db, check=check, budget=budget)
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "countries": [{"code": c, "en": v[0], "ar": v[1]} for c, v in C.COUNTRIES.items()],
            "bot": os.environ.get("FURSA_BOT_USERNAME", ""), "sources": sorted({i["source"] for i in out}), "items": out}
    with open(path, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    return data, report

if __name__ == "__main__":
    data, report = build(only=sys.argv[1:] or None)
    print(json.dumps(report, indent=1)); print(len(data["items"]), dict(Counter(i["type"] for i in data["items"])))
