# Jarvis 1.0.0 for Windows x64

## Choose one way to run Jarvis

| Distribution | Start | Updates |
| --- | --- | --- |
| Installer | Run **JarvisSetup-1.0.0-x64.exe** and open **Jarvis 1.0.0** in Start | Install another version side by side |
| Portable | Extract **Jarvis-1.0.0-win-x64.zip** completely into a short local path and open **Jarvis.exe** | Extract the new version to another empty directory |
| Git checkout | Run **Start.bat** in the project directory | Follow the [source patch guide](RELEASE.md) |

The installer and portable ZIP include Python 3.12, Qt and psutil for Windows x64. The desktop starts offline without a separate Python installation. Keep Jarvis.exe, app and runtime together. The ZIP is portable software, with settings stored under the Windows user profile. The GitHub source ZIP contains source code and requires the development setup.

These builds are unsigned. Check the origin of the files before running them. Compare the output below with **Jarvis-1.0.0-SHA256SUMS.txt** from a trusted release. A checksum detects changed bytes and does not establish publisher identity. Keep Windows security protections enabled.

~~~powershell
Get-FileHash .\JarvisSetup-1.0.0-x64.exe -Algorithm SHA256
Get-FileHash .\Jarvis-1.0.0-win-x64.zip -Algorithm SHA256
~~~

## First run and optional tools

On a fresh profile, select English or فارسی, wait for app indexing and try **open calculator**. On an existing profile, look in the tray if the saved start view is hidden. Exit all copies before switching. Use **Settings → General** to select the current copy for launch at sign-in.

The installer writes to %LOCALAPPDATA%\Programs\JarvisDesktop\1.0.0 for the current user. Open that folder in Explorer to access the helpers. In the portable edition, they are next to Jarvis.exe.

- Close Jarvis and run **Setup-Voice.bat** or **Setup-Vision.bat** only for the optional features you want. Package downloads need a network connection. The first setup in a new location creates separate environments under %LOCALAPPDATA%\JarvisDesktop\workers. Moving the folder can require setup again. Previously downloaded models are checked and reused. Existing source environments stay in the checkout.
- Ollama and LM Studio are separate installations. Existing local services work with all editions. **Check-Ollama.bat** checks the model list. **Download-Ollama.bat** is optional. No AI service, model, microphone, camera, sign-in task or browser is started by the installer.
- If the launcher fails, keep the package together and check it from the package directory with the following PowerShell commands. The self-test renders a demo window using an in-memory database. Exit code 0 means this check passed. The second command shows diagnostic output in the console.

~~~powershell
(Start-Process -FilePath .\Jarvis.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
.\runtime\python.exe -I -B -X utf8 .\app\entry.py --self-test
~~~

## Upgrade, rollback and removal

Exit Jarvis from the tray. Back up the profile before a version change. Install the new version, test it and keep the previous folder until satisfied. To return, exit the new copy and launch the old one. If necessary, select the preferred copy again for sign-in. Source rollback from 1.0.0 to 0.9.0 uses the [original patch](RELEASE.md). Both versions use the same profile schema.

Uninstall a specific version in **Settings → Apps → Installed apps**. For a portable copy, disable its sign-in setting before removing the extracted folder. The installer refuses an occupied version directory. If reinstalling the same version, uninstall it first and move any files you added out of that version folder. Uninstall keeps %LOCALAPPDATA%\JarvisDesktop, including memory, settings, backups, plugins, downloads, worker environments and models. Other copies share those files. Removing the program does not erase personal data.

## Build from the verified source checkout

1. Use 64-bit Python 3.12, a MinGW-w64 toolchain with x64 gcc and windres on PATH, and NSIS 3 with Unicode, MUI2 and the System plugin. Build from a short writable directory. On Linux use x86_64-w64-mingw32-gcc, x86_64-w64-mingw32-windres and makensis. The app targets x64. NSIS can use its Unicode x86 bootstrap on x64 systems when the AMD64 stub is unavailable.
2. Run **Build-Release.bat** on Windows or **python -m tools.build_windows** from the project root. The builder checks RELEASE.json and verifies the four input archives against packaging/windows/runtime.json. First build downloads about 104 MB to build/cache. Rebuild with **python -m tools.build_windows --offline** after caching. No user profile is copied. Build output and cache are ignored by Git.
3. Review the ZIP, installer and SHA-256 list in dist. Review the [dependency notices](THIRD_PARTY.md), provide corresponding dependency sources as required and decide on a project license before distributing. Sign final binaries with your own certificate if available and regenerate checksums after any signing or repacking.
4. Run **Build and test Windows packages** manually in GitHub Actions. It runs unit tests, builds, exercises the packages and attaches artifacts for review. It has read-only repository access and never publishes a release. The PowerShell script in tools/test_windows_release.ps1 is for a disposable test account only. It installs and removes the app, changes a test sign-in value and leaves temporary fixtures. It checks duplicate installation, reinstall, preservation of sample files and the portable fallback. A placeholder directory represents a second version in that test.

## Native release checklist

- On a clean Windows 10 or 11 x64 VM without Python, disconnect the network, run both self-tests and open the normal UI. Test English and Persian, a typed command, tray exit and relaunch.
- Test a real previous version and a profile backup. Verify notes, shortcuts and start-at-sign-in after upgrading and after returning to the earlier copy. Verify uninstall while closed, then reinstall. Confirm an unrelated file and the profile survive.
- Reconnect for optional setup. Check microphone and playback, OCR, Ollama and the remaining [device tests](TESTING.md). Record OS build, release checksums and observed results before publishing. A successful cross-build alone leaves these checks open.

# راهنمای ویندوز ۶۴ بیتی

برای نصب، **JarvisSetup-1.0.0-x64.exe** را اجرا کن و از منوی شروع **Jarvis 1.0.0** را باز کن. برای اجرای قابل‌حمل، بستهٔ ZIP را در یک مسیر کوتاه کامل استخراج کن و **Jarvis.exe** را کنار پوشه‌های app و runtime نگه دار. این دو روش به نصب جداگانهٔ پایتون نیاز ندارند. اگر از سورس استفاده می‌کنی همان روش **Apply-Patch.bat** و **Start.bat** را ادامه بده.

فایل‌ها امضای دیجیتال ندارند. منبع فایل‌ها را بررسی کن و با دستورهای بالای صفحه مقدار SHA-256 را با فهرست معتبر مقایسه کن. برای آزمایش، دستور بخش First run را در پوشهٔ برنامه اجرا کن. کد صفر به معنی موفقیت آزمون رابط است. برای آزمایش دستی زبان فارسی را انتخاب کن و بنویس «ماشین حساب رو باز کن».

مسیر نصب برای کاربر فعلی %LOCALAPPDATA%\Programs\JarvisDesktop\1.0.0 است. در همین پوشه و در نسخهٔ قابل‌حمل کنار فایل اجرایی، ابزارهای نصب صدا و بینایی و بررسی Ollama را پیدا می‌کنی. برنامه را ببند و فقط برای امکانات مورد نیاز **Setup-Voice.bat** و **Setup-Vision.bat** را اجرا کن. بسته‌های جانبی هر مسیر جدا نصب می‌شوند و به اینترنت نیاز دارند. مدل‌های سالم قبلی دوباره استفاده می‌شوند. محیط‌های قبلی سورس دست‌نخورده می‌مانند.

برای ارتقا ابتدا از حافظه پشتیبان بگیر و برنامه را از کنار ساعت کامل ببند. نسخهٔ جدید در پوشهٔ خودش نصب می‌شود. برای بازگشت، نسخهٔ جدید را ببند و قبلی را باز کن. اجرای هنگام ورود را در نسخهٔ دلخواه فعال کن. برای حذف از بخش برنامه‌های نصب‌شدهٔ ویندوز همان نسخه را انتخاب کن. برای نصب مجدد همان نسخه، پس از حذف، فایل‌های شخصی باقی‌مانده در مسیر نصب را جابه‌جا کن. برای نسخهٔ قابل‌حمل ابتدا اجرای خودکار را خاموش کن. حافظه، تنظیمات، مدل‌ها، محیط‌های جانبی و پشتیبان‌ها در %LOCALAPPDATA%\JarvisDesktop میان نسخه‌ها مشترک‌اند و پس از حذف باقی می‌مانند.

برای ساخت مجدد از سورس، پیش‌نیازهای بخش Build را نصب و **Build-Release.bat** را اجرا کن. خروجی در پوشهٔ dist است. گردش کار دستی گیت‌هاب آزمون‌ها را اجرا می‌کند و فایل‌ها را برای بازبینی تحویل می‌دهد. انتشار خودکار انجام نمی‌شود. پیش از انتشار عمومی، نصب و حذف روی ویندوز تمیز، ارتقا و بازگشت به نسخهٔ واقعی قبلی، صدا و دستگاه‌ها را جداگانه آزمایش کن.

## v2rayN system proxy

With the v2rayN WPF main window open, say “set proxy”, “clear proxy”, «پروکسی رو ست کن» or «پروکسی رو پاک کن». Quick voice actions apply the named setting directly when Windows controls are enabled and launch confirmation is off. Otherwise, approve the named change. Jarvis selects the matching English or Persian entry in the client’s own system proxy control. The control must be accessible to Jarvis at its existing privilege level. TUN mode has a separate switch in v2rayN.
