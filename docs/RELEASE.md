# Release and publication checklist

## First public snapshot

For a private installation, upgrade in place before publishing. Keep the original patch private. A diff can contain removed lines from older versions. Never push the original development history or your working folder wholesale.

1. Exit the assistant and run Start.bat once after patching. Close the program, then run Export-Public.bat. It validates RELEASE.json and writes a sibling directory named Jarvis-Public-0.3.0 for this release. Existing directories are never overwritten.
2. Inspect the new folder, including hidden files. It contains only the manifest-listed files plus the manifest. Neither Git history nor untracked files are copied. Check the contents yourself before publishing. Verify that its parent is outside any existing repository.
3. Open PowerShell **inside the new folder**. Review the author name and email that will be visible in commits. Set your desired public identity or GitHub's private email before the first commit.

~~~powershell
git init -b main
git add --all
git status --short
git diff --cached --stat
git config user.name
git config user.email
~~~

4. After review, make the first commit locally. Create an empty GitHub repository without generated files when ready. Add the remote using its actual URL and push only this branch.

~~~powershell
git commit -m "Release Jarvis Desktop 0.3.0"
~~~

The export tool never initializes a repository, creates a remote or pushes code. Do not include the old patch in a public release. A snapshot of the new version can be the public starting point. Decide on licensing before inviting reuse.

## Suggested repository listing

**Name**
jarvis-desktop-assistant

**About**
Bilingual Windows desktop assistant built with Python & PySide6. Launch apps, build routines, schedule reminders and keep local notes in English or Persian.

**Topics**
jarvis, reminders, productivity, bilingual, persian, farsi, windows, desktop-assistant, app-launcher, python, pyside6, qt6, desktop-automation, keyboard-shortcuts, offline-first, rtl, sqlite

Add these in the repository About settings. Metadata is not applied by pushing files. Pick the topics that fit the release. Add voice or LLM-related topics once those features actually ship. Pin a short demo or a screenshot without private data, test the Windows workflow, and describe real changes in each release.

[GitHub topics](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/classifying-your-repository-with-topics) · [GitHub repository search](https://docs.github.com/en/search-github/searching-on-github/searching-for-repositories)

## Applying future patches

Start from an unchanged tree. Close Jarvis and use Apply-Patch.bat. No Git repository is required, only Git for Windows. The updater validates the base, applies the patch in a temporary directory, checks the result and creates a source backup under the current profile's backups folder before installing the result. This is integrity checking, not a signature. Trust the patch source before applying. Back up the database separately before upgrading.

For a Git checkout you can use the same updater after Start.bat has created the local environment. Review git status and git diff before staging any release. Re-run Start.bat after changes to requirements. If you use the public directory as your working copy for later updates, run Start.bat there first. Avoid publishing individual patches containing private history.


## Profile migration in 0.3.0

The first normal launch snapshots the v1 database before the transactional upgrade to schema v2. To roll back, exit the app, keep a separate copy of the current profile, restore the older source and replace memory.sqlite3 with the matching pre-upgrade snapshot. Version 0.2.0 cannot read schema v2. Git apply does not back up source files.
