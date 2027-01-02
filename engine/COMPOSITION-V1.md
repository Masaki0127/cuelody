[English](COMPOSITION-V1.en.md) · [日本語](COMPOSITION-V1.md) · [简体中文](COMPOSITION-V1.zh-CN.md) · [繁體中文](COMPOSITION-V1.zh-TW.md)

# Cuelody 作曲入力仕様 v1

ここでは確定済みの指示、ABC 楽譜、打点などを明示する従来の入力を扱います。通常の新曲には [作曲設計 v2](COMPOSITION-IF.md) を使います。`options.design` と詳細入力は併用しません。構成を変えるときは `structure` の該当行を直し、影響する演奏と音声化の指示を見直します。v1 はこの入力仕様の版です。送信するキーや .aim の版は増えません。

## 3方式で変わるのは指示の単位

| 指示の出し方 | `composition_mode` | 構成の入力 | 確定文を置く場所 |
|---|---|---|---|
| 曲全体に指示を出す | `standard` | 曲全体を1区間として扱う。尺は `duration` 秒 | `options.ar` と `options.dit` を1組 |
| 曲の途中で指示を切り替える | `continuous` | `structure` を1本、曲順に書く | `structure[i].ar` と `.dit` を区間ごとに1組 |
| 楽器ごとに曲の途中で指示を切り替える | `arrangement` | 同じ `structure` に `instruments` と各行の `parts` を追加 | `structure[i].parts[楽器名]` に演奏する楽器ごとに1組。休止は `{"rest":true}` |

`auto` は方式を選ぶ入口です。スキルで送るときは上の3値から選びます。外側の `mode` は `music` です。

## スキルが作るリクエスト JSON の言語

3方式とも日本語で依頼できます。`cuelody-compose` は、曲全体の `prompt`、`plan` の説明、各区間・楽器・パートの `cue` と和声の説明、新しく書く `ar`・`dit` を英語で作成します。原文は会話に残し、JSON に日本語と英語を重ねて書きません。

指定された曲名・表示名と確定文はそのまま使います。区間名と楽器名を新しく付けるときは英語を基本とし、`variation_of` と `parts` の参照名を一致させます。テンポ、拍子、調、小節数、楽器の出入り、休止、終止は送信前に依頼と照合します。

## 何をどこに書くか

| 場所 | 書く内容 | 例 |
|---|---|---|
| `prompt` | 曲全体の希望。必須、1〜4000文字 | Return to the opening piano theme at the end. |
| `bpm`、`meter`、`keyscale` | 全曲のテンポ、拍子、調。指定された値を優先 | `120`、`"4/4"`、`"A minor"` |
| `plan.theme`、`plan.harmony`、`plan.ending` | 必要なときの共通の主題、和声、終わり方 | Answer the opening phrase in the final bars. |
| `structure[i]` | 区間の `name` と `bars` は必須。`cue` はこの区間全体の希望 | `{"name":"Theme","bars":4,"cue":"Build gradually."}` |
| `instruments[].cue` | その楽器に全曲で共通する指示。楽器名だけなら文字列でも可 | Keep the piano bass notes soft. |
| `parts[楽器名].cue` | その区間で、その楽器だけに適用する希望 | Move the right hand up an octave. |
| `ar`、`dit` | 確定した演奏指示と音声化指示。AR は音域・リズム・奏法、DiT は音色・強弱・空間 | `ar` は Play short, detached chords.　`dit` は Close, dry piano with minimal room sound. |

構成表は1〜64行です。区間名は重複を避けて1〜48文字、小節数は1〜512の整数、区間の `cue` は320文字以内です。楽器は1〜32件で、`parts` のキーは登録名に揃えます。既定の拍子は4/4です。全体は1〜600秒に収め、区間があるときは通常 `duration` を省きます。

## 構成表を一度書いて使い回す

たとえば「ピアノで始め、途中だけドラムを入れ、最後に冒頭の主題に戻る」という希望を、合奏の下書きにするとこうなります。

~~~text
{
  "composition_mode": "continuous",
  "prompt": "Open with solo piano. Add acoustic drums only in the middle, then return to the opening piano theme.",
  "bpm": 120,
  "structure": [
    {"name": "Intro", "bars": 4, "cue": "Solo piano states a gentle two-bar theme twice."},
    {"name": "Build", "bars": 4, "cue": "Bring in acoustic drums on beat one and build intensity with a steady backbeat."},
    {"name": "Reprise", "bars": 4, "cue": "Drop the drums. Repeat the opening theme on solo piano and let the last chord ring.", "variation_of": "Intro"}
  ]
}
~~~

1〜4小節が導入、5〜8小節が展開、9〜12小節が回帰です。`variation_of` は前の区間名を参照します。同じ音が自動で再現される保証はありません。楽器別にする場合もこの3行を共用し、ドラムの導入と回帰に `{"rest":true}` を置きます。省略した楽器は演奏の対象です。

全区間の一覧、対象の区間、小節位置、前後の指示は `structure` から読み取ります。別の `global_prompt`、`local_prompt`、`music_structure` は送信しません。小節番号は1始まり、`instructions[].section` は配列の先頭を0と数えます。曲順を変えたら確定文の対応も確認します。

## 誰が何を確定するか

- 確定文を用意する場合は先に全行を読み、主題の提示と回帰、楽器の出入り、強弱と終止を見てから各組を書きます。対象区間で今演奏する内容を優先し、後の区間の楽器が早く入らないようにします。楽器別では他の楽器を伴奏として書き込みません。構成表の全文を各組に追記する必要はありません。
- Editor の新規作曲ではローカル ACE が未確定の欄を提案します。複数区間がある通常の新曲では、現在の指示と前後の関係に加え、全区間の一覧が入ります。`cuelody plan` での一覧表示は生成の入力を変更しません。
- 下書きでは `ar`、`dit` を省略できます。この形式の記入例では演奏する対象ごとに両方を用意します。復元用の `instructions` で渡す場合は同じ文を重複させません。優先順は各欄ごとに `instructions` → 楽器の区間 → 区間 → 全曲です。手で直した側だけ `lockAr` または `lockDit` を有効にし、その側の文を残します。
- `standard` では曲の展開も1組の文に含めます。合奏の全行が同じ1組なら、実行時に全曲と同じ処理へまとまります。区間別では `lead_bars` は演奏指示の先行、`alpha` は切り替え時の確率補正です。構成上の時刻と実際の発音にはずれが生じます。

## 作曲せずに確かめる

PowerShell 7 で次の例を実行できます。`--legacy --example` は本書の記入済み `options` を表示します。ファイルに残す場合は新しい名前を指定してください。

~~~text
cuelody plan --legacy --example standard
cuelody plan --legacy --example continuous
cuelody plan --legacy --example arrangement
cuelody plan .\song.json
cuelody plan .\song.json --ready
~~~

`song.json` は上の下書きのような `options` か、`submit_job` の引数全体です。UTF-8 で512 KiBまで。外側の `workspace_dir` と `request_id` は使用せず、実行場所を基準に作曲条件を検査します。モデルの起動、ジョブ登録、プロジェクトの変更はありません。

`structure` に小節位置と開始秒、`targets` に演奏対象と解決後の文、`missing` に足りない項目が出ます。`--ready` は不足時にエラー終了します。`ready` は方式・構成・確定文の準備状況です。生成の成功や音の一致は別途確認します。確認結果の JSON は表示用です。送信には元の `options` を使います。

既存曲の編集や楽器追加は `project` の手順に従います。楽譜・素材引用の専用入力は `SONG-FORM.md`、既存曲の操作は `PROJECT.md` にまとめています。

## 確定文付きの依頼例と引数

下の JSON はそれぞれ MCP サーバー `cuelody` の `submit_job` に渡す引数一式。例の `workspace_dir` は実際の作業場所に、`request_id` は依頼ごとの新しい UUID に置き換える。入力例の指示文を他の曲に流用しない。

| 引数 | JSON 型 | 要否と条件 |
|---|---|---|
| `workspace_dir` | string | 必須。呼び出し元の既存ローカルフォルダーの絶対パス |
| `mode` | string | 必須。新曲は `music` |
| `options` | object | 必須。以下の作曲条件を入れる。詳細入力ではこの資料の方式別の表を確認する |
| `request_id` | string | 必須。1〜128文字。英数字、`_`、`.`、`:`、`-` を使える。同一依頼の通信再送時のみ再利用する |

「必須」は入力に必要な項目。「明示」は API が省略を許しても、指定した方式と指示文を保つためにこのスキルで渡す項目。「任意」は必要なときだけ渡す項目。省略時はキーごと省く。`object[]` はオブジェクトの配列、`string[]` は文字列の配列を表す。

| `options` の項目 | JSON 型 | 要否と条件 |
|---|---|---|
| `prompt` | string | 必須。曲全体の希望を英語で書く。空白だけは不可、1〜4000文字 |
| `ending_mode` | string | 任意。`natural` または `legacy`。新曲の終盤に適用する |
| `composition_mode` | string | 明示。上表の3値。省略時は `auto` で、楽器・打点指定、構成や切り替え位置、曲全体の順に判定する。楽譜指定の例外は下記参照 |
| `title` | string | 任意。Windows のファイル名に使える曲名、1〜65文字 |
| `bpm` / `meter` / `keyscale` | integer / string / string | 任意。1〜300、拍子（分子1〜99、分母2・4・8・16）、調（`Dm`、`A minor` など）。指定値を優先する |
| `duration` | integer | 任意。1〜600秒。曲全体のみで尺や楽譜の指定がなければ30秒。小節表があるときは通常省略。併記する場合は計算尺との差を0.51秒以内にする |
| `seed` | integer | 任意。0〜2147483647。省略時は実行IDから決まる |
| `output_dir` | string | 任意。ローカルの絶対パスか `workspace_dir` 基準の相対パス。インストール先への出力不可。省略時は `outputs/cuelody/曲名/実行ID/` |
| `instructions` | object[] | 任意。確定文の復元や手修正の固定に使う。対象の楽器と行を指定する |

**全方式で併用不可**　新曲の `mode=music` に既存素材の `options.source` を渡さない。`options` 直下の未知のキーも受付時にエラーになる。

### 依頼からモデル入力を作る

1. `prompt` に全体の曲調、楽器、音の質感を英語で書く。必要に応じて `plan.theme`、`plan.harmony`、`plan.ending` に主題・和声・終止をまとめる。`standard` は全曲の展開を1組の文で表す。
2. 区間がある2方式では先に `structure` を全行揃える。各行は `name`、`bars` とその場の希望 `cue`。主題の再登場は必要に応じ `variation_of` に前の区間名を書く。楽器別は `instruments[].cue` にその楽器の共通条件、`parts[楽器名].cue` に区間固有の条件、休止に `{"rest":true}` を使う。
3. 各組を書くときは全区間の順序、現在位置、前後の指示、主題が戻る場所を参照する。今の区間の演奏を優先し、後で入る楽器を先に鳴らさない。全区間の一覧を別のキーにしたり各文に貼り直したりしない。確定済みの文には追記しない。
4. 入力ファイルがある場合は `cuelody plan .\song.json` で対象と不足欄を確認できる。`--ready` は確定文まで揃ったかを確認する。確認結果は表示用で、投稿には元の `options` を使う。

詳細入力で確定文を明示する場合は各演奏に `ar`（旋律、リズム、奏法）と `dit`（音色、響き、録音空間）を1組ずつ書く。どちらも string。`ar` は1〜4000文字、`dit` は1〜2048文字。実際の生成は全方式でローカルの ACE を使う。

事前確認の希望があれば、切り替える小節と楽器に対応する文を提示する。人が直した側だけ `lockAr` / `lockDit`（任意の boolean、既定 `false`）を `true` にして同じ場所に対応する文も入れる。固定中の文は再提案時も保持し、解除は明示された箇所だけにする。確定文は翻訳・追記せず、指定のない文だけスキルが補う。

`options` 直下に `lockAr` / `lockDit` は置けない。全曲の固定には `options.instructions` の要素に `instrument`（string、`合奏`）、`section`（integer、`0`）、確定した `ar` / `dit` と固定フラグを入れる。途中で切り替える場合は行、楽器別は各 `parts[楽器名]` に直接フラグを置ける。

### 1. 曲全体に指示を出す（`standard`）

合奏1本を作る。通常の音源生成では `options.ar` と `options.dit`（ともに string）を1組明示する。`instructions` に同じ組を入れる場合は重ねて書かない。

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "ef386e94-982f-4886-a2fc-8bc567bcea94",
  "options": {
    "composition_mode": "standard",
    "prompt": "A quiet 16-second solo piano piece at 120 BPM. Let a delicate melody rise above soft broken chords, then settle into a gentle final cadence.",
    "duration": 16, "bpm": 120, "meter": "4/4", "keyscale": "A minor",
    "ar": "Solo piano in A minor. A sparse right-hand melody floats over even broken chords and settles into a quiet cadence.",
    "dit": "Warm felt piano, close microphones, soft hammer attacks and a short room decay."
  }
}
```

| 楽譜を使うときの `options` | JSON 型 | 要否と併用条件 |
|---|---|---|
| `score` / `score_file` | string | 任意、互いに併用不可。ABC 本文または既存の `.abc` ファイルのパス。UTF-8、最大64 KiB。拍子・調・テンポ・小節表は楽譜と揃える |
| `score_only` | boolean | 任意、既定 `false`。`true` は `mode=music` の ABC 下書き専用。音源用の指示は不要。`score`、`score_file`、音符指定と併用不可 |
| `structure[].melody` / `structure[].chords` | string[] | 任意。音符指定時は全行に両方が必須。各配列は1小節1要素。`bpm` と `keyscale` が必須。`score` / `score_file` と併用不可 |

楽譜なしの通常の `standard` に `structure` や `instruments` を併用するとエラーになる。楽譜を使う場合に限り、構成の照合や音符指定用の `structure` を渡せる。各行の `name`、`bars`、`cue` は必須で、行別の `ar` / `dit` や `parts` は使えない。

### 2. 曲の途中で指示を切り替える（`continuous`）

合奏を1本で演奏する。`options.structure` と各行の `ar` / `dit` を明示する。全行の組が同じなら `standard` と同じ処理になる。DiT は指定小節で切り替え、直前の音を重ねて参照する。長い演奏は内部で分ける。

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "d6de1377-5d05-4c37-a4af-b1a5d924e09f",
  "options": {
    "composition_mode": "continuous",
    "prompt": "An intimate eight-bar instrumental in A minor. Open with four bars of solo piano, bring in acoustic drums on the downbeat of bar 5, and end together in bar 8.",
    "bpm": 120, "meter": "4/4", "keyscale": "A minor",
    "plan": {"theme": "Repeat the opening two-bar piano motif in the second half.", "ending": "Resolve to A minor on the final drum hit and let the piano ring out."},
    "structure": [
      {"name": "Intro", "bars": 4, "cue": "Solo piano plays the two-bar motif twice over soft broken chords. Leave the drums silent.",
       "ar": "Solo piano introduces a gentle two-bar motif over broken chords in A minor.",
       "dit": "Warm close piano with a soft attack and a short room decay."},
      {"name": "Duet", "bars": 4, "cue": "Bring in drums on beat one. Accentuate the piano motif over the backbeat and land the final chord with the last drum hit.", "alpha": 0.8, "lead_bars": 0,
       "ar": "Piano repeats the motif as a drum kit enters with steady eighth notes and a firm backbeat. End together.",
       "dit": "The same warm piano with a dry, tight acoustic drum kit in the same small room."}
    ]
  }
}
```

**途中で切り替える2方式の共通項目**

| 項目 | JSON 型 | 要否と条件 |
|---|---|---|
| `options.structure` | object[] | 明示。1〜64行を曲順に並べる。API では省略時に構成を推定する。空配列は不可 |
| 各行の `name` / `bars` | string / integer | 行ごとに必須。大文字小文字を区別せず一意の名前（1〜48文字）と小節数（1〜512）。曲全体で1〜600秒に収める |
| `cue` | string | 任意。行の希望を320文字以内で記す。`ar` / `dit` と分ける |
| `ar` / `dit` | string / string | 明示。合奏は行ごと、楽器別は演奏する楽器ごとに1組 |
| `alpha` | number | 任意。0〜1。先頭は0、以降は既定1。演奏の指示が変わるとき、元の切り替え位置から最長1秒だけ確率を補正する |
| `lead_bars` | integer | 任意。0（既定）か1。先頭は0。直前の演奏が2小節以上ある場合、1で AR だけを1小節早める。DiT の境界は動かさない |
| `plan` | object | 任意。`theme`、`harmony`、`ending` などの文字列で主題や和声を共有する |

**併用不可**　`continuous` に `instruments`、`drum_mode`、打点指定、`plan.drum_ar` / `plan.drum_dit`、`score_only=true`、行別の `melody` / `chords` は使えない。楽器別の `parts` は次の方式で使う。全曲の `score` または `score_file` は、小節表と楽譜が一致する場合に使える。

### 3. 楽器ごとに曲の途中で指示を切り替える（`arrangement`）

楽器ごとに1本のトラックを作る。全楽器で小節、和声、主題を揃え、各楽器に単独の演奏を指示する。次の例では5小節目からドラムが入る。前の例と同じ構成でも楽器ごとに指示を分ける。

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "bf03287f-102f-41b9-9976-88863c4136e2",
  "options": {
    "composition_mode": "arrangement",
    "prompt": "An intimate eight-bar instrumental in A minor with separate piano and acoustic drum tracks. Open with four bars of solo piano, bring in drums on the downbeat of bar 5, and end together in bar 8.",
    "bpm": 120, "meter": "4/4", "keyscale": "A minor",
    "plan": {"theme": "Repeat the opening two-bar piano motif in the second half.", "ending": "Resolve to A minor on the final drum hit and let the piano ring out."},
    "instruments": [
      {"name": "Piano", "cue": "Keep the two-bar melody clear above the softer left-hand chords."},
      {"name": "Drums", "cue": "Use a tight acoustic kit with a dry snare and short, crisp hi-hats."}
    ], "drum_mode": "ace",
    "structure": [
      {"name": "Intro", "bars": 4, "cue": "Start quietly with solo piano.", "parts": {
        "Piano": {"cue": "Play the motif twice over soft broken chords.",
                  "ar": "Solo piano introduces a gentle two-bar motif over broken chords in A minor.",
                  "dit": "Warm close piano with soft hammer attacks and a short room decay."},
        "Drums": {"rest": true}
      }},
      {"name": "Duet", "bars": 4, "cue": "Bring in the drums, lift the dynamics and finish together.", "parts": {
        "Piano": {"cue": "Give the returning motif stronger accents and hold the final chord.",
                  "ar": "Solo piano repeats the opening motif with stronger accents and resolves to A minor.",
                  "dit": "The same warm piano, with clearer attacks and a short room decay."},
        "Drums": {"cue": "Enter on beat one, keep a steady backbeat and close with a short fill.",
                  "ar": "Solo drum kit enters on the downbeat with eighth-note hi-hats and a steady backbeat. Finish with a short fill.",
                  "dit": "Dry close acoustic drum kit, tight kick and crisp snare."}
      }}
    ]
  }
}
```

| 項目 | JSON 型 | 要否と条件 |
|---|---|---|
| `options.instruments` | array | 明示。1〜32件。各要素は重複しない楽器名（string、1〜64文字）か、`name`（必須 string）、`cue` / `score`（任意 string）を持つ object |
| `options.structure` | object[] | 明示。上の共通表と同じ。各行に `name` と `bars` が必須 |
| `structure[].parts` | object | 明示。キーは `instruments` の楽器名と完全一致。値は楽器ごとの object。省略すると休止にならず、共通の指示を継承するか不足分を補う |
| `parts[楽器名]` | object | 演奏する場合は `ar` / `dit` を明示。休止は `{"rest":true}` のみ。`rest` は任意の boolean。`alpha` / `lead_bars` は行の値を楽器別に上書きできる |
| `options.drum_mode` | string | 任意。`ace`（既定）ならドラムも1楽器として演奏。打点配置を指定されたときは `hits` |
| `structure[].drums` | string | `hits` のとき各行に明示。`four`（既定）、`breakbeat`、`half`、`no_kick`、`hat`、`kick`、`off` のいずれか |
| `plan.drum_ar` / `plan.drum_dit` | string / string | `hits` で打音を使う場合に明示。ドラム単独の素材に対する指示 |

**併用不可・方式が変わる組み合わせ**

- 同じ楽器・同じ行で `rest=true` と `ar` / `dit` / `cue` を併用しない。曲全体で全楽器を休止にはできない。楽譜付きの楽器は `rest` の代わりに ABC 内の休符を使う。
- `drum_mode=ace` と行の `drums` / `fill_beats` / `velocity` は併用不可。`hits` では `instruments` と `parts` からドラムを外し、二重に作らない。
- `options` 直下の `score` / `score_file`、`score_only=true`、行の `melody` / `chords` は `standard` の処理に切り替わり、行に `parts` が残るとエラーになる。楽器別の楽譜は `instruments[].score` に ABC 本文を入れる。

[詳細な入力条件と楽譜・素材引用の手順](SONG-FORM.md) は、確定文の復元、秒単位の配置、打点の調整、楽譜や原音の引用を扱うときに参照する。
