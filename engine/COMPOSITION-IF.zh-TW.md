[English](COMPOSITION-IF.en.md) · [日本語](COMPOSITION-IF.md) · [简体中文](COMPOSITION-IF.zh-CN.md) · [繁體中文](COMPOSITION-IF.zh-TW.md)

# 作曲設計 v2

以 `mode="music"` 提交一個 `options.design`。客戶端描述音樂，本地引擎計算時間線，ACE 提出 AR 和 DiT。固定提示詞、樂譜、指定鼓點或素材引用請單獨使用[詳細輸入 v1](COMPOSITION-V1.zh-TW.md)。

## 完整請求

將 `workspace_dir` 替換為已存在的本地絕對路徑，生成新的 `request_id`，儲存為 UTF-8 格式的 `request.json`。MCP 的 `preview_design` 省略 `request_id`。呼叫 `submit_job` 時提供全部四項。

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

## 選擇範圍

| `composition_mode` | 必填 | 省略 |
|---|---|---|
| `standard` | `prompt` | `structure`, `instruments` |
| `continuous` | `prompt`, `structure` | `duration`, `instruments`, `parts` |
| `arrangement` | `prompt`, `structure`, `instruments` | `duration` |

可以用四種語言與技能交流，新增音樂描述採用英語。指定名稱、固定文字和識別符號保持原樣。API 不會自動翻譯自由文字。請勿使用空字串或控制標籤。請求總長上限為 512 KiB。

## 設計欄位

- `prompt` 為 1 至 4000 個字元，一次描述場景、風格、樂器和音色。`standard` 的 `duration` 為 1 至 600 秒，預設 30 秒。自然結束時可能浮動。
- `bpm` 是 1 至 300 的整數，按四分音符計算。分段時可從提示詞讀取 BPM，否則用 120。`meter` 預設 4/4，分子 1 至 99，分母 2、4、8 或 16。`keyscale` 範例為 `Dm`、`F# minor` 或 `Bb major`。分段預設 A minor。
- 可選的 `plan.theme`、`plan.harmony`、`plan.ending` 各為 1 至 2048 個字元。`plan.loop=true` 優先滿足時長，請試聽迴圈銜接。
- `structure` 按曲序列出 1 至 64 行，總長 1 至 600 秒。每行必填 `name`（1 至 48 字元，忽略大小寫後唯一，禁用百分號、豎線、方括號和雙引號）和 `bars`（1 至 512）。第一小節從零秒開始。
- 每行可提供 `cue`（最多 320 字元）、`harmony`（最多 2048 字元）及 `variation_of`（與較早段落名完全一致）。變奏說明主題關係，實際聲音由 ACE 生成。
- `instruments` 註冊 1 至 32 件樂器，使用名稱（1 至 64 字元，忽略大小寫後唯一）或 `{"name":"Piano","cue":"Keep the bass soft."}`。通用指示最多 2048 字元。`parts` 以完全一致的名稱為鍵，指定區域性 cue 或 `{"rest":true}`。省略的樂器照常演奏。

## 執行與驗證

將 `title`（合法 Windows 檔名，1 至 65 字元）、`seed`（0 至 2147483647）、`output_dir` 和 `ending_mode` 放在 `design` 同級。預設 `natural`，`legacy` 優先滿足時長。相對路徑以 `workspace_dir` 為基準。`request_id` 使用 1 至 128 個 ASCII 英文字母、數字或 `_.:-`，僅相同請求重試時重用。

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

用 `cuelody plan .\request.json --ready` 驗證。`design_ready=true` 且 `instructions_ready=false` 表示設計有效，尚未執行 ACE。使用 `cuelody submit .\request.json --wait` 提交任務。透過 `job_status` 和 `report.md` 檢視進度與結果。參閱[範例與架構](../docs/composition-if-v2/README.zh-TW.md)。
