[English](SKILLS.en.md) · [日本語](SKILLS.md) · [简体中文](SKILLS.zh-CN.md) · [繁體中文](SKILLS.zh-TW.md)

# Cuelody 技能說明

可以使用英語、日語、簡體中文或繁體中文提問。請替換曲名、路徑和執行 ID。Codex 中用 `$`，Claude Code 中用 `/`，也可直接提及 Cuelody。檢視說明不會啟動任務。

- `$cuelody-compose` 用於創作原創樂曲、製作其他版本和新增樂器。
- `$cuelody-edit` 用於編輯現有的 .aim 或 WAV。

在 `cuelody help` 後加上 `cuelody-compose`、`cuelody-edit`、`modes`、`composition`、`files` 或 `all`。要臨時切換系統預設的語言，請用 `cuelody --lang zh-TW help modes`。

## cuelody-compose • 創作新曲

請用自己熟悉的語言描述音樂。技能會用英語為 ACE 撰寫新的音樂指示，保留指定的曲名、名稱和固定文字。

~~~text
$cuelody-compose 創作一首 30 秒、180 BPM 的原創 Artcore 純音樂，用清澈的鋼琴和絃樂。
$cuelody-compose 寫 12 小節 200 BPM、4/4 的樂曲。開頭只有鋼琴，第 5 小節加入碎拍，第 9 小節回到鋼琴。僅在鼓聲加入時使用 α 0.7。
$cuelody-compose 按樂器分軌創作 160 BPM、4/4 的樂曲。第 9 小節加入鼓聲，第 17 小節移除，在第 24 小節前再現主題。
$cuelody-compose 在 Song.aim 第 9 到 16 小節加入緩慢的高音長笛。保留原音軌，另存新檔案。
$cuelody-compose 僅重新生成 Song.aim 第 9 到 12 小節的鋼琴樂句，保留鼓聲和原版本。
$cuelody-compose 僅重新渲染 Song.aim 第 12 到 18 秒的鋼琴。保留演奏令牌，改為柔和音色。
~~~

## cuelody-edit • 編輯已有樂曲

請指定檔案、音軌、範圍和所需效果。另存新檔案以保留原件。

~~~text
$cuelody-edit 在 Song.aim 新增大提琴。前半段拉低音長音，後半段改成短音。保留現有聲部並另存。
$cuelody-edit 只將 Song.aim 獨立鼓軌第 9 到 12 小節的底鼓靜音。另存 .aim 和試聽 WAV。
$cuelody-edit 給 input/theme.wav 加上兩秒淡入，匯出另一個 WAV。
~~~

匯入的 WAV 或合奏音軌無法按單件樂器編輯。希望改變編曲並保留旋律和和絃時，請在有樂譜時要求使用樂譜重新生成。

## modes • 選擇指示方式

### 全曲指示

提供全曲指示，具體發展由 ACE 決定。

### 分段指示

在合奏音軌的指定小節或時間切換指示。請試聽確認實際進入位置。

### 按樂器和段落指定

各樂器共享時間線，獨立設定演奏和休止。以後可以單獨編輯某件樂器。

### 自動

一般描述使用全曲指示。“從第 9 小節開始”等時間提示會選擇分段。需要獨立音軌時請指定樂器。

### AR 與 DiT

AR 生成演奏，DiT 渲染聲音。只用 DiT 可以保留演奏令牌。手動修改會鎖定相應文字。選擇版本會恢復該版本的提示詞和鎖定狀態。

## composition • 作曲請求

新曲使用 `mode="music"`。音樂設計放入 `options.design`，`title`、`seed`、`ending_mode` 和 `output_dir` 與 `design` 同級。ACE 在本地提出 AR 和 DiT。

新增的 `prompt`、`plan.theme`、`plan.harmony`、`plan.ending` 和 `cue` 描述用英語撰寫。保留使用者指定的顯示名稱和固定文字。

- `standard` 使用 `prompt` 和目標秒數 `duration`（預設 30）。
- `continuous` 在 `structure` 中按演奏順序列出 `name`、`bars` 和 `cue`。用 `variation_of` 引用之前的段落名來再現主題。
- `arrangement` 增加 `instruments`。`parts` 的鍵須與註冊名一致。提供 `cue` 或 `{"rest":true}`。未列出的樂器照常演奏。引擎計算開始位置，休止時不會生成提案。

用 `cuelody plan --example continuous` 檢視範例，也可更換模式。提交前用 `cuelody plan .\request.json --ready` 或 `preview_design` 檢查。ACE 執行前 `design_ready=true` 且 `instructions_ready=false` 屬正常情況。

`cuelody schema` 接受 `openapi`、`design`、`request` 或 `preview`。固定文字、ABC 或鼓點使用 `cuelody plan --legacy --example standard` 展示的扁平格式。

## files • 儲存位置和恢復

技能和 CLI 預設儲存在工作目錄的 `outputs/cuelody/<曲名>/<运行ID>/`。編輯器使用“音樂”中的 Cuelody 目錄。恢復或更改路徑後請檢查 `output_dir`。

用 `song.aim` 編輯，用 `audio/audio.wav` 試聽。檢視生成的 `report.md`、`composition-plan.json` 和 `structure.json`。`partial` 表示需要確認。`failed` 時請先核對錯誤及執行 ID。

~~~text
$cuelody-compose 檢查這個執行 ID 的狀態和輸出目錄，不啟動新任務。
~~~

使用 `cuelody status ID`、`cuelody resume ID --wait` 和 `cuelody project validate .\Song.aim`。引數請見 `cuelody music --help` 或 `cuelody project --help`。
