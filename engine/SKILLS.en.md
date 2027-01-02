[English](SKILLS.en.md) · [日本語](SKILLS.md) · [简体中文](SKILLS.zh-CN.md) · [繁體中文](SKILLS.zh-TW.md)

# Cuelody skill help

Ask in English, Japanese, Simplified Chinese or Traditional Chinese. Replace paths, titles and IDs with your own. Use `$` in Codex or `/` in Claude Code. You can also ask by name. Asking for help never starts a job.

- `$cuelody-compose` creates original songs, alternate takes and new parts.
- `$cuelody-edit` edits an existing .aim or WAV.

Use `cuelody help` followed by `cuelody-compose`, `cuelody-edit`, `modes`, `composition`, `files` or `all`. To override the system language, try `cuelody --lang en help modes`.

## cuelody-compose • Create a song

Describe the sound in your language. The skill writes new musical directions for ACE in English. It preserves your title, exact names and locked text.

~~~text
$cuelody-compose Write 30 seconds of original instrumental Artcore with clear piano and strings at 180 BPM.
$cuelody-compose Make 12 bars at 200 BPM in 4/4. Start with piano, add breakbeats at bar 5 and return to piano at bar 9. Use α 0.7 only when drums enter.
$cuelody-compose Use separate tracks at 160 BPM in 4/4. Bring in drums at bar 9 and drop them at bar 17. Bring back the theme before bar 24.
$cuelody-compose Add a high, slow flute in bars 9–16 of Song.aim. Save a copy and keep the existing tracks.
$cuelody-compose Make a new phrase for just the piano in bars 9–12 of Song.aim. Keep the drums and the original take.
$cuelody-compose Render the piano again from 12 to 18 seconds in Song.aim. Keep the performance tokens and use a softer timbre.
~~~

## cuelody-edit • Edit an existing song

Specify the file, track, range and desired result. Save as a new file to retain the original.

~~~text
$cuelody-edit Add cello to Song.aim. Use long low notes in the first half, then short strokes. Keep all existing parts and save a copy.
$cuelody-edit Mute only the kick on the separate drum track in bars 9–12 of Song.aim. Save another .aim and a WAV for review.
$cuelody-edit Fade in input/theme.wav over two seconds. Export a separate WAV.
~~~

An imported WAV or mixed track cannot be edited as separate instruments. To preserve melody and harmony while changing the arrangement, ask for a score-based retake when a score is available.

## modes • Choose how to give instructions

### Whole song

One direction for the whole song. ACE decides how to develop it.

### By section

One ensemble track with different directions at specific bars or times. Listen to verify actual entrances.

### By instrument and section

Separate tracks with individual directions and rests on a common timeline. This makes later edits to one instrument possible.

### Auto

A general brief uses the whole song. Timing cues such as “at bar 9” select sections. Specify instruments to request individual tracks.

### AR and DiT

AR generates the performance. DiT renders sound. Use DiT alone to keep performance tokens. Manual revisions lock the corresponding text. Selecting a take restores its prompts and locks.

## composition • Composition requests

For a new song use `mode="music"`. Put the musical design under `options.design`. Put `title`, `seed`, `ending_mode` and `output_dir` next to `design`. ACE proposes AR and DiT locally.

Write new `prompt`, `plan.theme`, `plan.harmony`, `plan.ending` and `cue` descriptions in English. Preserve the user's display names and fixed text.

- `standard` uses `prompt` and approximate `duration` in seconds (default 30).
- `continuous` lists `name`, `bars` and `cue` in `structure` in playback order. Use `variation_of` with the exact name of an earlier section for a thematic return.
- `arrangement` adds `instruments`. Each `parts` key must match a registered name. Supply `cue` or `{"rest":true}`. Omitted instruments play. The engine calculates start positions and skips suggestions for rests.

Use `cuelody plan --example continuous` or replace the mode. Check `cuelody plan .\request.json --ready` or `preview_design` before submission. `design_ready=true` and `instructions_ready=false` are expected before ACE runs.

`cuelody schema` takes `openapi`, `design`, `request` or `preview`. For fixed text, ABC or drum hits use the flat format shown by `cuelody plan --legacy --example standard`.

## files • Files and recovery

The default folder for skills and CLI is `outputs/cuelody/<title>/<run_id>/` in the workspace. Editor uses Cuelody under Music. Check `output_dir` after resuming or changing the destination.

Open `song.aim` to edit and `audio/audio.wav` to listen. Check `report.md`, `composition-plan.json` and `structure.json` when present. A `partial` result needs review. For `failed`, check the error and ID before resuming.

~~~text
$cuelody-compose Check the status and output folder for this run ID without starting a new job.
~~~

Use `cuelody status ID`, `cuelody resume ID --wait` and `cuelody project validate .\Song.aim`. For arguments see `cuelody music --help` or `cuelody project --help`.
