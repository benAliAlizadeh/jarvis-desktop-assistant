# Local Ollama setup for Windows

Ollama is optional. Jarvis 0.4.0 uses local command patterns. Its optional [speech models](VOICE.md) run independently of Ollama. The separate Check-Ollama.bat utility only checks the model inventory at the loopback address. It sends no prompts.

1. Install the [native Windows app](https://ollama.com/download/windows). Start Ollama and open a new PowerShell window.
2. Download one local model and test a prompt. For slower CPUs use qwen3:1.7b instead of qwen3:4b throughout.
3. Run Check-Ollama.bat after the first Start.bat setup. A listed model is present. To check inference, use the run command below.

~~~powershell
ollama --version
ollama pull qwen3:4b
ollama ls
ollama run qwen3:4b "Say hello in one sentence."
ollama ps
ollama stop qwen3:4b
~~~

[CLI reference](https://docs.ollama.com/cli) · [Local-only mode](https://docs.ollama.com/faq) · [Model inventory](https://docs.ollama.com/api/tags)

# آماده‌سازی اختیاری Ollama و Qwen3 برای ویندوز

[بازگشت به راهنما](../README.fa.md) · [English summary](#english)

در نسخهٔ ۰٫۴٫۰ برای کار متنی یا صوتی به Ollama نیازی نداری. این راهنما برای آماده کردن مدل محلی و ارزیابی سرعت پیش از اضافه شدن قابلیت هوش مصنوعی است. ابزار بررسی فقط فهرست مدل‌ها را از همین رایانه می‌خواند.

## ۱. نصب

از [صفحهٔ رسمی دانلود ویندوز](https://ollama.com/download/windows) دانلود دستی را انتخاب کن، نصب‌کننده را اجرا و از منوی Start برنامهٔ Ollama را باز کن. [راهنمای رسمی](https://docs.ollama.com/windows) ویندوز ۱۰ نسخهٔ 22H2 یا جدیدتر را ذکر می‌کند. برای نصب بومی به Docker، WSL یا نصب پکیج پایتونی ollama نیاز نداری.

PowerShell تازه‌ای باز کن و این دستور را بزن.

~~~powershell
ollama --version
~~~

اگر دستور شناخته نشد، پنجرهٔ قبلی ترمینال را ببند و دوباره باز کن. اگر سرویس بالا نیست، Ollama را از منوی شروع باز کن. وقتی سرویس از قبل در حال اجراست نیازی به اجرای مجدد ollama serve نیست.

## ۲. فقط یک مدل را برای شروع انتخاب کن

| مدل محلی | حجم دانلود تقریبی | پیشنهاد |
|---|---|---|
| [qwen3:4b](https://ollama.com/library/qwen3:4b) | ۲٫۵ گیگابایت | نقطهٔ شروع برای بررسی کیفیت فارسی |
| [qwen3:1.7b](https://ollama.com/library/qwen3:1.7b) | ۱٫۴ گیگابایت | اگر مدل اول روی پردازنده کند بود |

این حجم مربوط به دانلود مدل است. فضای برنامه و حافظهٔ زمان اجرا جداست. مکان پیش‌فرض مدل‌ها در ویندوز زیر پوشهٔ کاربر است. فایل‌های مدل را داخل پروژه نگذار.

~~~powershell
ollama pull qwen3:4b
ollama ls
ollama run qwen3:4b "به فارسی در یک جمله سلام کن."
ollama ps
ollama stop qwen3:4b
~~~

دستور آخر مدل را از حافظهٔ فعال خارج می‌کند و فایل دانلودشده را نگه می‌دارد. برای مدل سبک‌تر در تمام دستورها نام مدل را با qwen3:1.7b جایگزین کن. پس از دانلود، برای آزمون محلی می‌توانی اتصال اینترنت را قطع و دستور run را تکرار کنی.

## ۳. بررسی بدون ارسال پیام

بعد از اجرای اولیهٔ Start.bat روی Check-Ollama.bat دوبار کلیک کن. ابزار تنها یک درخواست GET به مسیر محلی زیر می‌فرستد. از پراکسی استفاده نمی‌کند، تغییر مسیر را دنبال نمی‌کند و درخواست تولید پاسخ نمی‌فرستد.

~~~text
http://127.0.0.1:11434/api/tags
~~~

- listed یعنی نام مدل در فهرست دیده شد. برای ارزیابی سرعت و صحت مدل، دستور run را جداگانه اجرا کن.
- not listed یعنی مدل مورد نظر هنوز با آن نام دیده نشده است. اگر یکی از دو مدل در فهرست بود کافی است.
- Local Ollama not available یعنی برنامه پاسخ معتبر نگرفت. اجرای Ollama و پورت محلی را بررسی کن. در صورت تغییر نشانی سرویس، ابزار فعلی فقط پورت پیش‌فرض را می‌بیند.

## ۴. محدود کردن Ollama به مدل‌های محلی

در صورت تمایل برای همهٔ برنامه‌های حساب ویندوز خودت قابلیت‌های ابری Ollama را با متغیر محیطی زیر غیرفعال کن. این گزینه روی سایر برنامه‌هایی که در همین حساب از Ollama استفاده می‌کنند هم اثر دارد. مقدار قبلی را یادداشت کن. Ollama را از کنار ساعت کامل ببند و پس از خروج و ورود دوباره به حساب ویندوز اجرا کن.

~~~powershell
[Environment]::GetEnvironmentVariable("OLLAMA_NO_CLOUD", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_NO_CLOUD", "1", "User")
~~~

برای برگشت، مقدار قبلی را برگردان. اگر قبلاً وجود نداشت، از دستور زیر استفاده کن و دوباره وارد حساب ویندوز شو.

~~~powershell
[Environment]::SetEnvironmentVariable("OLLAMA_NO_CLOUD", $null, "User")
~~~

این گزینه قابلیت ابری را محدود می‌کند. دانلود و به‌روزرسانی جداگانه انجام می‌شوند. برای این پروژه به تغییر نشانی شبکه، بازکردن پورت، ورود به حساب ChatGPT یا نصب Codex نیاز نیست.
