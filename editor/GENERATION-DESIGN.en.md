[English](GENERATION-DESIGN.en.md) · [日本語](GENERATION-DESIGN.md) · [简体中文](GENERATION-DESIGN.zh-CN.md) · [繁體中文](GENERATION-DESIGN.zh-TW.md)

# From musical directions to an editable project

The Editor and engine use the same planning and rendering code. The UI language belongs to the user profile, separate from the musical request. Human-authored names and instructions, locked text and the identifiers in an .aim survive language changes. [ACE Music](https://acemusic.ai) provides local proposals and synthesis.

## Planning

The global prompt describes the common sound. Each active section and instrument has a source direction and a pair of AR and DiT prompts. A preview does not commit audio. Editing one prompt locks that field. Rests have no proposal. The confirmed prompts, actual source, seed and lock flags belong to the take. Adopting another take restores them together.

In standard mode one pair covers the song. Continuous mode shares a single performance history across a timeline. Arrangement mode gives each instrument its own history on a common clock. At 120 BPM, 4/4, the first three eight-bar blocks start at 0, 16 and 32 s. A one-bar lead into bar 9 switches AR conditioning at 14 s. α emphasizes the change at the entrance. Explicit rests and existing curves constrain these controls.

## Boundaries and endings

AR works at 25 frames/s. DiT windows include at most 768 frames (30.72 s). With 256 previous frames, 240 stay fixed and up to 16 are redrawn. This leaves 512 frames for new audio. Long sections can be divided with the same text. Only the actual ending should determine the final decay.

The Editor defaults to Cover when the full score is usable and the selection ends within 600 s. Scored modes use the full ABC, original plan duration and key. Cover generates from frame zero with the first selected prompt. Later prompt changes and α keep their positions in the selection. The new lead-in is discarded. Score + original performance uses the original performance up to the selection instead. Standard retakes use only recent history.

Both style modes put up to 500 reference tokens in the ACE style slot. These tokens never enter the performance prefix, DiT input or project media. DiT uses the active lead-in limited by the history setting. With or without a score, AR retakes and DiT-only renders may append up to 256 contiguous following tokens with the active sound prompts. A window boundary at the selection end lets the next window redraw up to 0.64 s. The entire render including both contexts fits within 15,000 frames. Both contexts are trimmed and only the selected range is mixed. No following tokens means no extra window.

Natural endings record the model stop, audible tail and selected attempt. Up to two ending retries may run in the same job. Loop or legacy requests prioritize duration. Listen before accepting any ending.

## Editing and persistence

Adding an instrument creates a separate performance. Whole-song regeneration preserves locked clips, rests, gaps, muted tracks, hits and later overdubs. Prompt locks preserve text while clip locks protect sound. Save a copy, reopen it and compare the master outside a retake sample for sample. For a new layer compare with the new track muted.
