[English](PROJECT.en.md) · [日本語](PROJECT.md) · [简体中文](PROJECT.zh-CN.md) · [繁體中文](PROJECT.zh-TW.md)

# 編輯 Cuelody 專案（.aim）

v2 專案包含母帶 WAV、原始演奏、段落、片段、鼓點、自動化、提示詞和歷史記錄。ACE 演奏包含 25 Hz 音樂令牌。匯入的 WAV 沒有令牌或獨立分軌。請保留原件。Cuelody 拒絕舊格式，不會覆蓋它們。

## 檢查和開啟

~~~powershell
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
~~~

`validate` 檢查檔案結構和雜湊值。`inspect` 測量已儲存的聲音，不重新作曲。MCP 使用 `submit_job`，指定 `mode="inspect"` 和 `options.source`。

~~~powershell
cuelody project open .\song.aim --folder .\take-work
cuelody project render .\preview.wav --folder .\take-work
cuelody project save .\revised.aim --folder .\take-work
cuelody project validate .\revised.aim
cuelody inspect .\revised.aim --wait
~~~

使用專用空目錄。`open` 解壓 .aim，`import` 從 WAV 開始。渲染或儲存前僅修改返回的 `model_file` 中目標欄位。保留未知欄位和生成歷史。使用其他模型 JSON 時傳入 `--model-file`。媒體路徑相對於解壓目錄。時間單位為秒，範圍包含起點、不包含終點。片段 `in` 和 `out` 指來源位置，`start` 和 `end` 指曲內位置。增益單位為 dB。

## 新增樂器

將以下內容儲存為 `add.json`。指定唯一的樂器名、指示及種子。省略 `range` 時覆蓋全曲。用段落 ID 作為 `parts` 的鍵，指定區域性指示或 `{"rest":true}`。現有音軌保留原位。將新軌靜音後與原母帶比較。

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

## 重新生成選區

另存為 `take.json`，將 `track` 和起止時間替換為實際專案值。使用 `open` 返回的工作目錄。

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

- `method="dit"` 保持演奏令牌，重新渲染音色。省略 `keep_score`。
- `method="ar"` 配合 `keep_score=false` 允許改變旋律。按樂譜改變樂器或氛圍時設為 `true`，不可用時請說明原因。省略時保持原有 API 行為。
- 來源須含 ABC 與令牌，在同軌原位置、原速度覆蓋選區，可來自舊版本。開頭拍號和 BPM 須一致，採用中的令牌須從曲首連續。ACE 獲得完整樂譜、原調性和時長。`history` 控制渲染參考的前置小節數，無樂譜時也用於演奏。
- 兩種方法均可額外渲染最多 256 幀後續令牌來引導結尾，然後丟棄該段。只修改選區。請重新開啟儲存的專案，驗證並逐取樣比較兩側。

`score`、`scoreStart`、`scoreDuration` 是可選素材欄位。`keepScore`、`arContextTokens`、`contextTokens`、`followingTokens` 記錄實際參考。片段與提示詞的 `takeGroup`、`take`、`active` 要一致。各版本保留 `ar`、`dit`、`lockAr` 和 `lockDit`。對應的 `draft` 欄位儲存未應用修改。提前指示時，`start` 仍為目標，`switchAt` 記錄切換時間。

## 編輯器的重新產生方式

編輯器重新生成演奏時會指定 `strategy`。有可用樂譜且選取範圍在 600 秒內結束時，預設選擇 `cover`。從曲首依原譜演奏到選取範圍結束，只採用選取的部分。`score` 參考曲首至選取範圍前的原演奏，`free` 使用前段演奏但不使用樂譜。如指定 `keep_score`，其值須與方式一致。省略方式時，原有 CLI 行為不變。

`cover_style` 為翻奏加入風格參考，`style` 為一般重新產生加入風格參考。編輯器單獨讀取 .aim 或 25 Hz JSON，以 `style.start`（秒）和 `style.codes`（1 至 500 個令牌）傳給 AR。歷史記錄儲存 `strategy`，並視需要記錄產生總幀數 `arGenerated`、參考起點 `styleStart`、幀數 `styleTokens` 和摘要 `styleHash`。參考路徑和參考令牌不會寫入專案。

## 用命令列比較

在 Radeon 環境下用自己的樂譜素材比較原演奏參考（`--baseline`）、翻奏和帶風格參考的翻奏。此指令碼與編輯器共用翻奏邏輯，只替換選取範圍。

~~~powershell
$python = "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe"
$common = @('--start','12','--end','20','--seed','1103','--ar','Electric guitar plays the main melody over bass and drums.','--dit','Clear guitar pick attacks, warm bass, tight drums.')
& $python -B -X utf8 tools/compare_cover.py song.aim baseline.wav @common --baseline
& $python -B -X utf8 tools/compare_cover.py song.aim cover.wav @common
& $python -B -X utf8 tools/compare_cover.py song.aim styled.wav @common --style guitar.aim --style-start 2
~~~

`--style` 接受 .aim 或 25 Hz 令牌 JSON。透過 `--track` 和 `--style-track` 選擇音軌（預設 `main`）。`--cover-lead` 同時替換前段渲染參考，可能改變入口音色。請試聽兩側銜接。

## MCP

`project` 工具接受 `workspace_dir`、`op`、`options`。按操作指定 `options.path` 與 `options.folder`。`new`、`regenerate` 和 `add_track` 需使用新的 `request_id`，透過 `job_status` 追蹤。用對應 ID 呼叫 `cancel_job`。編輯後應重新檢查渲染音訊，原測量值不再適用。
