# Jarvis Desktop Assistant

**A bilingual Windows launcher with local reminders, notes and routines.** Type a short English or Persian command to launch an app, find a video or draft a reminder. Your profile stays in SQLite on your computer.

[Quick start](#quick-start) · [Commands](#try-a-command) · [Reminders](#reminders) · [Privacy](#memory-and-privacy) · [راهنمای فارسی](README.fa.md)

![English desktop assistant with a reminder command in the input bar](docs/desktop.png)

**0.3.0 preview** · Windows x64 · Python 3.12 recommended · PySide6 · English LTR and Persian RTL

The text parser runs offline without an account, subscription or AI model. Search and web destinations use your browser. Voice and model-based command understanding are planned. The optional [Ollama inventory check](docs/OLLAMA.md) is separate from the assistant.

## Quick start

1. Install [Python for Windows](https://www.python.org/downloads/windows/) with pip and the Python launcher. Use Python 3.12 x64 for the recommended setup.
2. Clone **jarvis-desktop-assistant** or extract the repository ZIP into a writable directory.
3. Open **Start.bat**. The first run downloads pinned packages into a private environment. Select English (the default) or فارسی. To switch later, choose **Settings → Language**, save, then quit and reopen the app.
4. Wait for indexing, enter a command and press Enter. If an app is missing, use **Shortcuts** to add a trusted executable or folder.

For a simulated run from PowerShell without a persistent profile:

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
~~~

Omit the demo flag for real launches. To inspect a command without Qt, personal settings or installed apps:

~~~powershell
py -3.12 main.py --plan "open youtube"
~~~

## Try a command

Both command languages work regardless of interface language. The parser accepts supported phrases and a few Finglish patterns.

| English | فارسی | Result |
|---|---|---|
| Open YouTube | یوتیوب رو باز کن | Try the recognized app, then the website |
| Search YouTube for Python | توی یوتیوب پایتون پیدا کن | Search within YouTube |
| When I say music, open Spotify | هر وقت گفتم موزیک، اسپاتیفای رو باز کن | Save an alias after review |
| System status | وضعیت سیستم | Show CPU and RAM |
| Volume down | صدا رو کم کن | Lower volume with permission |
| Remind me in 15 minutes to stretch | ۱۵ دقیقه دیگه یادم بنداز کمی راه برم | Draft a one-time reminder |
| Remind me daily at 09:00 to read | هر روز ساعت ۹ صبح یادم بنداز کتاب بخونم | Draft a recurring reminder |
| Show reminders | یادآورها | Open the inbox |

Unknown targets require approval before a web search. You can choose Chrome with system fallback or the Windows default browser and select Google, Bing or DuckDuckGo.

## Reminders

Open **Memory → Reminders**, use **New reminder**, or type a command. If the hour is ambiguous, Jarvis asks for AM or PM. Check the local date, time, title and recurrence, then click **Add reminder**. A draft alone never schedules anything.

![Memory tab with a weekly, daily and one-time reminder](docs/reminders.png)

- Choose once, daily or weekly. Dates follow the computer's local wall clock. Select a reminder to edit or delete it.
- While Jarvis runs, it checks about every ten seconds. Windows may suppress tray messages. The in-app inbox retains pending reminders until you acknowledge or snooze them.
- **Done** clears a one-time reminder or acknowledges a recurring occurrence. **Snooze** delays the alert by ten minutes.
- Closing the app or turning off the PC pauses delivery. Missed reminders appear at the next launch. Multiple missed occurrences of the same reminder collapse into one. Reminders never launch programs.
- The floating ring and tray mode keep Jarvis running. Use the close button or tray exit action to quit.

## Routines and Windows controls

Open **Routines**, type a name like **work mode** and enter one instruction per line:

~~~text
Open Gmail
wait 2
Open YouTube
~~~

Save the routine, type its name in Assistant and review the destinations. Up to 20 lines and 1–60 seconds per wait are supported. Dispatch errors stop the remaining steps. Stopping prevents future steps and leaves already opened apps alone.

![Routine editor and session results](docs/routines.png)

Press **Esc** in the app, use the stop button or stop from the tray. **Windows** offers optional global shortcuts for showing Jarvis (**Ctrl+Alt+J**) and stopping a routine (**Ctrl+Alt+K**). Sign-in launch and system controls are also opt-in. Disable sign-in launch before moving the folder.

Closing a matched window and shutting down the PC require separate confirmations and are excluded from routines. Existing windows are matched by executable path where possible. Store apps, browser shortcuts and multi-window apps have limitations. Changes in Start menu folders trigger a refresh.

## Memory and privacy

| Memory tab | What is stored |
|---|---|
| Reminders | Local schedule, pending state and snooze time |
| Notes | Private text notes that you can edit or delete |
| History | Optional names of launched apps, recognized sites and completed named routines. No raw search queries or executable paths |
| Backups | Manual SQLite snapshots of profile data |

History and habit suggestions are **off by default**. Click **Apply** to change them. Choose 1, 7, 30 or 90 days of retention. Expired entries are pruned on startup and hourly. Turning recording off pauses collection. **Clear history** deletes past entries. The view shows the latest 300 entries. Suggestions appear after three matching launches and only fill the command bar.

The local database is at **%LOCALAPPDATA%\JarvisDesktop\memory.sqlite3**. It is unencrypted. Never put secrets in notes, URLs, aliases or routines. Store backups outside the repository and restore only trusted files. Restore replaces profile data, keeps the current language and local permission and recording choices, and closes the app. Previous backups can retain deleted data.

## Upgrade from 0.2.0

Exit Jarvis first. From a clean 0.2.0 project root with the patch in the same directory, use [Git for Windows](https://git-scm.com/download/win):

~~~powershell
git apply --check Jarvis-0.2.0-to-0.3.0.patch
git apply Jarvis-0.2.0-to-0.3.0.patch
.\Start.bat
~~~

Alternatively use **Apply-Patch.bat** with the same patch once. The updater stages changes and backs up the old source. Apply only trusted patches. The first normal launch saves a **jarvis-before-v2-*.sqlite3** snapshot before migrating the 0.2.0 profile. Keep that snapshot for rollback. [Upgrade and release notes](docs/RELEASE.md)

[Changelog](CHANGELOG.md) · [Roadmap](Jarvis-Plan.html) · [Contributing](CONTRIBUTING.md) · [Windows tests](docs/TESTING.md) · [Security](SECURITY.md)

## راهنمای فارسی

جارویس یک دستیار دسکتاپ ویندوز با رابط فارسی و انگلیسی است. برای شروع فایل Start.bat را اجرا و زبان فارسی را انتخاب کن. دستورها در هر دو زبان کار می‌کنند. برای یادآور بنویس «ساعت ۸ شب یادم بنداز تماس بگیرم»، زمان را بررسی کن و ثبت را بزن. تاریخچه و پیشنهاد عادت‌ها اختیاری هستند.

[راهنمای کامل فارسی، حافظه و پشتیبان‌گیری](README.fa.md)

This independent project has no selected project license yet. Third-party dependencies retain their own licenses.
