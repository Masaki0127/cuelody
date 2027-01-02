[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# 作曲設計 IF v2

**スキルが決めるのは、どんな曲を、どの順番で、誰が演奏するかまで。** Editor で入力した場合もスキルから依頼した場合も、ローカルの ACE が演奏用の AR と音声化用の DiT を作ります。

通常の新曲は `options.design` で受け付けます。[項目別の入力仕様と送信例](../../engine/COMPOSITION-IF.md) ／ [設計の JSON Schema](design.schema.json) ／ [投稿の JSON Schema](request.schema.json) ／ [OpenAPI 3.1](openapi.json)。確定文、楽譜、打点を直接指定する [詳細入力 v1](../../engine/COMPOSITION-V1.md) も引き続き使えます。

## 1. 「窓越しの返事」を3方式で設計する

雨上がりの駅で、見送る人の合図に少し遅れて返事が届く。冒頭のピアノは、短く弾む二音と長い三音目で二度呼びかけます。中盤でドラムが列車の動きを描き、最後は左手が同じリズムで三音を下って答えます。最初は何も返ってこなかった間に、最後は音が返ってくるのが聴きどころです。

3例とも120 BPM、4/4、ニ短調、目安は24秒です。人は自然文で依頼でき、スキルが次の設計を組み立てます。

| 方式と入力例 | スキルが決めること | ACE が作る指示 |
|---|---|---|
| [全曲 standard](standard.json) | 全体の希望と目安の尺。展開のタイミングはモデルに任せる | 全曲で合奏1組 |
| [区間別 continuous](continuous.json) | 導入・展開・回帰を各4小節に分け、各区間でどう変化するかを書く | 3区間で合奏3組 |
| [楽器別 arrangement](arrangement.json) | 同じ3区間に楽器を登録し、ドラムは導入と回帰で休止させる | ピアノ3組とドラム1組 |

1組は AR と DiT の一対です。楽器の出入りをトラック単位で指定できるのは楽器別です。合奏での「ドラムなし」は演奏への希望になります。

## 2. スキルと Editor が共有する入力

**スキルは3方式とも作曲リクエストの JSON を英語で作成します。** 日本語で依頼された場合、スキルが曲全体の `prompt`、`plan` の説明、各区間の `cue` と `harmony`、楽器と各パートの `cue` を自然な英語で書きます。小節数、休止、楽器の入る位置、主題の戻り方、終止を送信前に照合します。指定された曲名や表示名は日本語のまま使えます。`variation_of` や `parts` の参照名は対応する `name` と揃えます。

区間別では `prompt` に全体の情景と音の質感、`plan` に主題と和声と終わり方、`cue` にその区間で起こる変化を書きます。次の内容で **設計完了** とします。

~~~json
{
  "composition_mode": "continuous",
  "prompt": "On a rain-washed station platform, someone waves goodbye. A moment later a friend waves back through the window of the departing train. Write a short film cue for grand piano and acoustic drums alone, capturing the relief that softens the sadness of parting. Keep the piano close and prominent, with rounded attacks and a short, natural room decay. No vocals or train sound effects.",
  "bpm": 120,
  "meter": "4/4",
  "keyscale": "D minor",
  "plan": {
    "theme": "The call rises through three notes. Play the first two short and buoyant, then sustain the third. The answer descends through three notes in the same rhythm.",
    "harmony": "Stay in D minor with a brief glimpse of F major in the middle. Leave the call unresolved and save the first full resolution to the tonic for the answer.",
    "ending": "On the downbeat of the last bar, play a single soft chord over a low D. Slowly release the sustain pedal and let the sound die away without another attack."
  },
  "structure": [
    {
      "name": "Intro",
      "bars": 4,
      "cue": "Solo piano. Play the three-note call twice in the upper middle register of the right hand. Add only soft, single bass notes in the left hand. Make the second call a little quieter and leave the last beat empty, waiting for a reply."
    },
    {
      "name": "Build",
      "bars": 4,
      "cue": "Enter with a kick on beat one. Closed hi-hat eighths and rim clicks on beats two and four suggest the roll of wheels. Raise the piano call an octave over flowing left-hand arpeggios. In the last bar, stop the drums on the kick on beat three. Both players rest on beat four."
    },
    {
      "name": "Reprise",
      "bars": 4,
      "variation_of": "Intro",
      "cue": "Return to solo piano. Play the original right-hand call once at its opening pitch and rhythm. Wait one beat, then answer with three descending notes in the left hand's middle register. Keep the right hand silent during the answer and bring both hands together for the final chord."
    }
  ]
}
~~~

| 適用範囲 | 必須 | 必要なときだけ |
|---|---|---|
| 全方式 | `composition_mode`、`prompt` | `bpm`、`meter`、`keyscale`、`plan.theme`、`plan.harmony`、`plan.ending`、`plan.loop` |
| 全曲 | 共通項目のみ | `duration` 秒。省略時は30秒 |
| 区間別・楽器別 | 曲順に並べた `structure`。各行に `name`、`bars` | `cue`、`harmony`、`variation_of`。尺は小節から計算 |
| 楽器別 | `instruments` に楽器名、または `name` を持つオブジェクト | 楽器共通の `cue` と、区間ごとの `parts[楽器名]` |

- `prompt` は曲全体の希望です。日本語の原文は会話に残し、JSON に併記しません。区間表の全文は `structure` に一度だけ書きます。
- `structure` が唯一の曲順です。小節範囲と秒数は自動計算します。`variation_of` は前の区間の名前で主題の関連を示します。演奏素材そのものを複製する操作は別です。
- 楽器別で `parts` に書かなかった楽器は通常どおり演奏します。[楽器別の例](arrangement.json) では、ドラムの音色を `instruments` で一度決め、展開の `parts` にキックとリムクリックの位置、最後に止める拍を書いています。導入と回帰は `{"rest":true}` です。休止と個別指示は併用しません。
- `auto` は設計を作る前の方式選択です。ユーザーが方式を指定すればそれを優先し、選んだ結果を3値のいずれかで記録します。

[JSON Schema](design.schema.json) はこの設計部分だけを定義します。区間名の重複、前方の区間への参照、楽器名の対応、合計尺などは共通の検証処理でも確認します。

## 3. 全体の流れを毎回どう伝えるか

全曲は1組に展開を含めます。区間別と楽器別では、共通処理が `structure` から全区間の短い一覧を作り、**ACE が各組を提案する段階**で参照させます。下表は上の展開（`Build`）で ACE に伝える内容を日本語で説明したものです。

| 自動で組み立てる情報 | 展開を処理するときの例 |
|---|---|
| 全体の希望 | 別れの寂しさが安堵に変わる短い映画音楽。ピアノの丸い打鍵を近くに聴かせる |
| 全区間の見通し | 1〜4 Intro → 5〜8 Build → 9〜12 Reprise（Intro の変奏） |
| 現在地 | 全3区間の2番目。全12小節のうち5〜8小節 |
| 今演奏する内容 | 呼びかけを一オクターブ上げ、左手を分散和音に変える。ハイハットの八分刻みとリムクリックで車輪の揺れを描く |
| 前後のつながり | 導入末尾の静寂からキックで入る。8小節目の三拍目でドラムを止め、一拍空けてピアノ独奏に戻す |

現在の区間を優先します。将来の楽器や奏法は予告として扱います。楽器別では全区間の位置と対象楽器の出入りを共有し、他楽器の演奏指示を独奏用の文に混ぜません。休止には提案を作りません。生成済みの AR・DiT へ後から構成表を連結する処理も不要です。

長い曲では、必要に応じてほかの区間の説明を短くします。全区間の順序・長さ、現在の指示、対象楽器の制約を残します。見出しを含む ACE の入力上限に収まらない場合は、生成前に長すぎる項目を示します。末尾の区間を黙って落としません。

### 別の曲で8小節のサビを書く場合

[アートコアの入力例](artcore.json) は、雲を抜けた瞬間の開放感を描く180 BPMのインスト曲です。助走のピアノ独奏で示した主題を、サビの入りで弦に渡します。次は `structure` のサビ（`Chorus`）の行です。

~~~json
{
  "name": "Chorus",
  "bars": 8,
  "cue": "On the first kick, violins take the rising piano phrase up an octave. For four bars, use long, singing bow strokes over finely chopped breakbeats. For the next four, cellos answer with a descending line and piano adds short offbeat chords. Drop the drums on the last beat and let the strings ring."
}
~~~

## 4. 送信、確認、保存

1. `cuelody plan --example continuous` は設計を含む `options` を表示します。このフォルダーのファイルは設計単体なので、`cuelody plan .\docs\composition-if-v2\continuous.json --design` で確認できます。
2. 検査には `preview_design(workspace_dir, mode, options)` を使います。`design_ready=true` は設計を受け付けられる状態です。ACE は未実行なので `instructions_ready=false` です。開始小節・秒・演奏対象を確認できます。
3. 作曲するときは `submit_job` に上の3項目と新しい `request_id` を渡します。`options.design` から内部で `author="ace"` を補います。提案に失敗した場合は生成を止めます。明示的な事前確認は Editor で行えます。
4. 結果は `job_status(job_id)` で追跡します。入力した設計は `composition-design.json`、実際の指示や計算後の構成は `composition-plan.json` に保存します。

## 5. 登録先と検証

| 目的 | MCP リソース | CLI |
|---|---|---|
| OpenAPI | `cuelody://composition/openapi.json` | `cuelody schema openapi` |
| 投稿用の全項目 | `cuelody://composition/request.schema.json` | `cuelody schema request` |
| 3方式の設計 | `cuelody://composition/design.schema.json` | `cuelody schema design` |

OpenAPI の `operationId` はローカル MCP の `preview_design`、`submit_job`、`job_status` と一致します。組み込み用の [ASGI アプリ](../../engine/composition_asgi.py) は `GET /openapi.json`、`POST /v2/preview`、`POST /v2/jobs`、`GET /v2/jobs/{job_id}` を扱います。ローカルの信頼済み呼び出し元を想定しています。インストール時に HTTP ポートは開きません。

設計スキーマまたは API 定義を変更したら、`tools/build_composition_api.py` を導入済みの管理用 Python で実行し、配布用の2ファイルを更新します。[契約テスト](../../engine/test_composition_contract.py) が CLI、MCP、組み込み API、配布ファイルとスキル記入例の整合を検査します。
