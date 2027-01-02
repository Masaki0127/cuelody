[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody 引擎與命令列

編輯器、`cuelody` 命令和 MCP 伺服器共用本地引擎。參閱[安裝指南](../docs/SETUP.zh-TW.md)部署基礎引擎。作曲、重新生成和生成提示詞需要 [ACE Music](https://acemusic.ai)。Claude Code 和 Codex 的用法請看[技能與範例](SKILLS.zh-TW.md)。

## 語言

預設跟隨系統顯示語言。使用 `--lang auto`、`--lang en`、`--lang ja`、`--lang zh-CN` 或 `--lang zh-TW` 為單次命令覆蓋 `CUELODY_LANG`。安裝程式與 MCP 也可使用此環境變數。修改後重啟伺服器即可更新工具描述。單獨檢視某種語言的說明時可呼叫 `skill_help(topic="composition", lang="zh-TW")`。

排隊任務記錄提交時的語言，用於進度及報告。僅切換顯示語言並重用相同 ID 不會建立額外任務。JSON 欄位、狀態碼、識別符號、檔案路徑和使用者輸入保留原意。無需遠端翻譯 API。

## PowerShell 範例

請分別執行各範例。`plan` 與 `schema` 不生成聲音。確認請求後再提交。省略 `--wait` 會立即返回任務 ID。

```powershell
cuelody --lang zh-TW help modes
cuelody doctor
cuelody plan --example arrangement
cuelody schema request
cuelody plan .\request.json --ready
cuelody submit .\request.json --wait
cuelody music "Original upbeat piano game theme, no vocals" --bpm 190 --duration 90 --wait
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
```

請用實際 ID 替換 `RUN_ID`。`job_id` 和 `run_id` 標識同一次執行。省略 ID 的 `status` 顯示共享佇列。

```powershell
$id = 'RUN_ID'
cuelody status
cuelody status $id
cuelody wait $id
cuelody cancel $id
cuelody resume $id --wait
cuelody start --wait
cuelody stop --wait
```

只有通訊中斷後重試相同內容時才重用 `--request-id`。取消僅作用於指定任務，載入模型時請等待確認。恢復會建立新的執行並驗證先前的雜湊值。可用 `--output-dir` 修改父目錄。start 預載入 ACE，stop 釋放空閒的受管程序。

## 檔案與結果

請檢視 `output_dir`。命令和技能的預設儲存位置為工作目錄下的 `outputs\cuelody\<曲名>\<运行ID>`。檔案因操作而異。

| 檔案 | 用途 |
|---|---|
| `audio/audio.wav` | 檢查後的音訊 |
| `song.aim` | 含版本、令牌、提示詞及位置的可編輯專案 |
| `composition-design.json`、`composition-plan.json` | 提交的設計與實際指示 |
| `structure.json` | 段落、時間、音量和起音 |
| `score.abc`、`ace-plan.json` | 可獲取時的內部樂譜和生成條件 |
| `manifest.json` | 版本、種子、雜湊值、耗時和恢復資訊 |
| `report.md`、`report.json` | 檢查結果和待確認時間 |

`completed` 表示透過檢查。`partial` 時請在標記處試聽。`failed` 或 `cancelled` 的中間檔案不能當成成品。安裝目錄為 `%LOCALAPPDATA%\Cuelody`。`app` 存放程式碼與手冊，`env` 為管理用 Python，`ffmpeg` 為音訊工具，`ace` 和 `ace.json` 用於生成，`state` 儲存任務記錄，`logs` 儲存診斷日誌。

## 參考資料

- [創作新曲和 JSON v2](COMPOSITION-IF.zh-TW.md) · [詳細輸入 v1](COMPOSITION-V1.zh-TW.md)
- [曲式與樂譜](SONG-FORM.zh-TW.md) · [專案編輯](PROJECT.zh-TW.md) · [模型安裝](ACE.zh-TW.md)
