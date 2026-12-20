# Local voice on Windows

[Main guide](../README.md) · [فارسی](#راهنمای-صدا)

Voice is optional. The regular **Start.bat** installation continues to work on its own. The voice worker listens, transcribes or speaks in a separate process and exits after each task. Wake mode keeps a worker running while it waits for the phrase. Speech recognition and synthesis run independently of Ollama. When [Local AI](OLLAMA.md) is enabled, pressing Enter on a reviewed conversational transcript sends that text to the local model. Spoken answers start after generation completes. Quick actions cannot send arbitrary questions.

## Install once

Close Jarvis completely, including the tray. Run **Setup-Voice.bat** from the project root with Python 3.12 x64. The installer reuses a working voice environment. Otherwise it checks the desktop environment, common Python 3.12 installation folders, the optional py launcher and python.exe on PATH. It checks version and architecture before creating the separate voice environment. Pick a feature set first, then a speech recognition model. Downloads use your pip index, Hugging Face and, for wake detection, GitHub release assets. The script checks the size and SHA-256 of every model file, then loads the selected models without opening the mic or playing audio.

| First choice | Features | Model downloads with Base / Small |
|---|---|---|
| 1 | Dictation and installed Windows SAPI voices | 148 / 486 MB |
| 2 | Option 1 and Persian Piper | 211 / 549 MB |
| 3 | Option 1 and both Piper voices | 274 / 613 MB |
| 4 | Option 1 and wake word | 152 / 490 MB |
| 5 | All of the above | 278 / 616 MB |

The second prompt selects **1 Base** for a smaller download or **2 Small** for a first Persian trial. Numbers are rounded and exclude Python packages. The multilingual models run on CPU in INT8. Short commands, noise and names can cause mistakes. Check the transcript.

Choices 4 and 5 ask separately about non-commercial use of the pretrained wake models. Answer **y** only if the terms fit your use. Otherwise press Enter to skip the wake download. Repeating setup reuses verified files and adds components without removing previous downloads.

## Try a local command

1. Run **Start.bat**. In **Voice → Microphone**, click **Refresh devices** and choose your mic, language and installed model. Pick a fixed language for short phrases. Click **Test mic · 3 s** and speak. Look for a moving level meter and an input level result. This checks the microphone alone and discards the samples. Click **Save preferences**.
2. Open **Assistant** with an empty command bar. Hold **F8** while the main window has focus. Wait for **Listening**, say “Open Calculator”, then release. Alternatively click **Record**, speak and click **Finish**. Capture ends after at most 12 seconds.
3. Edit the transcript if needed. Press **Enter** to run the command or clear the field to discard it. A command typed during recognition takes priority.
4. Under **Voice → Speech**, select a Windows voice or an installed Piper voice, the appropriate output and speed. Click **Test voice**. Save the selection. Choose a voice that can read the language of the reply.
5. To fix recurring names open **Corrections** and save up to 24 literal replacements, one per line. For example, use `you tube => YouTube`. These rules only affect speech.

![Voice controls in the English interface](voice.png)

## Listening and control

- The microphone, wake word and quick actions start off each session. The reply mode at the bottom persists. The default **Voice input only** reads completed replies to submitted voice transcripts. **Read all replies** includes typed messages. Choose **Speech off** for silent operation. Use **Play reply** for one-time playback even when automatic speech is off. **Stop speech** interrupts playback without changing preferences. Demo mode disables voice.
- Enable **Listen for “Hey Jarvis”** and confirm. The mic then listens locally, including while hidden in the tray. Wait for the amber ring, say **Hey Jarvis** in English, pause until the green listening state, then give one command in the selected language. A higher threshold requires a stronger match. Waiting for the wake word uses more resources than push-to-talk.
- Wake mode pauses during playback and while a transcript awaits review. Clear the command bar to resume. **Mute / stop** in the window or tray cancels the worker, turns off listening and saves **Speech off**. Closing Jarvis stops audio and preserves the selected mode. Hiding the window keeps the app running.
- Quick actions are optional. They cover greetings, system status, the YouTube website and recognized Windows Calculator or Notepad targets. Normal launch confirmations still apply. Routines, local shortcuts, web searches, system changes and unrecognized targets require review. Anyone or any speaker within earshot could trigger a false match.
- Jarvis keeps command audio in RAM and writes no recording or transcript log. Saved corrections and device names are part of the local SQLite profile and its backups. Commands you run can still create notes, reminders, browser requests or optional launch history. Spoken replies may be audible to other people.

## Interrupted voice setup

Run **Setup-Voice.bat** once at a time and repeat your previous choices. The installer checks the pinned packages and runs pip check. If those checks pass, pip skips the install step. Whisper runs first in the download queue, followed by the selected Persian voice, wake models and English voice.

Compatible `.part` files under `%LOCALAPPDATA%\JarvisDesktop\voice-models` can resume from version 0.4.1. The downloader requests ranges of up to 8 MiB and keeps bytes received before a timeout. Repeated interruptions without progress trigger increasing delays, then a stop after six failed attempts. Once a model has the required length, it must pass SHA-256 verification. An invalid completed partial is discarded.

If the server cannot resume, the installer prints a manual download URL, exact destination and digest for the pending file. After setup exits, save the complete file at that destination without the `.part` suffix, then rerun setup to verify. A failed optional download does not stop the remaining groups. **Ready to use** lists the groups that passed the local load check. A fully successful run also prints **Ready. Start Jarvis**.

## Troubleshooting

- Manual startup is limited to 15 seconds. A timeout indicates which step failed. Releasing F8 during startup cancels the attempt. Use **Record** and **Finish** to rule out keyboard or focus problems.
- **No input signal** means the selected device delivered silence. Check mute and try a specific mic in **Voice**. If the level is low, adjust it in Windows. If audio was received but the transcript was unclear, check the selected Whisper language and model.
- The optional name and form of address come from **Settings**. The Piper voice names below are upstream model identifiers only. They are independent of your profile.

- If you only want text, skip setup. If setup cannot find Python, check `.\.venv\Scripts\python.exe --version` from the project folder. If necessary, install 64-bit Python 3.12 and reopen PowerShell. Run setup again after an interrupted download. Partial files may resume when the server supports ranges.
- If a device is missing, check Windows microphone access for desktop apps. Reconnect it, refresh the list and reselect the input or output. Try **System default** if a device name is duplicated. Select a Persian Piper voice if Windows lacks a suitable installed SAPI voice.
- A missing model means you should run setup for that feature or select one already listed on the Voice page. Try Base if Small is slow. To remove all voice downloads, close Jarvis and remove only the project’s `.venv-voice` folder and `%LOCALAPPDATA%\JarvisDesktop\voice-models`. Keep your profile database.

## Sources and terms

The [asset manifest](../jarvis/voice_assets.json) lists exact URLs, byte counts and SHA-256 digests. No weights are bundled in the repository. Review each upstream license before distribution or commercial use.

- [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) with multilingual [Base](https://huggingface.co/Systran/faster-whisper-base) or [Small](https://huggingface.co/Systran/faster-whisper-small)
- [Piper](https://github.com/OHF-Voice/piper1-gpl) and individual voice cards for [Persian Amir](https://huggingface.co/rhasspy/piper-voices/blob/main/fa/fa_IR/amir/medium/MODEL_CARD) and [English Lessac](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/lessac/medium/MODEL_CARD)
- [openWakeWord](https://github.com/dscripka/openWakeWord#license) pretrained models under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## راهنمای صدا

نصب صدا اختیاری است. جارویس را از کنار ساعت هم ببند و در پوشهٔ پروژه **Setup-Voice.bat** را اجرا کن. نصب به اینترنت و پایتون ۳٫۱۲ نسخهٔ ۶۴ بیتی نیاز دارد. نصب‌کننده محیط صوتی موجود را بررسی می‌کند. برای ساخت محیط صوتی ابتدا پایتون خود جارویس و مسیرهای معمول نصب ویندوز را بررسی می‌کند. وجود دستور py الزامی نیست. فرمان‌های صوتی پس از نصب روی پردازندهٔ خود سیستم به متن تبدیل می‌شوند. برای تشخیص و پخش صدا نیازی به Ollama نیست. وقتی هوش محلی روشن است، متن سؤال صوتی پس از بررسی و زدن Enter به مدل روی همین دستگاه می‌رسد. تا پایان تولید پاسخ و پخش صدا، بیدارباش منتظر می‌ماند.

| انتخاب اول | قابلیت |
|---|---|
| ۱ | تشخیص گفتار فارسی و انگلیسی و صداهای نصب‌شدهٔ ویندوز |
| ۲ | موارد بالا همراه صدای فارسی Piper |
| ۳ | موارد گزینهٔ ۱ همراه هر دو صدای فارسی و انگلیسی Piper |
| ۴ | موارد گزینهٔ ۱ به‌همراه بیدارباش |
| ۵ | همهٔ امکانات |

در انتخاب دوم **۱** مدل سبک Base و **۲** مدل Small است. برای شروع با فارسی Small را امتحان کن. انتخاب ۵ و سپس ۲ حدود ۶۱۶ مگابایت مدل دانلود می‌کند. حجم بسته‌های پایتون جداست. در گزینه‌های ۴ و ۵ فقط در صورت استفادهٔ غیرتجاری و پذیرش شرایط مدل بیدارباش، **y** بزن. با Enter از این دانلود می‌گذری. اگر دانلود قطع شد دوباره نصب را اجرا کن. فایل‌های کامل پس از بررسی دوباره استفاده می‌شوند.

اگر دانلود قطع شد، فقط یک پنجرهٔ **Setup-Voice.bat** باز کن و همان گزینه‌ها را انتخاب کن. پوشهٔ `%LOCALAPPDATA%\JarvisDesktop\voice-models` و فایل‌های `.part` را پاک نکن. ابتدا مدل تشخیص گفتار، بعد صدای فارسی، بیدارباش و صدای انگلیسی بررسی می‌شوند. پس از شش تلاش بی‌نتیجه برای یک فایل، نصب‌کننده آدرس دانلود دستی، مسیر ذخیره و مقدار SHA-256 را می‌نویسد. بعد از بسته شدن نصب‌کننده فایل کامل را با نام اصلی در مسیر اعلام‌شده ذخیره کن و نصب را دوباره اجرا کن. فهرست **Ready to use** بخش‌هایی را نشان می‌دهد که آزمون بارگذاری را گذرانده‌اند.

۱. **Start.bat** را اجرا کن. در **صدا ← میکروفن** روی «بررسی دستگاه‌ها» بزن، میکروفن، زبان فارسی و مدل نصب‌شده را انتخاب کن. «تست میکروفن» را بزن و سه ثانیه حرف بزن. این تست فقط سطح صدا را بررسی می‌کند و نمونه‌ها را دور می‌ریزد. سپس «ذخیره تنظیمات» را بزن.

۲. در صفحهٔ دستیار با کادر خالی، **F8** را نگه دار. صبر کن «در حال شنیدن» را ببینی، بگو «ماشین حساب رو باز کن» و کلید را رها کن. دکمه‌های «ضبط» و «پایان» هم همین کار را می‌کنند. هر فرمان حداکثر ۱۲ ثانیه است. پس از بازبینی و اصلاح متن **Enter** بزن یا متن را پاک کن.

۳. در «پاسخ صوتی» برای رابط فارسی، صدای فارسی Piper را انتخاب و تست کن. سرعت و خروجی قابل تنظیم است. تنظیمات را ذخیره کن. برای آزمایش «خودتو معرفی کن» را با F8 بگو و بعد از دیدن متن Enter بزن. در حالت «پاسخ به گفتار»، پاسخ پیام صوتی خوانده می‌شود. برای متن تایپی «همهٔ پاسخ‌ها» را انتخاب کن. «گفتار خاموش» پخش خودکار را متوقف می‌کند. حالت انتخابی نوار پایین ذخیره می‌شود. حتی در حالت خاموش هم با «پخش پاسخ» می‌توانی یک بار جواب را بشنوی. در «اصلاح نام‌ها» می‌توانی تا ۲۴ جایگزینی مثل `یو تیوب => یوتیوب` را هرکدام در یک سطر بنویسی و ذخیره کنی.

![تنظیمات گفتار فارسی](voice-fa.png)

۴. برای بیدارباش، گزینهٔ گوش‌به‌زنگ را روشن و تأیید کن. در وضعیت زرد بگو «Hey Jarvis»، تا سبز شدن حلقه مکث کن و فرمان را فارسی بگو. اگر بی‌دلیل فعال می‌شود آستانه را بالاتر ببر. هنگام پخش صدا یا بررسی متن، شنیدن موقتاً متوقف می‌شود. با خالی کردن کادر دوباره فعال می‌شود. در حالت مخفی هم میکروفن روشن می‌ماند. با «قطع صدا» از پنجره یا منوی کنار ساعت آن را خاموش کن.

۵. «اجرای سریع» جداگانه و اختیاری است. فقط برای سلام، وضعیت سیستم، نسخهٔ وب یوتیوب و نسخه‌های شناسایی‌شدهٔ ماشین‌حساب و نوت‌پد ویندوز عمل می‌کند. تأییدهای معمول برنامه پابرجا هستند. صدای دیگران هم می‌تواند به اشتباه فرمان بدهد. برای دقت بیشتر اجرای سریع را خاموش بگذار.

با «توقف پخش» تنظیمات تغییر نمی‌کند. «قطع صدا» میکروفن را می‌بندد و «گفتار خاموش» را ذخیره می‌کند. میکروفن، بیدارباش و اجرای سریع در شروع برنامه خاموش‌اند. صدا در حافظهٔ موقت پردازش می‌شود و جارویس فایل ضبط‌شده یا گزارش متن گفتار نمی‌سازد. نام دستگاه‌ها و اصلاحات ذخیره‌شده در پروفایل و پشتیبان آن می‌مانند. اگر فرمانی اجرا کنی، یادآور، یادداشت، درخواست مرورگر یا تاریخچهٔ اختیاری آن تابع تنظیمات قبلی است.

اگر کلید را قبل از شروع شنیدن رها کنی، ضبط لغو می‌شود. برای بررسی بدون کلید، یک بار «ضبط» را بزن و بعد از صحبت «پایان» را انتخاب کن. اگر میکروفن در ۱۵ ثانیه آماده نشد، پیام همان مرحله را بررسی کن. اگر سیگنالی نرسید ورودی دیگری را امتحان کن. برای صدای ضعیف، سطح میکروفن ویندوز را بالا ببر. اگر صدا رسید ولی متن تشخیص داده نشد، زبان و مدل تشخیص گفتار را بررسی کن.

نام‌های فنی مدل‌های Piper در فهرست منابع، شناسهٔ صدای مصنوعی هستند. نام و نحوهٔ خطاب کاربر را در «تنظیمات» وارد کن.

اگر صدایی دریافت نشد دسترسی میکروفن برنامه‌های دسکتاپ ویندوز را بررسی کن. «پیش‌فرض سیستم» را امتحان کن. برای حذف کامل بخش صوتی پس از بستن برنامه فقط پوشهٔ `.venv-voice` پروژه و `%LOCALAPPDATA%\JarvisDesktop\voice-models` را پاک کن. فایل بانک اطلاعاتی را نگه دار.
