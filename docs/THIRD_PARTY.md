# Third-party components in the Windows builds

The desktop ships the following components as separate files. The Windows build lock in packaging/windows/runtime.json records the exact upstream binary URLs and SHA-256 values. The packaging process selects files without editing the library binaries. The CPython runtime omits development headers, Tcl/Tk, tests and preinstalled site packages. The embedded ensurepip wheel is retained for optional environments.

| Component | Notices and source |
| --- | --- |
| CPython 3.12.16, python-build-standalone 20261215 | See runtime/LICENSE.txt including PSF and third-party terms. [CPython](https://github.com/python/cpython/tree/v3.12.16) · [Runtime release](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) · pip 26.3.1 includes its notices in the wheel under runtime/Lib/ensurepip/_bundled |
| PySide6 Essentials and Shiboken6 6.12.1 | Selected under LGPL v3. [Qt for Python source](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.12.1) · [Release files](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1/) |
| Qt 6.12.1 Core, GUI, Widgets, Network and selected plugins | Selected under LGPL v3. [Qt Base source](https://github.com/qt/qtbase/tree/v6.12.1) · [Qt Image Formats source](https://github.com/qt/qtimageformats/tree/v6.12.1) · [Component notices](../packaging/licenses/Qt-notices.txt) |
| psutil 7.2.2 | BSD 3-Clause. See runtime/Lib/site-packages/psutil-7.2.2.dist-info/LICENSE and [psutil](https://github.com/giampaolo/psutil/tree/release-7.2.2) |
| Microsoft Visual C++ runtime files | Microsoft runtime DLLs accompanying the upstream Windows distributions. [Redistributable information](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |
| Installer and launcher | [NSIS notices](../packaging/licenses/NSIS-notices.txt) for the installer, including third-party components. [MinGW-w64](https://www.mingw-w64.org/) runtime and [GCC runtime exception](https://www.gnu.org/licenses/gcc-exception-3.1.html) for the launcher. |

[GNU LGPL v3](../packaging/licenses/LGPL-3.0.txt) and [GNU GPL v3](../packaging/licenses/GPL-3.0.txt) are included. Qt and its Python bindings remain dynamically loaded and replaceable under runtime/Lib/site-packages. Users may modify or replace those libraries and reverse engineer the application for debugging such modifications. Keep the license texts and provide access to corresponding sources for the exact binaries when redistributing. Portions of this software are copyright © 1996–2026 The FreeType Project (www.freetype.org). All rights reserved.

[Voice](VOICE.md), [vision](VISION.md), [Ollama](OLLAMA.md) and other optional downloads have separate terms. No model weights are bundled. The optional openWakeWord pretrained models offered by setup are CC BY-NC-SA 4.0 for non-commercial use. These notices concern dependencies. No license for the application's own source is chosen here.

# وابستگی‌های نسخهٔ ویندوز

جدول بالا نسخه، منبع و مسیر مجوزهای پایتون، Qt، رابط پایتون، psutil و ابزار ساخت و نصب را نشان می‌دهد. کتابخانه‌های Qt به‌صورت پویا بارگذاری می‌شوند و امکان تعویض آن‌ها و بررسی برنامه برای اشکال‌زدایی تغییرات وجود دارد. متن مجوزها در پوشهٔ packaging/licenses قرار دارد. هنگام بازنشر، متن مجوزها را نگه دار و دسترسی به سورس متناظر کتابخانه‌ها را مطابق شرایط آن‌ها فراهم کن.

مدل‌های صوتی، بینایی و گفت‌وگو داخل بسته نیستند و مجوز مستقل دارند. مدل‌های آمادهٔ اختیاری openWakeWord در نصب صدا برای استفادهٔ غیرتجاری عرضه شده‌اند. این فهرست مجوز کد خود پروژه را تعیین نمی‌کند.
