# Local Ollama setup for Windows

Ollama is optional. Jarvis 0.4.3 uses local command patterns. Its optional [speech models](VOICE.md) run independently of Ollama. The separate Check-Ollama.bat utility only checks the model inventory at the loopback address. It sends no prompts.

## Recover an interrupted Windows installer

Use **Download-Ollama.bat** from your Jarvis project after the desktop environment exists. This optional helper targets the [official v0.40.25 Windows installer](https://github.com/ollama/ollama/releases/tag/v0.40.25). Its byte count and SHA-256 are pinned from [release metadata](https://api.github.com/repos/ollama/ollama/releases/tags/v0.40.25). For another version use the official Windows page.

1. Stop the earlier installer download. Keep `%TEMP%\OllamaSetup.exe` intact. Avoid rerunning the original PowerShell installer while recovering it. Allow about 2.2 GB of free space on the local profile drive for a separate copy, plus space for installation.
2. Run **Download-Ollama.bat**. A Jarvis partial takes priority. Otherwise the helper compares a sample of the original file against the pinned build, copies a matching candidate and requests the missing bytes. The original file stays untouched. A missing or different file prompts before starting a full download. Enter **N** to decline.
3. Re-run the same helper after a network failure. If the original copy is corrupt and the completed file failed verification, run `Download-Ollama.bat --fresh` to skip importing the old temporary copy.
4. After checking the full SHA-256 and the Windows Authenticode signature for Ollama Inc., the helper opens `%LOCALAPPDATA%\JarvisDesktop\downloads\ollama-0.40.25`. Run **OllamaSetup.exe** there. Never launch the partial or staging copy. If verification fails, check the clock and network and retry.

### If the connection drops repeatedly

After a Jarvis download has started, close any other downloads of the same installer. In PowerShell, from the project folder, run

~~~powershell
.\Download-Ollama.bat --resume
~~~

Look for **Found** and the saved byte count. This mode uses the existing Jarvis download, skips the older file in TEMP and stops if no usable file exists. It never starts a new download. For a timeout, unexpected SSL EOF or connection reset, it alternates the two configured sources and allows up to 30 consecutive failures. The wait reaches at most 60 seconds between attempts. New bytes reset the counter. Press **Ctrl+C** to pause. Run the same command to continue.

If the byte count stays fixed, try another connection and repeat the command. If the server ignores the requested range, the original retry limit still applies. A certificate error stops the transfer. A failed final SHA-256 check discards the invalid completed file. In that case, run the regular helper with `--fresh` and approve a new download only if wanted.

## Install and check a local model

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

در نسخهٔ ۰٫۴٫۳ برای کار متنی یا صوتی به Ollama نیازی نداری. این راهنما برای آماده کردن مدل محلی و ارزیابی سرعت پیش از اضافه شدن قابلیت هوش مصنوعی است. ابزار بررسی فقط فهرست مدل‌ها را از همین رایانه می‌خواند.

## ادامهٔ دانلود نصاب ویندوز

اگر دانلود قبلی قطع شده، دستور نصب اینترنتی را دوباره اجرا نکن. فایل `%TEMP%\OllamaSetup.exe` را نگه دار. **Download-Ollama.bat** را در پوشهٔ جارویس اجرا کن. این ابزار برای نسخهٔ ۰٫۴۰٫۲۵ ساخته شده و برای کپی جداگانه حدود ۲٫۲ گیگابایت فضای خالی روی درایو پروفایل ویندوز لازم دارد. فضای نصب خود Ollama جداست.

ابتدا فایل نیمه‌کارهٔ خود جارویس و بعد، در صورت نیاز، نمونه‌ای از فایل موقت قبلی بررسی می‌شود. ابزار از فایل سازگار کپی می‌گیرد و قسمت باقی‌مانده را دانلود می‌کند. اگر فایل موجود نباشد یا با نسخهٔ انتخابی فرق کند، پیش از شروع دانلود کامل اجازه می‌گیرد. برای انصراف **N** بزن. اگر ارتباط قطع شد همین ابزار را دوباره اجرا کن. اگر بررسی نهایی فایل ترکیبی به دلیل خرابی نسخهٔ قبلی ناموفق بود، با `Download-Ollama.bat --fresh` از کپی فایل موقت صرف‌نظر کن.

پس از تأیید SHA-256 و امضای ناشر توسط ویندوز، پوشهٔ فایل نهایی باز می‌شود. فقط **OllamaSetup.exe** در همان پوشه را اجرا کن. فایل موقت یا داخل پوشهٔ staging را اجرا نکن. برای مدل‌های صوتی جارویس نصب Ollama ضروری نیست.

### اگر اتصال مدام قطع شد

اگر دانلود در جارویس شروع شده، پنجره‌های دیگر دانلود همین نصاب را ببند. از پوشهٔ پروژه در PowerShell دستور زیر را اجرا کن.

~~~powershell
.\Download-Ollama.bat --resume
~~~

بعد از **Found** تعداد بایت‌های ذخیره‌شده را می‌بینی. این حالت فقط دانلود موجود جارویس را ادامه می‌دهد. اگر فایل مناسب پیدا نشود، بدون شروع دانلود جدید یا استفاده از فایل TEMP متوقف می‌شود.

اگر مهلت دریافت تمام شود یا اتصال با خطای SSL EOF یا قطع ارتباط متوقف شود، ابزار به نوبت دو منبع تعیین‌شده را امتحان می‌کند. پس از ۳۰ خطای پیاپی متوقف می‌شود. فاصلهٔ تلاش‌ها تا ۶۰ ثانیه زیاد می‌شود و با دریافت دادهٔ تازه شمارنده از نو شروع می‌شود. برای توقف موقت **Ctrl+C** بزن. برای ادامه همین دستور را دوباره اجرا کن.

اگر تعداد بایت‌ها تغییر نکرد، یک اتصال اینترنت دیگر را امتحان کن. اگر سرور بازهٔ خواسته‌شده را نپذیرد، محدودیت قبلی برقرار است. خطای اعتبار گواهی دانلود را متوقف می‌کند. اگر فایل کامل در بررسی نهایی SHA-256 رد شود، نسخهٔ نامعتبر حذف می‌شود. در این حالت فقط اگر قصد دانلود دوباره داری، ابزار را با `--fresh` اجرا و شروع دانلود را تأیید کن.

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
