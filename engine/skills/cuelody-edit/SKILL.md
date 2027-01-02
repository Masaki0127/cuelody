---
name: cuelody-edit
description: Edit a specified existing Cuelody .aim or WAV. Adjust levels, fades, drums, performance or timbre, or add a track. 对指定的现有 Cuelody 项目或 WAV 进行编辑，调整音量、淡入淡出、鼓点、演奏或音色，添加音轨。 對指定的現有 Cuelody 專案或 WAV 進行編輯，調整音量、淡入淡出、鼓點、演奏或音色，新增音軌。 既存の Cuelody プロジェクト（.aim）や WAV の具体的な編集に使う。音量・フェード・打点・演奏・音色の変更や楽器追加に対応する。相談、新しい曲の作曲、形式変換や再開は対象外。
---

## English

Respond in the user’s language. Use English for new ACE directions. Keep titles, fixed prompts, identifiers and paths verbatim. For examples only, call skill_help with topic="cuelody-edit" and lang="en", "ja", "zh-CN" or "zh-TW". Do not run examples. Open the named .aim or import the WAV into a new folder. Use dit for sound alone. Use ar with keep_score=false to change melody, or true to preserve melody and chords if eligible. Explain why an unavailable score blocks that request. Save a copy, validate it and verify unchanged regions.

## 简体中文

请用用户的语言回答。新增的 ACE 音乐指示用英语撰写，保留原曲名、固定提示词、标识符和路径。只咨询用法时，调用 skill_help 并指定 lang="zh-CN"，不要生成或编辑。请打开指定的 .aim 或将 WAV 导入新目录。只改音色用 dit。改旋律用 ar 和 keep_score=false，保留旋律与和弦时确认乐谱可用并设为 true。乐谱不可用时解释原因，不能擅自改变旋律。另存并验证未编辑的范围。

## 繁體中文

請用使用者的語言回答。新增的 ACE 音樂指示用英語撰寫，保留原曲名、固定提示詞、識別符號和路徑。只諮詢用法時，呼叫 skill_help 並指定 lang="zh-TW"，不要生成或編輯。請開啟指定的 .aim 或將 WAV 匯入新目錄。只改音色用 dit。改旋律用 ar 和 keep_score=false，保留旋律與和絃時確認樂譜可用並設為 true。樂譜不可用時解釋原因，不能擅自改變旋律。另存並驗證未編輯的範圍。

# 既存曲を編集する

操作は MCP サーバー `cuelody` のツールで行う。MCP が使えない場合だけ、同じ作業場所で `cuelody project --help` を確認する。

`skill_help(topic="cuelody-edit")` で使い方や例を確認できる。ヘルプ・相談・検査だけなら編集を始めない。対象は指定ファイル、指定実行ID、同じ会話で一意な直前の出力。曲、範囲、変更内容が曖昧なら不足分だけ確認し、別セッションの曲を探さない。

## .aim の編集

`%LOCALAPPDATA%\Cuelody\app\PROJECT.md` の該当操作を使う。実行結果に .aim がありトラックや演奏を変更する場合も同じ。既存のトラック、未編集範囲、過去のテイクを保つ。旧形式のファイルは変更しない。

1. `project` の `open` に `options.path` で元の .aim を指定する。WAV は `import` で取り込み、以降は .aim と同じように扱う。専用の作業フォルダーと `model_file` を確認し、未知の項目を保つ。作曲方式によるトラックの違いは `skill_help(topic="modes")` を参照する。
2. 音量、配置、打点などは対象だけを編集する。`regenerate` は対象トラックと秒範囲を指定し、選択内の指示の切り替わりを保つ。
   - 「音色だけ変えて」なら `method="dit"` で元の演奏トークンと AR を保つ。`keep_score` は省略する。
   - 「旋律を変えて」なら `method="ar"` と `keep_score=false` を指定する。
   - 「旋律はそのままで楽器や雰囲気を変えて」なら、楽譜が使える場合に `method="ar"` と `keep_score=true` を指定する。未採用のテイクも含め、同じトラックの元の位置に楽譜付きの演奏があり、範囲全体を覆うこと、曲頭から直前までトークンが続くこと、テンポと拍子が楽譜冒頭と一致することを確認する。使えない場合は理由を伝え、旋律の変更を伴う再生成に勝手に切り替えない。
3. 新しい楽器だけを重ねる場合は `add_track`。`instrument` に `name`、`cue`、`seed`、`ar`、`dit` を入れ、部分指定には `range` や `parts[構成ID]` を使う。休止は `{"rest":true}`。元の演奏を作り直さない。
4. 元のファイルを残し別名の .aim に `save`。`validate` と `submit_job` の `mode="inspect"` で確認し、開き直して対象外の音声・素材・テイクと固定状態を照合する。追加トラックはミュートして元音源と比較する。WAV も必要なら `render` を使う。

ACE 用のリクエスト JSON では新しく書く `cue`、`ar`、`dit` と下書きを英語で作成する。指定された曲名・楽器名や確定文は原文を保つ。手修正した側の `draftAr` ／ `draftDit` に対応する `draftLockAr` ／ `draftLockDit` を有効にする。固定解除は明示された箇所だけ。採用する音声、確定文、`lockAr` ／ `lockDit` は同じテイクから復元する。

## できない編集

全楽器が1本にまとまった曲や WAV では、1つの楽器だけを取り出して変えられない。楽器別のトラックがあるか先に確認し、なければ楽器の追加か区間の再生成を提案する。依頼のない変更で代用しない。

## 終了までの追跡

`workspace_dir` は呼び出し元の絶対パス。投稿や再開は新しい `request_id` を発行し、同じ内容の通信再送だけ同じ ID を使う。受付後は再投稿せず、`job_status(job_id)` で1秒から最大15秒まで間隔を延ばしながら終了まで追う。中止の依頼は対象の `cancel_job`。実行ID、成果物の実際のパス、検査結果、未達・失敗の理由と再開方法をユーザーの使用言語で伝える。

`project` の `regenerate` と `add_track` は非同期。`open`、`validate` などその場で結果を返す操作は追跡不要。音源やプロジェクトを外部に送らない。
