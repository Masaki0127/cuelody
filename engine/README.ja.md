[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody エンジン

ローカルの ACE Music で作曲し、`.aim` プロジェクトを編集する Windows 用のエンジンです。コマンド `cuelody`、MCP サーバー `cuelody`、Editor が同じエンジンを使います。導入方法は [SETUP.md](../docs/SETUP.md) にまとめています。

仮想環境の有効化、サーバーの起動、ポートの指定は不要です。処理は要求されたときに始まり、使われなくなったモデルは自動で終了します。

## 表示言語

Windows の表示言語に従います。`cuelody --lang zh-TW help` のように `auto`、`en`、`ja`、`zh-CN`、`zh-TW` のいずれかを指定できます。環境変数 `CUELODY_LANG` は CLI、MCP、導入時にも使えます。MCP の `skill_help` は `lang` で言語を選べます。設定は依頼内容や保存した曲には含まれません。

## 依頼のしかた

| したいこと | Claude Code・Codex への依頼 | PowerShell |
|---|---|---|
| 新しい曲を作る | `cuelody-compose` スキル | `cuelody music`、`cuelody submit` |
| 既存の曲を編集する | `cuelody-edit` スキル | `cuelody project` |
| 曲を検査する | 「この .aim を検査して」 | `cuelody inspect` |
| 使い方を調べる | 「Cuelody の使い方を教えて」 | `cuelody help` |

[スキルの使い分けと依頼例](SKILLS.md) は `cuelody help all` でも読めます。

## PowerShell

次はそれぞれ独立した例です。`--wait` を省くと受付IDがすぐに返ります。表示される job_id と run_id は同じです。

~~~powershell
cuelody doctor
cuelody music 'Original upbeat piano game theme, no vocals' --bpm 190 --duration 90 --wait
cuelody plan --example arrangement
cuelody submit .\request.json --wait
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait

$id = 'ここを実行IDに置換'
cuelody status
cuelody status $id
cuelody wait $id
cuelody cancel $id
cuelody resume $id --wait
cuelody start --wait
cuelody stop --wait
~~~

- 通信の再送では、同じ依頼に同じ `--request-id` を使います。新しい依頼には別の ID を使います。内容が異なる再送は拒否します。
- `cancel` は指定したジョブだけを止めます。モデルの読み込み中や推論中は、中止が確定するまで時間がかかることがあります。
- 再開した結果は、元の実行と同じ親フォルダーに新しい ID で保存します。元の音源は上書きしません。`--output-dir` で保存先の親フォルダーを変更できます。

## 保存されるもの

既定の保存先は、呼び出した場所の `outputs\cuelody\曲名\実行ID` です。

| ファイル | 用途 |
|---|---|
| `audio\audio.wav` | 検査済みの音源 |
| `song.aim` | 編集用のプロジェクト。演奏、トークン、指示、配置、マスターを含む |
| `composition-design.json`、`composition-plan.json` | 入力した設計と、実際に使った指示 |
| `structure.json` | 区間の順序、長さ、音量、立ち上がりの検査 |
| `score.abc`、`ace-plan.json` | ACE の内部楽譜と生成条件（取得できた場合） |
| `manifest.json` | 版、条件、シード、ハッシュ、経過時間、再開に使う情報 |
| `report.md`、`report.json` | 検査結果と要確認の時刻 |

`completed` は検査を通過した状態、`partial` は一部が未達の状態です。`failed` と `cancelled` の途中ファイルは完成品として使わないでください。

## 導入先

すべて `%LOCALAPPDATA%\Cuelody` にあります。

| 場所 | 内容 |
|---|---|
| `app` | エンジン本体と説明書 |
| `env` | 管理用の Python |
| `ffmpeg` | FFmpeg |
| `ace`、`ace.json` | ACE Music の実行環境、重み、設定 |
| `state` | ジョブの台帳とロック |
| `logs` | `runtime.jsonl` と `ace.log` |
| `settings.json` | 待ち時間の設定（秒） |
| `backups` | 変更前の Codex の設定 |

コマンドは `~/.local/bin/cuelody.exe` に置きます。`settings.json` の既定値は、モデルの終了までの待機 600、管理プロセスの終了までの待機 15、読み込みの期限 1200、推論の期限 2400、停止の期限 90 です。

## 仕組み

管理プロセスは要求時に起動し、SQLite の台帳とプロセス間ロックで仕事を1件ずつ進めます。ACE とはループバック（`127.0.0.1`）だけで通信します。MCP は標準入出力で接続し、接続やツール一覧の取得では推論もダウンロードも始まりません。曲や指示を外部に送信しません。

## 説明書

- [作曲設計 v2](COMPOSITION-IF.md)　通常の新曲の入力項目
- [詳細入力 v1](COMPOSITION-V1.md)　確定した指示、楽譜、打点を直接渡す入力
- [曲の構成を指定する](SONG-FORM.md)　区間、楽譜、素材の引用、終わり方
- [プロジェクトを扱う](PROJECT.md)　`.aim` の検査と編集
- [ACE Music の構成](ACE.md)　版、規約、再検査
