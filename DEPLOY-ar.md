# تشغيل فرصة على جهازك أو الـ RDP مع HTTPS (دليل سريع)

الفكرة: برنامج واحد (`python -m fursa.run`) بيشغّل الموقع + بوت تيليجرام + تحديث الفرص كل ٦ ساعات. ngrok بيدي الموقع رابط HTTPS من الإنترنت.
مهم: الجهاز لازم يفضل شغال 24 ساعة، ولو اتقفل الموقع والبوت بيقفوا.

## ١) المتطلبات
- Python 3.10 أو أحدث (python.org، علّم على "Add to PATH").
- فك ضغط ملف `fursa.zip` في فولدر، مثلا `C:\fursa-app`.
- حساب ngrok مجاني (ngrok.com) ومعاه Authtoken ودومين مجاني ثابت (Domains في لوحة ngrok).
- بوت تيليجرام (التوكن من BotFather). لا تبعت التوكن في أي شات.

## ٢) ملف الإعدادات (PowerShell) `start.ps1` جوه الفولدر
```powershell
cd C:\fursa-app
$env:FURSA_DB            = "C:\fursa-app\state\fursa.db"
$env:TELEGRAM_BOT_TOKEN_FILE = "C:\fursa-app\secrets\bot-token.txt"   # ملف فيه التوكن بس، سطر واحد
$env:FURSA_BOT           = "unban_swift_bot"                         # اسم البوت من غير @
$env:FURSA_SITE_URL      = "https://YOUR-NAME.ngrok-free.app"        # رابط ngrok أو الدومين بتاعك
$env:FURSA_SECURE        = "1"        # كوكي Secure + HSTS (لازم HTTPS)
$env:FURSA_PROXY         = "1"        # الموقع ورا ngrok: خد الـ IP الحقيقي
$env:FURSA_REQUIRE_LINK  = "1"        # بوابة الربط: أي حد يدوس Start من غير حساب يتقاله يسجل في الموقع الأول
$env:FURSA_REQUIRE_VERIFY = "1"       # لازم تأكيد الإيميل قبل ربط تيليجرام
$env:FURSA_REFRESH_HOURS = "6"
$env:FURSA_OPERATOR      = "اسمك أو اسم المشروع"
$env:FURSA_CONTACT       = "email@example.com"   # بيظهر في صفحتي الخصوصية والشروط
# الإيميل (اختار واحد، شوف ٤):
$env:FURSA_SMTP_HOST     = "smtp.gmail.com"
$env:FURSA_SMTP_PORT     = "587"
$env:FURSA_SMTP_USER     = "your.address@gmail.com"
$env:FURSA_SMTP_PASS_FILE = "C:\fursa-app\secrets\smtp-pass.txt"   # App Password في ملف، سطر واحد
$env:FURSA_MAIL_FROM     = "Fursa <your.address@gmail.com>"
New-Item -ItemType Directory -Force C:\fursa-app\state | Out-Null
python -m fursa.run 8080
```
على Linux/Mac نفس الأسماء بـ `export NAME=value` وبعدها `python3 -m fursa.run 8080`.

## ٣) ngrok (نافذة PowerShell تانية)
```powershell
ngrok config add-authtoken <TOKEN_FROM_NGROK>
ngrok http 8080 --url=YOUR-NAME.ngrok-free.app
```
افتح الرابط `https://YOUR-NAME.ngrok-free.app` من موبايلك. لو ngrok طلب صفحة تحذير للمرة الأولى، اضغط Visit Site. لما تشتري دومين تقدر تربطه بـ ngrok أو Cloudflare Tunnel (مجاني) وتغيّر `FURSA_SITE_URL`.

## ٤) الإيميل (تأكيد الحساب وإعادة كلمة السر)
- للتجربة دلوقتي (من غير دومين): Gmail. فعّل التحقق بخطوتين ثم اعمل App Password (myaccount.google.com/apppasswords). الحد حوالي ٥٠٠ رسالة في اليوم. الأحسن تعمل جيميل جديد للمشروع.
- بعد ما تجيب دومين: Brevo (مجاني، ٣٠٠ رسالة في اليوم، `smtp-relay.brevo.com` بورت 587 ومفتاح SMTP). فعّل SPF وDKIM للدومين عشان الرسايل ماتروحش للسبام.
- لو سيبت `FURSA_SMTP_HOST` فاضي: مفيش رسالة هتتبعت، ومفيش مستخدم جديد هيقدر يربط تيليجرام.

## ٥) اختبار بعد التشغيل (٥ دقايق)
1. افتح الرابط → حساب جديد → لازم توصلك رسالة تأكيد → اضغط الرابط.
2. ربط تيليجرام من نافذة الحساب → اضغط Start في البوت.
3. من حساب تيليجرام تاني (مش مربوط) دوس Start → لازم يتقاله يسجل في الموقع الأول.
4. "نسيت كلمة السر" → رابط → كلمة جديدة.
5. صفحات `/privacy` و `/terms` بتفتح بالعربي والإنجليزي.

## ٦) ملاحظات
- بوت واحد = تشغيل واحد بس. لو شغلت البوت على جهازين بنفس التوكن تيليجرام هيضرب (Conflict). اقفل أي تشغيل تاني قبل ما تبدأ.
- النسخة الاحتياطية: انسخ `state\fursa.db` من وقت للتاني (فيه الحسابات).
- الموقع بيحدّث الفرص لوحده كل ٦ ساعات، والصفحة بتجدد نفسها كل ٢٠ دقيقة.
- ما تنشرش لناس برا قبل ما تحط `FURSA_CONTACT` وتتأكد إن الإيميل شغال.
