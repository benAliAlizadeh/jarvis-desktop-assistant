# Updating a Git checkout

Use the same checkout for running Jarvis and publishing changes. The app keeps each Windows user's profile and models under `%LOCALAPPDATA%\JarvisDesktop`. Git ignores the local environments and downloaded patches.

## Apply a release patch

1. Review `git status --short` and save your own source changes first. Close Jarvis, including the tray icon. Place a trusted patch beside **Apply-Patch.bat**. Run **Start.bat** once before the first update to set up Python.
2. Apply the patch and wait for the success message. The updater verifies both releases and saves the previous source files in the profile's backups folder. It preserves the repository and local profile.
3. Run **Start.bat**, test the change and review the diff in your usual Git client. Stage the updated project files, including `RELEASE.json` and the new `Setup-Vision.bat`, `tools/setup_vision.py`, `jarvis/vision*.py` modules, `tests/test_vision.py`, `docs/VISION.md` and its two screenshots. The patch already includes the new manifest.

~~~powershell
.\Apply-Patch.bat .\Jarvis-0.6.0-to-0.7.0.patch
~~~

## Check the staged changes

The last command is an optional read-only comparison. Run it after staging and before committing.

~~~powershell
git status --short
git diff --cached --stat
.\.venv\Scripts\python.exe tools\update.py --check-commit
~~~

The check verifies the working files against `RELEASE.json`, compares the tracked file list and reports unstaged differences or tracked files covered by the project's ignore rules. Untracked files are outside the commit. Review the content of the diff yourself, especially new files, screenshots and configuration. This check cannot identify personal information embedded in an allowed file or inspect earlier commits.

Commit the changes and push to your existing remote as usual. No export step or second working folder is needed. If you maintain your own changes beyond a supplied patch, see [Contributing](../CONTRIBUTING.md) for the manifest workflow.

## Installations without a Git checkout

An extracted source ZIP supports the same updater with Git for Windows installed. Use `python tools/update.py --verify` to check the release on disk. A source backup excludes the profile database. Keep database backups separately and review the [voice model terms](VOICE.md) before distributing any optional weights.

## Voice upgrade in 0.4.0

The profile schema is unchanged. Install the optional voice environment in the target checkout using Setup-Voice.bat. The installer reuses verified models under the Windows profile. No weights are part of the release.

## Profile migration in 0.3.0

The first normal launch snapshots the v1 database before the transactional upgrade to schema v2. To roll back, exit the app, keep a separate copy of the current profile, restore the older source and replace memory.sqlite3 with the matching pre-upgrade snapshot. Version 0.2.0 cannot read schema v2. Git apply does not back up source files.
