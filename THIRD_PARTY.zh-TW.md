[English](THIRD_PARTY.md) · [日本語](THIRD_PARTY.ja.md) · [简体中文](THIRD_PARTY.zh-CN.md) · [繁體中文](THIRD_PARTY.zh-TW.md)

# 第三方軟體與模型

[MIT 許可](LICENSE) 適用於此倉庫自身的程式碼和文件。下列元件在安裝或構建過程中另行下載，適用各自的條款。

## 使用 [ACE Music](https://acemusic.ai) 生成音樂

ACE Music v1 Flash v0.4.4 程式碼和 CLI 使用 [Apache-2.0](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE)。模型權重另適用 TimeDomain, Inc. 的 [ACE Music v1 Flash 社羣許可協議](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE)。使用或再分發前請閱讀完整條款。以下為專案現有宣告的摘要。

- 分發修改版時，在作曲與播放介面、CLI 說明、文件及 README 中保留帶連結的 [ACE Music](https://acemusic.ai) 標識。
- 含關聯公司的年收入合計超過 50 萬美元，或透過服務向他人提供生成功能時，可能需要另行許可。
- 將輸出用於訓練其他 AI 模型受到限制。

## 執行環境

| 元件 | 條款 | 用途 |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/legal.html) | LGPL | 使用共享庫進行轉換與伸縮 |
| CPython 3.12、3.14 | PSF License | 執行環境 |
| [ROCm](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html)、[AMD PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE) | 各元件許可 | GPU 生成 |
| [manager.lock](engine/manager.lock) | MIT、BSD、Apache-2.0、PSF、MPL-2.0（certifi） | 佇列、MCP 和音訊處理 |
| [ace.lock](engine/ace.lock) | MIT、BSD、Apache-2.0、ISC、PSF、MPL-2.0（tqdm 部分程式碼）等 | 生成 |

已安裝的管理用套件版本及許可見 `%LOCALAPPDATA%\Cuelody\app\manager-packages.json`。

## 編輯器

| 元件 | 條款 | 分發 |
|---|---|---|
| [Electron](https://github.com/electron/electron/blob/main/LICENSE) 和 Chromium | MIT 及各元件許可 | `LICENSE`、`LICENSES.chromium.html` |
| React, React DOM, Scheduler | MIT | `ThirdPartyNotices.txt` |
| [Lucide](https://lucide.dev/license) | ISC, MIT | `ThirdPartyNotices.txt` |
| 構建工具 | MIT、Apache-2.0、BlueOak-1.0.0、ISC | 不包含在發行包中 |
