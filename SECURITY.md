# Security and privacy

Use a trusted source for the program, dependencies and patches. A manifest can detect mismatches but cannot authenticate its author. Run with ordinary user permissions. Review what each executable or Start menu shortcut does before launching it.

Profiles and routine contents are private, local and unencrypted. Do not put secrets in commands. The browser can use existing accounts, remember queries and connect to websites. The Ollama check uses the local HTTP endpoint only. Offline commands and local chat do not need an online AI account.

For a sensitive issue, use GitHub private vulnerability reporting when enabled or request a private reporting channel without posting details. Do not post credentials, databases, private patches, full window titles, dumps, local paths or unredacted screenshots.

Notes, reminders, settings, shortcuts, saved routines, optional launch names and SQLite snapshots may contain personal information. The notification summary shows a count. Keep profile files outside Git. Deleting activity in the app does not erase earlier backups. Only restore trusted files.

The [optional voice worker](docs/VOICE.md) processes command audio in memory. Wake mode keeps the mic active in the tray until muted, paused or closed. A voice match does not establish identity. Quick actions and spoken replies can affect or disclose information to people nearby. Use transcript review in shared rooms. Keep model files, device names, voice corrections and recordings private. Verify the source of any model you install.

## Local conversations

Local AI is off until enabled. Jarvis connects directly to 127.0.0.1 on port 11434 for Ollama or 1234 for LM Studio and does not follow redirects or system proxies. It checks the local inventory before model loads and questions, excludes known remote entries and never requests a model download. Use trusted local services only. Their configuration, logs and network access are outside Jarvis. Disable LM Link for on-device use. Jarvis cannot detect every remote routing decision made inside a server. An optional LM Studio token is held in memory only and sent only to its loopback endpoint. It is cleared on provider changes, disabling chat or exiting. The CPU comparison sends fixed prompts to Ollama and copies results only at your request. For an additional server-side control see [local-only mode](docs/OLLAMA.md).

The local model receives the language instruction, submitted question and bounded recent turns. It receives no automatic dump of profile data, audio or launch history. Jarvis keeps conversation text in memory only. Chat replies are displayed as plain text. They never run as commands. **Ask with note** sends one selected note only after approval. The reply may quote it. The default voice mode reads replies to confirmed voice input and can be turned off. The setting persists. Audio replies can be overheard. Review a voice transcript before sending. Use **Ask AI** to discuss a command without triggering the regular command handler.

**Suggest action** uses a separate classification request for unknown text. Jarvis accepts one identifier from a fixed list. The model supplies no command arguments, URLs or executable paths. Review the local destination and confirm before execution. A saved shortcut can run on later uses of its phrase under the usual launch settings. Save only trusted destinations.

## Optional online requests

The separate [Online AI window](docs/ONLINE.md) starts with permission off. Check the exact HTTPS destination, model and request body before each send. Only use dedicated API keys and trusted providers. Jarvis never uses a browser session for inference. A custom endpoint receives the key you assign to it and may forward data. No automatic fallback runs when a service fails. Remote answers cannot authorize actions.

Windows Credential Manager holds saved keys for the current user. Other programs with user access may read them. Jarvis keeps prompts and results out of its SQLite databases and hides raw provider errors. Never include secrets in model IDs or URLs. The separate online.sqlite3 contains unencrypted settings, available credit and reservations. Profile restore does not reset them. Provider retention and actual charges are independent of local storage and estimates. Protect your account with provider-side restrictions.

## Vision and desktop input

[Vision](docs/VISION.md) starts idle. Hide private information before selecting a region or window. The full selected display is temporarily captured for region selection. Visible overlays can be included in a window crop. Camera access requires confirmation for each still. OCR is local. Local explanations share only approved text with the selected loopback model. Treat all extracted content and model replies as untrusted. They cannot authorize input.

A click can have irreversible effects. Only target a safe window, review the point and use the cancellation interval. Focus, process, geometry and pixel checks cannot eliminate every race. Do not use these tools for sensitive transactions or credentials. Hold Esc to stop pending work. Browser, mail, editor, file and clipboard handoffs have separate effects. A public page request exposes the requested URL to its site. Check the destination and avoid secret links. Never commit personal screenshots or vision data.
