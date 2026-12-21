# Measure Jarvis on your PC

Open **Windows → Performance**. Wait for indexing and any current local model request to finish. Choose a test or **Run all**. **Stop** cancels remaining tests. Closing the dialog cancels its active worker or local request. A local model server may keep a loaded model in memory according to its settings.

![Performance tests in Jarvis](performance.png)

| Test | Time | Latency |
|---|---|---|
| Idle | At least 10 seconds with no test worker or new model request | Planning the built-in system status command once, without executing it |
| Voice | Start an isolated process, synthesize a fixed sentence with Piper, resample and transcribe with Whisper | Start to the first synthesized audio buffer |
| Model | Verify the selected local model and complete one fixed request | Start to first visible text, including connection and loading |

The voice test uses a locally installed Piper voice and Whisper Base or Small. It prefers the current choices when available. Audio stays in memory. No microphone, speaker or file recording is involved. The synthetic phrase is never executed. The test measures latency and checks for a non-empty transcript. It does not score recognition accuracy.

The model test requires Local AI enabled and a locally available model in Ollama or LM Studio. Jarvis uses its existing loopback interface and sends **Reply only with the word Ready.** with a standard system instruction. It omits the conversation, notes, greeting and personal settings. Keep remote integrations disabled in the local server for offline use. The test does not contact an online provider or download a model. Missing prerequisites and failed requests get a status message. The next test can still run.

## Reading the numbers

- **App CPU** is the main process CPU time divided by elapsed time, expressed as a percentage of one logical core. Multithreaded work can exceed 100%.
- **App MB** is the highest sampled resident memory of the main process, in decimal MB. Samples are taken roughly every second at idle and every 250 ms under load. Short spikes may be missed.
- **Host CPU** and system memory include external model services, the operating system and other apps. The voice worker has a separate CPU and sampled memory reading. Host readings cannot isolate model cost.
- **Battery** shows the charge and power source at the start and end. AC means plugged in, DC means on battery. Equal readings appear once. A dash means unavailable. A brief sample cannot establish power consumption or battery life.
- **Copy report** places aggregate results on the clipboard. The report excludes prompts, answers, recordings, model names, paths and credentials. Jarvis does not automatically save or upload it.

## Development measurements

Three consecutive runs used the Persian Windows page and test dialog with Qt offscreen on Linux, Python 3.12, PySide6 6.12.1, a temporary in-memory profile, app scanning disabled and no voice or model load. The provisional target for the main process was below 1% CPU and at most 250 MB RSS at idle.

| Run | Seconds | Planning (ms) | App CPU | App MB |
|---|---:|---:|---:|---:|
| 1 | 10.00 | 2.35 | 0.33% | 92.6 |
| 2 | 10.01 | 0.29 | 0.40% | 92.7 |
| 3 | 10.01 | 0.46 | 0.44% | 92.7 |

These figures apply only to that environment. The Windows laptop, real speech models, real inference and battery readings still need measurement. For a baseline, disable Local AI and wake detection, wait for indexing and repeat Idle three times. Then enable the desired local model and compare cold and warm runs under similar conditions. Repeat on battery if available.

---

# سنجش عملکرد روی رایانهٔ خودت

در بخش «ویندوز» روی «آزمون عملکرد» بزن. ابتدا صبر کن تا اسکن برنامه‌ها و درخواست قبلی مدل تمام شوند. یک ردیف یا «آزمون کامل» را انتخاب کن. «توقف» آزمون جاری و بقیهٔ صف را لغو می‌کند. با بستن پنجره درخواست محلی یا پردازش صدا قطع می‌شود. خود سرویس محلی ممکن است مدل را طبق تنظیماتش در حافظه نگه دارد.

![آزمون عملکرد جارویس](performance-fa.png)

| آزمون | زمان کل | تأخیر |
|---|---|---|
| بیکار | حداقل ۱۰ ثانیه بدون درخواست جدید مدل یا پردازش صوتی | تشخیص یک فرمان ثابت وضعیت سیستم بدون اجرای آن |
| صدا | ساخت گفتار با Piper و تبدیل همان گفتار به متن با Whisper | زمان رسیدن اولین بخش صوتی |
| مدل | بررسی موجود بودن مدل محلی و دریافت پاسخ به یک پیام ثابت | زمان تا اولین متن قابل نمایش، با احتساب اتصال و بارگذاری |

تست صدا به یک صدای Piper و مدل Base یا Small نصب‌شده نیاز دارد. یک جملهٔ ثابت ساخته می‌شود و به‌صورت داخلی به متن برمی‌گردد. فرمان اجرا نمی‌شود و میکروفن و بلندگو به کار نمی‌افتند. این آزمون خالی نبودن متن را بررسی می‌کند و دقت تشخیص گفتار را امتیاز نمی‌دهد.

برای آزمون مدل، هوش محلی باید روشن باشد. پیام ثابت انگلیسی از مدل می‌خواهد فقط کلمهٔ Ready را بنویسد. تاریخچهٔ گفتگو، یادداشت و مشخصات شخصی وارد درخواست نمی‌شوند. برای کار آفلاین، اتصال‌های راه دور را در خود سرویس محلی هم خاموش کن. اگر یکی از آزمون‌ها در دسترس نباشد، بقیه ادامه پیدا می‌کنند.

## تفسیر نتایج

- درصد CPU برنامه بر مبنای یک هستهٔ منطقی است. رم برنامه بیشترین مقدار RSS مشاهده‌شده بر حسب مگابایت ده‌دهی است. نمونه‌گیری در بیکاری تقریباً هر ثانیه و در فعالیت هر ۲۵۰ میلی‌ثانیه انجام می‌شود. جهش‌های خیلی کوتاه ممکن است ثبت نشوند.
- آمار کل سیستم، سرویس مدل و برنامه‌های دیگر را هم شامل می‌شود. دادهٔ فرایند صدا جداست. از آمار کل سیستم نمی‌توان مصرف اختصاصی مدل را نتیجه گرفت.
- باتری درصد شارژ و وضعیت برق ابتدا و انتهای آزمون را نشان می‌دهد. AC یعنی متصل به برق، DC یعنی روی باتری و خط تیره یعنی داده در دسترس نیست. دو مقدار یکسان یک بار نمایش داده می‌شوند. این تست کوتاه برای محاسبهٔ مصرف انرژی یا عمر باتری کافی نیست.
- «کپی گزارش» اعداد و وضعیت آزمون‌ها را بدون متن گفتگو، صدا، نام مدل، مسیر و کلید دسترسی در کلیپ‌بورد می‌گذارد. گزارش به‌صورت خودکار ذخیره یا ارسال نمی‌شود.

نتایج جدول بالا مربوط به سه نوبت آزمون در محیط توسعهٔ لینوکس با رابط فارسی و بدون نمایشگر واقعی است. برای بررسی هدف بیکاری روی لپ‌تاپ ویندوزی، هوش محلی و بیدارباش را خاموش کن و بعد از پایان اسکن سه بار «بیکار» را بزن. هدف اولیه کمتر از ۱٪ پردازنده و حداکثر ۲۵۰ مگابایت رم برای خود برنامه است. سپس هوش محلی را روشن کن و آزمون صدا و مدل را انجام بده. برای مقایسه، یک بار ابتدای بارگذاری مدل و بار دیگر در حالت آماده تست بگیر.
