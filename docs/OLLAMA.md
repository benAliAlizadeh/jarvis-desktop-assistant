# Local model servers for Windows

## Local AI in Jarvis 0.6.0

If the Instruct model already works in PowerShell, go straight to **Local AI** in Jarvis. Turn on **Enable local conversations**. The choice is saved immediately. **Refresh models** rechecks Ollama and preloads the selected model. Choose an installed text model in the list. The default is qwen3:4b-instruct. The qwen3:4b thinking model can spend much more time generating a reply. Changing models clears the chat and preserves reminders, preferences and shortcuts.

- **Assistant** checks regular commands before chat. Try “Hello, how are you?” for a built-in response. Type “Why is the sky blue?” and press Enter for a streamed model reply. Ask “What about sunset?” as a follow-up. For a recognized launch command, **Ask AI** leaves the text in place. Press Enter to run it, or click **Ask anyway** to discuss it without running it. Greetings and simple introductions stay local. Try “Introduce yourself” or “سلام، خوبی؟ خودتو معرفی کن”. The introduction appears in chat without adding a turn to the next model request. Model output is never dispatched, searched or executed.
- **Stop** or Esc cancels generation. Retry is available for ordinary chat after an error or cancellation. A failed chat never automatically falls back to a browser. Use **Conversation** to return to chat after a local command. **New chat**, model changes, disabling chat and quitting clear the conversation in Jarvis. Hiding the window keeps the session alive.
- The default **Voice input only** mode reads the completed reply after you review your F8 transcript and press Enter. **Read all replies with Persian Piper** selects the Persian voice and includes typed messages. For other voices see [Voice](VOICE.md). Wake detection waits during chat and playback. Speech skips fenced code and links and is limited to 1,800 characters for conversation replies.
- Try “I need to do some math” with Enter. Jarvis offers a local preview even when chat is off. **Suggest action** tries local rules first. For unrecognized input it asks the selected local model to classify the current message, without chat history. Only one recognized identifier can reach review. Jarvis supplies the destination from installed apps or its built-in actions and prompts for missing details. Use **Cancel** or edit the input to discard a proposal. Saved shortcuts need their own approval and follow normal shortcut rules on future use.
- **Summarize** uses the most recent complete exchanges that fit the chat budget. **Ask with note** ranks notes locally by shared words. Review the question and one selected note before a single local request. These special replies appear on screen but do not become context for future questions. Start a new chat to clear them.
- Local chat starts disabled. When enabled, Jarvis preloads the chosen model with an empty request at startup. The idle time requested on subsequent requests is 5, 15, 30 (default) or 60 minutes. Ollama can release the model earlier. **Unload model** explicitly requests immediate release and may affect other local apps. A new question reloads the model. Turning off chat cancels requests and preserves the shared server's idle policy.
- The Ollama client uses only 127.0.0.1 on port 11434, no proxies, redirects, cloud tags, automatic downloads or external tools. Use a trusted local Ollama installation. The assistant sends the current message, a short language instruction and up to four previous complete pairs within a character budget. There is no automatic access to notes, files, reminders or launch history. Jarvis keeps chat text out of the database. Use the local-only Ollama setting below for server-wide policy.
- No cloud credentials are needed. Web commands and first-time software and model downloads are separate. Demo mode disables chat. Stop Ollama to test offline commands, then reopen Ollama and select **Refresh models**. The Check-Ollama.bat utility lists supported example tags without loading a model or sending a prompt.

## Compare on CPU

Open **Local AI**, enable conversations and choose Ollama. Use **Compare on CPU** to select an installed model or a pair. For an optional smaller model, run `ollama pull qwen3:1.7b` in PowerShell and refresh. [The model page](https://ollama.com/library/qwen3:1.7b) lists the download. Jarvis never pulls models itself.

If a new PowerShell window cannot find Ollama after installation in its default per-user folder, run `& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" list`. Replace `list` with `pull qwen3:1.7b` only if needed. This uses the installed executable directly and leaves PATH unchanged.

- Each model receives an empty warm-up request and then two separate fixed Persian questions about a greeting and the sky. No history, notes or voice recordings are included. The test uses a 4096-token context, temperature zero, seed 42, a 192-token output limit and a two-minute idle request. The [Qwen3 short-answer hint](https://huggingface.co/Qwen/Qwen3-1.7B) is also used for recognized hybrid Ollama tags in normal chat. A model can ignore it.
- **First text** measures wall time until visible text. **Total** covers the full question, including its inventory check. These times exclude the separate warm-up and speech. Generation speed uses Ollama's [output token count and evaluation duration](https://docs.ollama.com/api/usage). A dash indicates missing timing data.
- The test requests CPU inference. Check the processor reported after each model's questions. Jarvis labels CPU only when the [running model entry](https://docs.ollama.com/api/ps) reports zero video memory. The displayed size describes the loaded model. Peak process memory is measured separately by the operating system. GPU or unknown results do not establish a CPU comparison. Loading and idle settings can affect other clients of this Ollama server.
- Read both answers before choosing a model. An incomplete answer cannot establish quality. **Stop** cancels the remaining requests. **Copy results** places the report on your clipboard. The results are discarded when you close this window. Choose the model you prefer in Local AI.

## LM Studio

1. Use a trusted installation supporting the [v1 model inventory](https://lmstudio.ai/docs/developer/rest/list). Download a GGUF or MLX language model in LM Studio. Turn off [LM Link](https://lmstudio.ai/docs/developer/core/lmlink) for on-device work. A server listening locally can still delegate inference to another machine.
2. Start the server in Developer on port 1234. In Jarvis choose **Local AI → LM Studio**, enable chat and refresh. Select a model explicitly. If the server requires [authentication](https://lmstudio.ai/docs/developer/core/authentication), enter a local API token under **Session token**. An empty value forgets it. It also clears when you change providers, disable chat or quit. Never paste it in chat or commit it.
3. The model list refreshes without loading a second copy. With [just-in-time loading](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict) enabled, the first prompt can load a model. The idle duration is a request for such loads. For manual loading use LM Studio. If multiple instances exist, keep one before continuing. **Unload model** targets the one loaded instance and may affect other clients.
4. Chat, voice replies, summaries and approved notes use the selected service. **Suggest action** requires [structured output](https://lmstudio.ai/docs/developer/openai-compat/structured-output). An unsupported reply cannot launch anything. Switching providers clears the current conversation. There is no automatic fallback.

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
2. Download one local model and test a prompt. For slower CPUs use qwen3:1.7b instead of qwen3:4b-instruct throughout.
3. Run Check-Ollama.bat after the first Start.bat setup. A listed model is present. To check inference, use the run command below.

~~~powershell
ollama --version
ollama pull qwen3:4b-instruct
ollama ls
ollama run qwen3:4b-instruct "Say hello in one sentence."
ollama ps
ollama stop qwen3:4b-instruct
~~~

[CLI reference](https://docs.ollama.com/cli) · [Local-only mode](https://docs.ollama.com/faq) · [Model inventory](https://docs.ollama.com/api/tags)

# آماده‌سازی اختیاری Ollama و Qwen3 برای ویندوز

[بازگشت به راهنما](../README.fa.md) · [English summary](#english)

## هوش محلی در نسخهٔ ۰٫۶٫۰

اگر مدل Instruct را از قبل داری، مستقیم به «هوش محلی» برو. «فعال کردن گفت‌وگوی محلی» را روشن کن. گزینهٔ پیش‌فرض qwen3:4b-instruct است. مدل qwen3:4b برای فکر کردن زمان بیشتری صرف می‌کند. مدل را می‌توانی از فهرست مدل‌های نصب‌شده عوض کنی. انتخابت همان لحظه ذخیره می‌شود.

- در «دستیار» عبارت «سلام، خوبی؟» را بنویس. پاسخ احوال‌پرسی و درخواست‌های معمول معرفی مانند «سلام، خوبی؟ خودتو معرفی کن» مستقیم در جارویس ساخته می‌شود. معرفی در گفت‌وگو دیده می‌شود و وارد سابقهٔ ارسالی به مدل نمی‌شود. برای امتحان مدل بپرس «فرق حافظه و فضای ذخیره‌سازی چیه؟» و سپس «یه مثال بزن». پیش از پاسخ، فرمان‌ها و میانبرهای شناخته‌شده بررسی می‌شوند. برای باز کردن برنامه Enter یا «اجرا» را بزن. اگر دستور باز کردن شناسایی شده باشد، «از هوش بپرس» متن را نگه می‌دارد تا با «فقط بپرس» آن را بدون اجرا به گفت‌وگو بفرستی. پاسخ مدل هرگز به‌عنوان دستور اجرا نمی‌شود.
- با Esc یا «توقف» تولید پاسخ را متوقف کن. در گفت‌وگوی معمولی پس از قطع ارتباط «تلاش دوباره» را بزن. متن چت خودکار به جست‌وجوی وب فرستاده نمی‌شود. بعد از اجرای یک فرمان با «گفت‌وگو» به پیام‌ها برگرد.
- حالت پیش‌فرض «پاسخ به گفتار» جواب سؤال صوتی را بعد از بازبینی متن و Enter می‌خواند. «خواندن همهٔ پاسخ‌ها با صدای فارسی» موتور فارسی را انتخاب می‌کند و پاسخ تایپی را هم می‌خواند. حالت پخش ذخیره می‌شود. بیدارباش تا پایان پاسخ و پخش مکث می‌کند. از پاسخ کامل مدل حداکثر ۱۸۰۰ نویسه پس از کنار گذاشتن نشانی‌های وب و قطعه‌کدهای حصاردار خوانده می‌شود.
- برای «می‌خوام یه حساب کتابی بکنم» یا «فردا باید به بانک برم» با Enter پیشنهاد محلی می‌بینی. برای درخواست ناشناخته روی «پیشنهاد فرمان» بزن. فقط همان پیام برای تشخیص نوع کار به مدل می‌رسد. جارویس مقصد را از فهرست محلی انتخاب می‌کند یا جزئیات را می‌پرسد. برای لغو متن را تغییر بده یا «لغو» را بزن. با «ثبت میانبر» و تأیید دوباره، برنامهٔ پیشنهادی را به یک عبارت متصل کن. دفعهٔ بعد این عبارت مثل یک میانبر معمولی عمل می‌کند.
- «خلاصهٔ گفتگو» از چند پرسش و پاسخ کامل اخیر استفاده می‌کند. برای «پرسش با یادداشت»، برنامه یادداشت‌ها را بر اساس کلمه‌های مشترک مرتب می‌کند. پس از تأیید، فقط سؤال و یک یادداشت به مدل محلی می‌رسند. پاسخ این دو ابزار در صفحه می‌ماند و وارد سابقهٔ ارسالی به مدل نمی‌شود.
- با روشن بودن هوش محلی، جارویس در شروع کار مدل را با یک درخواست خالی آماده می‌کند. از درخواست بعدی، مدت نگهداری انتخابی ۵، ۱۵، ۳۰ یا ۶۰ دقیقه است. مقدار اولیه ۳۰ دقیقه است. اگر حافظه کم باشد ممکن است Ollama مدل را زودتر آزاد کند. «آزادسازی حافظهٔ مدل» ممکن است بر سایر برنامه‌ها اثر بگذارد. با سؤال بعدی مدل دوباره بارگیری می‌شود. خاموش کردن چت، زمان آزادسازی سرویس مشترک را تغییر نمی‌دهد.
- فقط پیام فعلی، دستور کوتاه پاسخ‌گویی و حداکثر چهار پرسش و پاسخ کامل اخیر تا سقف طول تعیین‌شده وارد گفت‌وگو می‌شوند. جارویس مکالمه را در بانک اطلاعاتی ذخیره نمی‌کند. «گفت‌وگوی جدید»، تغییر مدل، خاموش کردن هوش محلی و خروج کامل، مکالمه را از جارویس پاک می‌کند. مخفی کردن پنجره کنار ساعت مکالمه را نگه می‌دارد.
- مدل‌ها باید روی همین دستگاه نصب باشند. چت از پراکسی، تغییر مسیر، مدل‌های ابری و دانلود خودکار استفاده نمی‌کند. برای محدود کردن خود سرویس Ollama هم بخش ۴ را ببین. اگر سرویس در دسترس نبود، Ollama را باز کن و «بررسی مدل‌ها» را بزن. در این فاصله فرمان‌های بومی همچنان کار می‌کنند.

## مقایسه روی CPU

در «هوش محلی» سرویس Ollama را انتخاب کن و «مقایسه روی CPU» را بزن. می‌توانی یک مدل را به‌تنهایی آزمایش کنی. برای مقایسه با مدل کوچک‌تر، در صورت تمایل دستور `ollama pull qwen3:1.7b` را در پاورشل اجرا کن و «تازه‌سازی» را بزن. دانلود مدل اختیاری است.

اگر پاورشل جدید دستور ollama را نمی‌شناسد و نصب در پوشهٔ پیش‌فرض کاربر است، دستور `& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" list` را اجرا کن. فقط در صورت نیاز به دانلود، به‌جای `list` عبارت `pull qwen3:1.7b` را بگذار. این روش PATH را تغییر نمی‌دهد.

- هر مدل جداگانه آماده می‌شود و دو سؤال فارسی یکسان می‌گیرد. گفت‌وگو، یادداشت‌ها و فایل صوتی ارسال نمی‌شوند. حداکثر خروجی هر پرسش ۱۹۲ توکن است. برای مدل‌های ترکیبی شناخته‌شدهٔ Qwen3 در Ollama از راهنمای `/no_think` در آزمون و چت استفاده می‌شود. ممکن است مدل آن را نادیده بگیرد.
- «اولین متن» زمان رسیدن اولین بخش قابل مشاهده و «کل» زمان پاسخ کامل با بررسی فهرست مدل‌هاست. آماده‌سازی اولیه و پخش صدا جدا هستند. سرعت تولید از آمار Ollama محاسبه می‌شود. خط تیره یعنی آمار کافی وجود ندارد.
- وقتی سرویس مقدار حافظهٔ ویدئویی را صفر گزارش کند، برچسب CPU نمایش داده می‌شود. عدد حافظه اندازهٔ مدل بارگذاری‌شده است. اگر GPU یا پردازندهٔ نامشخص دیدی، نتیجه را آزمون قطعی پردازنده حساب نکن. بارگذاری ممکن است روی برنامه‌های دیگری که از Ollama استفاده می‌کنند اثر بگذارد.
- متن هر دو جواب را هم بررسی کن. برای نگه داشتن گزارش قبل از بستن پنجره «کپی نتایج» را بزن. آزمون مدل پیش‌فرض را عوض نمی‌کند. انتخاب مدل با خودت است.

## استفاده از LM Studio

۱. برای اجرای پردازش روی همین رایانه، LM Link را خاموش کن. یک مدل زبانی را در LM Studio نصب کن و سرور محلی را در بخش Developer روی پورت ۱۲۳۴ روشن کن. نسخهٔ سرویس باید فهرست مدل‌ها را از مسیر `/api/v1/models` ارائه کند.

۲. در بخش «هوش محلی» سرویس LM Studio را انتخاب کن، گفتگو را روشن کن و «بررسی مدل‌ها» را بزن. اگر احراز هویت فعال است، توکن محلی را در «توکن نشست» وارد کن. با ثبت مقدار خالی، تغییر سرویس، خاموش کردن گفتگو یا خروج از برنامه، توکن پاک می‌شود. توکن را داخل چت ننویس.

۳. مدل را انتخاب کن. اگر بارگیری خودکار فعال باشد، اولین درخواست مدل را آماده می‌کند. زمان نگهداری برای این بارگیری درخواست می‌شود. در حالت دستی ابتدا مدل را در LM Studio باز کن. برای آزادسازی حافظه باید حداکثر یک نمونه از آن مدل فعال باشد.

۴. انتخاب سرویس و مدل حفظ می‌شود. تغییر سرویس، متن گفت‌وگو را پاک می‌کند. هنگام خطا، پیام به سرویس دیگر منتقل نمی‌شود. «پیشنهاد فرمان» نیاز به پشتیبانی مدل از خروجی ساختاریافته دارد.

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
| [qwen3:4b-instruct](https://ollama.com/library/qwen3:4b-instruct) | ۲٫۵ گیگابایت | نقطهٔ شروع برای بررسی کیفیت فارسی |
| [qwen3:1.7b](https://ollama.com/library/qwen3:1.7b) | ۱٫۴ گیگابایت | اگر مدل اول روی پردازنده کند بود |

این حجم مربوط به دانلود مدل است. فضای برنامه و حافظهٔ زمان اجرا جداست. مکان پیش‌فرض مدل‌ها در ویندوز زیر پوشهٔ کاربر است. فایل‌های مدل را داخل پروژه نگذار.

~~~powershell
ollama pull qwen3:4b-instruct
ollama ls
ollama run qwen3:4b-instruct "به فارسی در یک جمله سلام کن."
ollama ps
ollama stop qwen3:4b-instruct
~~~

دستور آخر مدل را از حافظهٔ فعال خارج می‌کند و فایل دانلودشده را نگه می‌دارد. برای مدل سبک‌تر در تمام دستورها نام مدل را با qwen3:1.7b جایگزین کن. پس از دانلود، برای آزمون محلی می‌توانی اتصال اینترنت را قطع و دستور run را تکرار کنی.

## ۳. بررسی بدون ارسال پیام

بعد از اجرای اولیهٔ Start.bat روی Check-Ollama.bat دوبار کلیک کن. ابزار تنها یک درخواست GET به مسیر محلی زیر می‌فرستد. از پراکسی استفاده نمی‌کند، تغییر مسیر را دنبال نمی‌کند و درخواست تولید پاسخ نمی‌فرستد.

~~~text
http://127.0.0.1:11434/api/tags
~~~

- listed یعنی نام مدل در فهرست دیده شد. برای ارزیابی سرعت و صحت مدل، دستور run را جداگانه اجرا کن.
- not listed یعنی مدل مورد نظر هنوز با آن نام دیده نشده است. برای مدل پیش‌فرض، سطر qwen3:4b-instruct را بررسی کن.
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
