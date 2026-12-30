# Local voice on Windows

[Main guide](../README.md) · [فارسی](#راهنمای-صدا)

Voice is optional. The regular **Start.bat** installation continues to work on its own. Audio runs outside Qt. Wake mode keeps its detector and, after the first command, its recognizer in a local worker. It closes the input before transcription and parks without a device between turns. Speech recognition and synthesis run independently of Ollama. When [Local AI](OLLAMA.md) is enabled, pressing Enter on a reviewed conversational transcript sends that text to the local model. Spoken answers start after generation completes. A separate Hands-free option allows spoken questions to use the enabled local model.

## Install once

**Telegram TinyASR (Persian and English).** Run **Setup-Voice.bat**, choose the features you use, then choose recognizer **5**. In **Settings → Voice & wake → Microphone**, select **Telegram TinyASR**, choose the language and save. The two language packs, voice activity detector, language identifier and runtime module total about 76 MB. The optional Wasmtime Python package runs the module locally. The first request loads its model. A fixed language skips language identification. Bilingual mode chooses a pack for each utterance and can show an uncertain command for review. Automatic language selection in this installation covers Persian and English.

**مدل تلگرام برای فارسی و انگلیسی.** در **Setup-Voice.bat** ابتدا امکانات موردنیازت و سپس برای مدل، گزینهٔ **۵** را انتخاب کن. در «تنظیمات ← صدا و بیدارباش ← میکروفن» مدل **Telegram TinyASR** و زبان دلخواه را انتخاب کن و ذخیره کن. برای فرمان‌های هر دو زبان، «فارسی و انگلیسی» را بگذار. با انتخاب «فارسی» یا «English» مرحلهٔ تشخیص زبان حذف می‌شود. مدل بعد از دانلود روی لپ‌تاپ اجرا می‌شود.

The optional setup downloads the published TinyASR module and assets separately. Upstream publishes its licensing terms with the [recognizer source](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84) and [Telegram model weights](https://huggingface.co/TelegramMessenger/TinyASR/tree/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239).

Close Jarvis completely, including the tray. Run **Setup-Voice.bat** from the project root with Python 3.12 x64. The installer reuses a working voice environment. Otherwise it checks the desktop environment, common Python 3.12 installation folders, the optional py launcher and python.exe on PATH. It checks version and architecture before creating the separate voice environment. Pick a feature set first, then a speech recognition model. Downloads use your pip index, Hugging Face and, for wake detection, GitHub release assets. The script checks the size and SHA-256 of every model file, then loads the selected models without opening the mic or playing audio.

| First choice | Features | Model downloads with Base / Small |
|---|---|---|
| 1 | Dictation and installed Windows SAPI voices | 148 / 486 MB |
| 2 | Option 1 and Persian Piper | 211 / 549 MB |
| 3 | Option 1 and both Piper voices | 274 / 613 MB |
| 4 | Option 1 and wake word | 152 / 490 MB |
| 5 | All of the above | 278 / 616 MB |

The second prompt selects **1 Base** for a smaller download or **2 Small** for a first Persian trial. **4 Large-v3-Turbo** installs a multilingual model with a shorter decoder (~1.62 GB). **3 Medium** downloads about 1.53 GB for recognition alone. Select it under Voice → Microphone after setup. It uses more memory and can take longer on CPU. Numbers are rounded and exclude Python packages. The multilingual models run on CPU in INT8. Short commands, noise and names can cause mistakes. Check the transcript.

Choices 4 and 5 include a separate 415 kB [Jarvis acoustic model](https://github.com/TaterTotterson/Tater-Wake-Words/tree/fe6115ee18b5f4356e9fc3a69df5ff744782cb0e/microWakeWordsV9) for the English name alone. Earlier installs can rerun setup to add it. The shorter trigger also checks for acoustic support from the Hey Jarvis model. For your own Persian pronunciation, enroll both forms as described below. If joined speech misses the trigger, say the name and start the command when the ring turns green. Choices 4 and 5 ask separately about non-commercial use of the pretrained wake models. Answer **y** only if the terms fit your use. Otherwise press Enter to skip the wake download. Repeating setup reuses verified files and adds components without removing previous downloads.

Open **Settings → Voice & wake** in the sidebar. On smaller windows use the navigation list at the top. In the Section list, choose Microphone for devices and language, or Hands-free for listening and execution permissions. **Preferences → Find a setting** also takes you directly to each section.

## Try a local command

To review misheard commands later, enable **Voice & wake → Recognition problems**. It keeps up to 100 distinct problems on this device, with the model, language setting and repeat count. Choose an entry, enter what you meant and select **Save correction**. You can edit saved rules in **Corrections**. For an error without a transcript, check the microphone in **Diagnostics**. Audio is never included in this list.

در «صدا و بیدارباش ← خطاهای شنیدن»، ثبت خطا را روشن کن. برای آزمایش، در «تشخیص محلی» دکمهٔ «ضبط یک فرمان بدون اجرا» را بزن. وقتی برداشتی اشتباه ثبت شد، آن را از فهرست «خطاهای شنیدن» انتخاب کن، شکل درست را بنویس و «ثبت اصلاح» را بزن. همان فرمان را دوباره در «تشخیص محلی» بگو و «اصلاح‌شده» و «مقصد» را ببین. خطاهای بدون متن مثل ورودی ضعیف هم در فهرست قابل تشخیص‌اند. «پاک کردن فهرست» اصلاح‌های ذخیره‌شده را نگه می‌دارد.

1. Run **Start.bat**. In **Voice → Microphone**, click **Refresh devices** and choose your mic, language and installed model. Choose **Persian and English** to switch languages from one request to the next. Fixed-language and general auto-detection modes are also available. In bilingual mode a request first detected as another language can be transcribed for manual review. The automatic endpoint waits 0.96 seconds after speech. Choose 0.64 seconds for a quicker response or 1.28 seconds if you pause in a longer request. Click **Test mic · 3 s** and speak. Look for a moving level meter and an input level result. This checks the microphone alone and discards the samples. Click **Save preferences**.
2. Open **Assistant** with an empty command bar. Hold **F8** while the main window has focus. Wait for **Listening**, say “Open Calculator”, then release. Alternatively click **Record**, speak and click **Finish**. Capture ends after at most 12 seconds.
3. Edit the transcript if needed. Press **Enter** to run the command or clear the field to discard it. A command typed during recognition takes priority.
4. Under **Voice → Speech**, select a Windows voice or an installed Piper voice, the appropriate output and speed. Click **Test voice**. Save the selection. Choose a voice that can read the language of the reply.
5. To fix recurring names open **Corrections** and save up to 24 literal replacements, one per line. For example, use `you tube => YouTube`. These rules only affect speech.

![Voice controls in the English interface](voice.png)

## Ring on wake only

Choose **Preferences → Personality → Start in → Ring on wake only** or switch to it from the tray menu. When listening is enabled, the ring appears after the wake word, stays visible during the request and fades away afterwards. You can click the tray icon to return to settings. To use this at sign-in, enable Windows startup under **Windows** and save the listening permission under **Voice & wake → Hands-free**.

## Listening and control

1. In **Voice → Microphone**, select the input, language and model, then save. When the local voice and wake models are installed, a fresh profile starts listening for Jarvis and runs everyday commands automatically. Turn either option off in Hands-free.
2. Opening a known service prefers its installed app, including Chrome-installed YouTube or SoundCloud. With no app, Jarvis opens the official site in the selected browser. **Voice → Hands-free** also lets you always open the YouTube website. Calculator and Notepad can use Windows system destinations. Chrome can use a standard installation. For another app, pick its exact indexed executable or Store identity and click **Allow target**. For a Start menu link, add the actual executable under Shortcuts first. Revoke the exact grant here. Changing the destination requires a new grant.
3. To use the ring after restarting, select **Settings → Personality → Start in → Floating ring** and save. In **Voice → Hands-free**, leave **Restore these listening and execution permissions at startup** checked. Windows sign-in startup has a separate setting. **Mute / stop** and **Sleep** turn off listening and quick actions, including remembered permission.
4. Wait for amber. Say “Jarvis” or “Hey Jarvis”, then “یوتیوب رو باز کن”, with a pause or continuously. Green means listening, purple means local processing. The window stays hidden, the ring stays in place, and a tray-only session uses its tray icon. No greeting or beep plays on wake. **Speech off** keeps successful commands silent. In **Voice input only** or **Read all replies**, the microphone waits until playback finishes. For local questions, also enable the Hands-free question option and configure Local AI. Hover over the ring or tray icon for a short answer preview.
5. With quick actions on, media transport, named services, explicit searches and saved web or folder destinations run directly. Volume commands use the Windows controls permission. Requests to show reminders or draft one open the reminder screen. Global launch confirmation still applies. When a wake command needs confirmation, click its button at the bottom of the Jarvis window within 12 seconds. In the background, the same action is available by right-clicking the ring or tray icon. A manual-review item opens Jarvis on your click. The original typed draft is preserved. Expiry cancels. Unknown text never starts a search. The tray also offers stop, mute, sleep and quit.

Under **Hands-free**, enable **Briefly show what Jarvis heard** for a five-second transcript next to the ring or in the tray tooltip. The caption does not take focus. Mute clears it immediately.

**Lower playback while listening to a wake command** is on by default. After the wake word, Windows playback sessions run at a quarter of their previous channel levels until command recording ends. Music and video keep their place. Playback also recovers on silence, cancellation or microphone failure. Changes to the Windows volume slider or an app's mixer volume still apply.

6. Say «لطفاً یوتیوبو باز کن» to open YouTube. To search, say «برو توی یوتیوب، آهنگ باران رو پیدا کن» to open the results directly with quick actions on. For playback, say «توی یوتیوب آهنگ باران رو پخش کن». Saved video shortcuts, catalogue lookup and the browser’s autoplay setting determine the result. See Music controls below.
7. A sustained acoustic match can wake on “Jarvis” alone. The listener also compares short words with bundled English and Persian pronunciation features derived from synthetic speech. For a personal pronunciation open **Voice → Persian wake**. Press **Sample**, consent to saving local features, wait for green and clearly say only «جارویس». Repeat until three consistent samples are accepted. For the joined Persian prefix, select «هی جارویس» and enroll three samples of that pronunciation too. Press **Test word**, repeat the word, and try an unrelated word. Enroll again to replace all three or select **Delete patterns**. An enrolled pronunciation can also combine a partial personal match with the acoustic detector when the name runs into a command. This acoustic match provides no speaker authentication. Raw audio stays in RAM. Derived templates are local profile data and can also be present in previously created backups.
8. **Voice → Diagnostics** can test one utterance or the whole wake → command path without launching anything. It shows the temporary raw and corrected text, target, decision and available timings. Leaving the test page clears the text. Last-launch timing is a content-free summary. F8 and the Record button still provide editable dictation; keep quick actions off for review before Enter.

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

- [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) with multilingual [Base](https://huggingface.co/Systran/faster-whisper-base), [Small](https://huggingface.co/Systran/faster-whisper-small), [Medium](https://huggingface.co/Systran/faster-whisper-medium) and [Large-v3-Turbo](https://huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2)
- [Piper](https://github.com/OHF-Voice/piper1-gpl) and individual voice cards for [Persian Amir](https://huggingface.co/rhasspy/piper-voices/blob/main/fa/fa_IR/amir/medium/MODEL_CARD) and [English Lessac](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/lessac/medium/MODEL_CARD)
- The standalone English [Jarvis model bundle](https://github.com/TaterTotterson/Tater-Wake-Words/blob/fe6115ee18b5f4356e9fc3a69df5ff744782cb0e/microWakeWordsV9/jarvis.wake-bundle.json) comes from TaterTotterson’s [MIT-licensed repository](https://github.com/TaterTotterson/Tater-Wake-Words/blob/fe6115ee18b5f4356e9fc3a69df5ff744782cb0e/LICENSE). It uses the shared openWakeWord frontend.
- [openWakeWord](https://github.com/dscripka/openWakeWord#license) pretrained models under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## راهنمای صدا

در «ترجیحات ← شخصیت ← شروع برنامه»، «نمایش حلقه فقط هنگام فراخوانی» را انتخاب و ذخیره کن. از منوی کنار ساعت هم می‌توانی همین حالا وارد این حالت شوی. با روشن بودن شنیدن، حلقه هنگام فراخوانی ظاهر می‌شود و پس از فرمان یا پاسخ محو می‌شود. برای ورود بعدی، «اجرای جارویس هنگام ورود» در بخش ویندوز و به‌خاطرسپردن مجوز شنیدن در «بی‌دست» دو تنظیم جدا هستند.

در «میکروفن» زبان «فارسی و انگلیسی» برای تغییر زبان بین فرمان‌هاست. زبان رابط مستقل است. در «تشخیص محلی» زبان تشخیص‌داده‌شده را هم می‌بینی.

در نوار کناری «تنظیمات ← صدا و بیدارباش» را باز کن. در پنجرهٔ کوچک مسیرها در فهرست بالای صفحه هستند. از فهرست «بخش» برای زبان و دستگاه ورودی «میکروفن» و برای مجوز شنیدن و اجرا «بی‌دست» را انتخاب کن. در «ترجیحات» هم می‌توانی تنظیم دلخواه را جست‌وجو کنی.

نصب صدا اختیاری است. جارویس را از کنار ساعت هم ببند و در پوشهٔ پروژه **Setup-Voice.bat** را اجرا کن. نصب به اینترنت و پایتون ۳٫۱۲ نسخهٔ ۶۴ بیتی نیاز دارد. نصب‌کننده محیط صوتی موجود را بررسی می‌کند. برای ساخت محیط صوتی ابتدا پایتون خود جارویس و مسیرهای معمول نصب ویندوز را بررسی می‌کند. وجود دستور py الزامی نیست. فرمان‌های صوتی پس از نصب روی پردازندهٔ خود سیستم به متن تبدیل می‌شوند. برای تشخیص و پخش صدا نیازی به Ollama نیست. وقتی هوش محلی روشن است، متن سؤال صوتی پس از بررسی و زدن Enter به مدل روی همین دستگاه می‌رسد. تا پایان تولید پاسخ و پخش صدا، بیدارباش منتظر می‌ماند.

| انتخاب اول | قابلیت |
|---|---|
| ۱ | تشخیص گفتار فارسی و انگلیسی و صداهای نصب‌شدهٔ ویندوز |
| ۲ | موارد بالا همراه صدای فارسی Piper |
| ۳ | موارد گزینهٔ ۱ همراه هر دو صدای فارسی و انگلیسی Piper |
| ۴ | موارد گزینهٔ ۱ به‌همراه بیدارباش |
| ۵ | همهٔ امکانات |

در انتخاب دوم **۱** مدل سبک Base و **۲** مدل Small است. گزینهٔ **۴** مدل چندزبانهٔ Large-v3-Turbo با حجم حدود ۱٫۶۲ گیگابایت است. گزینهٔ **۳** مدل چندزبانهٔ Medium را برای مقایسه نصب می‌کند (حدود ۱٫۵۳ گیگابایت). پس از نصب در «صدا ← میکروفن» مدل را انتخاب کن. حافظهٔ بیشتری لازم دارد و ممکن است کندتر جواب بدهد. برای شروع با فارسی Small را امتحان کن. انتخاب ۵ و سپس ۲ حدود ۶۱۶ مگابایت مدل دانلود می‌کند. حجم بسته‌های پایتون جداست. با انتخاب ۴ یا ۵ در منوی اول، مدل ۴۱۵ کیلوبایتی واژهٔ تکی Jarvis هم نصب می‌شود. برای تلفظ شخصی فارسی، هر دو عبارت را طبق راهنمای پایین ثبت کن. اگر گفتار پیوسته گاهی تشخیص داده نشد، نام را بگو و بعد از سبز شدن حلقه فرمان را شروع کن. در گزینه‌های ۴ و ۵ فقط در صورت استفادهٔ غیرتجاری و پذیرش شرایط مدل بیدارباش، **y** بزن. با Enter از این دانلود می‌گذری. اگر دانلود قطع شد دوباره نصب را اجرا کن. فایل‌های کامل پس از بررسی دوباره استفاده می‌شوند.

اگر دانلود قطع شد، فقط یک پنجرهٔ **Setup-Voice.bat** باز کن و همان گزینه‌ها را انتخاب کن. پوشهٔ `%LOCALAPPDATA%\JarvisDesktop\voice-models` و فایل‌های `.part` را پاک نکن. ابتدا مدل تشخیص گفتار، بعد صدای فارسی، بیدارباش و صدای انگلیسی بررسی می‌شوند. پس از شش تلاش بی‌نتیجه برای یک فایل، نصب‌کننده آدرس دانلود دستی، مسیر ذخیره و مقدار SHA-256 را می‌نویسد. بعد از بسته شدن نصب‌کننده فایل کامل را با نام اصلی در مسیر اعلام‌شده ذخیره کن و نصب را دوباره اجرا کن. فهرست **Ready to use** بخش‌هایی را نشان می‌دهد که آزمون بارگذاری را گذرانده‌اند.

۱. **Start.bat** را اجرا کن. در **صدا ← میکروفن** روی «بررسی دستگاه‌ها» بزن، میکروفن، زبان فارسی و مدل نصب‌شده را انتخاب کن. «تست میکروفن» را بزن و سه ثانیه حرف بزن. این تست فقط سطح صدا را بررسی می‌کند و نمونه‌ها را دور می‌ریزد. سپس «ذخیره تنظیمات» را بزن.

۲. در صفحهٔ دستیار با کادر خالی، **F8** را نگه دار. صبر کن «در حال شنیدن» را ببینی، بگو «ماشین حساب رو باز کن» و کلید را رها کن. دکمه‌های «ضبط» و «پایان» هم همین کار را می‌کنند. هر فرمان حداکثر ۱۲ ثانیه است. پس از بازبینی و اصلاح متن **Enter** بزن یا متن را پاک کن.

۳. در «پاسخ صوتی» برای رابط فارسی، صدای فارسی Piper را انتخاب و تست کن. سرعت و خروجی قابل تنظیم است. تنظیمات را ذخیره کن. برای آزمایش «خودتو معرفی کن» را با F8 بگو و بعد از دیدن متن Enter بزن. در حالت «پاسخ به گفتار»، پاسخ پیام صوتی خوانده می‌شود. برای متن تایپی «همهٔ پاسخ‌ها» را انتخاب کن. «گفتار خاموش» پخش خودکار را متوقف می‌کند. حالت انتخابی نوار پایین ذخیره می‌شود. حتی در حالت خاموش هم با «پخش پاسخ» می‌توانی یک بار جواب را بشنوی. در «اصلاح نام‌ها» می‌توانی تا ۲۴ جایگزینی مثل `یو تیوب => یوتیوب` را هرکدام در یک سطر بنویسی و ذخیره کنی.

![تنظیمات گفتار فارسی](voice-fa.png)

۴. پس از نصب مدل‌های صوتی و بیدارباش، در پروفایل تازه شنیدن محلی و اجرای خودکار فرمان‌های روزمره روشن است. هر کدام را می‌توانی در «صدا ← بی‌دست» خاموش کنی. فرمان «باز کن» برای سرویس‌های شناخته‌شده، اول برنامهٔ نصب‌شده را باز می‌کند. اگر نصب نباشد، سایت رسمی در مرورگر انتخابی باز می‌شود. در «بی‌دست» هم می‌توانی وب رسمی یوتیوب را به‌عنوان مقصد همیشگی انتخاب کنی. برای برنامه‌های دیگر، فایل اجرایی یا شناسهٔ Store را بررسی کن و «اجازه به مقصد» بزن. برای میان‌بر منوی شروع، ابتدا فایل اجرایی اصلی را در بخش میانبرها اضافه کن. از همان فهرست می‌توانی مجوز را لغو کنی. ماشین‌حساب و نوت‌پد ویندوز و کروم در مسیر نصب استاندارد شناسایی می‌شوند.

۵. در «تنظیمات ← شخصیت»، «شروع برنامه» را روی «حلقهٔ شناور» بگذار و ذخیره کن. در بخش «بی‌دست» گزینهٔ بازیابی تنظیمات شنیدن و اجرا را روشن بگذار. اجرای هنگام ورود ویندوز تنظیم مستقلی دارد. وقتی حلقه زرد شد بگو «Jarvis» یا «Hey Jarvis» و سپس «یوتیوب رو باز کن». می‌توانی مکث کنی یا پیوسته بگویی. سبز نشان‌دهندهٔ شنیدن و بنفش نشان‌دهندهٔ پردازش است. بیداری بی‌صداست. برای اجرای کاملاً ساکت «گفتار خاموش» را انتخاب کن. هنگام پخش، میکروفن بسته است. برای پاسخ به پرسش‌ها، مدل محلی و اجازهٔ پرسش صوتی را روشن کن. با نگه‌داشتن نشانگر روی حلقه یا آیکن کنار ساعت، پیش‌نمایش کوتاه پاسخ را می‌بینی.

۶. با اجرای سریع، کنترل پخش، سرویس‌های شناخته‌شده، جست‌وجو و باز کردن میانبرهای وب یا پوشه مستقیم انجام می‌شود. تنظیم صدا به دسترسی کنترل سیستم نیاز دارد. درخواست نمایش یا تنظیم یادآور، صفحهٔ یادآورها را باز می‌کند. اگر فرمان بیدارباش به تأیید نیاز داشت، ظرف ۱۲ ثانیه دکمهٔ همان فرمان را پایین پنجرهٔ جارویس بزن. در پس‌زمینه، همین گزینه با راست‌کلیک روی حلقه یا آیکن کنار ساعت در دسترس است. مواردی که بررسی دستی لازم دارند فقط با کلیک خودت پنجره را باز می‌کنند. متن در حال تایپ حفظ می‌شود. انقضا درخواست را لغو می‌کند. توقف، قطع میکروفن، خواب و خروج در منوی کنار ساعت در دسترس‌اند. قطع میکروفن و خواب، اجازهٔ شنیدن و اجرای سریع را برای شروع بعدی هم خاموش می‌کنند.

در «صدا ← میکروفن»، مکث پایان فرمان به‌طور پیش‌فرض ۰٫۹۶ ثانیه است. برای پاسخ زودتر ۰٫۶۴ و برای جمله‌هایی با مکث طولانی‌تر ۱٫۲۸ ثانیه را انتخاب و ذخیره کن.

در زبانهٔ «بی‌دست» می‌توانی «متنی را که جارویس شنیده چند ثانیه نشان بده» را فعال کنی. متن پنج ثانیه کنار حلقه دیده می‌شود. در حالت کنار ساعت، روی آیکن مکث کن. با قطع میکروفن متن فوراً پاک می‌شود.

گزینهٔ «کم کردن صدای موسیقی و ویدیو هنگام شنیدن فرمان» در همین بخش از ابتدا روشن است. بعد از بیدارباش، صدای پخش به یک‌چهارم سطح قبلی می‌رسد و با پایان ضبط، سکوت، لغو یا خطای میکروفن برمی‌گردد. آهنگ و ویدیو به پخش ادامه می‌دهند. اگر هنگام فرمان ولوم ویندوز یا برنامه را تغییر دهی، انتخابت حفظ می‌شود.

۷. برای باز کردن یوتیوب بگو «لطفاً یوتیوبو باز کن». برای جست‌وجو بگو «برو توی یوتیوب، آهنگ باران رو پیدا کن» تا با اجرای سریع، نتیجه‌ها مستقیم باز شوند. برای پخش بگو «توی یوتیوب آهنگ باران رو پخش کن». جزئیات انتخاب ویدیو در بخش کنترل موسیقی آمده است.
۸. «Jarvis» به‌تنهایی می‌تواند جارویس را بیدار کند. برای واژه‌های کوتاه، جارویس از نمونه‌های تلفظ انگلیسی و فارسیِ ساخته‌شده با گفتار مصنوعی هم کمک می‌گیرد. برای ثبت تلفظ شخصی به «صدا ← بیدارباش فارسی · آزمایشی» برو. «نمونه» را بزن و ذخیرهٔ ویژگی‌های محلی را تأیید کن. بعد از سبز شدن حلقه، فقط «جارویس» را واضح بگو. تا پذیرفته‌شدن سه نمونه تکرار کن. برای تلفظ پیوسته، «هی جارویس» را هم از فهرست انتخاب و سه نمونهٔ آن را جدا ثبت کن. با «آزمون واژه» هم تلفظ خودت و هم یک واژهٔ دیگر را امتحان کن. سه نمونهٔ تازه جای الگوی قبلی را می‌گیرند و «پاک کردن الگوها» نمونه‌های ذخیره‌شده را از پروفایل فعلی حذف می‌کند. صدا در حافظهٔ موقت است. الگو ممکن است در پشتیبان قبلی پروفایل هم وجود داشته باشد. برای گفتار پیوسته، تشخیص صوتی دوم می‌تواند تطبیق نسبی با الگوی ثبت‌شده را تأیید کند. این ویژگی برای تشخیص هویت گوینده نیست.

۹. در «صدا ← تشخیص محلی» یک فرمان یا یک بیدارباش همراه فرمان را بدون اجرا آزمایش کن. متن خام و اصلاح‌شده، مقصد، تصمیم و زمان‌های موجود موقتاً نمایش داده می‌شوند. با خروج از صفحه، متن پاک می‌شود. خلاصهٔ زمان آخرین اجرا محتوای گفتار را ندارد. برای بازبینی و ویرایش متن با F8 یا دکمهٔ ضبط، اجرای سریع را خاموش بگذار.

اگر کلید را قبل از شروع شنیدن رها کنی، ضبط لغو می‌شود. برای بررسی بدون کلید، یک بار «ضبط» را بزن و بعد از صحبت «پایان» را انتخاب کن. اگر میکروفن در ۱۵ ثانیه آماده نشد، پیام همان مرحله را بررسی کن. اگر سیگنالی نرسید ورودی دیگری را امتحان کن. برای صدای ضعیف، سطح میکروفن ویندوز را بالا ببر. اگر صدا رسید ولی متن تشخیص داده نشد، زبان و مدل تشخیص گفتار را بررسی کن.

نام‌های فنی مدل‌های Piper در فهرست منابع، شناسهٔ صدای مصنوعی هستند. نام و نحوهٔ خطاب کاربر را در «تنظیمات» وارد کن.

اگر صدایی دریافت نشد دسترسی میکروفن برنامه‌های دسکتاپ ویندوز را بررسی کن. «پیش‌فرض سیستم» را امتحان کن. برای حذف کامل بخش صوتی پس از بستن برنامه فقط پوشهٔ `.venv-voice` پروژه و `%LOCALAPPDATA%\JarvisDesktop\voice-models` را پاک کن. فایل بانک اطلاعاتی را نگه دار.

## Music controls

Say “pause the music”, “previous track”, “آهنگ رو عوض کن” or “نام آهنگ فعلی”. Windows routes these commands to the current media session. To address the installed SoundCloud player, say “pause SoundCloud”, “resume SoundCloud”, “next track on SoundCloud” or “ساندکلود رو پاز کن”. Start a track in that app once so it registers a media session. A named request only uses a session registered to SoundCloud. Support for skipping depends on the player and queue.

“Search SoundCloud for rain” opens SoundCloud results. “Play Rain on YouTube” or «آهنگ باران رو از یوتیوب پخش کن» opens a matching saved YouTube video shortcut. For other titles, enter a [YouTube Data API v3](https://developers.google.com/youtube/data/reference/rest/v3/search/list) key in Settings → Music to open the first matching video. Only the requested title is sent to the catalogue. Keys are stored in Windows Credential Manager. With no key or no usable result, Jarvis opens the search results and says so. The browser controls autoplay.

### کنترل موسیقی

با «آهنگ رو عوض کن»، «آهنگ قبلی» و «نام آهنگ فعلی» پخش‌کنندهٔ فعال ویندوز را کنترل کن. با «ساندکلود رو پاز کن» یا “resume SoundCloud” همان برنامه را هدف بگیر. اول یک آهنگ در SoundCloud پخش کن تا ویندوز آن را بشناسد.

برای باز کردن مستقیم ویدیو، در «میانبرها» نوع «سایت» را انتخاب کن و لینک ویدیو را با نام آهنگ ذخیره کن. برای عنوان‌های تازه، کلید YouTube Data API v3 را در «تنظیمات ← موسیقی» ذخیره کن. اگر کلید یا نتیجهٔ مناسب پیدا نشود، جارویس صفحهٔ جست‌وجو را باز می‌کند. شروع خودکار پخش به تنظیم مرورگر بستگی دارد.

## Reviewing short bilingual commands

Select **Voice → Microphone → Persian and English**. Jarvis detects each utterance locally. For unclear short commands about a named service or music, it can compare Persian and English readings of the same audio. With quick actions enabled, a clearly recognized everyday command can run when the language readings agree on its subject. Speculative alternatives stay available for review. Turn quick actions off to edit each transcript before execution. The diagnostics page shows the first reading and the proposed text. If another local pass is needed and Large-v3-Turbo and Medium are both installed, the retry may take longer.

در «صدا ← میکروفن»، «فارسی و انگلیسی» را انتخاب کن. اگر فرمان کوتاهی دربارهٔ یک سرویس یا موسیقی نامفهوم باشد، جارویس برداشت فارسی و انگلیسی همان صدا را روی دستگاه مقایسه می‌کند. با اجرای خودکار، اگر فرمان روزمره واضح باشد و برداشت‌ها دربارهٔ موضوع آن توافق داشته باشند، جارویس آن را اجرا می‌کند. برداشت‌های نامطمئن در حلقه یا منوی کنار ساعت قابل بازبینی هستند. برای ویرایش هر فرمان، اجرای خودکار را خاموش کن. در «تشخیص محلی» برداشت اول و متن پیشنهادی را می‌بینی. اگر مدل‌های Large-v3-Turbo و Medium نصب باشند و بررسی دوباره لازم شود، پاسخ می‌تواند بیشتر طول بکشد.
