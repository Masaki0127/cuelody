[English](SETUP.en.md) · [日本語](SETUP.md) · [简体中文](SETUP.zh-CN.md) · [繁體中文](SETUP.zh-TW.md)

# 在 Windows 上安裝 Cuelody

在 Windows 11 x64 上以普通使用者執行 PowerShell 5.1 或 7。安裝 [Git](https://git-scm.com/)、[uv](https://docs.astral.sh/uv/) 以及構建編輯器所需的 [Node.js 24](https://nodejs.org/)。Python 由 uv 管理。生成音樂需預留約 30 GB 空間。

## 選擇環境

**預覽。** 使用獨立 Windows 賬戶及包含本次修改的工作目錄。下面的穩定版標籤尚無語言選擇功能。開發專案與正式專案請分開。開發版不要執行 `Register.cmd`。`CUELODY_HOME` 只選擇編輯器連線的引擎。即使使用 `--agents none` 也會安裝引擎和啟動器到當前賬戶。

**穩定版。** 僅在需要之前的穩定版時執行以下命令。

```powershell
git clone --branch v2.2.0 https://github.com/Masaki0127/cuelody.git
cd cuelody
```

## 基礎安裝與語言

在倉庫根目錄執行。預覽版省略第一行時跟隨系統顯示語言。可固定為 `en`、`ja`、`zh-CN` 或 `zh-TW`。恢復自動選擇時設為 `auto`。

```powershell
$env:CUELODY_LANG = 'zh-TW'
uv run engine/setup.py --agents none
& "$HOME\.local\bin\cuelody.exe" doctor
```

引擎、管理用 Python 和 FFmpeg 位於 `%LOCALAPPDATA%\Cuelody`。將 `%USERPROFILE%\.local\bin` 新增到 PATH，或執行 `uv tool update-shell` 後重新開啟 PowerShell。編輯和匯出 WAV 只需要基礎環境及編輯器。

## 註冊智慧體

從下列命令中選擇一個。省略 `--agents` 會註冊檢測到的客戶端。安裝後重啟對應客戶端。可執行 `cuelody help` 並詢問技能用法，無需作曲即可確認。註冊衝突時請先檢查已有專案。

```powershell
uv run engine/setup.py --agents claude
uv run engine/setup.py --agents codex
uv run engine/setup.py --agents claude codex
```

## 本地音樂生成

僅做編輯時可跳過 [ACE Music](https://acemusic.ai) v1 Flash v0.4.4。請參閱[固定版本與條款](../engine/ACE.zh-TW.md)，閱讀安裝程式提供的完整條款，同意後再繼續。下載中斷可再次執行相同命令。

```powershell
uv run engine/setup_ace.py
cuelody music "Original calm solo piano, no vocals" --duration 40 --wait
```

在 `outputs\cuelody` 中檢查 `audio\audio.wav` 與 `song.aim`。狀態為 `partial` 時請檢視 `report.md`。測試顯示卡為 RX 9070 GRE（12 GB，gfx1201）。檢測不到 GPU 時請檢查驅動和目標架構。其他架構尚未驗證。

## 構建與測試編輯器

```powershell
cd editor
npm.cmd ci
node node_modules/electron/install.js
npm.cmd test
npm.cmd start
```

PowerShell 禁止指令碼時使用 `npm.cmd`。缺少 Electron 時請重試 install.js 步驟。執行 `npm.cmd run dist` 在本地生成 EXE 和 ZIP。當前版本的目錄為 `editor\dist\Cuelody 2.2.0`。用 `Cuelody.exe` 或 `editor\Launch.cmd` 啟動。僅在正式安裝時，將發行包解壓到倉庫之外並使用其中的 `Register.cmd` 註冊 .aim。

請在倉庫根目錄執行引擎測試。常規測試只需要基礎環境，無需 GPU。

```powershell
& "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe" -B -X utf8 -m unittest discover -s engine
```

## 更新或移除

用 `cuelody status` 確認任務完成。執行 `cuelody stop --wait` 釋放空閒模型。正式環境請在乾淨的工作目錄中獲取標籤並切換至選定的穩定版。按原來的註冊選項重新安裝基礎環境。ACE 固定版本變化時重新安裝 ACE。正式編輯器需另行構建並重新註冊。

使用 `uv run engine/setup.py --unregister` 取消註冊。僅移除一個客戶端時加 `--agents codex` 或 `--agents claude`。請在已註冊的編輯器目錄中執行以下命令以解除檔案關聯。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Register.ps1 -Remove
```

請先備份專案和未儲存的恢復資料。完全移除還需刪除 `%LOCALAPPDATA%\Cuelody` 中的引擎、模型與任務記錄以及 `%APPDATA%\Cuelody` 中的編輯器設定和恢復資料。請保留“音樂”目錄和工作目錄內的輸出。
