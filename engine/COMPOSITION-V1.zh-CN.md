[English](COMPOSITION-V1.en.md) · [日本語](COMPOSITION-V1.md) · [简体中文](COMPOSITION-V1.zh-CN.md) · [繁體中文](COMPOSITION-V1.zh-TW.md)

# 详细作曲输入 v1

由引擎提出提示词的新曲请用[设计 v2](COMPOSITION-IF.zh-CN.md)。明确指定 AR 与 DiT、锁定、ABC、鼓点或素材引用时使用此处的扁平 `options` 字段。请勿与 `options.design` 混合。请求使用 `mode="music"`、绝对路径 `workspace_dir` 及新的 `request_id`。

## 范围和语言

`prompt` 指定全曲方向。`plan.theme`、`plan.harmony` 和 `plan.ending` 描述主题、和声与结尾。`cue` 是局部指示。AR 描述节奏、奏法和乐句，DiT 描述音色、力度和空间。新增指示使用英语，保留用户指定的各语言名称、乐谱、标识符和确认文本。编辑提示词后设置 `lockAr` 或 `lockDit`，需要重新提案时才解除对应项。

## 复用时间线

把以下内容保存为 UTF-8 JSON，可检查顺序、演奏目标和缺少的指示。段落名须唯一。`variation_of` 指向前面段落名。各乐器共用时间线。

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

`plan --ready` 可在不启动任务的情况下检查详细提示词。提交前请提供实际工作目录及唯一 ID。以下示例互相独立。特殊设置请参阅[曲式与乐谱](SONG-FORM.zh-CN.md)。

## 全曲

`standard` 使用 `duration`、`options.ar` 和 `options.dit` 控制全曲合奏。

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

## 分段

`continuous` 使用各段的 `structure[i].ar` 和 `structure[i].dit`，共享演奏历史。只写一次曲序，引擎根据小节数和速度计算起点。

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

## 乐器分轨

`arrangement` 增加 `instruments`。在 `structure[i].parts` 使用注册名。为演奏声部提供提示词，休止时设置 `{"rest":true}`。省略某声部时该声部仍会演奏。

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
