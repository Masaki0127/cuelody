[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody

Compose and edit music on your Windows PC. Describe which instruments should play, when they should enter and how the music should change. Generate with [ACE Music](https://acemusic.ai) v1 Flash and edit the result on a timeline.

> **Development preview** — This checkout supports English, Japanese, Simplified Chinese and Traditional Chinese. The stable `v2.2.0` tag predates this change. [Setup and isolation](docs/SETUP.en.md) explains how to try the development version separately.

![Cuelody timeline and take inspector](docs/images/editor.en.png)

## A first project

1. Open the Editor and start a song. Try “Piano alone for eight bars, drums from bar nine, then bring the theme back quietly.” Choose a single ensemble or separate instruments.
2. Select a range to change a performance or render the same notes with a different sound. Compare takes at the same position. When a score is available you can use it to guide a retake.
3. Split, move or stretch clips, add a track, and edit fades, beats and effects. Save a single `.aim` project with audio, directions, takes and placement. Export WAV for listening.

The Editor follows the OS display language. Use the language menu to override it or return to automatic selection. Unsupported preferences fall back to English. Song names, existing instructions and files stay as written. No translation service is required.

## Requirements and setup

| Task | Requirements |
|---|---|
| Edit and export WAV | Windows 11 x64 and [uv](https://docs.astral.sh/uv/) |
| Build the Editor | Also [Node.js](https://nodejs.org/) 24 |
| Generate or regenerate | AMD Radeon and about 30 GB free. Tested on RX 9070 GRE (12 GB). |

From the repository root in a **separate development profile**, follow the [setup guide](docs/SETUP.en.md). The base setup installs the engine and command. For generation, review the model terms during the separate ACE step.

```powershell
uv run engine/setup.py --agents none
uv run engine/setup_ace.py
cd editor
npm.cmd ci
node node_modules/electron/install.js
npm.cmd start
```

## CLI, Claude Code and Codex

```powershell
cuelody --lang en help
cuelody plan --example continuous
cuelody music "Original upbeat piano theme, no vocals" --bpm 160 --duration 90 --wait
```

With agent registration enabled, try `$cuelody-compose` and `$cuelody-edit` in Codex or use `/` in Claude Code. Ask in any supported language. The skills write new musical directions for ACE in English.

## Manuals

- [Setup, updates and troubleshooting](docs/SETUP.en.md)
- [Editor and keyboard shortcuts](editor/README.md) · [Generation and retakes](editor/GENERATION-DESIGN.en.md)
- [Skills and examples](engine/SKILLS.en.md) · [Engine and CLI](engine/README.md)
- [Composition v2](engine/COMPOSITION-IF.en.md) · [Project operations](engine/PROJECT.en.md) · [ACE versions](engine/ACE.en.md)

## License

Code and documentation use the [MIT License](LICENSE). ACE Music weights have separate terms. Review [third-party notices](THIRD_PARTY.md) before commercial use or redistribution.
