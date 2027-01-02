[English](THIRD_PARTY.md) · [日本語](THIRD_PARTY.ja.md) · [简体中文](THIRD_PARTY.zh-CN.md) · [繁體中文](THIRD_PARTY.zh-TW.md)

# 第三者のソフトウェアとモデル

[LICENSE](LICENSE)（MIT）の対象は、このリポジトリのコードと文書だけです。次のものはリポジトリに含まれません。導入やビルドのときに利用者の PC へダウンロードされ、それぞれの条件が適用されます。

## 音楽生成　ACE Music

| 対象 | 条件 |
|---|---|
| ACE Music v1 Flash のコードと CLI（v0.4.4） | [Apache-2.0](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE) |
| ACE Music v1 Flash の重み | [ACE Music v1 Flash Community License Agreement](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE)（TimeDomain, Inc.） |

重みの規約は MIT とは異なります。利用や改変版の公開の前に全文を確認してください。特に関係する条件の要約です。

- 重みを使う製品やサービスを他者に提供するときは、作曲や再生の画面に「[ACE Music](https://acemusic.ai)」をリンク付きで表示します。CLI ではヘルプと文書、リポジトリでは README にも必要です。**Cuelody を改変して公開するときも、この表示を残してください。**
- 本人と関連会社の年間売上の合計が50万米ドルを超える場合や、生成機能を他者に提供するサービスでは、個別の許諾が必要になることがあります。
- 出力をほかの AI モデルの学習に使うことは制限されています。

## 実行環境

| 対象 | 条件 | 用途 |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/legal.html)（共有ライブラリ版） | LGPL | 音声の変換と伸縮 |
| CPython 3.12、3.14 | PSF License | 実行環境 |
| [ROCm](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html) と AMD 版 [PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE) | 各コンポーネントの条件 | GPU での生成 |
| 管理用の Python パッケージ（[manager.lock](engine/manager.lock)） | MIT、BSD、Apache-2.0、PSF、MPL-2.0（certifi） | キュー、MCP、音声処理 |
| ACE 用の Python パッケージ（[ace.lock](engine/ace.lock)） | MIT、BSD、Apache-2.0、ISC、PSF、MPL-2.0（tqdm の一部）ほか | 生成 |

導入した管理用パッケージの版とライセンスの一覧は `%LOCALAPPDATA%\Cuelody\app\manager-packages.json` にあります。

## Editor

| 対象 | 条件 | 配布物での扱い |
|---|---|---|
| [Electron](https://github.com/electron/electron/blob/main/LICENSE) と Chromium | MIT、各コンポーネントの条件 | `LICENSE`、`LICENSES.chromium.html` |
| React、React DOM、Scheduler | MIT | `ThirdPartyNotices.txt` |
| [Lucide](https://lucide.dev/license) | ISC、MIT | `ThirdPartyNotices.txt` |
| ビルドにだけ使うパッケージ | MIT、Apache-2.0、BlueOak-1.0.0、ISC | 含まれません |
