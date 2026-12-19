# Jarvis Desktop · Persian Windows Assistant

[راهنمای فارسی](README.fa.md) · [Commands](#try-a-command) · [Ollama setup](docs/OLLAMA.md) · [Roadmap](Jarvis-Plan.html) · [Changelog](CHANGELOG.md)

**A local-first Windows app launcher and routine builder for Persian speakers.** Type a short command in Persian, supported English or Finglish patterns to launch apps, open websites, search YouTube, or run a sequence with pauses. The interface is in Persian (RTL).

**دستیار فارسی ویندوز** برای اجرای برنامه‌ها، تعریف میانبر، جست‌وجوی وب و خودکارسازی کارهای روزمره با پایتون.

![Jarvis Desktop 0.2.0 in demo mode with a Persian YouTube search](docs/desktop.png)

**0.2.0 · Early preview** · Windows x64 · Python 3.12 recommended · PySide6 · SQLite

Local commands work offline after setup. No subscription, AI model, microphone, telemetry or account is required. Searches and web destinations use the browser and its active profile. Voice and model-based command understanding are planned.

## Quick start

1. Install [64-bit Python for Windows](https://www.python.org/downloads/windows/) with pip and the Python launcher.
2. Download the repository ZIP and extract it, or clone the repository. Open the directory containing VERSION.
3. Double-click **Start.bat**. The first run downloads the pinned dependencies into a local virtual environment. No administrator rights are needed.
4. Wait for Start menu indexing. Type a command and press Enter. For a missing application, use **میانبرها** to register a trusted executable or folder.

Prefer PowerShell? Run these commands in the extracted folder. The demo uses a temporary profile and simulates launches.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
~~~

Remove the demo flag to use real actions. To inspect a single command without loading Qt, a personal profile or the installed app index, run:

~~~powershell
py -3.12 main.py --plan "open youtube"
~~~

## Try a command

| Persian | Alternative | Result |
|---|---|---|
| کروم رو باز کن | jarvis chrome ro baz kon | Focus or launch an identified Chrome executable |
| یوتیوب رو بیار | Open YouTube | Prefer a recognized app, otherwise open the website |
| توی یوتیوب پایتون پیدا کن | Search YouTube for Python | Search YouTube directly |
| وضعیت سیستم | System status | CPU and memory snapshot |
| صدا رو کم کن | Volume down | Lower volume if controls are enabled |
| هر وقت گفتم موزیک، اسپاتیفای رو باز کن | — | Save an alias after confirmation |

The command parser uses deterministic patterns. Unknown destinations require approval before a web search. The browser preference supports Chrome with system fallback or the Windows default. Search engines include Google, Bing and DuckDuckGo.

## Build a routine

Open **روال‌ها** and enter a name such as **شروع کار**. Enter one instruction per line. For a first test try:

~~~text
جیمیل رو باز کن
مکث ۲
یوتیوب رو باز کن
~~~

Select **ذخیره** to save, then type the name in the assistant. Review the resolved destinations before running. You can also preview and run the editor directly.

![Right-to-left routine editor showing two destinations and a pause](docs/routines.png)

- Up to 20 lines, with waits of 1–60 seconds. Steps run in order. A dispatch error stops the remaining steps. A successful dispatch does not guarantee that an app finished loading.
- Press **Esc** in the main window, use the red stop button or choose stop from the tray. Stopping cancels future steps only.
- Optional global shortcuts in **ویندوز** are **Ctrl+Alt+J** to show the assistant and **Ctrl+Alt+K** to cancel the current routine. They must be available on your system.
- Existing-window matching uses the exact executable path when available. Store apps, browser shortcuts and apps with multiple windows have limitations. Start menu folder changes trigger a rescan. Use manual rescan for other changes.

## Controls and privacy

Windows controls, startup at sign-in and global shortcuts are off by default. Closing a matched window and shutting down the PC are separate commands that always ask for confirmation. Neither can be a routine step. The launcher does not interpret user input as shell code. Only register programs you trust.

- Data lives in **%LOCALAPPDATA%\JarvisDesktop\memory.sqlite3**. It includes settings, aliases and routine text in plain SQLite. Avoid secrets in commands or URLs. Routine results stay in memory for the current session. Close Jarvis before backing up the database.
- The optional sign-in setting registers the current installation under the current user's Windows Run key. Disable it before moving or deleting this folder.
- **Check-Ollama.bat** is a separate, optional local inventory check. Jarvis does not send prompts to Ollama, ChatGPT or Codex. See [local model preparation](docs/OLLAMA.md).
- The tray icon and movable floating ring keep the assistant accessible. Animation stops while idle. Use the window close button or the tray exit action to quit.

## Updating and contributing

For a release patch, exit the app and use **Apply-Patch.bat** with [Git for Windows](https://git-scm.com/download/win) installed. Repository initialization is unnecessary. The updater checks version and file contents, stages the patch and backs up the previous source. Apply only trusted patches. See [upgrade notes](docs/RELEASE.md).

[Contributing](CONTRIBUTING.md) · [Security and privacy](SECURITY.md) · [Windows checks](docs/TESTING.md)

This is an independent desktop project. No project license has been selected yet. Third-party dependencies retain their own licenses.
