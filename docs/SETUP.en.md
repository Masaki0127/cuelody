[English](SETUP.en.md) · [日本語](SETUP.md) · [简体中文](SETUP.zh-CN.md) · [繁體中文](SETUP.zh-TW.md)

# Install Cuelody on Windows

Use Windows 11 x64 and PowerShell 5.1 or 7 as a regular user. Install [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/) and [Node.js 24](https://nodejs.org/) for the Editor build. uv manages Python. Allow about 30 GB free for generation.

## Choose your environment

**Preview.** Use the checkout containing these changes in a separate Windows account. The stable tag below does not include language selection. Keep development and installed projects separate. Never register a dev build with `Register.cmd`. `CUELODY_HOME` only selects the Editor bridge. Even `--agents none` installs the engine and launcher in the current profile.

**Stable release.** For the previous release only, start with the following commands.

```powershell
git clone --branch v2.2.0 https://github.com/Masaki0127/cuelody.git
cd cuelody
```

## Base setup and languages

Run at the repository root. For this preview, omit the first line to use the OS display language. To pin a language select `en`, `ja`, `zh-CN` or `zh-TW`. Reset to `auto` for automatic selection.

```powershell
$env:CUELODY_LANG = 'en'
uv run engine/setup.py --agents none
& "$HOME\.local\bin\cuelody.exe" doctor
```

The engine, management Python and FFmpeg are under `%LOCALAPPDATA%\Cuelody`. Add `%USERPROFILE%\.local\bin` to PATH or run `uv tool update-shell` and open a new PowerShell. Editing and WAV export need only this base and the Editor.

## Agent registration

Choose one command. Omitting `--agents` registers detected clients. Restart the relevant client after setup. Check `cuelody help` and ask for the skill guide to verify without composing. If registration conflicts with an existing entry, inspect that entry first.

```powershell
uv run engine/setup.py --agents claude
uv run engine/setup.py --agents codex
uv run engine/setup.py --agents claude codex
```

## Local music generation

[ACE Music](https://acemusic.ai) v1 Flash v0.4.4 is optional for editing. See [pinned versions and terms](../engine/ACE.en.md). Read the terms in the installer and accept only if you agree. Run the same command to resume an interrupted download.

```powershell
uv run engine/setup_ace.py
cuelody music "Original calm solo piano, no vocals" --duration 40 --wait
```

Check `outputs\cuelody` for `audio\audio.wav` and `song.aim`. Read `report.md` for a `partial` result. Tested on RX 9070 GRE (12 GB, gfx1201). Check the driver and target if GPU detection fails. Other targets are unverified.

## Editor build and tests

```powershell
cd editor
npm.cmd ci
node node_modules/electron/install.js
npm.cmd test
npm.cmd start
```

Use `npm.cmd` when PowerShell blocks scripts. If Electron is missing, repeat the install.js step. To build a local EXE and ZIP run `npm.cmd run dist`. The release folder is `editor\dist\Cuelody 2.2.0` for this version. Use `Cuelody.exe` or `editor\Launch.cmd`. Only for a production install, extract the release outside the checkout and use its `Register.cmd` to register .aim.

Run engine tests at the repository root. The regular test suites need the base installation and no GPU.

```powershell
& "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe" -B -X utf8 -m unittest discover -s engine
```

## Update or remove

Check `cuelody status` and let jobs finish. Release an idle model with `cuelody stop --wait`. For production, fetch tags and switch to the chosen stable tag in a clean checkout. Run base setup again with your previous registration choices. Repeat ACE setup when its pinned version changes. Rebuild and register the new production Editor separately.

To remove registration run `uv run engine/setup.py --unregister`. Add `--agents codex` or `--agents claude` for one client. Remove the file association from the registered Editor folder with the command below.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Register.ps1 -Remove
```

Back up projects and unsaved recovery data first. A full removal also deletes the engine, models and queue under `%LOCALAPPDATA%\Cuelody` and Editor settings and recovery data under `%APPDATA%\Cuelody`. Keep the Music folder and workspace outputs.
