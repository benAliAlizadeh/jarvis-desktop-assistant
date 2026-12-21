# Local command packs

## Try one

1. Open **Settings → Plugins**, choose **Clock** and check **Local clock**. Select **Apply access** and confirm. New packs always start disabled.
2. Select a command and click **Use in assistant**. Read the draft and press Enter. You can also type **plugin time** directly. Voice transcription requires review before running a plugin command.
3. Select **Device** and grant only **Battery status**. Try **plugin battery** and **plugin free memory**. The second command remains blocked until you grant Available RAM. A desktop without a battery can report that the reading is unavailable.
4. Use **Disable** to revoke all grants immediately. To revoke just one, clear its checkbox and apply. A change in the checkboxes takes effect only after **Apply access**. The command list shows the current saved permissions.

![Device plugin and two permissions](plugins.png)

## Import a plugin

Select **Import JSON** and choose [example-plugin.json](example-plugin.json). Check the ID, version and permissions. Select **Show text**, apply and try **plugin take a break**. The command **plugin python docs** requires a separate browser grant and a fresh confirmation showing the destination every time. A browser can contact external sites and follow redirects. Review the destination first.

Jarvis keeps a copy of imported packs and their grants in **%LOCALAPPDATA%\JarvisDesktop\plugins.sqlite3**. Editing the original JSON file has no effect. To update a pack, keep its ID and import a higher three-part version. The new version starts disabled. **Remove** deletes an imported pack and its grants. Bundled packs can be disabled. Restoring a profile backup leaves this separate store unchanged.

## Build a pack

Start with the example. Save a UTF-8 JSON object up to 16 KiB with these fields.

| Field | Accepted value |
|---|---|
| api | Integer 1 |
| id | Lowercase dotted ID beginning with a letter, up to 48 characters. The jarvis. prefix is reserved |
| name | Display name up to 36 characters |
| version | Three decimal components such as 1.2.0, each up to five digits, no leading zeros |
| permissions | Unique names, exactly the permissions needed by the commands |
| commands | 1–12 entries. Each has an action and 1–6 phrases of up to 48 characters. Only link and text require a value |

| Action | Permission | Result |
|---|---|---|
| time, date | clock.read | Local 24-hour time or Gregorian date |
| battery | battery.read | Charge level and power source when available |
| memory | memory.read | Available system memory in GiB |
| text | text.show | A fixed line of at most 100 characters, subject to normal local speech settings |
| link | browser.open | Review an HTTPS address up to 200 characters before opening. Use a lowercase domain and a simple path without credentials, ports, query or fragment |

Write phrases without the **plugin** or **افزونه** prefix. Use words, digits, spaces and hyphens. Repeated phrases after normalization are rejected. Two granted commands cannot share the same phrase. Exact existing shortcuts, app names and routines retain priority. Hover over a command to see its alternative phrases.

The host interprets a fixed set of actions. There is no shell, Python entry point, arbitrary file access, background hook, AI tool or routine step. Unknown formats and unsupported actions are rejected. At most 32 packs including bundled ones are supported. Keep personal packs outside the source tree.

---

# افزونه‌های محلی

## اولین فرمان

۱. در «تنظیمات» بخش «افزونه‌ها»، «ساعت و تاریخ» را انتخاب کن. تیک «ساعت دستگاه» را بزن، «اعمال دسترسی» را انتخاب و تأیید کن. هر افزونه در شروع خاموش است.

۲. یک فرمان را انتخاب کن و «انتقال به دستیار» را بزن. متن را ببین و Enter بزن. می‌توانی مستقیماً بنویسی «افزونه ساعت» یا «افزونه تاریخ». فرمان صوتی افزونه هم پیش از اجرا نیاز به بررسی دارد.

۳. در «وضعیت دستگاه» فقط مجوز باتری را بده. «افزونه باتری» را امتحان کن. «افزونه رم آزاد» تا وقتی مجوز جداگانه‌اش را ندهی اجرا نمی‌شود. اگر دستگاه باتری نداشته باشد، برنامه در دسترس نبودن این مقدار را گزارش می‌کند.

۴. «غیرفعال کردن» همهٔ مجوزهای همین افزونه را فوراً لغو می‌کند. برای لغو یک مورد، تیک آن را بردار و «اعمال دسترسی» را بزن. فهرست فرمان‌ها وضعیت ذخیره‌شده را نشان می‌دهد.

![افزونهٔ وضعیت دستگاه و دسترسی‌های جداگانه](plugins-fa.png)

## نصب و ساخت افزونه

با «افزودن از فایل»، [نمونهٔ آماده](example-plugin.json) را انتخاب کن. شناسه، نسخه و مجوزها را بررسی کن. با مجوز «نمایش متن» بنویس «افزونه استراحت». برای «افزونه راهنمای پایتون» مجوز مرورگر هم لازم است. هر بار نشانی را قبل از باز شدن تأیید می‌کنی. مرورگر می‌تواند به سایت‌های بیرونی متصل شود یا به نشانی دیگری برود.

فایل نمونه را بیرون پوشهٔ پروژه کپی کن. قالب JSON با کدگذاری UTF-8 و حداکثر حجم ۱۶ کیبی‌بایت است. شمارهٔ API برابر ۱ و نسخه سه‌بخشی است. شناسه باید با حرف کوچک انگلیسی شروع شود و چند بخش جداشده با نقطه داشته باشد. نام‌های دارای پیشوند jarvis. رزرو هستند. برای هر افزونه ۱ تا ۱۲ فرمان و برای هر فرمان ۱ تا ۶ عبارت بدون پیشوند «افزونه» بنویس. جدول بالا نام دقیق عملیات و مجوزهای مجاز را نشان می‌دهد.

افزونه فقط به ساعت، تاریخ میلادی، وضعیت باتری، مقدار رم در دسترس، نمایش متن ثابت و باز کردن لینک HTTPS با تأیید کاربر دسترسی دارد. برای هر عملیات باید مجوز متناظر را بدهی. اجرای اسکریپت، فرمان سیستم، کار در پس‌زمینه یا فراخوانی از روال و مدل ممکن نیست. در تداخل عبارت‌ها، میانبرها، نام برنامه‌های شناخته‌شده و روال‌های قبلی اولویت دارند.

جارویس یک کپی از افزونه و مجوزهایش را در بانک plugins.sqlite3 کنار پروفایل ویندوز نگه می‌دارد. برای تغییر افزونه باید نسخهٔ بالاتر را با همان شناسه دوباره وارد کنی. مجوزها بعد از ارتقا پاک می‌شوند. «حذف» برای افزونه‌های واردشده در دسترس است. بازیابی پشتیبان پروفایل، بانک افزونه‌ها را تغییر نمی‌دهد.
