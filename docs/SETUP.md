[English](SETUP.en.md) · [日本語](SETUP.md) · [简体中文](SETUP.zh-CN.md) · [繁體中文](SETUP.zh-TW.md)

# 導入手順

> 4言語機能は開発版の変更です。下記の安定版には含まれません。開発版を確認する場合はこの変更のある作業ツリーと隔離環境で手順2から実施してください。表示は OS の言語に従います。導入時に固定するには、例として `$env:CUELODY_LANG="ja"` を設定します。

Windows の PowerShell で実行します。Windows に付属の Windows PowerShell 5.1 でも、PowerShell 7 でも使えます。管理者権限は不要です。

## 1. 準備

| 必要なもの | 用途 | 確認 |
|---|---|---|
| Windows 11（64ビット） | すべて | |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python の取得と実行 | `uv --version` |
| [Git](https://git-scm.com/download/win) | ソースの取得。GitHub の ZIP でも可 | `git --version` |
| [Node.js](https://nodejs.org/) 24（x64） | Editor のビルド | `node --version` |
| AMD Radeon と最新のドライバー | 作曲と再生成 | |

Python を別に入れる必要はありません。作曲には空き容量が約30 GB 必要です。

```powershell
git clone --branch v2.2.0 https://github.com/Masaki0127/cuelody.git
```

```powershell
cd cuelody
```

以降のコマンドは、このフォルダーで実行します。安定版のタグを指定しているため、Git は `detached HEAD` と表示します。この状態で導入できます。

## 2. 基本環境

```powershell
uv run engine/setup.py
```

次の順に進みます。何度実行しても、導入済みの部分は飛ばします。

1. 管理用の Python 3.12.16 とパッケージを `%LOCALAPPDATA%\Cuelody\env` に入れます。版とハッシュは [manager.lock](../engine/manager.lock) で固定しています。
2. FFmpeg（LGPL 版）を `%LOCALAPPDATA%\Cuelody\ffmpeg` に入れます。
3. エンジンを `%LOCALAPPDATA%\Cuelody\app` に、`cuelody` コマンドを `%USERPROFILE%\.local\bin` に置きます。
4. この PC にある Claude Code と Codex に、スキルと MCP サーバーを登録します。

確認します。

```powershell
& "$HOME\.local\bin\cuelody.exe" doctor
```

`cuelody` だけで呼び出すには、`%USERPROFILE%\.local\bin` を PATH に加えます。次のコマンドの後に、新しい PowerShell を開いてください。

```powershell
uv tool update-shell
```

ここまでで、Editor での編集と WAV の書き出しができます。

## 3. Claude Code と Codex への登録

`setup.py` は見つかったものすべてに登録します。登録先は選べます。

```powershell
uv run engine/setup.py --agents claude
```

```powershell
uv run engine/setup.py --agents codex
```

```powershell
uv run engine/setup.py --agents claude codex
```

```powershell
uv run engine/setup.py --agents none
```

| | スキル | MCP サーバー `cuelody` | 確認 |
|---|---|---|---|
| Claude Code | `~/.claude/skills` | `claude mcp add --scope user` で登録 | `claude mcp get cuelody` |
| Codex | `~/.agents/skills` | `~/.codex/config.toml` の印を付けた範囲に追加 | `codex mcp get cuelody` |

- `--agents none` や片方だけの指定は、すでに登録したものを外しません。外すときは[削除](#8-登録の解除と削除)の手順を使います。
- Claude Code への登録には `claude` コマンドが必要です。
- 手を加えたスキルは上書きも削除もしません。新しい版に戻すときは、そのファイルを移動してから `setup.py` を実行します。
- 開いている会話には反映されません。登録後に新しい会話を始めてください。
- Codex では `$cuelody-compose`、Claude Code では `/cuelody-compose` でスキルを指定できます。普通の文章で頼んでも使われます。

## 4. ACE Music

作曲と再生成に ACE Music v1 Flash v0.4.4 を使います。編集だけなら不要です。[固定した版と配布元](../engine/ACE.md)を確認できます。

```powershell
uv run engine/setup_ace.py
```

1. ACE Music の重みの規約が表示されます。全文を確認し、同意する場合は `yes` と入力します。
2. 専用の Python 3.14.11、AMD 版 PyTorch、ACE Music のコード、重みを `%LOCALAPPDATA%\Cuelody\ace` に入れます。
3. GPU で計算して結果を確かめます。

途中で止まったときは、同じコマンドで続きから再開します。

| 指定 | 用途 |
|---|---|
| `--models フォルダー` | 取得済みの重みを使う。`lm`、`dit`、`decoder` を含むフォルダーを指定します。同じドライブならファイルを共有し、容量を使いません |
| `--gpu-target gfx1100` | GPU の種類を変える。既定は RX 9070 系の `gfx1201` です |
| `--skip-gpu-check` | GPU の確認を省く |
| `--accept-license` | 規約の全文を読んで同意済みの本人が、確認の入力を省く |

動作を確認したのは **RX 9070 GRE（12 GB）と Windows 11 だけ**です。ほかの種類の名前は [AMD の対応表](https://rocm.docs.amd.com/en/docs-10.1.0/about/release-notes.html)で調べられます。`gfx1201` 以外では、パッケージの版は固定されますが、ハッシュの照合は行いません。

40秒の曲を作って確かめます。

```powershell
cuelody music "Original calm solo piano, no vocals" --duration 40 --wait
```

初回は、GPU 用の準備でモデルの起動に時間がかかります。確認した環境では約4分、ACE Music の案内では10〜20分かかることもあります。2回目からは短くなります。

結果は、実行したフォルダーの `outputs\cuelody` に保存されます。`audio\audio.wav` を再生でき、`song.aim` があれば、導入は成功です。

状態が `partial` のときは、曲末などに要確認の箇所があります。導入の失敗ではありません。理由は `report.md` で確認できます。

曲全体への指示で作る場合は、30秒以上を指定してください。12秒と15秒で試したところ、ACE Music が150秒を超える楽譜を書き、曲の途中で終わりました。

## 5. Editor のビルド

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

`editor\dist` に `Cuelody 2.2.0\Cuelody.exe` と、配布用の ZIP ができます。Electron 本体は2行目の `install.js` で取得します。

- 起動　`editor\Launch.cmd`
- `.aim` をダブルクリックで開く　`editor\dist\Cuelody 2.2.0\Register.cmd`
- ビルドせずに試す　`npm.cmd start`

実行ファイルは未署名です。ほかの PC で初めて開くと、Windows の確認画面が出ることがあります。

## 6. テスト

GPU と ACE Music は不要です。基本環境を導入してから実行します。

エンジン

```powershell
& "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe" -B -X utf8 -m unittest discover -s engine
```

Editor（`editor` フォルダーで実行）

```powershell
npm.cmd test
```

作曲の入力仕様を変えたときは、配布用の JSON を作り直します。

```powershell
& "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe" -X utf8 tools/build_composition_api.py
```

## 7. 更新

作曲中の仕事がないことを確かめ、Editor を閉じてから実行します。

```powershell
cuelody status
```

ACE Music のサービスが待機中なら、更新前に `cuelody stop --wait` で停止してください。導入に使ったリポジトリの直下で、[タグ一覧](https://github.com/Masaki0127/cuelody/tags)から使いたい版を指定します。次は v2.2.0 に更新する例です。

```powershell
git fetch origin --tags
git switch --detach v2.2.0
```

```powershell
uv run engine/setup.py
```

作曲や再生成に使う ACE Music の版が変わったときは、次のコマンドで専用環境も更新します。Editor が変わったときは手順5も実行します。

```powershell
uv run engine/setup_ace.py
```

v0.4.3 から v0.4.4 へは、既存の重みを照合して再利用します。CLI と Python パッケージを一緒に更新してください。途中で止まった場合は同じコマンドで再開できます。既存の CLI がどちらの公式配布物とも一致しないときは上書きを中止します。

### 開発用と本番用を分ける

- 開発では別のフォルダーに通常の `git clone` で `main` を取得し、変更ごとに `feature/機能名` などのブランチを作ります。テストを通してから `main` に統合します。
- 本番では動作確認済みのコミットを `v2.2.0` のようなタグで固定します。公開したタグは動かさず、修正には新しい番号を付けます。Cuelody と ACE Music の版は別々に管理します。
- 本番用 Editor は ZIP をリポジトリの外に展開し、その中の `Register.cmd` を実行します。`CUELODY_HOME` を未設定にすると、導入済みのエンジンを使います。更新時も新しいフォルダーで再登録します。
- フォルダーを分けても、通常の `setup.py` や `setup_ace.py` は同じユーザーの導入先を更新します。開発用にエンジンや ACE Music を入れ替えるときは、別の Windows ユーザーなど、導入先も分けた環境で検証します。

## 8. 登録の解除と削除

Claude Code、Codex、`cuelody` コマンドの登録を外します。

```powershell
uv run engine/setup.py --unregister
```

片方だけ外す場合は `--unregister --agents codex` のように指定します。

すべて削除する場合は、登録を外した後に次のフォルダーを消します。

| 場所 | 内容 |
|---|---|
| `%LOCALAPPDATA%\Cuelody` | エンジン、ACE Music、仕事の記録 |
| `%APPDATA%\Cuelody` | Editor の設定と復元データ |

曲は消えません。Editor で作った曲は「ミュージック」フォルダーの `Cuelody`、コマンドとスキルで作った曲は作業フォルダーの `outputs\cuelody` にあります。

`.aim` の関連付けは、登録したときのフォルダーで次を実行して外します。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Register.ps1 -Remove
```

## 困ったとき

| 症状 | 対処 |
|---|---|
| `uv` や `cuelody` が見つからない | PowerShell を開き直します。続く場合は手順2の PATH を確認します |
| `npm` が「スクリプトの実行が無効」で止まる | `npm` ではなく `npm.cmd` を使います |
| ダウンロードが途中で止まる | 同じコマンドをもう一度実行します。続きから再開します |
| 「ハッシュが一致しません」 | もう一度実行します。続く場合は、配布元のファイルが変わった可能性があります。Issue で知らせてください |
| 「GPU を利用できません」 | AMD のドライバーを更新して再起動します。RX 9070 系以外は `--gpu-target` を確認します |
| 「同じ名前の別のコマンドがあります」 | 表示された `cuelody.exe` を確認し、不要なら移動してから再実行します |
| 「cuelody という別の登録があります」 | 表示された設定の `cuelody` を確認し、不要なら外してから再実行します |
| Editor に「エンジンが未導入です」と出る | 手順2を実行し、Editor を開き直します |
| 作曲が失敗する | `cuelody status 実行ID` の内容と `%LOCALAPPDATA%\Cuelody\logs` を確認します |

配布元がファイルを削除すると、固定した版を導入できなくなることがあります。FFmpeg は月末版、ほかは正式な配布版に固定しています。
