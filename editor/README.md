[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody Editor

Open a `.aim` project or import a WAV. For original music, choose **New**. Audio generation uses [ACE Music](https://acemusic.ai) v1 Flash. You can edit, audition and export without a GPU once the base engine is installed.

## Language and launch

The language menu in the top bar starts on **Auto (OS)**. Cuelody follows the first supported display language, defaulting to English. Choose English, 日本語, 简体中文 or 繁體中文 to remember an override on this PC. Switching preserves your draft and the current project. Return to Auto to follow Windows again. System file pickers can still use the Windows language.

Launch `Cuelody.exe` or open an associated .aim. In development use `npm.cmd start` in `editor`. Keep the installed engine and the Editor on matching revisions. Register file associations only from the permanent release folder.

## Start a song

- **Whole song** uses a single pair of performance and sound prompts. Set an approximate duration and give the overall direction once.
- **By section** uses a single ensemble. Give each section a name, bar count and cue. At 120 BPM in 4/4, four bars last eight seconds.
- **By instrument and section** uses separate tracks. Each instrument can play or rest in each section. Choose ACE drums for a performance or a hit lane for individual beats.
- **Auto** uses the brief. Try “Start with piano and bring in drums at bar 9.” For precise timing use an explicit section table.

Preview the prompts before starting. AR describes phrasing and performance. DiT describes the sound and recording space. You can edit and lock either prompt or enter both manually. Rethinking leaves locked fields alone. Wording in different languages can lead to different model suggestions. Check the actual instructions before rendering.

Natural endings allow time for decay and up to two retries of the ending. Turn this off for strict length or a loop. A `partial` result includes review notes in `report.md`.

## Edit the timeline

1. Click the title or tempo to set title, BPM, meter and key. WAV import starts at 120 BPM. Changing BPM adjusts the grid.
2. Click the ruler to seek. Drag across the ruler or waveform to select. Hold Alt to bypass snapping, or use start and end fields in seconds. Resize the lower panel by dragging its upper edge.
3. Name a range without changing its audio. Removing a label keeps the sound. Moving, duplicating, resizing or deleting a section also affects clips, hits, directions and automation. You can insert four empty bars. Detected transitions are estimates.
4. Select clips to split, move, stretch, fade or change gain. M mutes a track and S solos it. Monitor volume is independent of export level. Lock a range to protect its audio and tokens. Placing a copied range replaces content on that track.
5. In the hits lane, click to add or select, drag to move and right-click to delete. Edit hi-hats, snare, kick, fills, velocity and timing. Guides are silent. Mixed WAV files have no separate stems.
6. Use automation points for volume, filter, reverb, delay and ducking. α and history are generation settings. History uses the value at the start. Inspect source times and codes in the token panel.

## Revise a performance

The song prompt describes the whole piece. Local prompts describe particular sections or instruments. Select a prompt to view the full text. Editing the global draft keeps local instructions. Review the affected tracks before regenerating a whole song. Locked clips, rests, gaps, muted performances, hits and overdubs are preserved. A prompt lock protects text. A clip lock protects audio.

### Choose a retake method

Select a track and range, then click **Regenerate performance**. Click the method name next to **Regenerate** to compare all five methods and their descriptions. A gold star marks the recommended method for this range. A check marks your current choice. Select a method or press Esc to cancel. The Editor remembers your choice until you open another project or reopen the song.

| Method | When to use it |
|---|---|
| Cover (default) | Change the instruments or mood. ACE plays the original score from the beginning through the selection and keeps only the selected part. Later edits take longer. |
| Cover + style reference | Play a cover with a sample performance as a style guide. |
| Score + original performance | Stay close to the melody and chords using the score and the original performance up to the selection. |
| Standard retake | Change the melody with a prompt and recent performance context, without a score. |
| Style reference | Guide a standard retake with a sample performance. |

For either style method, click **Choose reference…** and open your own `.aim` with performance tokens or a 25 Hz token JSON file. Choose a passage if more than one is available. Set its start and duration in 0.04 s steps, up to 20 s. The sample audio stays out of the mix. WAV encoding is unavailable. Select the reference again after reopening the project.

A score must cover the selection on the same track at its original position and speed. Tokens must be continuous from the beginning. The initial meter and BPM must match. Previous takes can supply the score. Without a usable score, the default is **Standard retake**. For selections ending after 600 s with a score, the default is **Score + original performance**. The Editor explains unavailable choices. Listen to the takes to check the result.

Choose **Render audio only** for timbre changes with fixed tokens. Both methods can render up to 10.24 s of following tokens for context, then discard that extra sound. Use the headphones to audition takes before adopting one. Selecting a take restores its prompts and locks. Review seeds and settings in history.

Use **Add instrument** for a new track over the whole song or a chosen range. Specify the name, direction, seed and any section rests. Mute the new track to compare with the previous mix. To replace one instrument in a mixed recording you need its separate track.

## Save, restore and export

Save a copy before experimenting. Reopen recent projects or a recovery entry from the library. Instant playback favors responsiveness and can change pitch when stretching. Use the rendered preview to hear pitch-preserving stretch, effects, pan and transitions before WAV export. The shared renderer supports songs up to 20 minutes.

| Shortcut | Action |
|---|---|
| Space / Home / L | Play or pause / start / loop selection |
| ← / → / S | Move by grid / split at playhead |
| + / − / F / 0 | Zoom in / out / selection / song |
| Ctrl / Shift + wheel | Zoom / horizontal scroll |
| Ctrl+N / Ctrl+O / Ctrl+I | New / open / import WAV |
| Ctrl+S / Ctrl+Shift+S / Ctrl+E | Save / save as / export WAV |
| Ctrl+Z / Ctrl+Y / F1 | Undo / redo / guide |
