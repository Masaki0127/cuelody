[English](PROJECT.en.md) · [日本語](PROJECT.md) · [简体中文](PROJECT.zh-CN.md) · [繁體中文](PROJECT.zh-TW.md)

# Editing a Cuelody project (.aim)

A v2 project bundles the master WAV, source performances, sections, clips, drum hits, automation, prompts and history. ACE performances include 25 Hz music tokens. Imported WAV files have no tokens or independent stems. Keep a copy of the original. Cuelody rejects older formats and does not overwrite them.

## Check and open

~~~powershell
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
~~~

`validate` checks the archive structure and hashes. `inspect` measures the saved audio without recomposing. For MCP use `submit_job` with `mode="inspect"` and `options.source`.

~~~powershell
cuelody project open .\song.aim --folder .\take-work
cuelody project render .\preview.wav --folder .\take-work
cuelody project save .\revised.aim --folder .\take-work
cuelody project validate .\revised.aim
cuelody inspect .\revised.aim --wait
~~~

Use a dedicated empty folder. `open` unpacks an .aim and `import` starts from WAV. Edit only the intended fields in the returned `model_file` before rendering or saving. Keep unknown fields and generation history. To use a different model JSON pass `--model-file`. Media paths are relative to the extracted project. Times are seconds. Ranges include the start and exclude the end. Clip `in` and `out` refer to the source while `start` and `end` are song positions. Gain is in dB.

## Add an instrument

Save the following as `add.json`. Give the new track a unique name, cue and seed. Omit `range` to cover the whole song. Use `parts` keyed by section ID for local cues or `{"rest":true}`. Active tracks remain in place. Compare the saved master with the new instrument muted.

~~~json
{
  "instrument": {
    "name": "Flute", "cue": "Sustain a gentle, legato line in the upper register.", "seed": 804,
    "range": {"start": 8, "end": 16},
    "ar": "Unaccompanied solo concert flute plays a restrained high melody with long, legato notes and quiet breaths.",
    "dit": "One isolated concert flute with airy attacks, gentle vibrato and a short, natural room sound."
  }
}
~~~

~~~powershell
cuelody project add_track --folder .\take-work --request .\add.json --wait
cuelody project save .\flute.aim --folder .\take-work
cuelody project validate .\flute.aim
cuelody inspect .\flute.aim --wait
~~~

## Regenerate a selection

Save as `take.json`, replacing `track` and times with actual project values. Use the work folder from `open`.

~~~json
{
  "track":"keys", "start":15.0, "end":18.0, "method":"ar", "history":4,
  "seed":2014, "fade":0.055, "keep_score":false,
  "ar":"An original lower-register piano answer with broad intervals. No drums or vocals.",
  "dit":"Warm acoustic piano with clear left-hand attacks, natural short room, no percussion."
}
~~~

~~~powershell
cuelody project regenerate --folder .\take-work --request .\take.json --wait
cuelody project save .\take-B.aim --folder .\take-work
cuelody inspect .\take-B.aim --wait
~~~

- `method="dit"` keeps performance tokens and renders a different timbre. Omit `keep_score`.
- `method="ar"` with `keep_score=false` lets the melody change. Set it to `true` for a score-guided change to instrumentation or mood. If unavailable, report the reason. Omitting it preserves previous API behavior.
- The source must have ABC and tokens at the original position and speed on the same track and cover the entire selection. Previous takes may qualify. The starting meter and BPM must match and active tokens must be continuous from the beginning. ACE receives the complete score, original key and duration. `history` controls the preceding bars for sound and, without a score, for performance.
- Both methods can render and discard up to 256 following frames to guide the end. Only the selected range changes. Reopen the saved project, validate and compare samples on either side.

`score`, `scoreStart` and `scoreDuration` are optional source fields. `keepScore`, `arContextTokens`, `contextTokens` and `followingTokens` record the contexts used. Align `takeGroup`, `take` and `active` across clips and prompts. Preserve `ar`, `dit`, `lockAr` and `lockDit` per take. The corresponding `draft` fields hold unapplied changes. With a lead-in, `start` remains the target and `switchAt` records the switch.

## Editor retake methods

The Editor sends `strategy` for AR retakes. The default is `cover` when a score is usable and the selection ends within 600 seconds. This plays the full score from the beginning through the end of the selection and keeps only the selected performance. Use `score` for the original performance prefix or `free` for recent history without a score. If present, `keep_score` must agree with the method. Omitting the strategy preserves existing CLI behavior.

`cover_style` adds a reference to a cover. `style` adds one to a standard retake. The Editor reads a separate .aim or 25 Hz JSON and passes `style.start` in seconds and `style.codes` with 1–500 tokens to AR. History records `strategy` and, where applicable, the generated frame count `arGenerated`, reference time `styleStart`, frame count `styleTokens` and digest `styleHash`. It omits reference paths and reference tokens.

## Compare from the command line

Use your own scored material and the Radeon environment. The script shares the Editor's cover implementation. Compare the original performance prefix (`--baseline`), a cover and a cover with a style reference. Only the selection changes.

~~~powershell
$python = "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe"
$common = @('--start','12','--end','20','--seed','1103','--ar','Electric guitar plays the main melody over bass and drums.','--dit','Clear guitar pick attacks, warm bass, tight drums.')
& $python -B -X utf8 tools/compare_cover.py song.aim baseline.wav @common --baseline
& $python -B -X utf8 tools/compare_cover.py song.aim cover.wav @common
& $python -B -X utf8 tools/compare_cover.py song.aim styled.wav @common --style guitar.aim --style-start 2
~~~

`--style` accepts an .aim or 25 Hz token JSON. Select tracks with `--track` and `--style-track` (default `main`). `--cover-lead` also replaces the preceding render context and may change the entry timbre. Check both joins by ear.

## MCP

The `project` tool takes `workspace_dir`, `op` and `options`. Use `options.path` and `options.folder` as appropriate. For `new`, `regenerate` and `add_track`, send a fresh `request_id` and poll `job_status`. Use `cancel_job` for that ID. Review the rendered audio after edits, since measurements from the original no longer apply.
