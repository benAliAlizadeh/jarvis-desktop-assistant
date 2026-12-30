# Online AI (optional)

**Regular ChatGPT.** In **Online AI → My ChatGPT**, enable online access, enter a question and choose **Copy and open ChatGPT**. Paste the question and send it in your browser using your ChatGPT account. The reply appears in that chat.

**چت عادی.** در «هوش آنلاین ← حساب ChatGPT من»، اجازهٔ آنلاین را روشن کن، سؤالت را بنویس و «کپی و باز کردن چت عادی» را بزن. در مرورگر با حساب خودت وارد شو، با Ctrl+V متن را بچسبان و بفرست. پاسخ در همان چت می‌آید.

**Reply inside Jarvis.** Install or update the [official Codex CLI](https://developers.openai.com/codex/cli/) and reopen Jarvis. In **My ChatGPT**, choose **Sign in with ChatGPT**, then **Ask Codex in Jarvis**. Review the text before sending. Each question starts a fresh text-only thread with your ChatGPT account's Codex allowance. Account availability and limits depend on your plan. The CLI manages the browser sign-in. Jarvis requires an app-server version that supports isolated, tool-free threads. [Codex authentication](https://developers.openai.com/codex/auth/) · [App-server protocol](https://developers.openai.com/codex/app-server/)

**پاسخ داخل جارویس.** ابزار رسمی Codex CLI را نصب یا به‌روز کن و جارویس را دوباره باز کن. در «حساب ChatGPT من»، «ورود با ChatGPT» را بزن. اگر قبلاً وارد شده‌ای، اتصال تأیید می‌شود. برای هر سؤال، «پاسخ داخل جارویس با Codex» را بزن و متن را تأیید کن. هر پرسش مستقل است و از سهمیهٔ Codex همان حساب استفاده می‌کند.

Jarvis starts in local mode. The **Online AI** window is for one request at a time. The command bar, local chat, microphone, wake word, routines, local model comparison and local speech keep their existing paths. You can leave the window closed and skip this guide. Demo mode disables online access.

![Online AI with permission off](online.png)

## Set up a service

1. Open **Assistant → Online AI → Models and keys**. Select a service. Enter the exact API model ID and the highest applicable input and output prices in USD per million tokens. For ElevenLabs, use the model ID, voice ID and USD per 1,000 characters. Use positive amounts with up to six decimals. If you cannot determine an appropriate rate, leave the service unconfigured.
2. Choose **Save model**, then **Set API key**. Check the destination and enter a dedicated, restricted API key. Never enter a password, browser cookie or ChatGPT or Codex session token. API charges are separate. Models of one service share a key and credit. Each custom endpoint has its own entry. Saving another model ID adds a choice.
3. In **Budget**, set both daily and monthly USD limits across all services and save them. Check your provider dashboard. Select the service and confirm how much credit is available today in USD. This is manual. Jarvis makes no balance inquiry. If you use some of the credit elsewhere, enter the new remaining amount. Confirm it again each local day and after changing keys. A new confirmation replaces the balance and keeps past reservations.
4. In **Request**, select Question, Summary, Rewrite, Translate to Persian, Translate to English or Read aloud. Choose a primary model and optionally a different backup, then **Save choices**. Repeat per task. Choosing **None** for both clears that mapping.

## Send one request

Enter up to 4,000 characters, or 600 for speech. **Use draft** copies only the current command bar text and replaces the online input. No conversation, notes, profile or audio are added automatically. Turn on permission for this window, then choose **Review request**. Inspect the destination, model, full JSON body and estimated cost. The API key goes in an authentication header and stays hidden in the preview. Choose **Cancel** to exit without a request or reservation.

After approval, Jarvis reserves the estimate and sends a single HTTPS request. **Stop** cancels local processing. A service may already have received or billed a request. A failure can offer **Review backup**. The backup has its own preview, price, credential check and approval. There is no automatic retry or switch to online mode. Closing the window stops outstanding work, clears text and audio from the window and resets permission. No online prompts or answers are saved in the profile.

Answers appear as plain text and cannot trigger actions. **Prepare speech** replaces the input with the answer and selects Read aloud. Edit it if needed, then review the separate request. **Send and play** requests mono 24 kHz PCM and plays it on the default Windows output. Other people may hear it. **Replay** uses the last audio in memory without another request. The Voice tab controls local speech separately.

## Billing and storage

Jarvis estimates input units from the UTF-8 request size in bytes plus 1,024 units for overhead. The output allowance is 512 tokens. Speech uses the text character count. Estimates round up to the next millionth of a dollar. Unset rates, limits, missing or exhausted credit and over-budget requests block sending. Reservations use the PC's local calendar day and month. Timeouts, failures and cancellations after approval retain the reservation. Access or payment errors (HTTP 401, 402 and 403) require a new credit confirmation.

Actual charges depend on the provider, tokenizer, model, reasoning, taxes and pricing tiers. Local estimates cannot guarantee the final bill. Set limits at the provider too. Only send information the chosen service may process or retain. Gateways and custom services can forward requests to other operators. Avoid endpoints with uncertain costs or routing.

Only the current Windows user's Credential Manager stores saved API keys under `JarvisDesktop/Online/v1/`. Other processes running as this user may access those credentials. **Forget key** removes the shared local entry. Revoke a compromised key at its provider. Removing a model deletes its task associations and leaves the shared credential in place. Use **Forget key** first if removing the last model.

`%LOCALAPPDATA%\JarvisDesktop\online.sqlite3` stores models, endpoints, voice IDs, prices, task choices, limits, manual credit and daily reservation totals. This unencrypted file is separate from profile backups. Keep secrets out of those fields and out of screenshots. Jarvis uses direct HTTPS without system proxies, redirection or session cookies. Check the model, its access permissions, network and service limits after an error. Some networks require a proxy. Do not disable TLS verification.

## Provider references

Use a model supporting the listed operation, available in your account. The app does not fetch a model catalogue or price list.

| Service | Request and identifier |
|---|---|
| [OpenAI API](https://developers.openai.com/api/docs/guides/text) | Responses, text model with storage disabled in the request |
| [Anthropic Claude](https://platform.claude.com/docs/en/api/messages/create) | Messages, exact model ID |
| [Google Gemini](https://ai.google.dev/api/generate-content) | generateContent, model ID without the models/ prefix |
| [DeepSeek](https://api-docs.deepseek.com/), [xAI Grok](https://docs.grok.com/developers/quickstart), [Groq](https://console.groq.com/docs/api-reference), [Mistral](https://docs.mistral.ai/api/endpoint/chat) | Chat completions, one text response |
| [OpenRouter](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion) | Specific vendor/model ID with provider fallback disabled in the request |
| Custom HTTPS | Trusted compatible full URL ending in /chat/completions with bearer authentication. No URL credentials, query, fragment, IP literal or local host name. Use only a key issued for that endpoint. |
| [ElevenLabs](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) | Text to speech, model ID and voice ID with PCM access |

# هوش آنلاین اختیاری

جارویس در حالت محلی شروع می‌شود. پنجرهٔ «هوش آنلاین» برای ارسال یک درخواست در هر نوبت است. کادر دستور، گفت‌وگوی محلی، میکروفن، بیدارباش، روال‌ها، مقایسهٔ مدل‌های محلی و خواندن پاسخ با صدای محلی همچنان مسیر خودشان را دارند. برای کار محلی هیچ‌کدام از مراحل زیر لازم نیست. در حالت نمایشی ارسال آنلاین غیرفعال است.

![هوش آنلاین با اجازهٔ ارسال خاموش](online-fa.png)

## تنظیم سرویس

۱. در صفحهٔ «دستیار» روی **هوش آنلاین** بزن و به «مدل‌ها و کلیدها» برو. سرویس، شناسهٔ دقیق مدل و بالاترین تعرفهٔ قابل اعمال برای ورودی و خروجی به دلار برای هر میلیون توکن را وارد کن. برای ElevenLabs شناسهٔ مدل، شناسهٔ صدا و هزینهٔ هزار نویسه به دلار لازم است. عدد باید مثبت و حداکثر شش رقم اعشار داشته باشد. اگر نرخ دقیق در دسترس نیست، سرویس را تنظیم نکن. پیوند راهنمای هر سرویس در جدول بالا آمده است.

۲. «ذخیرهٔ مدل» و سپس «ثبت کلید API» را بزن. مقصد را بررسی کن. فقط کلید مستقل همان سرویس را وارد کن. گذرواژه، کوکی مرورگر و توکن نشست ChatGPT یا Codex را وارد نکن. این بخش از حساب چت استفاده نمی‌کند و هزینهٔ API مستقل است. مدل‌های هر سرویس، کلید و اعتبار مشترک دارند. هر نشانی سفارشی ورودی جداگانه دارد. برای افزودن مدل دیگر، شناسهٔ جدید را ذخیره کن.

۳. در «بودجه»، سقف روزانه و ماهانهٔ مجموع سرویس‌ها را به دلار ذخیره کن. اعتبار قابل استفاده را در پنل ارائه‌دهنده بررسی کن، سرویس را انتخاب و مبلغ در دسترس امروز را به دلار تأیید کن. این مرحله دستی است و جارویس از سرویس استعلام نمی‌گیرد. پس از مصرف در جای دیگر، عدد را اصلاح کن. مبلغ تازه جایگزین مانده می‌شود و رزروهای قبلی باقی می‌مانند. هر روز و پس از تغییر کلید دوباره اعتبار را تأیید کن.

۴. در «درخواست»، یکی از کارهای پرسش، خلاصه‌سازی، بازنویسی، ترجمه به فارسی، ترجمه به انگلیسی یا خواندن متن را انتخاب کن. مدل اصلی و در صورت نیاز یک مدل جایگزین متفاوت انتخاب کن و «ذخیرهٔ انتخاب‌ها» را بزن. تنظیم هر کار مستقل است. خالی گذاشتن هر دو گزینه و ذخیره، انتخاب قبلی را پاک می‌کند.

## ارسال و پخش

تا ۴۰۰۰ نویسه و برای گفتار تا ۶۰۰ نویسه بنویس. «متن کادر دستیار» فقط پیش‌نویس فعلی دستیار را جایگزین ورودی این پنجره می‌کند. تاریخچه، یادداشت، پروفایل و صدای میکروفن خودکار اضافه نمی‌شوند. اجازهٔ ارسال را برای همین پنجره روشن کن و «بررسی درخواست» را بزن. مقصد، مدل، متن کامل JSON و برآورد هزینه را بخوان. کلید در سربرگ درخواست ارسال می‌شود و در پیش‌نمایش پنهان است. با «لغو» در این مرحله، ارسال و رزرو انجام نمی‌شود.

با تأیید، جارویس مبلغ برآوردی را از بودجهٔ محلی رزرو می‌کند و یک درخواست می‌فرستد. پس از خطا، «بررسی جایگزین» به تأیید و بودجهٔ جداگانه نیاز دارد. ارسال مجدد خودکار وجود ندارد. «توقف» کار محلی را لغو می‌کند. ممکن است درخواست قبلاً به سرویس رسیده باشد. با بستن پنجره، ارسال و پخش متوقف، متن و صوت پنجره پاک و اجازهٔ ارسال خاموش می‌شود. متن و پاسخ آنلاین در پروفایل ذخیره نمی‌شوند.

پاسخ فقط به شکل متن نمایش داده می‌شود و دستوری اجرا نمی‌کند. «آماده‌سازی گفتار» پاسخ را در ورودی می‌گذارد و «خواندن متن» را انتخاب می‌کند. متن را بررسی و در صورت نیاز کوتاه کن. «ارسال و پخش» به تأیید جداگانه نیاز دارد. صدا از خروجی پیش‌فرض ویندوز پخش می‌شود و ممکن است دیگران آن را بشنوند. «پخش مجدد» از صدای موجود در حافظه استفاده می‌کند و درخواست تازه‌ای نمی‌فرستد. تنظیمات صدای محلی جداست.

## هزینه و حریم خصوصی

برآورد متن از تعداد بایت‌های UTF-8 درخواست به‌اضافهٔ ۱۰۲۴ واحد ورودی و حداکثر ۵۱۲ توکن خروجی به دست می‌آید. برای گفتار تعداد نویسه‌ها ملاک است. مبلغ به بالا تا یک‌میلیونیم دلار گرد می‌شود. بدون تعرفه، سقف یا اعتبار کافی، درخواست ارسال نمی‌شود. روز و ماه بر اساس تقویم میلادی و ساعت محلی رایانه حساب می‌شوند. پس از شروع ارسال، حتی با لغو، خطا یا پایان مهلت، رزرو باقی می‌ماند. پس از خطاهای ۴۰۱، ۴۰۲ یا ۴۰۳ اعتبار را دوباره تأیید کن.

صورتحساب واقعی به تعرفه، مدل و روش محاسبهٔ ارائه‌دهنده بستگی دارد. سقف محلی مبلغ واقعی را تضمین نمی‌کند. در پنل ارائه‌دهنده هم محدودیت بگذار. سرویس ممکن است داده را نگه دارد یا به مقصد دیگری منتقل کند. فقط متن مجاز برای اشتراک را ارسال کن. برای نشانی سفارشی از HTTPS با پایان /chat/completions و کلید مخصوص همان مقصد استفاده کن. جارویس تغییر مسیر را دنبال نمی‌کند و از پراکسی سیستم و کوکی مرورگر استفاده نمی‌کند.

کلید هر سرویس در Windows Credential Manager کاربر فعلی با پیشوند `JarvisDesktop/Online/v1/` ذخیره می‌شود. برنامه‌های دیگر همان کاربر هم ممکن است به آن دسترسی داشته باشند. «حذف کلید» نسخهٔ محلی را حذف می‌کند. کلید افشاشده را در پنل سرویس باطل کن. حذف مدل، کلید مشترک را نگه می‌دارد. پیش از حذف آخرین مدل می‌توانی کلید را پاک کنی.

فایل `%LOCALAPPDATA%\JarvisDesktop\online.sqlite3` شامل مشخصات مدل، نشانی، شناسهٔ صدا، تعرفه‌ها، انتخاب‌ها، سقف‌ها، اعتبار دستی و مجموع رزروهای روزانه است. این فایل رمزگذاری نشده و از پشتیبان پروفایل جداست. در این فیلدها اطلاعات محرمانه وارد نکن.
