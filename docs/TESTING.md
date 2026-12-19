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
