# Jarvis Desktop Assistant

**A Windows desktop assistant with offline voice commands, reminders, notes and routines.** Type or speak a short English or Persian command to launch an app, find a video or draft a reminder. Your profile stays in SQLite on your computer.

[Quick start](#quick-start) · [Plugins](docs/PLUGINS.md) · [Performance](docs/PERFORMANCE.md) · [Local voice](docs/VOICE.md) · [Vision](docs/VISION.md) · [Online AI](docs/ONLINE.md) · [Commands](#try-a-command) · [Reminders](#reminders) · [Privacy](#memory-and-privacy) · [راهنمای فارسی](README.fa.md)

![Jarvis Desktop with Record and Run controls](docs/desktop.png)

**1.0.0** · Windows x64 · Bundled Python 3.12 · PySide6 · English LTR and Persian RTL

The text parser runs offline without an account, subscription or AI model. Search and web destinations use your browser. Optional local speech uses Faster-Whisper, Windows SAPI or Piper, and the local “Jarvis” and “Hey Jarvis” wake words. For conversations, turn on [Local AI](docs/OLLAMA.md) and choose Ollama or LM Studio. The default is Ollama with qwen3:4b-instruct. Conversation replies are plain text. The separate **Suggest action** button can request one supported action for review.

## Quick start

**Windows package** · Choose one build from the maintainer's release assets when available. Run **JarvisSetup-1.0.0-x64.exe** for a Start menu shortcut, or extract **Jarvis-1.0.0-win-x64.zip** completely and double-click **Jarvis.exe**. Both include Python and Qt. Choose English or فارسی on first launch and try **open calculator**. The voice, vision and local AI downloads are optional. [Package guide, checksums and uninstall](docs/WINDOWS.md) · [Third-party notices](docs/THIRD_PARTY.md)

### From the source checkout

1. Install [Python for Windows](https://www.python.org/downloads/windows/) with pip. The Python launcher is optional. Use Python 3.12 x64 for the recommended setup.
2. Clone [jarvis-desktop-assistant](https://github.com/benAliAlizadeh/jarvis-desktop-assistant) or extract the repository ZIP into a writable directory.
3. Open **Start.bat**. The first run downloads pinned packages into a private environment. Select English (the default) or فارسی. To switch later, choose **Settings → General → Language**, save, then quit and reopen the app.
4. Wait for indexing, enter a command and press Enter. If an app is missing, use **Shortcuts** to add a trusted executable or folder.

From the project directory in PowerShell, run `.\Start.bat`. The window opens and the terminal is ready for another command. Launch it again to bring the existing session forward. Use `.\Start.bat --background` for the startup view saved in settings, or `.\Start.bat --debug` to show diagnostic output.

In **Settings**, enter your preferred name and leave **Address me as** empty to use it. Both fields are optional and stay in the local profile. Ask “What is my name?” to check it. The voice label identifies the speech language.

For a simulated run from PowerShell without a persistent profile, use the following commands. If Python 3.12 is on PATH and the launcher is unavailable, replace `py -3.12` with `python`.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
~~~

Omit the demo flag for real launches. To inspect a command without Qt, personal settings or installed apps:

~~~powershell
py -3.12 main.py --plan "open youtube"
~~~

## Make it yours

Open **Dashboard** to see the microphone, model and reminder status. Choose **Settings → Personality** to name the assistant, choose a reply style or open the dashboard on startup. **Settings → Ring and power** has a live preview and three animation modes.

**Sleep** pauses commands and voice while keeping reminders active. **Hide** keeps Jarvis running in the tray with the current voice permissions. Read the [personalization guide](docs/PERSONALIZATION.md) to adjust the ring and compare resource use.

![Dashboard with a greeting and links to reminders, shortcuts and routines](docs/dashboard.png)

## Plugins and performance

In **Settings → Plugins**, select **Device**, check **Battery status** and choose **Apply access**. Confirm, then type **plugin battery** in Assistant and press Enter. Plugins start disabled. You can also [import a command pack](docs/PLUGINS.md) without installing more Python packages.

Open **Windows → Performance** to [measure the app on your PC](docs/PERFORMANCE.md). The idle test works without voice or a local model. The optional voice test uses synthetic audio and the optional model test uses a fixed prompt. Results stay in the dialog until you copy them or close it.

## Local voice

Exit Jarvis and run **Setup-Voice.bat** once with Python 3.12 x64. Pick **1** then **1** for the smallest download, or **2** then **2** for Persian speech with Whisper Small and Piper. Start Jarvis, open **Voice** and select an installed model and language. Select **Refresh devices**, choose your microphone, then click **Test mic · 3 s** and speak. Save your preferences. On **Assistant**, hold **F8**, wait for **Listening**, speak and release. Review the text and press **Enter**.

With voice installed, **Voice input only** reads the answer to a confirmed transcript by default. Try “Introduce yourself”. **Read all replies** adds typed questions. **Speech off** disables automatic playback. The selection persists. Use **Play reply** to hear a reply once and **Stop speech** to interrupt it.

With the optional wake and speech models installed, new profiles listen locally at startup. Turn listening off under Voice → Hands-free or from the tray. Recording, spoken replies and wake detection use a separate local worker. Open the [voice guide](docs/VOICE.md) for model sizes, wake word terms, device selection and name corrections.

![Local voice settings with wake word and quick actions turned off](docs/voice.png)

### Recover interrupted downloads

- **Voice** — Run **Setup-Voice.bat** again with your previous choices. It checks installed packages, resumes compatible partial files and verifies each model. [Troubleshooting](docs/VOICE.md)
- **Ollama for Windows** — Run **Download-Ollama.bat** separately if you want to recover a compatible Windows installer. For repeated disconnections, use `.\Download-Ollama.bat --resume` with an existing Jarvis download. The tool checks the file and opens its folder. Ollama is optional for this release. [Details and pinned version](docs/OLLAMA.md)

## Chat on this PC

Run **Start.bat** and open **Local AI**. With local conversations enabled, Jarvis starts a standard Windows installation of Ollama when its local service is stopped. Turn on **Enable local conversations**. Choose the installed model if necessary. For all replies in Persian, select **Read all replies with Persian Piper** if the voice is installed. Go to **Assistant**, type a question and press Enter. Press Esc to stop generation. Use **New chat** to clear the conversation.

The regular command box still runs recognized commands first. For an app command, **Ask AI** offers **Enter** to run it or **Ask anyway** for conversation only. Greetings and simple introductions work even when Ollama is offline. Follow-ups use up to four recent complete exchanges from the current chat. The Ollama model loads in the background at startup when enabled and requests a 30-minute idle period. Change it under **Keep loaded** or choose **Unload model**. Microphone permissions reset on exit.

Try “I want to code” or “It's too loud”. Jarvis shows the proposed action first. Review the target before confirming. Use **Suggest action** on other ambiguous text to ask the local model for a suggestion. **Save as shortcut** offers a separate confirmation for installed apps. **Summarize** uses recent exchanges. **Ask with note** lets you select and approve one note for one question. [Setup, privacy and checks](docs/OLLAMA.md)

### Compare local models

Under **Command desk → Microphone & model**, choose **Fast with verification** when both TinyASR and Whisper Turbo are installed. Clear commands use TinyASR. If the language is uncertain on a short recognized command, Whisper checks the same recording locally. Matching actions continue through the usual command permissions. Input, language and model selections save immediately.

In **Local AI**, select **Ollama → Compare on CPU**. Run a single installed model or choose two different models. The test uses two fixed Persian questions. Inspect the answers, first visible text time, total time, generation speed and memory reported by Ollama. The active chat model stays selected.

For **LM Studio**, disable LM Link for on-device processing, start the local server on port 1234 and select a downloaded model under **Local AI**. Each provider remembers its model. Switching clears the conversation. See [local services and CPU tests](docs/OLLAMA.md#compare-on-cpu).

![Local AI settings and CPU comparison button](docs/local-ai.png)

## Read a screen or photo

Choose **Assistant → Vision**. Select a region or a visible window, or open a PNG or JPEG. Close Jarvis and run **Setup-Vision.bat → 1** once for Persian and English text recognition. Reopen Jarvis, check the preview, choose **Read text**, correct the result and select the error you want to **Explain locally**. The selected local model receives only the reviewed text. An image does not authorize commands.

**Mouse and keyboard** allows one reviewed pointer action per captured window or a single line of literal text in Notepad. Hold **Esc** during the three-second delay to cancel. Camera photos, reading a public HTML page, file tools and draft handoffs are described in the [bilingual vision guide](docs/VISION.md).

For a busy window, drag around one panel in the preview. For English terminal output choose **Terminal & code** and then **Read text**. **Whole image** restores the original. Check numbers before using them. Existing OCR installations need no update.

![Vision workspace with a sample error](docs/vision.png)

## Optional online requests

On **Assistant**, choose **Online AI** to ask one question, summarize, rewrite, translate or request speech. The window starts with sending disabled. Each service needs its own API key, prices and confirmed credit. Set spending limits and choose a model per task. Review the destination, request and estimated cost each time. A backup model needs separate approval. The command bar and local chat do not switch to online services. See [Online AI setup, providers and billing](docs/ONLINE.md).

## Try a command

Say **“Give me an update”** for a short offline briefing with your reminders and system readings. Follow up with **“Briefing details”** or **“Close the briefing”**.

Say **“Give me a world update”** or select **City weather · online** in the briefing for temperatures in Istanbul, Helsinki and Tokyo with UTC timestamps. The app requests these three fixed locations from [Open-Meteo](https://open-meteo.com/en/terms). Its free endpoint supports non-commercial use.

Say **“Open live cameras in Istanbul and Tokyo”** or choose the cities under **Command desk → City cameras**. The cards start muted automatically. Istanbul shows short traffic-camera clips that refresh at the source, and Tokyo shows the HMTV broadcast from Tokyo Bay. Selecting an open city focuses its card. Use **Close** on the card or say **“Close live cameras”** to stop the desk. [Sarıyer Live](https://sariyer.live/en/live/sariyer-entrance) · [HMTV](https://kick.com/hmtv-live)

If the Helsinki player reports an error or stalls at startup, the card switches to dated images from another camera in Helsinki. **Past 24 hours** also opens a city's timelapse in the Istanbul, Tokyo and Helsinki cards. Both live feeds and timelapses require internet access. [Windy webcam player](https://embed.windy.com/config/webcam)

Drag the globe to rotate it, then select a pin or use the city buttons. The map is bundled with Jarvis and uses [Natural Earth land data](https://www.naturalearthdata.com/).

**“Open world desk”** opens the map with the Kraków marina camera playing through the [HORN Sailing Club player](https://horncam.mkilinski.dev/). The city buttons display local times. Use **Full screen** to present the desk.

To switch cities with a webcam, choose **Hand movement** and **Start camera**. Wave on the right side of the preview for the next city or on the left for the previous city. Pause between gestures. The controller processes the video locally and releases the camera when its window is hidden or closed.

Both command languages work regardless of interface language. The parser accepts supported phrases and a few Finglish patterns.

| English | فارسی | Result |
|---|---|---|
| Introduce yourself | سلام، خوبی؟ خودتو معرفی کن | Get a local introduction |
| Open YouTube | یوتیوب رو باز کن | Try the recognized app, then the website |
| Search YouTube for Python | توی یوتیوب پایتون پیدا کن | Search within YouTube |
| When I say music, open Spotify | هر وقت گفتم موزیک، اسپاتیفای رو باز کن | Save an alias after review |
| System status | وضعیت سیستم | Show CPU and RAM |
| Volume down | صدا رو کم کن | Lower volume with permission |
| Remind me in 15 minutes to stretch | ۱۵ دقیقه دیگه یادم بنداز کمی راه برم | Draft a one-time reminder |
| Remind me daily at 09:00 to read | هر روز ساعت ۹ صبح یادم بنداز کتاب بخونم | Draft a recurring reminder |
| Show reminders | یادآورها | Open the inbox |

With local chat enabled, unmatched conversation goes to the model. Unrecognized launch targets still require approval before a web search. You can choose Chrome with system fallback or the Windows default browser and select Google, Bing or DuckDuckGo.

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

## Upgrade from 0.9.0

Exit Jarvis first. From a clean 0.9.0 project root with the patch in the same directory, use [Git for Windows](https://git-scm.com/download/win):

~~~powershell
git apply --check Jarvis-0.9.0-to-1.0.0.patch
git apply Jarvis-0.9.0-to-1.0.0.patch
.\Start.bat
~~~

Alternatively use **Apply-Patch.bat** with the same patch once. The updater checks the patch and backs up the old source. Your Git index stays unchanged. Apply only trusted patches. The profile schema is unchanged. Plugin grants are local to the Windows user and stored alongside the profile in plugins.sqlite3. If a voice download was interrupted, repeat **Setup-Voice.bat** with the same choices before starting Jarvis. [Upgrade and release notes](docs/RELEASE.md)

**Using Git?** You can commit the patched checkout directly. After staging the changes, optionally run `python tools/update.py --check-commit` to compare the staged files with the release.

[Changelog](CHANGELOG.md) · [Roadmap](Jarvis-Plan.html) · [Contributing](CONTRIBUTING.md) · [Windows tests](docs/TESTING.md) · [Security](SECURITY.md)

## راهنمای فارسی

جارویس یک دستیار دسکتاپ ویندوز با رابط فارسی و انگلیسی است. برای شروع فایل Start.bat را اجرا و زبان فارسی را انتخاب کن. دستورها در هر دو زبان کار می‌کنند. برای یادآور بنویس «ساعت ۸ شب یادم بنداز تماس بگیرم»، زمان را بررسی کن و ثبت را بزن. تاریخچه و پیشنهاد عادت‌ها اختیاری هستند.

برای فرمان صوتی، برنامه را ببند و Setup-Voice.bat را اجرا کن. پس از نصب، زبان گفتار را در «صدا» روی فارسی بگذار و در صفحهٔ دستیار F8 را نگه دار.

[راهنمای کامل فارسی](README.fa.md) · [افزونه‌ها](docs/PLUGINS.md) · [آزمون عملکرد](docs/PERFORMANCE.md) · [هوش آنلاین اختیاری](docs/ONLINE.md) · [بینایی](docs/VISION.md) · [نصب و تنظیم صدا](docs/VOICE.md)

This independent project has no selected project license yet. Third-party dependencies retain their own licenses.
