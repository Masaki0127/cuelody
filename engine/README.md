[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody engine and command line

The Editor, `cuelody` and the MCP server share one local engine. [Setup](../docs/SETUP.en.md) installs the base engine. [ACE Music](https://acemusic.ai) is needed to compose, regenerate and propose prompts. See [skills and examples](SKILLS.en.md) to use Claude Code or Codex.

## Languages

The command follows your OS display languages. Use `--lang auto`, `--lang en`, `--lang ja`, `--lang zh-CN` or `--lang zh-TW` to override `CUELODY_LANG` for one invocation. The environment variable also works for installers and MCP. Restart the server to update its tool descriptions. Call `skill_help(topic="composition", lang="en")` for one localized page.

A queued job records the submitting language for progress and reports. Reusing an ID never creates an extra job merely because the display language changes. JSON fields, state codes, identifiers, file paths and user-authored text retain their original meaning. No remote translation API runs.

## PowerShell examples

Run the examples separately. `plan` and `schema` do not generate audio. Only submit an approved request. Without `--wait` submission returns the job ID immediately.

```powershell
cuelody --lang en help modes
cuelody doctor
cuelody plan --example arrangement
cuelody schema request
cuelody plan .\request.json --ready
cuelody submit .\request.json --wait
cuelody music "Original upbeat piano game theme, no vocals" --bpm 190 --duration 90 --wait
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
```

Use your own ID in place of `RUN_ID`. `job_id` and `run_id` identify the same run. `status` without an ID shows the shared queue.

```powershell
$id = 'RUN_ID'
cuelody status
cuelody status $id
cuelody wait $id
cuelody cancel $id
cuelody resume $id --wait
cuelody start --wait
cuelody stop --wait
```

Reuse `--request-id` only to retry identical content after a communication failure. Cancel targets just one job. Wait for confirmation when the model is loading. Resume creates a new run and checks previous hashes. Change its parent directory with `--output-dir`. Start preloads ACE and stop releases an idle managed worker.

## Files and results

Check `output_dir`. The default CLI and skills path is `outputs\cuelody\<title>\<run_id>` under the workspace. Files depend on the operation.

| File | Purpose |
|---|---|
| `audio/audio.wav` | Checked audio |
| `song.aim` | Editable project with takes, tokens, prompts and placement |
| `composition-design.json`, `composition-plan.json` | Design submitted and directions used |
| `structure.json` | Sections, timing, levels and onsets |
| `score.abc`, `ace-plan.json` | Internal score and conditions if available |
| `manifest.json` | Versions, seed, hashes, duration and recovery data |
| `report.md`, `report.json` | Findings and times to check |

`completed` passed checks. For `partial`, listen at the indicated times. Do not treat intermediary files from `failed` or `cancelled` as finished output. Local files live under `%LOCALAPPDATA%\Cuelody`. Look in `app` for code and manuals, `env` for management Python, `ffmpeg` for audio tools, `ace` and `ace.json` for generation, `state` for queue data and `logs` for diagnostics.

## Reference

- [New songs and JSON v2](COMPOSITION-IF.en.md) · [Advanced inputs v1](COMPOSITION-V1.en.md)
- [Song form and scores](SONG-FORM.en.md) · [Editing projects](PROJECT.en.md) · [Model setup](ACE.en.md)
