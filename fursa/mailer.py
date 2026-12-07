"""Outgoing email for Fursa (verification and password reset). Standard library only, any SMTP provider.

  FURSA_SMTP_HOST=smtp.gmail.com  FURSA_SMTP_PORT=587 (STARTTLS; 465 = SSL)  FURSA_SMTP_USER=you@gmail.com
  FURSA_SMTP_PASS_FILE=/path/to/file (or FURSA_SMTP_PASS)  FURSA_MAIL_FROM="Fursa <you@gmail.com>"
  FURSA_SITE_URL=https://your-domain   (base of the links inside the emails)
Without FURSA_SMTP_HOST nothing is sent: the message goes to the server log only (development mode).
"""
import os, smtplib, ssl, threading, traceback
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

MSG = {
 "verify": {"en": ("Confirm your email for Fursa", "Welcome to Fursa.\n\nConfirm your email to unlock Telegram alerts:\n{url}\n\nThe link works once for 24 hours. If you did not create this account, ignore this email and nothing happens."),
            "ar": ("أكد إيميلك في فرصة", "أهلا بيك في فرصة.\n\nأكد الإيميل عشان تقدر تربط تيليجرام وتوصلك التنبيهات:\n{url}\n\nالرابط بيشتغل مرة واحدة لمدة ٢٤ ساعة. لو مش أنت اللي عملت الحساب تجاهل الرسالة ومفيش حاجة هتحصل.")},
 "reset": {"en": ("Reset your Fursa password", "Someone asked to reset the password of this Fursa account.\n\nSet a new password here:\n{url}\n\nThe link works once for 1 hour. If it was not you, ignore this email: your password stays the same."),
           "ar": ("إعادة تعيين كلمة سر فرصة", "فيه حد طلب إعادة تعيين كلمة سر حساب فرصة ده.\n\nاختار كلمة سر جديدة من هنا:\n{url}\n\nالرابط بيشتغل مرة واحدة لمدة ساعة. لو مش أنت تجاهل الرسالة وكلمة السر هتفضل زي ما هي.")},
}

def configured(): return bool(os.environ.get("FURSA_SMTP_HOST"))
def site_url(): return os.environ.get("FURSA_SITE_URL", "").rstrip("/")

def _password():
    f = os.environ.get("FURSA_SMTP_PASS_FILE")
    return open(f).read().strip() if f else os.environ.get("FURSA_SMTP_PASS", "")

def _deliver(to, subject, body):
    host = os.environ["FURSA_SMTP_HOST"]; port = int(os.environ.get("FURSA_SMTP_PORT", "587")); user = os.environ.get("FURSA_SMTP_USER")
    m = EmailMessage(); m["From"] = os.environ.get("FURSA_MAIL_FROM") or user or "fursa@localhost"; m["To"] = to; m["Subject"] = subject
    m["Date"] = formatdate(localtime=False); m["Message-ID"] = make_msgid(domain="fursa")
    m.set_content(body)
    ctx = ssl.create_default_context()
    if os.environ.get("FURSA_SMTP_INSECURE") == "1": s = smtplib.SMTP(host, port, timeout=20)          # tests / local relay only
    elif port == 465: s = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
    else: s = smtplib.SMTP(host, port, timeout=20); s.starttls(context=ctx)
    with s:
        if user: s.login(user, _password())
        s.send_message(m)

def send(kind, to, token, lang="en", wait=False):
    """Queue an email. The link carries the token in the URL fragment (#verify=… / #reset=…) so it never reaches server logs."""
    subj, tpl = MSG[kind]["ar" if lang == "ar" else "en"]
    url = f"{site_url() or 'http://localhost:8080'}/#{kind if kind == 'reset' else 'verify'}={token}"
    body = tpl.format(url=url)
    def go():
        try:
            if configured(): _deliver(to, subj, body)
            else: print(f"[mail not configured] {kind} for {to[:2]}***", flush=True)
        except Exception as e: print("mail error", type(e).__name__, e, flush=True)
    t = threading.Thread(target=go, daemon=True); t.start()
    if wait: t.join(30)
    return t
