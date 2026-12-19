# Contributing to Jarvis Desktop

Start with a small reproducible command. Use fake destinations and avoid sharing real profile data. Use English first and include Persian translations for user-facing strings. Check both LTR and RTL layouts. English and Persian reports are welcome.

1. Create a branch. Use Python 3.12 and the dependencies from requirements.txt.
2. Keep command parsing in jarvis/commands.py, native controls in jarvis/desktop.py and structured routines in jarvis/routines.py. Keep storage outside the release tree. Load audio libraries only in the optional voice worker. Use simulated audio for tests and never commit recordings or model files.
3. Add tests for accepted and denied actions. Do not send prompts or telemetry, interpret user input as shell commands, or bypass permission checks.
4. Run the checks below. Review the staged files before refreshing the release manifest. The manifest covers all tracked files except itself, including documentation and images.

~~~powershell
python -m unittest discover -v
git add --all
git diff --cached --stat
python tools/update.py --release
git add RELEASE.json
python tools/update.py --verify
~~~

For maintainers cutting a new patch, bump VERSION and update the changelog before generating RELEASE.json. Run the following from the project root, replacing BASE and the example numbers. Use the actual source commit as BASE. Git's output option avoids text re-encoding in Windows PowerShell. Include binary diffs for screenshots.

~~~powershell
git diff --cached --binary --full-index --no-renames --output=../Jarvis-0.4.0-to-0.4.1.patch BASE
~~~

Apply the patch to a fresh base copy using its original updater and test the exported tree too. Keep the first private-to-public upgrade out of releases. See [publication notes](docs/RELEASE.md).
