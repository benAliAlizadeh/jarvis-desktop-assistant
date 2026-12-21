# Vision and desktop actions

Open **Assistant → Vision**. Everything starts idle. A screen, camera, document or web page supplies information only. Jarvis never sends its contents to the command parser, online AI, a routine or an automatic click. Demo mode disables the workspace.

![Vision preview with a sample error](vision.png)

## Optional installation

Screen and window selection, opening an image, file tools and the single-action controls use the existing desktop installation. For text recognition, camera or page reading, close Jarvis after running **Start.bat** at least once. Run the following in the project directory.

~~~powershell
.\Setup-Vision.bat
~~~

| Choice | Installed in .venv-vision | Purpose |
|---|---|---|
| 1 | [tesserocr](https://pypi.org/project/tesserocr/) and verified [Tesseract language data](https://github.com/tesseract-ocr/tessdata_fast) | Read Persian and English images locally |
| 2 | [OpenCV headless](https://pypi.org/project/opencv-python-headless/) and its dependencies | Take one camera photo |
| 3 | [Playwright](https://playwright.dev/python/) | Read public HTML using an installed Edge or Chrome |
| 4 | All three | Enable all optional tools |

For an error message choose **1**. Python 3.12 x64 is recommended. Setup uses prebuilt packages only. It reuses matching versions and verifies the two language files against pinned SHA-256 values. Rerun the same option after an interrupted installation. The script does not capture an image, enable camera access, open a browser or pull a language model. The two OCR files total about 4.55 MB. Python packages are additional downloads. Keep the language files in `%LOCALAPPDATA%\JarvisDesktop\vision\tessdata`. Dependencies and model files retain their own licenses and stay outside Git.

## Window capture in 0.7.1

Select **List windows**, pick a restored window such as VS Code and choose **Capture window**. The result appears in the preview. The app does not save an image file automatically. Screen capture uses the desktop app even if the optional OCR tools are absent. If setup previously completed, skip reinstalling it.

If Windows declines to raise the window, use **Alt+Tab** within eight seconds to switch to that exact window. The app waits for a manual switch only during capture. Mouse and keyboard actions still stop immediately on a focus failure. Press Esc to cancel.

| Code | Next step |
|---|---|
| V01 | Restore the target, refresh the list and select the window again. Changes to its title or position invalidate the old selection. |
| V02 | The window was out of focus. Try again and switch to the selected window if prompted. |
| V03 | The display layout changed or the display is unavailable. Refresh the list. |
| V04 | Reduce the window size and select it again. |
| V05 | Try **Select region** on that display. A region supports OCR but cannot be used to send mouse or keyboard input. |

## Read one terminal panel

1. Capture the window or open an image. In the preview, drag a rectangle around the lines you want with a little margin. Leave out tabs, icons, sidebars, progress bars when possible and other columns. A full window can mix unrelated panels. Drag again to narrow the crop, or use **Whole image** to start over. Both operations use the image in memory. Only the selected area goes to OCR. The mouse tab keeps its original window coordinates.
2. Choose **Terminal & code** in the language list and select **Read text**. This mode assumes one block of English text. It samples the background, increases contrast, enlarges small characters up to 3× within the pixel limit and tries to preserve spacing. It uses the installed English data. For Persian output select Persian or the mixed option instead.
3. Check paths, punctuation, versions and indentation against the image. **Review zeros** appears if a dotted number contains a possible misread zero. Compare the original (−) and proposed (+) lines. Confirm to apply all shown changes or cancel to edit manually. Ctrl+Z undoes the edit. This check misses some errors, including a zero read as another digit. No recognized command runs automatically.
4. For exact text, copy directly from the terminal when possible and paste into **Text and explanation** with Ctrl+V. Keep credentials out of the clipboard. A new read replaces the editor text. **Clear** releases both the original and cropped images from the workspace.

## Explain an error

1. Leave the error visible. Choose the display and **Select region**. Jarvis hides its windows, freezes the selected display in memory and lets you drag a rectangle. Press Esc to cancel. The frozen screen includes everything visible, so hide sensitive material first.
2. Alternatively use **List windows**, choose a restored window and select **Capture window**. Jarvis brings it forward and captures the visible part on its main monitor. Overlays may appear. For a window spanning displays, move it to one monitor first. If the title or placement changed, list the windows again. An existing PNG or JPEG can also be opened locally.
3. Inspect the image. Choose English for English errors, Persian for Persian passages or both for mixed text. Select **Read text**. Correct transcription mistakes, especially numbers, paths and punctuation. If recognition is poor, increase the source font, crop more closely or switch to one language. OCR does not describe general objects in a photo.
4. To get an explanation, enable **Local AI** and choose an installed Ollama or LM Studio model. In **Text and explanation**, select up to 1,800 characters or use the whole short text, then **Explain locally**. Check the exact excerpt and the local model before confirming. No image, notes or previous chat accompany it. The answer stays in this window and cannot perform actions. Check that the local model server itself is configured for offline use. See [local service settings](OLLAMA.md).

**Camera** requires a separate confirmation each time. Choose camera 1–4 and **Take photo**. Allow desktop camera access in Windows if needed. The worker reads a few frames to let the device settle, returns one still image and releases the camera. There is no continuous preview or recording. Camera numbering follows device order. Check who is in view before approving. Stop if unsure.

## One action at a time

Use a harmless test window such as an empty Notepad document. Only **Capture window** creates an action target. A region, photo or imported image cannot authorize input.

- For the pointer, open **Mouse and keyboard**, mark a point in the preview and choose move, one left click, or one wheel step up or down. A mark alone does nothing. Test **Move pointer** first.
- For typing, place the caret in a Notepad document before capture. Select **Type in Notepad** and enter a single line of up to 160 characters in the dedicated field. The tool sends literal Unicode input without Enter or clipboard shortcuts. It can replace a selection. It checks the foreground Notepad editor and rejects unsupported controls.
- **Review action** shows the destination and exact input. Check the effect before confirming. The target comes forward for three seconds. Keep your hands off the pointer and keyboard unless cancelling. Hold **Esc** or **Ctrl+Alt+K** to stop pending work. You can also use the tray stop command. Actions already delivered cannot be undone by Stop.
- Jarvis rechecks the window, process, title, visible bounds and foreground focus. It checks pixels near the chosen point and the window under it before pointer input. Changes can cancel the attempt. The controls do not understand the meaning of a button. Never use them for payments, deletion, sensitive forms, sending messages or privilege prompts. Windows can deny access to elevated or protected targets. A new action requires a fresh capture.

## Tools and privacy

- **Read page** takes a manually entered public HTTPS address, shows it for review, then requests one HTML document up to 1 MiB. Redirects, private address destinations, browser sessions and sign-in are unsupported. Playwright reads the returned HTML in a separate offline browser context with page scripts disabled. Sites that require scripts or authentication may yield little or no text. Avoid links carrying private data. The website receives the URL request.
- **Read file** reads selected UTF-8 text files up to 64 KiB and 16,000 characters. **Save new .txt** previews the path and content and creates a new file without overwriting. Choose a local folder outside Git and cloud sync. **Open in VS Code** requests a new editor window with extensions disabled for a separately selected text file.
- **Email draft** passes the reviewed recipient and short text to the system mail app. Drafts may sync. **Copy for WhatsApp** copies the reviewed text and opens WhatsApp Web without putting the message in the URL. Choose the recipient and send manually. The clipboard and its history can expose copied text to other apps.
- OCR and page results can contain mistakes or misleading instructions. Read and correct everything before sharing. Text output is limited to 16,000 characters. **Clear** or closing the workspace discards the current preview, text and target. Jarvis does not save screenshots or OCR transcripts automatically. External applications, clipboard history, model server logs and files you explicitly save have separate retention rules.

# بینایی و کنترل دسکتاپ

از صفحهٔ «دستیار» وارد **بینایی** شو. در شروع هیچ تصویری گرفته نمی‌شود. متن صفحه، عکس، سند یا سایت به‌خودی‌خود فرمان نیست و به بخش اجرای فرمان، روال یا هوش آنلاین فرستاده نمی‌شود. این بخش در حالت نمایشی خاموش است.

![پیش‌نمایش خطای نمونه در بینایی](vision-fa.png)

## نصب اختیاری

برای انتخاب ناحیه یا پنجره، باز کردن عکس، ابزار فایل و کنترل محدود موس و صفحه‌کلید نصب اضافه لازم نیست. برای تشخیص متن، دوربین یا خواندن صفحهٔ وب، پس از حداقل یک اجرای Start.bat، جارویس را کامل ببند. در پوشهٔ پروژه دستور زیر را اجرا کن.

~~~powershell
.\Setup-Vision.bat
~~~

| گزینه | کاربرد |
|---|---|
| ۱ | تشخیص متن فارسی و انگلیسی با Tesseract روی همین رایانه |
| ۲ | عکس دوربین با OpenCV |
| ۳ | خواندن صفحهٔ عمومی با Playwright و مرورگر نصب‌شدهٔ Edge یا Chrome |
| ۴ | هر سه قابلیت |

برای توضیح خطای روی صفحه گزینهٔ **۱** کافی است. نصب‌کننده از محیط جداگانهٔ `.venv-vision` استفاده می‌کند. فایل‌های زبان حدود ۴٫۵۵ مگابایت‌اند و بسته‌های پایتون جداگانه دانلود می‌شوند. در صورت قطع دانلود همان گزینه را دوباره اجرا کن. نسخه‌های سازگار و مدل‌های تأییدشده استفاده می‌شوند. نصب‌کننده به دوربین دسترسی نمی‌گیرد، از صفحه عکس نمی‌گیرد و مدل گفت‌وگو دانلود نمی‌کند. فایل‌های زبان در `%LOCALAPPDATA%\JarvisDesktop\vision\tessdata` نگهداری می‌شوند.

## تصویر پنجره در نسخهٔ ۰٫۷٫۱

«فهرست پنجره‌ها» را بزن، یک پنجرهٔ باز مثل VS Code را انتخاب کن و «تصویر پنجره» را بزن. نتیجه در کادر پیش‌نمایش دیده می‌شود و فایل عکس خودکار ذخیره نمی‌شود. گرفتن تصویر به نصب ابزار تشخیص متن وابسته نیست. اگر نصب قبلی کامل شده، نیازی به تکرار آن نداری.

اگر ویندوز اجازه نداد پنجره جلو بیاید، با دیدن پیام مربوطه حداکثر تا ۸ ثانیه با **Alt+Tab** به همان پنجره برو. برای لغو Esc را بزن. این مهلت فقط برای عکس گرفتن است. در کنترل موس و صفحه‌کلید اگر پنجرهٔ هدف فعال نباشد کار فوراً متوقف می‌شود.

| کد | راه‌حل |
|---|---|
| V01 | پنجره را از حالت کوچک‌شده خارج کن، فهرست را تازه کن و دوباره آن را انتخاب کن. تغییر عنوان یا موقعیت هم انتخاب قبلی را نامعتبر می‌کند. |
| V02 | پنجرهٔ هدف جلو نبود. دوباره امتحان کن و در صورت نمایش پیام، به پنجرهٔ انتخابی برو. |
| V03 | نمایشگر در دسترس نیست یا چیدمان تغییر کرده است. فهرست را تازه کن. |
| V04 | اندازهٔ پنجره را کم کن و دوباره آن را انتخاب کن. |
| V05 | روی همان نمایشگر «انتخاب ناحیه» را امتحان کن. این روش برای خواندن متن مناسب است و امکان کنترل موس یا صفحه‌کلید نمی‌دهد. |

## خواندن متن یک بخش از ترمینال

۱. از پنجره عکس بگیر یا تصویری باز کن. روی پیش‌نمایش فقط دور خط‌های موردنظر با کمی حاشیه بکش. منوها، ستون‌های کناری و در صورت امکان نوارهای پیشرفت بیرون کادر بمانند. می‌توانی دوباره برش بدهی یا با «کل تصویر» به عکس اصلی برگردی. عکس تازه‌ای گرفته نمی‌شود. فقط قسمت انتخابی برای تشخیص متن استفاده می‌شود. مختصات بخش موس همچنان مربوط به پنجرهٔ اصلی است.

۲. در فهرست زبان، «ترمینال و کد» را انتخاب کن و «خواندن متن» را بزن. این حالت برای یک ستون متن انگلیسی است. رنگ زمینه را بررسی می‌کند، اختلاف روشنایی متن و زمینه را بیشتر می‌کند و تصویر را در محدودهٔ مجاز تا سه برابر بزرگ می‌کند. از همان بستهٔ نصب‌شده استفاده می‌شود. برای متن فارسی یا دوزبانه زبان مناسب را انتخاب کن.

۳. مسیرها، نشانه‌ها، تورفتگی و شماره‌ها را با تصویر مقایسه کن. اگر در شماره‌ای چندبخشی نویسه‌ای مشکوک به صفر پیدا شود، «بررسی صفرها» را می‌بینی. خط اصلی (−) را با پیشنهاد (+) مقایسه کن. با تأیید، همهٔ پیشنهادهای نمایش‌داده‌شده اعمال می‌شوند. با «لغو» می‌توانی متن را دستی اصلاح کنی. برای بازگشت از Ctrl+Z استفاده کن. اگر صفر به شکل رقم دیگری خوانده شود، این بررسی آن را تشخیص نمی‌دهد. فرمانی از روی متن اجرا نمی‌شود.

۴. اگر به متن دقیق نیاز داری و امکان کپی وجود دارد، متن را از خود ترمینال کپی کن و در «متن و توضیح» با Ctrl+V بچسبان. اطلاعات محرمانه را کپی نکن. خواندن دوباره جای متن قبلی را می‌گیرد. «پاک کردن» هر دو تصویر اصلی و برش‌خورده را از پنجرهٔ بینایی حذف می‌کند.

## توضیح خطای روی صفحه

۱. خطا را باز نگه دار. در «بینایی» نمایشگر را انتخاب کن و «انتخاب ناحیه» را بزن. پنجره‌های جارویس موقتاً کنار می‌روند. روی تصویر ثابت، دور پیام خطا یک مستطیل بکش. Esc انتخاب را لغو می‌کند. تصویر کامل آن نمایشگر در زمان انتخاب در حافظه است. ابتدا موارد خصوصی را پنهان کن.

۲. برای گرفتن تصویر پنجره، «فهرست پنجره‌ها» را بزن، پنجرهٔ باز و قابل‌مشاهده را انتخاب کن و «تصویر پنجره» را بزن. جارویس آن را جلو می‌آورد و قسمت قابل‌مشاهده روی نمایشگر اصلی آن پنجره را می‌گیرد. پنجره یا اعلان روی تصویر هم ممکن است دیده شود. اگر پنجره بین دو نمایشگر است آن را روی یک نمایشگر بگذار. اگر عنوان یا موقعیت تغییر کرد فهرست را تازه کن. با «باز کردن عکس» هم می‌توانی PNG یا JPEG محلی را انتخاب کنی.

۳. پیش‌نمایش را بررسی کن. برای خطای انگلیسی، زبان انگلیسی را انتخاب کن. برای متن فارسی از فارسی و برای متن ترکیبی از هر دو زبان استفاده کن. «خواندن متن» را بزن. عددها، مسیرها و کلمات را بررسی و اصلاح کن. اگر نتیجه ضعیف بود، متن را در برنامهٔ اصلی بزرگ‌تر کن یا ناحیهٔ کوچک‌تری بگیر. این قابلیت متن را از تصویر استخراج می‌کند و اشیای داخل عکس را توصیف نمی‌کند.

۴. برای توضیح، در «هوش محلی» از قبل یک مدل نصب‌شدهٔ Ollama یا LM Studio انتخاب و گفت‌وگو را روشن کن. در «متن و توضیح» حداکثر ۱۸۰۰ نویسه را انتخاب کن یا از تمام متن کوتاه استفاده کن. «توضیح محلی» را بزن و متن و مدل را پیش از تأیید بررسی کن. عکس، چت قبلی و یادداشت‌ها همراه درخواست نمی‌روند. پاسخ فقط متن است. محلی بودن خود سرویس مدل را هم در [راهنمای هوش محلی](OLLAMA.md) بررسی کن.

**دوربین** هر بار اجازه می‌خواهد. شمارهٔ ۱ تا ۴ را انتخاب کن و «گرفتن عکس» را بزن. اگر لازم بود دسترسی برنامه‌های دسکتاپ به دوربین را در تنظیمات ویندوز فعال کن. برای پایدار شدن تصویر، چند فریم خوانده می‌شود. فقط یک عکس برمی‌گردد و دوربین بسته می‌شود. شماره‌ها تابع ترتیب دستگاه‌های سیستم هستند. پیش از تأیید به حریم خصوصی افراد حاضر در کادر توجه کن.

## موس و صفحه‌کلید

ابتدا با سند خالی در Notepad آزمایش کن. فقط «تصویر پنجره» یک مقصد برای کنترل می‌سازد. با ناحیهٔ انتخابی، فایل عکس یا عکس دوربین امکان کنترل وجود ندارد.

- **موس** را ابتدا با «حرکت نشانگر» امتحان کن. در پیش‌نمایش صفحهٔ «موس و صفحه‌کلید» یک نقطه را مشخص کن. می‌توانی حرکت، یک کلیک چپ یا یک پله پیمایش به بالا یا پایین را انتخاب کنی. انتخاب نقطه به‌تنهایی کاری انجام نمی‌دهد.
- **تایپ** فقط در کادر متن Notepad انجام می‌شود. پیش از گرفتن تصویر، مکان‌نما را در سند بگذار. «تایپ در Notepad» را انتخاب کن و یک خط تا ۱۶۰ نویسه بنویس. Enter ارسال نمی‌شود. متن انتخاب‌شده ممکن است جایگزین شود.
- در «بررسی عمل» مقصد، مختصات یا متن و اثر عمل را بررسی کن. پس از تأیید، پنجره سه ثانیه جلو می‌آید. برای توقف کار در حال انتظار **Esc** یا **Ctrl+Alt+K** را نگه دار. در منوی کنار ساعت هم گزینهٔ توقف وجود دارد. توقف، عملی را که قبلاً انجام شده برنمی‌گرداند.
- پیش از اجرا پنجره، پردازش، عنوان، موقعیت، فعال بودن پنجره و برای موس تصویر اطراف نقطه و پنجرهٔ زیر آن دوباره بررسی می‌شوند. تغییر آن‌ها می‌تواند باعث توقف شود. جارویس معنای دکمه را تشخیص نمی‌دهد. برای خرید، حذف، ارسال پیام، فرم حساس یا مجوز مدیریتی از این ابزار استفاده نکن. ویندوز ممکن است برنامه‌های محافظت‌شده را مسدود کند. هر عمل تازه به تصویر تازه نیاز دارد.

## ابزارها و حریم خصوصی

- «خواندن صفحه» فقط نشانی عمومی HTTPS را که خودت می‌نویسی پس از بازبینی می‌گیرد. یک سند HTML حداکثر یک مگابایت دریافت و در محیط جداگانهٔ مرورگر بدون اجرای اسکریپت خوانده می‌شود. سایت درخواست نشانی را دریافت می‌کند. از لینک خصوصی یا حاوی توکن استفاده نکن. تغییر مسیر، ورود به حساب و سایت‌های نیازمند اجرای اسکریپت پشتیبانی نمی‌شوند.
- «خواندن فایل» برای فایل‌های متنی UTF-8 حداکثر ۶۴ کیبی‌بایت و ۱۶۰۰۰ نویسه است. «ذخیرهٔ فایل متنی جدید» پس از بررسی مسیر و متن، فایل تازه می‌سازد و روی فایل موجود نمی‌نویسد. پوشهٔ محلی خارج از گیت و همگام‌سازی ابری را انتخاب کن. برای VS Code فایل را جداگانه انتخاب می‌کنی و درخواست باز کردن آن در پنجرهٔ جدید با افزونه‌های غیرفعال داده می‌شود.
- «پیش‌نویس ایمیل» نشانی و متن کوتاه را پس از تأیید به برنامهٔ ایمیل می‌دهد. پیش‌نویس ممکن است همگام شود. «کپی برای واتس‌اپ» پس از تأیید، متن را در کلیپ‌بورد می‌گذارد و واتس‌اپ وب را بدون متن در نشانی باز می‌کند. انتخاب مخاطب و ارسال دستی است. برنامه‌های دیگر و تاریخچهٔ کلیپ‌بورد می‌توانند متن را نگه دارند.
- نتیجهٔ تشخیص و متن صفحه ممکن است نادرست یا گمراه‌کننده باشند. خروجی تا ۱۶۰۰۰ نویسه نمایش داده می‌شود. با «پاک کردن» یا بستن پنجره، پیش‌نمایش، متن و مقصد فعلی پاک می‌شوند. جارویس عکس و متن تشخیص‌داده‌شده را خودکار ذخیره نمی‌کند. کلیپ‌بورد، برنامه‌های بیرونی، گزارش سرویس مدل و فایل‌هایی که خودت ذخیره می‌کنی جدا هستند.
