[English](COMPOSITION-IF.en.md) · [日本語](COMPOSITION-IF.md) · [简体中文](COMPOSITION-IF.zh-CN.md) · [繁體中文](COMPOSITION-IF.zh-TW.md)

# Cuelody 作曲設計 v2

日本語で「最初の4小節はピアノだけ、5小節目でドラムを入れて、最後にピアノに戻して」と依頼できます。スキルは曲全体の希望と区間ごとの変化を英語で書き、プログラムが開始位置を計算します。ローカル ACE は Editor と共通の処理で演奏用の AR と音声化用の DiT を提案し、曲を生成します。

**通常の新曲は `options.design` に設計を1つ入れます。** 外側の `mode` は `"music"` です。確定文、楽譜、打点などを直接指定する場合は [詳細入力 v1](COMPOSITION-V1.md) を使い、2つの形式を混ぜません。

## 送信前に確認できる例

次は `submit_job` 引数全体の例です。`workspace_dir` は実在する作業フォルダーに替え、`request_id` は依頼ごとに新しく発行します。`preview_design` に渡す場合は `request_id` を省きます。

~~~json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "b8a50c00-0dd9-4694-bd00-bf4db733db02",
  "options": {
    "title": "A Late Reply",
    "seed": 731,
    "design": {
      "composition_mode": "arrangement",
      "prompt": "A small cinematic instrumental for grand piano and acoustic drums. Keep the melody close and leave room for a quiet answer.",
      "bpm": 120,
      "meter": "4/4",
      "keyscale": "D minor",
      "plan": {
        "theme": "Two short rising notes lead to a longer third note. Answer with a descending phrase in the same rhythm.",
        "harmony": "Stay in D minor and touch F major in the middle.",
        "ending": "Play one soft chord over low D on the final downbeat and let it decay."
      },
      "instruments": [
        {"name": "Piano", "cue": "Keep the upper voice clear above a gentle left hand."},
        {"name": "Drums", "cue": "Use a short kick, closed hi-hat and dry rim clicks."}
      ],
      "structure": [
        {"name": "Intro", "bars": 4, "cue": "Call twice, then leave one beat empty.", "parts": {
          "Piano": {"cue": "State the rising call twice in the right hand, softer the second time."},
          "Drums": {"rest": true}
        }},
        {"name": "Build", "bars": 4, "cue": "Increase rhythmic activity without speeding up.", "parts": {
          "Piano": {"cue": "Move the call up an octave over flowing eighth-note arpeggios."},
          "Drums": {"cue": "Enter on beat one. Play rim clicks on two and four. Stop on beat three of the last bar."}
        }},
        {"name": "Reprise", "bars": 4, "variation_of": "Intro", "cue": "Return to the opening register and answer the call.", "parts": {
          "Piano": {"cue": "Play the call once. After a beat of silence, let the left hand answer in the middle register."},
          "Drums": {"rest": true}
        }}
      ]
    }
  }
}
~~~

この例は24秒、各区間は1・5・9小節目（0・8・16秒）から始まります。提案対象はピアノ3組とドラム1組です。

## 方式ごとの必須項目

| Editor の表記 | `composition_mode` | `prompt` に加えるもの | 使えないもの |
|---|---|---|---|
| 曲全体に指示を出す | `standard` | 必要なら `duration` 秒。全体の展開は `prompt` で説明 | `structure`、`instruments` |
| 曲の途中で指示を切り替える | `continuous` | 必須の `structure`。合奏を1本のトラックで演奏 | `duration`、`instruments`、`parts` |
| 楽器ごとに曲の途中で指示を切り替える | `arrangement` | 必須の `structure` と `instruments`。必要な区間だけ `parts` を指定 | `duration` |

`auto` は設計を決める前の選択です。`design` には上の3値のいずれかを入れます。未指定の任意項目はキーごと省きます。未知のキー、`null`、空白だけの説明文は使えません。

## 設計の項目

| `options.design` の項目 | 型・範囲 | 書き方と省略時の扱い |
|---|---|---|
| `composition_mode` | string、必須 | 上の3方式のいずれか |
| `prompt` | string、必須、1〜4000文字 | 全体の情景、ジャンル、音色、制約を英語で一度書く。区間表の全文や日本語の原文を併記しない |
| `bpm` | integer、1〜300 | 四分音符基準。区間別では未指定なら `prompt` の BPM、次に120。全曲では ACE に任せられる |
| `meter` | string | 拍子。分子1〜99、分母2・4・8・16。既定 `4/4` |
| `keyscale` | string | `Dm`、`F# minor`、`Bb major` など。区間があれば既定 `A minor` |
| `duration` | integer、1〜600秒 | 全曲のみ、既定30秒。自然終了では実際の長さに幅がある |
| `plan.theme` | string、1〜2048文字 | 旋律の動きやリズム、どこでどう再提示・応答するか |
| `plan.harmony` | string、1〜2048文字 | 調の中心や和声の推移。区間ごとの補足は各行の `harmony` |
| `plan.ending` | string、1〜2048文字 | 最後の発音と余韻。ループなら冒頭へのつなぎ方 |
| `plan.loop` | boolean、既定 `false` | `true` は指定尺優先。継ぎ目は試聴して確認 |
| `structure` | object 配列、1〜64行 | 全トラックで共有する時系列。合計1〜600秒。順序・小節・前後関係はここから計算 |
| `instruments` | 配列、1〜32件 | 楽器名か `{"name":"Piano","cue":"Keep the bass soft."}`。名前は1〜64文字、大文字小文字を区別せず一意。任意の `cue` は1〜2048文字でその楽器の共通条件 |

スキルは `prompt`、`plan` の説明、各階層の `cue` と和声を英語で作成します。ユーザーが指定した曲名・表示名は日本語でも保持します。英訳はスキルの担当です。API が任意の入力文を機械翻訳する処理はありません。

### 構成表の各行

| 項目 | 型・範囲 | 意味 |
|---|---|---|
| `name` | string、必須、1〜48文字 | 区間名。重複不可。大文字小文字の違いだけでは区別できない。%・縦棒・角括弧・二重引用符は不可 |
| `bars` | integer、必須、1〜512 | この区間の小節数。第1小節から各行の長さを累積する |
| `cue` | string、1〜320文字 | この区間での音域、強弱、楽器の入りと抜き、次の区間への移り方 |
| `harmony` | string、1〜2048文字 | この区間だけの和声やコードの方向性 |
| `variation_of` | string、1〜48文字 | 前の行の `name` に完全一致。回帰・変奏の関係を伝える。波形の複製は行わない |
| `parts` | object、楽器別のみ | 登録名をキーに、この楽器・区間での `{"cue":"Play softly."}`（1〜2048文字）か `{"rest":true}` の一方を指定 |

楽器別では省略した楽器も演奏します。全区間を通して全楽器を休止にする指定、存在しない楽器・未来の区間への参照はエラーです。`1小節の秒数 = 240 × 拍子の分子 ÷ 拍子の分母 ÷ bpm`。検査結果の開始秒は25 Hzの音楽トークン境界に丸めます。

### ACE に渡る内容

区間が複数あるときは、各提案に全区間の小節範囲、曲順、変奏元、現在位置を添えます。楽器別では対象楽器の演奏・休止とその楽器の指示を伝えます。他楽器の個別指示や後続区間の演奏を現在の指示に貼り付ける必要はありません。提案時の入力は見出し込みで1件4096文字までです。長い曲では他区間の説明を短くします。現在の指示と全区間の位置を残せない場合は、入力を短くするよう登録前に知らせます。

## 外側の引数と実行設定

| 場所 | 型・範囲 | 必須条件と意味 |
|---|---|---|
| `workspace_dir` | string | 必須。作業中の実在するローカルフォルダーの絶対パス |
| `mode` | string | 必須。新曲は `music` |
| `request_id` | string、1〜128文字 | 投稿時のみ必須。半角英数字、`_`、`.`、`:`、`-`。新規依頼ごとに発行。同じ内容の通信再送にだけ再利用 |
| `options.design` | object | v2 では必須。上記の設計だけを入れる |
| `options.title` | string、1〜65文字 | Windows のファイル名に使える曲名。予約名、末尾の空白・ピリオドは不可 |
| `options.seed` | integer、0〜2147483647 | 省略時は実行IDから決定。0も有効 |
| `options.output_dir` | string | 絶対パスか作業場所基準の出力親フォルダー。既定は `outputs/cuelody/曲名/実行ID/`。インストール先は不可 |
| `options.ending_mode` | string | `natural` は自然な終止を待つ。`legacy` は指定尺を優先。既定は `natural`、ループは `legacy` が優先 |

## スキーマを取得して検査する

~~~powershell
cuelody schema openapi
cuelody schema design
cuelody schema request
cuelody schema preview
cuelody plan --example continuous
cuelody plan --example arrangement | Set-Content -Encoding utf8 .\options.json
cuelody plan .\options.json --ready
cuelody plan .\design.json --design
cuelody plan .\request.json --ready
~~~

`design.json` は設計単体、`options.json` は `{"design": ...}`、`request.json` は先頭の例のような引数全体です。ファイルは UTF-8、512 KiB 以下。MCP の `preview_design` と `cuelody plan` はジョブや出力ファイルを作りません。`design_ready=true` は設計が有効であること、`instructions_ready=false` は ACE がまだ指示を提案していないことを示します。返った `targets` や開始位置は診断用です。投稿には元の入力を使います。

作曲を依頼されたときだけ `submit_job` または `cuelody submit .\request.json --wait` を使います。`job_status(job_id)` で追跡し、`partial` の場合は失敗した工程と保存済みの成果物を確認してください。`composition-design.json` は再利用できる設計、`composition-plan.json` は提案後の実使用文を含む実行記録です。事前に AR・DiT を確認したい場合は Editor の「指示を事前確認」を使います。

MCP の登録リソースは `cuelody://composition/openapi.json`、`cuelody://composition/request.schema.json`、`cuelody://composition/design.schema.json`。この OpenAPI の対象は v2 新曲の検査、登録、進捗取得です。既存曲の編集と詳細入力はそれぞれの手順を利用してください。
