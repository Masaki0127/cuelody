# Cuelody

曲のどこで、どの楽器が、どう変わるかを言葉で指示して作曲し、そのまま編集できる Windows 用のツールです。生成も編集も自分の PC で動きます。

音楽の生成には [ACE Music](https://acemusic.ai) v1 Flash を使います。[導入する版と実行環境](engine/ACE.md)を固定しています。

> **English** — Cuelody is a local composer and editor for Windows. Describe a song section by section and instrument by instrument, generate it with [ACE Music](https://acemusic.ai) v1 Flash on an AMD Radeon GPU, then edit the result on a timeline. It works from the desktop editor, the `cuelody` command, Claude Code and Codex. The documentation and the interface are in Japanese.

![Cuelody の編集画面](docs/images/editor.png)

## できること

- **区間ごとの指示**　「最初の8小節はピアノだけ、9小節目からドラムを入れて」のように、曲の途中で指示を切り替えます。
- **楽器ごとの指示**　楽器別にトラックを作り、出入りや休止を指定します。後から楽器だけを足すこともできます。
- **部分的な作り直し**　選んだ範囲の演奏や音色だけを再生成し、テイクを聴き比べます。元のテイクは残ります。
- **タイムライン編集**　移動、分割、伸縮、音量、フェード、打点、エフェクトを編集し、WAV に書き出します。
- **Claude Code と Codex**　日本語で頼むと、スキルが構成を設計して作曲や編集を進めます。

曲は `.aim` という1つのファイルに、音源、指示、テイク、配置をまとめて保存します。

## 必要な環境

| 用途 | 必要なもの |
|---|---|
| 編集と WAV 書き出し | Windows 11（64ビット）、[uv](https://docs.astral.sh/uv/) |
| Editor のビルド | 上記と [Node.js](https://nodejs.org/) 24 |
| 作曲と再生成 | 上記と AMD Radeon GPU、空き容量 約30 GB |

動作を確認した GPU は **Radeon RX 9070 GRE（12 GB）だけ**です。ほかの Radeon は未確認です。NVIDIA の GPU には対応していません。

## 導入

PowerShell で実行します。以下は安定版 `v2.2.0` を使う手順です。詳しい説明、確認方法、困ったときの対処は [docs/SETUP.md](docs/SETUP.md) にあります。

```powershell
git clone --branch v2.2.0 https://github.com/Masaki0127/cuelody.git
```
```powershell
cd cuelody
```

1. エンジン、`cuelody` コマンド、Claude Code と Codex への登録

   ```powershell
   uv run engine/setup.py
   ```

2. ACE Music。規約への同意を確認してから、約12 GB をダウンロードします。編集だけなら不要です。

   ```powershell
   uv run engine/setup_ace.py
   ```

3. Editor

   ```powershell
   cd editor
   ```
   ```powershell
   npm.cmd ci
   ```
   ```powershell
   node node_modules/electron/install.js
   ```
   ```powershell
   npm.cmd run dist
   ```

   `editor\dist\Cuelody 2.2.0\Cuelody.exe` ができます。

## 使い方

**Editor**　「新規作曲」で曲の希望を書き、「作曲を開始」を押します。操作は [Editor の説明書](editor/README.md) を参照してください。

**Claude Code と Codex**　どのフォルダーでも、次のように頼めます。[依頼例の一覧](engine/SKILLS.md)

```text
Cuelody で、160 BPM、24小節の曲を作って。ピアノで始めて、9小節目からドラム、最後はピアノだけに戻して。
```

**コマンド**

```powershell
cuelody music "Original upbeat piano theme, no vocals" --bpm 160 --duration 90 --wait
```

## 説明書

| 文書 | 内容 |
|---|---|
| [導入手順](docs/SETUP.md) | 導入、登録、ビルド、テスト、更新、削除 |
| [Editor](editor/README.md) | 画面と編集の操作 |
| [スキルと依頼例](engine/SKILLS.md) | Claude Code、Codex での頼み方 |
| [エンジン](engine/README.md) | コマンド、保存されるファイル、仕組み |
| [作曲設計 v2](engine/COMPOSITION-IF.md) | JSON で指示する場合の入力項目 |
| [演奏と音声化](editor/GENERATION-DESIGN.md) | 生成処理の設計 |

## ライセンス

このリポジトリのコードと文書は [MIT License](LICENSE) です。ACE Music の重みには別の規約が適用され、商用利用や改変版の公開に条件があります。[THIRD_PARTY.md](THIRD_PARTY.md) を確認してください。
