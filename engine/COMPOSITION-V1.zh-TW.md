[English](COMPOSITION-V1.en.md) · [日本語](COMPOSITION-V1.md) · [简体中文](COMPOSITION-V1.zh-CN.md) · [繁體中文](COMPOSITION-V1.zh-TW.md)

# 詳細作曲輸入 v1

由引擎提出提示詞的新曲請用[設計 v2](COMPOSITION-IF.zh-TW.md)。明確指定 AR 與 DiT、鎖定、ABC、鼓點或素材引用時使用此處的扁平 `options` 欄位。請勿與 `options.design` 混合。請求使用 `mode="music"`、絕對路徑 `workspace_dir` 及新的 `request_id`。

## 範圍和語言

`prompt` 指定全曲方向。`plan.theme`、`plan.harmony` 和 `plan.ending` 描述主題、和聲與結尾。`cue` 是區域性指示。AR 描述節奏、奏法和樂句，DiT 描述音色、力度和空間。新增指示使用英語，保留使用者指定的各語言名稱、樂譜、識別符號和確認文字。編輯提示詞後設定 `lockAr` 或 `lockDit`，需要重新提案時才解除對應項。

## 複用時間線

把以下內容儲存為 UTF-8 JSON，可檢查順序、演奏目標和缺少的指示。段落名須唯一。`variation_of` 指向前面段落名。各樂器共用時間線。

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

`plan --ready` 可在不啟動任務的情況下檢查詳細提示詞。提交前請提供實際工作目錄及唯一 ID。以下範例互相獨立。特殊設定請參閱[曲式與樂譜](SONG-FORM.zh-TW.md)。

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

`continuous` 使用各段的 `structure[i].ar` 和 `structure[i].dit`，共享演奏歷史。只寫一次曲序，引擎根據小節數和速度計算起點。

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

## 樂器分軌

`arrangement` 增加 `instruments`。在 `structure[i].parts` 使用註冊名。為演奏聲部提供提示詞，休止時設定 `{"rest":true}`。省略某聲部時該聲部仍會演奏。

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
