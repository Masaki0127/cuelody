[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody

在 Windows 電腦上作曲和編輯音樂。描述樂器的進出時間與樂曲變化，使用 [ACE Music](https://acemusic.ai) v1 Flash 在本地生成，然後直接在時間線上編輯。

> **開發預覽**　當前程式碼支援英語、日語、簡體中文和繁體中文。穩定版 `v2.2.0` 尚未包含這項改動。請參閱[安裝與隔離](docs/SETUP.zh-TW.md)，在單獨的環境中試用開發版。

![Cuelody 時間軸和版本比較](docs/images/editor.zh-TW.png)

## 第一個專案

1. 開啟編輯器，新建樂曲。試試“前八小節鋼琴獨奏，第九小節加入鼓聲，然後輕柔地再現主題”。可以選擇合奏或分軌。
2. 選擇範圍，更換演奏或用不同音色重新渲染相同音符。在同一位置比較版本。樂譜可用時可用它引導重新生成。
3. 分割、移動、伸縮片段，新增音軌，編輯淡入淡出、鼓點和效果。將音訊、指示、版本和位置一起儲存到 `.aim` 專案，匯出 WAV 試聽。

編輯器預設跟隨系統顯示語言。可在語言選單中手動選擇或切回自動。沒有匹配語言時使用英語。曲名、已有指示和檔案保持原樣，無需翻譯服務。

## 環境要求和安裝

| 用途 | 要求 |
|---|---|
| 編輯和匯出 WAV | Windows 11 x64 與 [uv](https://docs.astral.sh/uv/) |
| 構建編輯器 | 另需 [Node.js](https://nodejs.org/) 24 |
| 生成或重新生成 | AMD Radeon 和約 30 GB 可用空間。已測試 RX 9070 GRE（12 GB）。 |

請在**獨立的開發使用者環境**中，從倉庫根目錄按照[安裝說明](docs/SETUP.zh-TW.md)操作。基礎安裝會部署引擎和命令。需要生成音樂時，請在單獨安裝 ACE 時閱讀模型條款。

```powershell
uv run engine/setup.py --agents none
uv run engine/setup_ace.py
cd editor
npm.cmd ci
node node_modules/electron/install.js
npm.cmd start
```

## 命令列、Claude Code 與 Codex

```powershell
cuelody --lang zh-TW help
cuelody plan --example continuous
cuelody music "Original upbeat piano theme, no vocals" --bpm 160 --duration 90 --wait
```

註冊智慧體後，在 Codex 中使用 `$cuelody-compose` 和 `$cuelody-edit`，Claude Code 中用 `/`。可用任一支援的語言提出請求。技能會用英語為 ACE 撰寫新的音樂指示。

## 使用手冊

- [安裝、更新和故障排除](docs/SETUP.zh-TW.md)
- [編輯器和快捷鍵](editor/README.zh-TW.md) · [生成與重新生成](editor/GENERATION-DESIGN.zh-TW.md)
- [技能和範例](engine/SKILLS.zh-TW.md) · [引擎與命令列](engine/README.zh-TW.md)
- [作曲介面 v2](engine/COMPOSITION-IF.zh-TW.md) · [專案操作](engine/PROJECT.zh-TW.md) · [ACE 版本](engine/ACE.zh-TW.md)

## 許可

程式碼和文件使用 [MIT 許可](LICENSE)。ACE Music 權重適用單獨條款。商業使用或再分發前請閱讀[第三方說明](THIRD_PARTY.zh-TW.md)。
