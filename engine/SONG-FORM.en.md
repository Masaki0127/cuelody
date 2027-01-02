[English](SONG-FORM.en.md) · [日本語](SONG-FORM.md) · [简体中文](SONG-FORM.zh-CN.md) · [繁體中文](SONG-FORM.zh-TW.md)

# Song form, scores and checks

The [v2 design](COMPOSITION-IF.en.md) covers normal requests. These controls also support [detailed input](COMPOSITION-V1.en.md) for direct scores, fixed prompts and explicit performance changes.

## Timing and entrances

Use one global meter and quarter-note BPM. Seconds per bar = 240 × numerator ÷ denominator ÷ BPM. Bar 1 begins at 0 s. Use 1–64 unique sections of 1–512 bars each, totaling 1–600 s. With explicit `start_bar` or `start_seconds`, align both to the same position and avoid gaps or overlap. Round partial bar counts up when timing by seconds.

For a transition after at least two bars, `lead_bars=1` can advance the AR direction by one bar. α ranges from 0 to 1 and strengthens the change near the target. It starts at 0 for the opening. The next direction or the song end limits the effect. In an instrument plan, explicit rest suppresses generation and ends continuous history for that part.

## Drums and quotation

For independent hits use `drum_mode="hits"`. The patterns are `off`, `four`, `breakbeat`, `no_kick`, `hat`, `kick` and `half`. A fill uses `fill_beats` (0–8 within the section). `velocity` ranges from 0.05 to 1. When using instrument stems, a separate kit is unnecessary in hit mode.

Use `variation_of` to suggest a return. For explicit reuse, select the detailed quotation workflow with `quote_bars` and a source section. Allow time for a new response and check the join. Quotation-only fields such as `history`, `gain`, `end_gain` and `effects` are separate from normal prompt switching.

## Score workflow

- Use `score_only=true` without supplied notes or ABC for a score draft. No WAV or editable project is generated in that step.
- Supply `score` or `--score FILE.abc` as UTF-8 ABC of up to 64 KiB. Include meter, unit length, tempo and key. Put complete bars after `K:`. All voices in each section must have equal bar counts. Keep section names and order consistent.
- Alternatively fill `melody` and `chords` for every section with one entry per bar. Provide `bpm` and `keyscale`. The unit is a sixteenth note, so 4/4 takes 16 units and 6/8 takes 12. The engine does not fill in omitted bars.

## Listening and recovery

A natural close allows up to two retries in the same job. `ending_mode="legacy"` and `plan.loop=true` prioritize duration. Inspect the last 100 ms RMS and final 10 ms peak, then listen. A waveform alone cannot establish why the model stopped.

Check `structure.json` and `report.md` for score length, tempo, repeated bars, silence, onset density and bass energy. From the second section onward specify only one of `min_rise_db` and `min_drop_db`, above 0 and up to 120 dB. A score time is a prediction. Compare returns and transitions by ear. Keep the result of a partial job and review the flagged times before deciding whether to edit or submit a new design.
