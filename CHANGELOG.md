# Changelog

## 1.0.0 — Windows packages

- Added a 64-bit graphical launcher, portable ZIP and offline installer for the current user. The main desktop includes CPython and Qt. Optional models and workers remain separate.
- Added verified build inputs, dependency notices, SHA-256 output, an isolated desktop self-test and a manual Windows build workflow. The workflow creates artifacts without publishing a release.
- Each version has a Start menu shortcut and its own uninstall entry. Removal keeps profile data, downloaded models, other versions and files outside the package list. Source users can keep their existing environments.
- Windows installation, upgrade and rollback still require a native test before publication. These builds are unsigned.

نسخهٔ ۱٫۰٫۰ فایل اجرایی، بستهٔ قابل‌حمل و نصاب آفلاین ویندوز را اضافه می‌کند. حذف برنامه حافظه، مدل‌ها و فایل‌های شخصی را نگه می‌دارد. پچ سورس با محیط‌های قبلی کار می‌کند. پیش از انتشار، نصب، ارتقا و بازگشت را روی ویندوز بررسی کن. این بسته‌ها امضای دیجیتال ندارند.

## 0.9.0 — Plugins and local performance tests

- Added opt-in Clock and Device packs, JSON import, per-permission controls, version checks and an example pack. A command uses the explicit plugin prefix. Link launches always require confirmation.
- Added an on-demand performance dialog for the idle app, synthetic speech and local model response. Copy an aggregate report without chat, audio or credentials.
- Added reverse application of a trusted release patch with verification and a source backup. Expanded failure, recovery and offline tests. No dependency changes.

در ۰٫۹٫۰ از بخش «تنظیمات» افزونه‌ها را مدیریت کن و در بخش «ویندوز» عملکرد برنامه را بسنج. افزونه‌ها در شروع خاموش‌اند و آزمون صدا از میکروفن استفاده نمی‌کند. روش برگشت به ۰٫۸٫۰ در [راهنمای به‌روزرسانی](docs/RELEASE.md) آمده است.

## 0.8.0 — Personalization and dashboard

- Choose an assistant name, reply style, greeting and startup view. The user's name, form of address and installed wake phrase are independent.
- Open the dashboard for local counts, the next reminder time and voice and model status. Sleep pauses commands and voice while reminders keep running.
- Preview nine ring states, adjust its appearance and save its position by dragging. The ring adapts to display changes.
- Choose Normal, Battery saver or Gaming. Compare process CPU, memory and ring repaints on demand. No dependency changes are required.

در نسخهٔ ۰٫۸٫۰ نام دستیار، لحن، خوشامدگویی و صفحهٔ شروع را انتخاب کن. داشبورد وضعیت صدا، هوش محلی و یادآورها را نشان می‌دهد. حالت خواب فرمان‌ها و میکروفن را متوقف می‌کند. برای تنظیم حلقه و مقایسهٔ مصرف، [راهنمای شخصی‌سازی](docs/PERSONALIZATION.md) را ببین.

## 0.7.2 — Reading terminal output

- Drag to crop the current preview at the original resolution. Restore the full image without capturing again. Window input coordinates stay tied to the original image.
- Added **Terminal & code** for a single block of English text, with dark and light backgrounds, bounded enlargement and a left-to-right editor. The existing OCR installation is sufficient.
- Review possible zero substitutions in version numbers before applying them. Cancel keeps the original text and Ctrl+Z undoes an accepted edit.

در نسخهٔ ۰٫۷٫۲ روی پیش‌نمایش دور متن بکش. با «کل تصویر» عکس اصلی برمی‌گردد. برای خروجی انگلیسی، «ترمینال و کد» را انتخاب کن. «بررسی صفرها» پیشنهادهای اصلاح شماره‌ها را قبل از تغییر نشان می‌دهد. نصب دوباره لازم نیست.

## 0.7.1 — Window capture

- Matched Windows monitor origins to actual screenshot pixels, including scaled and secondary displays with different Qt and Windows names. Added a native crop of the same visible rectangle when Qt cannot resolve the display.
- Added capture-specific messages and an eight-second manual switch when Windows declines to bring the selected window forward. Input actions still require immediate focus and fresh validation.
- Fixed the misleading Ready message after an interrupted vision setup. Existing installations need no package changes.

نسخهٔ ۰٫۷٫۱ مشکل ثبت تصویر پنجره با نام‌های متفاوت نمایشگر را رفع می‌کند. در صورت نیاز، برای رفتن به همان پنجره با Alt+Tab هشت ثانیه فرصت داری. پیام موفقیت نصب فقط پس از تکمیل بررسی‌ها نمایش داده می‌شود.

## 0.7.0 — Vision and desktop actions

- Added a region and window picker, local image preview, single camera photos and optional Persian and English OCR. A selected excerpt can receive a local explanation without the screenshot, conversation or profile.
- Added one reviewed mouse action or one line of Notepad input per window capture. Confirm the target and hold Esc to cancel during the three-second delay.
- Added reviewed public page reading, file tools, VS Code handoff, email drafts and clipboard handoff to WhatsApp Web. Sending remains manual. Optional packages use a separate environment. See [Vision](docs/VISION.md).

نسخهٔ ۰٫۷٫۰ انتخاب ناحیه یا پنجره، باز کردن عکس، عکس دوربین، تشخیص محلی متن فارسی و انگلیسی و توضیح خطا را اضافه می‌کند. کنترل موس و تایپ در Notepad در هر نوبت یک عمل تأییدشده را می‌پذیرند. خواندن صفحهٔ عمومی، ابزار فایل و تهیهٔ پیش‌نویس اختیاری‌اند.

## 0.6.0 — Optional online requests

- Added a separate, permission-gated window for questions, summaries, rewriting, translation and ElevenLabs speech. Local commands and conversations keep their existing behavior.
- Added per-task primary and backup model choices for eight text services and compatible HTTPS endpoints. Every request has its own preview and approval. Keys use Windows Credential Manager.
- Added manual rates, daily credit confirmation, local spending limits and persistent estimates. Failed attempts keep their reservation. See the [online guide](docs/ONLINE.md) for setup and limitations.

نسخهٔ ۰٫۶٫۰ پنجرهٔ جداگانهٔ «هوش آنلاین» را برای کارهای متنی و خواندن متن اضافه می‌کند. ارسال در ابتدا خاموش است. هر ارسال و هر جایگزین به تأیید جدا نیاز دارد. کلیدها در ویندوز ذخیره می‌شوند. تعرفه و اعتبار دستی‌اند و سقف هزینه برآوردی است.

## 0.5.4 — Local model choice and CPU comparison

- Added LM Studio on loopback with an explicit model picker, streamed conversation, structured suggestions, unload and optional session token. Each provider remembers its own model. Changing providers clears the chat and cancels pending requests.
- Added an on-demand Ollama comparison with two fixed Persian questions, response times, throughput, reported model memory, processor placement and a copyable report. Real laptop measurements are still needed.
- Added the Qwen3 hybrid short-answer hint and a foreground startup mode for PowerShell diagnostics.

نسخهٔ ۰٫۵٫۴ انتخاب بین Ollama و LM Studio، مقایسهٔ مدل‌های نصب‌شده روی پردازنده و نمایش خطای شروع در پاورشل را اضافه می‌کند. نتیجهٔ واقعی آزمون به اجرای آن روی لپ‌تاپ بستگی دارد.

## 0.5.3 — Spoken replies and reviewed actions

- The default speech mode reads replies to confirmed voice input. Change the mode, replay a reply or interrupt speech from the main window. The mode persists. Wake listening and quick actions still require opt-in each session. Piper can retry at the output device's native rate and in stereo.
- Indirect requests can open a review for an installed app, volume change, search or reminder draft. An optional local classifier can suggest one supported action. Saving an app shortcut requires separate confirmation.
- Local chat adds on-demand summaries, questions with one approved note, a configurable model idle period and an explicit unload button. Chat and model suggestions remain optional.

نسخهٔ ۰٫۵٫۳ به گفتار تأییدشده پاسخ صوتی می‌دهد. برای فرمان‌های غیرمستقیم، پیشنهاد را پیش از اجرا بررسی کن. در گفت‌وگوی محلی می‌توانی درخواست خلاصه بدهی، یک یادداشت را برای یک سؤال انتخاب کنی یا حافظهٔ مدل را آزاد کنی.

## 0.5.2 — Local introductions and Git checks

- Jarvis answers common self-introduction requests in Persian and English without waiting for a model. It recognizes greetings combined with an introduction, including common speech variations. More specific questions still reach local chat when enabled.
- An introduction appears in the conversation when chat is enabled. The voice reader can speak it. The local exchange stays out of the model history.
- Updated the Persian conversation prompt to reduce repetition of sample replies.
- Expanded the ignore rules for local files. An optional `python tools/update.py --check-commit` compares staged files with the verified release in the current checkout. The release builder reports tracked files covered by project ignore rules.

نسخهٔ ۰٫۵٫۲ درخواست‌های معمول معرفی جارویس را مستقیم پاسخ می‌دهد. می‌توانی همان پوشهٔ به‌روز‌شده را در گیت بررسی و کامیت کنی.

## 0.5.1 — Push-to-talk and local profiles

- F8 and Record show audio startup stages. Windows checks for Finish without a blocking stdin read. The selected input can retry at its native rate and in stereo. Manual startup times out after 15 seconds.
- **Voice → Microphone → Test mic** checks three seconds of input without Whisper or Ollama. Early release, missing signal, low input and an unclear transcript have separate messages.
- New profiles start with optional name and title fields. The Persian speech option uses a language label. Saved profiles and voice downloads are unchanged.
- Enter recognizes more Persian spellings of Calculator and Notepad. For a recognized launch command, Ask AI offers a choice between Enter to run and Ask anyway to discuss.

نسخهٔ ۰٫۵٫۱ به بخش صدا تست میکروفن و گزارش مرحلهٔ اتصال را اضافه می‌کند. در تنظیمات می‌توانی نام و نحوهٔ خطاب را برای پروفایل خودت تعیین کنی. برای اجرای فرمان در صفحهٔ دستیار Enter بزن.

## 0.5.0 — Local Ollama conversations

- Enable **Local AI** to select an installed model. Jarvis defaults to qwen3:4b-instruct, preloads it on startup when enabled and asks Ollama for 30 minutes of idle retention.
- Text streams into a scrollable conversation with stop, retry and new chat. Follow-ups reuse recent complete exchanges in memory. The Persian prompt requests brief, natural answers. Common greetings are handled without a model.
- Local commands keep their existing permissions. Chat uses only loopback. Replies cannot launch programs or trigger web searches. The diagnostic recognizes the Instruct tag.
- Persian Piper can read complete answers for this session. The wake listener waits for generation and playback. Existing installations, databases and models are reused.

نسخهٔ ۰٫۵٫۰ گفت‌وگوی محلی با Ollama، پاسخ تدریجی، احوالپرسی فوری و خواندن پاسخ‌ها با صدای فارسی را اضافه می‌کند. در «هوش محلی» گفت‌وگو را روشن کن. انتخاب پیش‌فرض qwen3:4b-instruct است. به نصب دوبارهٔ مدل‌ها نیازی نیست.

## 0.4.3 — Resume Ollama on unstable connections

- Run `Download-Ollama.bat --resume` to continue an existing Jarvis download with up to 30 consecutive failures for temporary interruptions. This mode skips the old TEMP installer and cannot start a new download.
- Existing download paths, the pinned Ollama release, verification steps and normal voice download retry settings are unchanged.

برای ادامهٔ دانلود قبلی جارویس در اتصال ناپایدار، دستور `Download-Ollama.bat --resume` را اجرا کن. این حالت تا ۳۰ خطای موقت پیاپی را مدیریت می‌کند و دانلود تازه‌ای را آغاز نمی‌کند.

## 0.4.2 — Resume interrupted downloads

- Voice setup checks previously installed packages and downloads the speech recognizer and Persian voice before other options. Unfinished optional features are reported separately.
- The downloader validates byte ranges, retains partial progress after a disconnect and checks the complete SHA-256 before using a file.
- Download-Ollama.bat can copy and continue a compatible Windows installer. It checks the pinned release digest and publisher before opening the folder. No installer is launched automatically.

نسخهٔ ۰٫۴٫۲ امکان ادامهٔ دانلود مدل‌های صوتی و بازیابی نصاب سازگار Ollama را اضافه می‌کند. فایل اصلی نصاب دست‌نخورده می‌ماند و مدل انگلیسی پس از تشخیص گفتار و صدای فارسی دانلود می‌شود.

## 0.4.1 — Windows voice setup

- Setup-Voice.bat can create its own environment when the py launcher is missing. It checks Python 3.12 x64 before creating the environment and preserves an existing voice installation.

نصب صدا در ویندوز بدون دستور py هم امکان‌پذیر است. نصب‌کننده برای ساخت محیط جداگانه، نخست پایتون محیط جارویس را بررسی می‌کند.

## 0.4.0 — Optional local voice

- Added a separate Windows installer for multilingual Faster-Whisper Base or Small, Windows SAPI, Persian and English Piper voices, and opt-in “Hey Jarvis” detection.
- Added push-to-talk with F8 in the main window, recording controls, audio levels and color feedback. Microphone, speech and quick actions start off.
- Added transcript review, literal name corrections, device selection, voice speed and local mute controls. Voice runs locally and keeps the existing command permissions.
- Kept the 0.3.0 profile schema and the text-only installation. See the [voice guide](docs/VOICE.md) for terms and the [Windows checklist](docs/TESTING.md) for hardware testing.

نسخهٔ ۰٫۴٫۰ تشخیص گفتار، پاسخ صوتی، بیدارباش اختیاری و اصلاح نام‌ها را به‌صورت محلی اضافه می‌کند. متن پیش از اجرا قابل ویرایش است. برای راه‌اندازی Setup-Voice.bat را اجرا کن.

## 0.3.0 — Reminders, memory and bilingual UI

- English-first language picker, Persian RTL mode, bilingual commands and English alias teaching.
- Local one-time, daily and weekly reminders with explicit review, overdue inbox, Done and ten-minute snooze.
- Editable notes, optional launch history and optional repeated-name suggestions with no automatic execution.
- SQLite profile snapshots, validated restore and automatic pre-migration copy for version 0.2.0 users.
- Reminders require the application to run. No model or microphone is involved.

نسخهٔ ۰٫۳٫۰ شامل رابط دوزبانه، یادآورهای محلی، یادداشت، تاریخچهٔ اختیاری و پشتیبان‌گیری از پروفایل است.

## 0.2.0 — Windows routines preview

- Added saved routines with per-line commands, waits, target preview, stop controls and session-only results.
- Added a CPU and RAM snapshot, optional volume keys, and separately confirmed close and shutdown commands.
- Added optional global shortcuts and sign-in launch, a single-instance lock, Start menu refresh and best-effort window reuse.
- Moved user data outside the project to the generic JarvisDesktop profile, with migration for a single verified 0.1.0 backup. Old databases are retained.
- Added Persian and English guides, screenshots, an optional local Ollama inventory check, a manifest-based public export and Windows CI.
- Voice, LLM routing, scheduled jobs and unattended automation remain future work.

## 0.1.0 — Initial prototype

Text commands, website fallback, app discovery, aliases, SQLite preferences, floating indicator, tray mode and release patching.
