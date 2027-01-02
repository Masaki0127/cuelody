[English](COMPOSITION-V1.en.md) · [日本語](COMPOSITION-V1.md) · [简体中文](COMPOSITION-V1.zh-CN.md) · [繁體中文](COMPOSITION-V1.zh-TW.md)

# Detailed composition inputs v1

Use [design v2](COMPOSITION-IF.en.md) for new songs when the engine should propose prompts. Use the flat `options` fields here for explicit AR and DiT, locks, ABC, hit timing and source quotation. Do not mix these fields into `options.design`. Requests use `mode="music"`, an absolute `workspace_dir` and a new `request_id`.

## Scope and language

`prompt` sets the global direction. `plan.theme`, `plan.harmony` and `plan.ending` describe repeated ideas, harmony and the close. `cue` is local. AR covers rhythm, articulation and phrasing. DiT covers timbre, dynamics and space. Write new directions in English. Preserve the user's names, score, identifiers and approved text in any language. Editing a prompt sets `lockAr` or `lockDit`. Unlock only to request a new proposal for that field.

## Reuse a timeline

Save the following as UTF-8 JSON to check ordering, active targets and missing directions. Keep section names unique. Each `variation_of` points to a previous name. The timeline is shared across instruments.

~~~text
{
  "composition_mode": "continuous",
  "prompt": "Open with solo piano. Add acoustic drums only in the middle, then return to the opening piano theme.",
  "bpm": 120,
  "structure": [
    {"name": "Intro", "bars": 4, "cue": "Solo piano states a gentle two-bar theme twice."},
    {"name": "Build", "bars": 4, "cue": "Bring in acoustic drums on beat one and build intensity with a steady backbeat."},
    {"name": "Reprise", "bars": 4, "cue": "Drop the drums. Repeat the opening theme on solo piano and let the last chord ring.", "variation_of": "Intro"}
  ]
}
~~~

~~~text
cuelody plan --legacy --example standard
cuelody plan --legacy --example continuous
cuelody plan --legacy --example arrangement
cuelody plan .\song.json
cuelody plan .\song.json --ready
~~~

`plan --ready` checks detailed directions without starting a job. Supply a real workspace and unique ID before submitting. The examples below are independent. See [song form](SONG-FORM.en.md) for special controls.

## Whole song

`standard` takes `duration`, `options.ar` and `options.dit` for the full ensemble.

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "ef386e94-982f-4886-a2fc-8bc567bcea94",
  "options": {
    "composition_mode": "standard",
    "prompt": "A quiet 16-second solo piano piece at 120 BPM. Let a delicate melody rise above soft broken chords, then settle into a gentle final cadence.",
    "duration": 16, "bpm": 120, "meter": "4/4", "keyscale": "A minor",
    "ar": "Solo piano in A minor. A sparse right-hand melody floats over even broken chords and settles into a quiet cadence.",
    "dit": "Warm felt piano, close microphones, soft hammer attacks and a short room decay."
  }
}
```

## Sections

`continuous` uses `structure[i].ar` and `structure[i].dit` per section, with one performance history. Write the sequence once. The engine computes starts from bars and tempo.

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "d6de1377-5d05-4c37-a4af-b1a5d924e09f",
  "options": {
    "composition_mode": "continuous",
    "prompt": "An intimate eight-bar instrumental in A minor. Open with four bars of solo piano, bring in acoustic drums on the downbeat of bar 5, and end together in bar 8.",
    "bpm": 120, "meter": "4/4", "keyscale": "A minor",
    "plan": {"theme": "Repeat the opening two-bar piano motif in the second half.", "ending": "Resolve to A minor on the final drum hit and let the piano ring out."},
    "structure": [
      {"name": "Intro", "bars": 4, "cue": "Solo piano plays the two-bar motif twice over soft broken chords. Leave the drums silent.",
       "ar": "Solo piano introduces a gentle two-bar motif over broken chords in A minor.",
       "dit": "Warm close piano with a soft attack and a short room decay."},
      {"name": "Duet", "bars": 4, "cue": "Bring in drums on beat one. Accentuate the piano motif over the backbeat and land the final chord with the last drum hit.", "alpha": 0.8, "lead_bars": 0,
       "ar": "Piano repeats the motif as a drum kit enters with steady eighth notes and a firm backbeat. End together.",
       "dit": "The same warm piano with a dry, tight acoustic drum kit in the same small room."}
    ]
  }
}
```

## Instrument parts

`arrangement` adds `instruments`. Use the registered name in `structure[i].parts`. Provide prompts for each active part or `{"rest":true}` for silence. Omitting a part keeps it active.

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "bf03287f-102f-41b9-9976-88863c4136e2",
  "options": {
    "composition_mode": "arrangement",
    "prompt": "An intimate eight-bar instrumental in A minor with separate piano and acoustic drum tracks. Open with four bars of solo piano, bring in drums on the downbeat of bar 5, and end together in bar 8.",
    "bpm": 120, "meter": "4/4", "keyscale": "A minor",
    "plan": {"theme": "Repeat the opening two-bar piano motif in the second half.", "ending": "Resolve to A minor on the final drum hit and let the piano ring out."},
    "instruments": [
      {"name": "Piano", "cue": "Keep the two-bar melody clear above the softer left-hand chords."},
      {"name": "Drums", "cue": "Use a tight acoustic kit with a dry snare and short, crisp hi-hats."}
    ], "drum_mode": "ace",
    "structure": [
      {"name": "Intro", "bars": 4, "cue": "Start quietly with solo piano.", "parts": {
        "Piano": {"cue": "Play the motif twice over soft broken chords.",
                  "ar": "Solo piano introduces a gentle two-bar motif over broken chords in A minor.",
                  "dit": "Warm close piano with soft hammer attacks and a short room decay."},
        "Drums": {"rest": true}
      }},
      {"name": "Duet", "bars": 4, "cue": "Bring in the drums, lift the dynamics and finish together.", "parts": {
        "Piano": {"cue": "Give the returning motif stronger accents and hold the final chord.",
                  "ar": "Solo piano repeats the opening motif with stronger accents and resolves to A minor.",
                  "dit": "The same warm piano, with clearer attacks and a short room decay."},
        "Drums": {"cue": "Enter on beat one, keep a steady backbeat and close with a short fill.",
                  "ar": "Solo drum kit enters on the downbeat with eighth-note hi-hats and a steady backbeat. Finish with a short fill.",
                  "dit": "Dry close acoustic drum kit, tight kick and crisp snare."}
      }}
    ]
  }
}
```
