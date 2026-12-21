# Windows acceptance checks

Run the unit tests in a temporary profile or a fresh checkout. The suite mocks launches and sensitive Windows operations. Offscreen CI does not establish native focus, sound, hotkey or tray behavior.

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe tools\update.py --verify
.\.venv\Scripts\python.exe main.py --demo
~~~

| Check | Expected result |
|---|---|
| Fresh start | The English-first picker offers Persian and English. The chosen interface opens and indexing finishes. A second normal copy reports that Jarvis is already running. |
| Upgrade | A previously saved test name, title and alias survive. The original database remains untouched. |
| Offline | Open Calculator or a registered executable without an internet connection. Unknown names require consent before web search. |
| Focus | Register a normal executable and request it twice. If Windows can identify the existing window it is brought forward or flashed. |
| Installation | Add a trusted Start menu shortcut and confirm a rescan, or use the manual scan for Store apps. |
| Routine | Save a named routine with a five-second pause. Cancel it during the pause. The later steps must not run. |
| Controls | Leave system controls disabled, then try volume down. Enable controls and repeat. Restore the original volume. |
| Sensitive actions | Check only the cancellation path for shutdown. Do not confirm shutdown while testing. Use an empty test document to check close confirmation. |
| Hotkeys | Enable shortcuts and test Ctrl+Alt+J and Ctrl+Alt+K while another window has focus. Disable both afterwards if unwanted. |
| Sign-in | Opt in only on a test account. Verify startup on the next sign-in and disable it before moving the installation. |
| Tray | Test floating ring, return, hide, restore and exit. |
| Resource use | Compare idle CPU and memory after indexing, with the floating ring, and while hidden. Record Windows build and hardware. |
| Language | On first launch verify both choices. Save the other language and restart. Test commands in both languages. |
| Reminder | Draft a reminder for one minute from now. Check the inbox after ten-second polling, snooze, then acknowledge. |
| Suspension | Quit before a due time. Relaunch and verify that a single pending entry appears. |
| Privacy | History starts off. Opt in to both choices, open a known site three times, copy its suggestion, then clear history. |
| Profile | Back up a disposable profile, change a note, restore and restart. Confirm the original note and local permission choices. |

## Optional voice hardware checks

Run on a Windows 3.12 x64 Python installation with a test profile. The regular unit suite uses fakes for hardware. Installing NumPy 1.26.4 in the test environment also exercises synthetic audio buffers. The voice installer separately loads selected models without recording.

| Action | Expected result |
|---|---|
| Start with no voice environment | Text commands work. Record opens setup information. No microphone use. |
| Microphone test | Refresh inputs, pick one and run Test mic. Check live levels, then the three-second result. Verify the command bar is unchanged and no transcript, file or chat request appears. Repeat with muted and unplugged inputs. |
| Push-to-talk startup | Release F8 immediately. Verify cancellation before Listening. Hold until Listening and check levels. Verify Finish, focus loss, the 12-second cap and cancellation. Try a native-rate stereo input and a missing saved device. A blocked manual startup must time out after 15 seconds. |
| New local profile | Leave the title blank. Save a test name and check both greetings and “اسم من چیه؟” without Ollama. Check the name stays in the local profile outside the checkout. |
| Install and disconnect from the network | Select a microphone and an installed model. Press F8 in the main window. Wait for Listening and speak a short command. Release F8 and check the transcript before Enter. |
| Try English and Persian | Try “Open Calculator” and “ماشین حساب رو باز کن” separately. Test a name correction. Document recognition mistakes without uploading audio. |
| Test a speaker | Choose the output and play a Windows voice. Try each installed Piper voice. Check both a slow and a fast rate. |
| Wake word | If installed, confirm wake mode and wait for amber. Say “Hey Jarvis”, pause for green, then give one command. Confirm the input closes during spoken output and rearms after playback, including with a saved draft behind the ring. |
| Mute and exit | From the tray, mute while armed, recording and speaking in separate runs. Check the microphone indicator and worker exit. Restart after mute to verify the microphone stays off, including with remembered permissions. |
| Ambiguous requests | Try a web search and a routine name. Manual capture keeps the transcript editable. Background capture keeps the draft intact and never runs these actions. |

### Local Persian recognition sample

The first twelve test rows in [Persian Common Voice 21](https://huggingface.co/datasets/aliyzd95/common_voice_21_0_fa) contain 46 reference words. Decode each clip at 16 kHz with the regular local worker, Persian selected, CPU INT8, two inference threads, beam size 3 and VAD on. Compare words after Jarvis text normalization and punctuation removal. Count insertions, deletions and substitutions by minimum edit distance. The following run used a four-core Windows laptop. Times exclude loading and vary with background work.

| Model | Word errors / reference words | Exact utterances | Median decode |
|---|---:|---:|---:|
| Small | 37 / 46 | 0 / 12 | 4.4 s |
| Medium | 31 / 46 | 1 / 12 | 14.2 s |
| Large-v3-Turbo | 26 / 46 | 3 / 12 | 19.4 s |

These short public clips measure transcription. Test wake recall and command execution separately. In synthetic Piper trials both names woke the worker when spoken alone and before a pause. Connected commands produced misses. The five negative phrases in the final run produced no wakes. Personal microphones, accents and background noise need their own checks.

### Hands-free acceptance on the laptop

Test the bare acoustic name and the prefixed one separately, first alone, then followed by a pause and by a joined command. Try “service” as a negative control. Repeat with «جارویس» and «هی جارویس» after Persian enrollment. Record wake detection separately from the recognized command.

With multiple recognizers installed, compare Small, Medium and Large-v3-Turbo in Voice → Diagnostics on the same mic. Repeat a short command, a negative command and a song search. Compare the raw transcript, destination and decode time. The test must never launch the destination.

1. Follow the one-time setup in [Local voice](VOICE.md). Choose the intended browser. Use a disposable profile with default launch confirmation for unattended trials. Separately enable global confirmation and check both menu approval and expiry. Leave a draft on Settings, switch to the ring, and focus another application.
2. Run ten positive trials. Alternate “Hey Jarvis” and the enrolled «جارویس». For each word use two paused and two continuous requests across quiet and usual background noise. Use the fifth trial for each word in tray-only mode. Include the continuous Persian form «هی جارویس یوتیوب رو باز کن». Ask for the official YouTube site. Close the test tab between trials. Repeat with a same-name app indexed.
3. Run ten negative trials. Use two wake-only silences, two addressed negative commands («یوتیوب رو باز نکن», «نه، باز نکن»), a quoted question, a similar target name, an interrupted phrase, an unrelated conversation before the wake, ordinary room noise and playback from Jarvis. Count a wake separately from an action. Switch views during decoding, unplug the selected input, mute, sleep, cancel, then test a fresh turn after restoring consent.
4. Use one-shot wake diagnostics for raw transcript and target scoring, then repeat the same inputs in execution mode and count actual opens. For each set record **wake / raw text / target / correct launches / unintended launches / window appearances / duplicates**. Initial goal is 9/10 correct launches, zero unintended launches, zero reveals and zero duplicates. Note the cold first request after startup separately from later warm requests. Record the tail, model load, decode and endpoint-to-launch figures in milliseconds. The tail measures detector silence in 80 ms blocks. At the default pause it is twelve blocks. Measuring true human speech-end timing requires an independent reference. Keep only counts and timings.

### مقایسهٔ محلی تشخیص فارسی

دوازده فایل نخست بخش آزمون [Common Voice 21 فارسی](https://huggingface.co/datasets/aliyzd95/common_voice_21_0_fa) در مجموع ۴۶ کلمهٔ مرجع داشتند. تعداد کلمه‌های اضافه، حذف یا جایگزین‌شده برای Small برابر ۳۷، برای Medium برابر ۳۱ و برای Large-v3-Turbo برابر ۲۶ بود. میانهٔ زمان تبدیل روی لپ‌تاپ چهار‌هسته‌ای ویندوز به‌ترتیب ۴٫۴، ۱۴٫۲ و ۱۹٫۴ ثانیه بود. این مجموعه کوچک است و زمان به بار پردازنده بستگی دارد. در آزمون جدا با صدای مصنوعی، هر دو نام با مکث کار کردند و در بعضی فرمان‌های پیوسته بیدارباش جا افتاد. دقت صدای شخصی و نرخ اجرای درست فرمان را در آزمون زیر جدا بسنج.

### آزمون بی‌دست روی لپ‌تاپ

برای هر دو عبارت «جارویس» و «هی جارویس» جداگانه، واژهٔ تنها، فرمان با مکث و فرمان پیوسته را امتحان کن. واژهٔ «سرویس» را هم برای بررسی فعال‌شدن اشتباه بگو. نتیجهٔ بیدار شدن و درست نوشتن فرمان را جدا ثبت کن.

اگر Small، Medium و Large-v3-Turbo نصب شده‌اند، در آزمون تشخیصی صدا با یک میکروفن یک فرمان کوتاه، فرمان منفی و درخواست جست‌وجوی آهنگ را برای هر مدل تکرار کن. متن خام، مقصد و زمان تبدیل را مقایسه کن. آزمون نباید مقصد را باز کند.

۱. طبق [راهنمای صدا](VOICE.md) شنیدن و اجرا را فعال و مرورگر را انتخاب کن. برای آزمون بدون کلیک، از پروفایل آزمایشی با تأیید اجرای پیش‌فرض استفاده کن. تأیید عمومی را هم جداگانه با اجازهٔ یک‌باره و انقضا بسنج. یک پیش‌نویس بگذار، تنظیمات را باز کن، به حلقه برو و در مرورگر یا VS Code مشغول کار شو.

۲. ده بار بازکردن یوتیوب را بسنج. پنج بار با «Hey Jarvis» و پنج بار با «جارویس» ثبت‌شده. برای هر عبارت، حالت مکث و یک‌نفس را در سکوت و نویز معمول امتحان کن و بار پنجم در حالت فقط کنار ساعت بگو. نمونهٔ پیوستهٔ «هی جارویس یوتیوب رو باز کن» را هم بگنجان. بین نوبت‌ها تب آزمایشی را ببند. با یک برنامهٔ هم‌نام در فهرست هم تکرار کن.

۳. ده نمونهٔ منفی بزن. دو بار فقط بیدارباش و سکوت، دو فرمان منفی، یک سؤال نقل‌شده، یک نام مشابه، یک عبارت نیمه‌تمام، گفت‌وگوی نامرتبط پیش از بیدارباش، نویز معمول و صدای پخش‌شدهٔ جارویس. بیداری با اجرای فرمان دو شمارش جدا دارد. تغییر دستی حالت هنگام تبدیل، جداکردن میکروفن، قطع، خواب، لغو و گرفتن مجوز دوباره را هم امتحان کن.

۴. در «تشخیص محلی» متن خام و مقصد را بشمار. همان ورودی‌ها را در حالت اجرا تکرار کن و دفعات بازشدن واقعی را بشمار. برای هر مجموعه، «بیداری درست / متن درست / مقصد درست / اجرای درست / اجرای ناخواسته / نمایش پنجره / اجرای تکراری» را جدا بنویس. هدف اولیه ۹ اجرای درست از ۱۰، صفر ناخواسته، صفر نمایش و صفر تکرار است. زمان سکوت انتهایی، بارگیری مدل، پایان تبدیل و فاصلهٔ تشخیص سکوت تا شروع اجرا را در نوبت سرد و گرم جدا ثبت کن. آشکارساز سکوت را در بلوک‌های ۸۰ میلی‌ثانیه‌ای می‌شمارد. مقدار پیش‌فرض دوازده بلوک است. اندازه‌گیری از پایان واقعی صدای انسان مرجع مستقل می‌خواهد. فقط زمان و شمارش لازم است.

## Interrupted downloads

- Test recovery in a disposable Windows profile. Pause a voice model transfer and re-run setup with identical choices. Confirm an existing partial resumes, verified packages are reused and a wrong digest never reaches the final filename.
- With the optional Ollama helper, check that an unrelated temporary file remains unchanged and a new download waits for consent. Cancel before transferring a large file unless wanted.
- Confirm a compatible partial continues after an interruption. Verify that only the checked installer folder opens, and that refusing the Windows publisher check prevents that step.
- On a disposable profile, run `Download-Ollama.bat --resume` without a partial. Confirm no prompt or network transfer occurs. With a real partial, interrupt the connection and check that a seventh timeout or unexpected SSL EOF still permits recovery. Press Ctrl+C during a wait, restart the same command and verify the saved offset.

## Local chat on Windows

1. Check the upgrade with a disposable 0.8.0 profile. Verify the source backup, existing preferences, routines, shortcuts and installed voices. Leave Local AI off and test a launch.
2. Start Ollama. Open Local AI and turn it on. Verify qwen3:4b-instruct is selected. Run `ollama ps` after preload and after a question. The idle period should be near 30 minutes. Restart Jarvis and check automatic preload without enabling speech.
3. With Ollama stopped, test “سلام، خوبی؟” and “سلام خوب هستی خودت شو معرفی کن”. Verify the full introduction appears and plays once when spoken replies are enabled. Reopen Ollama, refresh models, then ask “چرا آسمان آبیه؟”. Check that the interface responds while text arrives. Try a follow-up, Esc, retry, long text, new chat and model changes. Verify layout in both languages.
4. Enable Persian speech. Hold F8, speak, review and submit. Check that only the completed reply plays, mute stops playback, wake waits and microphone permissions reset when exiting. Test a failed request and confirm no web search opens.
5. Verify the same chat with internet disconnected and Ollama running. Confirm “Open YouTube” with Ask AI keeps the command and offers Ask anyway. Confirm neither click launches a browser. Test “ماشین‌حساب رو باز کن.” with Enter. Turn off Local AI and confirm commands still work.

6. With **Voice input only**, verify a typed introduction stays silent until **Play reply**. Speak the same request with F8, check the transcript, press Enter and listen. Test interrupting playback, restarting with **Read all replies**, and restarting after **Mute / stop**.
7. With chat off, try “می‌خوام یه حساب کتابی بکنم”. Cancel, edit the text and test a confirmed launch separately. Check that “فردا باید به بانک برم” opens an unsaved draft for tomorrow only after approval. With chat enabled, try an ambiguous request with **Suggest action** and check that no app opens before approval.
8. Ask two questions, summarize, then try **Ask with note** with a disposable note. Cancel once and check that the input remains. Confirm once. Start a new chat and check that text and replay are cleared.
9. Choose a 5-minute idle period and ask another question. Verify with `ollama ps`. When other clients are idle, try **Unload model**, check the process list again and ask a new question.

10. On Windows, check that `.\Start.bat` opens a separate window. Quit fully. Check that `.\Start.bat --debug` keeps the console attached until exit.
11. Compare qwen3:4b-instruct and qwen3:1.7b with Ollama if both are installed. Record first text, wall time, tokens per second, reported model size and CPU placement. Check the actual Persian answers for brevity, natural wording and factual accuracy. Repeat once with other applications idle. Stop a run and verify that the normal chat model and history are unchanged.
12. With LM Link disabled, run LM Studio locally. Enable the session token if required. Check a streamed reply, an approved note, voice output and model unload. Switch services while an answer is pending. Confirm no late text arrives, history clears, both model preferences survive a restart, the token is forgotten and offline commands still work.

The automated suite uses an HTTP fixture bound to a random loopback port. It cannot measure the installed model's speed, Windows audio or microphone quality.

## Online AI in 0.6.0

1. Open a disposable profile with local chat off. Confirm a local greeting works. Open Online AI and confirm sending is disabled. Use draft, close, reopen and verify empty fields, permission off and the original command bar unchanged.
2. Use the offline test suite for provider payloads, redirects, credit, failures, cancellations, approval changes, fallback, vault calls and audio. Test Windows Credential Manager separately with a disposable key. Remove the key before removing the last model. Keep secrets out of issue reports.
3. For an optional live test with a restricted account, use a short non-sensitive message. Check the preview and cancel it. Verify zero reservation. Only send if the request and cost are acceptable. Check the resulting plain text, reservation and provider dashboard. A failed primary request must never call the backup without fresh approval.
4. On Windows, check online speech only with an authorized test voice. Verify default output, Stop, Replay without rebilling and closing during playback. Leave the window closed for local microphone, wake and Piper tests. Verify that no new key, profile, recording or ledger file appears in Git.

## Vision on Windows

1. From a disposable 0.8.0 installation apply the patch, start the app and check that no capture, camera or web request occurs at startup. Run Setup-Vision.bat with option 1 twice. Confirm the second run reuses verified OCR assets. Verify that the voice environment and local profiles are unchanged.
2. In Notepad, type sample Persian and English lines. Select a region at 100%, 125% and 150% display scaling and on a secondary display. Check cancellation, a restored window, a PNG, a dark background, an empty region and a protected window. Correct OCR before explaining only a selected error. Verify a displayed command never enters the command bar. Disable local chat and repeat. No fallback should occur.
3. Use only a disposable Notepad document. Test a pointer move first, then a click on empty document space, scrolling and one literal line. Switch windows, resize, change the title, cover the point or hold Esc during the delay. Expect cancellation on a detected mismatch. Check the tray stop action and Ctrl+Alt+K. Confirm one action needs a new capture and a new confirmation.
4. If installed and permission is available, test camera denial, a missing camera, a single photo and cancellation. Check that the device light turns off. Test a public direct HTML document with Edge or Chrome. Check redirect rejection. Use disposable local files and test rejection of an existing destination. Cancel all draft handoffs in a shared environment.
5. Close the workspace during a slow operation. Check that Jarvis reappears, the command draft is preserved and no late reply, screenshot or worker remains. Reopen the workspace and confirm it is empty.

### Window capture in 0.7.1

1. Capture a restored VS Code window with a non-sensitive sample open. Check that the preview shows the selected window, Read text is enabled and the crop is correct at 150% scaling. Try an external monitor left of the primary display. Include a panel whose model label differs from its Windows display identifier.
2. If Windows denies the focus change, use Alt+Tab to bring the selected window forward within eight seconds. Test timeout and Esc separately. Switching to another app must never produce a capture of that app or a queued mouse action.
3. Resize or rename a window after listing it. Expect V01 and a restored Jarvis window. Refresh and select it again. Check that a cancelled setup never prints the final Ready line.

### Terminal OCR in 0.7.2

1. With the existing OCR installation, capture a non-sensitive window with several panels. Drag on its preview in both directions. Crop again. Check that only the selected pixels reach OCR, the mouse tab retains its original coordinates and **Whole image** restores the first preview without a new capture.
2. Read one English terminal block on a dark background and a light background. Check the paths and numbers manually. If **Review zeros** appears, cancel first, then review, accept and undo. Compare a Persian sample in the regular modes. Check the UI in both languages.
3. Verify that editing or cropping never launches a command. Cancel a read, clear the workspace, close it and reopen. Check that neither preview nor extracted text returns.


## Personalization in 0.8.0

1. Apply the patch to a disposable 0.8.0 checkout with a populated profile. Confirm startup still opens Assistant and no voice devices are started. Check the profile name, shortcuts, notes, model choice and routines. Test both interface languages.
2. Save a title, an assistant name, a greeting with both placeholders and a startup view. Restart and check the dashboard and greeting. Try a custom name with a comma and a familiar command. Clear the settings to restore the defaults.
3. Drag the floating ring across two displays, including a screen to the left of the primary. Change scaling, unplug a screen, reconnect it and restart. Check that the ring is reachable. Click to restore the window and test reset position.
4. Preview all nine states with motion disabled. Compare actual listening, speech, a running routine, an unavailable local service and recovery. A disabled local provider should show Off. Check that rendering stops when hidden.
5. Compare all three modes with other tasks idle. Record the displayed process CPU, RSS and repaint counts. Close the comparison early and confirm that it stops. Check that no microphone or model was activated by the test.
6. Check each startup view, including recovery if no tray is available. Hide with wake detection active, then choose Sleep from the tray. Test F8, the launcher hotkey and a due reminder. Resume and confirm that wake detection and Quick actions remain off. Try to sleep partway through a routine and check that it must finish or be cancelled first.

## Plugins, performance and recovery in 0.9.0

1. In a disposable 0.8.0 checkout, keep an unrelated file, shortcuts, a note and a routine. Apply the 0.9.0 patch. Check both languages and confirm existing app launches still work when Local AI is unreachable.
2. Grant only Battery status to Device. Check that the memory command is blocked, disable the plugin and try both commands. Restart and verify the result. Use the [example pack](example-plugin.json) to cancel a link and verify no browser window opens.
3. Run each [performance test](PERFORMANCE.md) separately and repeat with Run all. Stop early during synthesis and during a local request. Test with no battery, with a charger and on battery where available. Close the dialog and verify F8, local chat and routine cancellation.
4. Use the [rollback command](RELEASE.md) with the same trusted patch, verify the 0.8.0 release and compare the Git status and local data. Apply the patch again. Ensure profile data and plugin choices persist. Confirm that a changed source file blocks rollback without losing the edit.

## Bilingual voice and media

1. In Voice → Microphone choose Persian and English. Under local recognition diagnostics alternate «یوتیوب رو باز کن» and “pause SoundCloud”. Check the detected language, transcript and proposed action for each.
2. Select Ring on wake only. With hands-free permissions enabled, say “Jarvis” and then “Hey Jarvis” on separate turns. Check that the desktop app keeps focus and the ring disappears after each turn.
3. While SoundCloud is playing, pause it by name, pause again, then resume. Check that a second pause keeps it paused. Search for a title on YouTube and then play a saved YouTube shortcut. Confirm that these open different browser destinations.

### آزمون فارسی روی ویندوز

۱. در «صدا ← میکروفن»، «فارسی و انگلیسی» را انتخاب کن. در تشخیص محلی، یک بار «یوتیوب رو باز کن» و بار بعد «pause SoundCloud» بگو. زبان، متن شنیده‌شده و مقصد هر فرمان را ببین.

۲. «نمایش حلقه فقط هنگام فراخوانی» را انتخاب کن. با مجوز بی‌دست، «جارویس» و «هی جارویس» را در دو نوبت بگو. بعد از هر فرمان، حلقه باید کنار برود و پنجره‌ای که در آن کار می‌کنی فعال بماند.

۳. وقتی ساندکلود آهنگ پخش می‌کند، دو بار «ساندکلود رو پاز کن» و سپس «resume SoundCloud» بگو. برای یوتیوب یک عنوان را جست‌وجو کن و سپس یک آهنگ ذخیره‌شده در میانبرها را پخش کن. نشانی صفحهٔ نتایج و صفحهٔ ویدیو را مقایسه کن.
