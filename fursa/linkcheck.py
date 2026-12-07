"""Check that listing apply links still open. Standard library only.

classify(url) -> (verdict, detail)
  ok       the page loads (2xx) and does not say the job is gone
  dead     404/410, or the page says the position is closed/filled/not found, or a job board redirected to its board root
  blocked  the site refuses robots (403/429/999/Cloudflare): we cannot tell, the listing is kept
  error    timeout / DNS / TLS / 5xx: we cannot tell, kept (removed only after repeated failures, see prune)
"""
import re, socket, ssl, time as _t, urllib.request, urllib.error, concurrent.futures as cf
from urllib.parse import urlparse

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
GONE = re.compile(r"(no longer (accepting (applications|candidates)|available|open for applications)|(this )?(job|position|posting|role|opportunity) (has been|was) (filled|closed|removed)|"
                  r"(this )?(job|position|posting) (is )?(no longer|not) (available|open|found|active)|(job|posting|listing) (has )?expired|applications? (for this \w+ )?(are|is|have) (now )?closed|"
                  r"page not found|404|we couldn.t find (that|this) (job|page))", re.I)
_STRIP = re.compile(r"(?is)<(script|style|noscript|template|svg)\b.*?</\1>|<!--.*?-->")
def visible_text(html):
    """Text a person would see, without scripts, styles and JSON bundles (those hold error-page strings on every page)."""
    t = re.sub(r"(?s)<[^>]+>", " ", _STRIP.sub(" ", html)); return re.sub(r"\s+", " ", t).strip()

class _R(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):            # Python < 3.11 does not follow 308
        if code == 308: return urllib.request.Request(newurl, headers=dict(req.header_items()), method=req.get_method())
        return super().redirect_request(req, fp, code, msg, headers, newurl)
_R.http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302
_OPEN = urllib.request.build_opener(_R, urllib.request.HTTPSHandler(context=ssl.create_default_context()))

def classify(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.8", "Accept-Language": "en"})
        with _OPEN.open(req, timeout=timeout) as r:
            final = r.geturl(); code = r.status; buf = []; got = 0; t0 = _t.time()
            while got < 150000 and _t.time() - t0 < 20:                  # hard cap: a server that drips bytes cannot stall the refresh
                ch = r.read1(16384) if hasattr(r, "read1") else r.read(2048)
                if not ch: break
                buf.append(ch); got += len(ch)
            body = b"".join(buf).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code in (404, 410): return "dead", f"HTTP {e.code}"
        if e.code in (400, 401, 403, 405, 406, 429, 451, 999, 503) or 300 <= e.code < 400: return "blocked", f"HTTP {e.code}"     # sites that refuse bots (400/403/429) or loop redirects: cannot tell
        return "error", f"HTTP {e.code}"
    except (urllib.error.URLError, socket.timeout, ssl.SSLError, ConnectionError, TimeoutError, OSError) as e:
        return "error", type(getattr(e, "reason", e)).__name__
    host, fh = urlparse(url), urlparse(final)
    if ("greenhouse.io" in fh.netloc and ("error=true" in final or fh.path.rstrip("/").count("/") < 2 and "/jobs/" in url)) or ("lever.co" in fh.netloc and fh.path.rstrip("/").count("/") < 2 and "/" in url.replace("https://", "")[url.replace("https://", "").find("/"):].strip("/") and len(url.split("/")) > 4):
        return "dead", "redirected to board root"
    vt = visible_text(body)
    if len(vt) < 40: return "ok", f"HTTP {code} (page needs JavaScript, text not checked)"          # app shell: cannot read it, the link itself opens
    if GONE.search(vt[:1500]): return "dead", "page says closed or not found"
    return "ok", f"HTTP {code}"

import time as _t, collections as _c
def _host_key(url):
    h = urlparse(url).netloc.lower(); p = h.split("."); return ".".join(p[-3:]) if "myworkdayjobs" in h or "icims" in h else ".".join(p[-2:])

def check_all(items, workers=24, timeout=15, budget=None, gap=0.15):
    """-> {item_id: (verdict, detail)}.
    One worker per site, one request at a time per site (polite, avoids 429). A site that answers 429 twice in a row is treated as
    blocked for the rest of the run. With `budget` (seconds) no new check starts after time is up; the rest wait for the next refresh."""
    groups = _c.defaultdict(list)
    for i in items: groups[_host_key(i["url"])].append(i)
    out = {}; end = _t.time() + budget if budget else None
    def run(group):
        throttled = 0
        for i in group:
            if end and _t.time() > end: return
            if throttled >= 2: out[i["id"]] = ("blocked", "HTTP 429 (site rate-limits us)"); continue
            try: v = classify(i["url"], timeout)
            except Exception as e: v = ("error", type(e).__name__)
            throttled = throttled + 1 if v[1] == "HTTP 429" else 0
            out[i["id"]] = v; _t.sleep(gap)
    with cf.ThreadPoolExecutor(min(workers, len(groups) or 1)) as ex: list(ex.map(run, groups.values()))
    return out
