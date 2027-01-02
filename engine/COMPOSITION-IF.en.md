[English](COMPOSITION-IF.en.md) · [日本語](COMPOSITION-IF.md) · [简体中文](COMPOSITION-IF.zh-CN.md) · [繁體中文](COMPOSITION-IF.zh-TW.md)

# Composition design v2

Submit a single `options.design` with `mode="music"`. The client describes the music and the local engine prepares the timeline. ACE proposes AR and DiT. For fixed prompts, scores, explicit hits or quotation use [detailed inputs v1](COMPOSITION-V1.en.md) separately.

## A complete request

Replace `workspace_dir` with an existing local absolute path and generate a fresh `request_id`. Save UTF-8 JSON as `request.json`. For MCP `preview_design` omit `request_id`. For `submit_job` supply all four fields.

~~~json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "b8a50c00-0dd9-4694-bd00-bf4db733db02",
  "options": {
    "title": "A Late Reply",
    "seed": 731,
    "design": {
      "composition_mode": "arrangement",
      "prompt": "A small cinematic instrumental for grand piano and acoustic drums. Keep the melody close and leave room for a quiet answer.",
      "bpm": 120,
      "meter": "4/4",
      "keyscale": "D minor",
      "plan": {
        "theme": "Two short rising notes lead to a longer third note. Answer with a descending phrase in the same rhythm.",
        "harmony": "Stay in D minor and touch F major in the middle.",
        "ending": "Play one soft chord over low D on the final downbeat and let it decay."
      },
      "instruments": [
        {"name": "Piano", "cue": "Keep the upper voice clear above a gentle left hand."},
        {"name": "Drums", "cue": "Use a short kick, closed hi-hat and dry rim clicks."}
      ],
      "structure": [
        {"name": "Intro", "bars": 4, "cue": "Call twice, then leave one beat empty.", "parts": {
          "Piano": {"cue": "State the rising call twice in the right hand, softer the second time."},
          "Drums": {"rest": true}
        }},
        {"name": "Build", "bars": 4, "cue": "Increase rhythmic activity without speeding up.", "parts": {
          "Piano": {"cue": "Move the call up an octave over flowing eighth-note arpeggios."},
          "Drums": {"cue": "Enter on beat one. Play rim clicks on two and four. Stop on beat three of the last bar."}
        }},
        {"name": "Reprise", "bars": 4, "variation_of": "Intro", "cue": "Return to the opening register and answer the call.", "parts": {
          "Piano": {"cue": "Play the call once. After a beat of silence, let the left hand answer in the middle register."},
          "Drums": {"rest": true}
        }}
      ]
    }
  }
}
~~~

## Choose the scope

| `composition_mode` | Required | Omit |
|---|---|---|
| `standard` | `prompt` | `structure`, `instruments` |
| `continuous` | `prompt`, `structure` | `duration`, `instruments`, `parts` |
| `arrangement` | `prompt`, `structure`, `instruments` | `duration` |

Use English for new musical descriptions, even when talking to the skill in another language. Preserve specific names, locked phrases and identifiers. The API does not translate free text. Avoid blank strings or control tags. The full request limit is 512 KiB.

## Design fields

- `prompt` is 1–4000 characters. Describe scene, genre, instruments and texture once. `standard` accepts `duration` of 1–600 seconds, default 30. Natural endings vary.
- `bpm` is an integer from 1 to 300, counted in quarter notes. For section plans the engine reads BPM from the prompt or uses 120. `meter` defaults to 4/4, numerator 1–99, denominator 2, 4, 8 or 16. Use `Dm`, `F# minor` or `Bb major` for `keyscale`. The section default is A minor.
- Optional `plan.theme`, `plan.harmony` and `plan.ending` take 1–2048 characters each. `plan.loop=true` prioritizes duration. Listen to verify the loop.
- `structure` lists 1–64 rows in playback order, totaling 1–600 s. Each requires `name` (1–48 characters, unique ignoring case, no percent signs, vertical bars, square brackets or double quotes) and `bars` (1–512). Bar 1 starts at zero.
- Each row may include `cue` (up to 320 characters), `harmony` (up to 2048) and `variation_of` (exact earlier name). A variation signals a thematic relationship and leaves the sound to ACE.
- Register 1–32 `instruments` by name (1–64 characters, unique ignoring case) or `{"name":"Piano","cue":"Keep the bass soft."}`. A shared cue can contain 2048 characters. Use the exact name in `parts` with a local cue or `{"rest":true}`. Unlisted instruments play normally.

## Execution and validation

Place `title` (1–65 characters valid as a Windows file name), `seed` (0–2147483647), `output_dir` and `ending_mode` next to `design`. `natural` is the default. `legacy` prioritizes duration. Relative paths use `workspace_dir`. Each `request_id` is 1–128 ASCII letters, digits or `_.:-`. Reuse only for an identical retry.

~~~powershell
cuelody schema openapi
cuelody schema design
cuelody schema request
cuelody schema preview
cuelody plan --example continuous
cuelody plan --example arrangement | Set-Content -Encoding utf8 .\options.json
cuelody plan .\options.json --ready
cuelody plan .\design.json --design
cuelody plan .\request.json --ready
~~~

Use `cuelody plan .\request.json --ready` for validation. `design_ready=true` and `instructions_ready=false` indicate a valid design before ACE runs. `cuelody submit .\request.json --wait` submits the job. Check `job_status` and `report.md`. See [examples and schemas](../docs/composition-if-v2/README.md).
