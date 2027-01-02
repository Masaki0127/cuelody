[English](SONG-FORM.en.md) · [日本語](SONG-FORM.md) · [简体中文](SONG-FORM.zh-CN.md) · [繁體中文](SONG-FORM.zh-TW.md)

# 曲の構成を指定する

対象は Windows 上の ACE Music v1 Flash v0.4.4。ここでの ABC は作曲用の楽譜です。

## 指示の出し方を選ぶ

通常の新曲は [3方式の作曲入力仕様](COMPOSITION-IF.md) を参照してください。`cuelody plan --example continuous` で記入済みの `options` を表示し、`cuelody plan .\song.json` で構成と不足項目を確認できます。どちらも曲を生成しません。

|Editor とスキルでの表記|composition_mode|入力と演奏の関係|
|---|---|---|
|自動|auto|楽器の配列や打点の指定があれば arrangement、構成や切り替える時刻の指定があれば continuous、それ以外は standard を選びます。|
|曲全体に指示を出す|standard|全曲で ar と dit を1組使い、合奏を1本のトラックにします。|
|曲の途中で指示を切り替える|continuous|区間ごとに合奏の指示を作り、全楽器をまとめて演奏します。|
|楽器ごとに曲の途中で指示を切り替える|arrangement|共通の区間表に合わせ、楽器ごとにトラックを作ります。|

通常の新曲では Editor とスキルに共通のローカル ACE が演奏の ar と音声化の dit を提案します。スキルは日本語の依頼から options.design の prompt、plan の説明、各 cue を英語で作成します。指定した曲名や表示名は日本語のまま使えます。確定済みの文はそのまま使います。確認済みの instructions を渡す場合は instrument、section（曲の構成の行番号、0始まり）、ar、dit、lockAr、lockDit を指定します。手で変えた側だけを固定します。

## MCP の追加項目と入力の優先順

### 自然なエンディング

新曲は `ending_mode=natural` が既定です。ループは `plan.loop=true` で指定します。ループ、`ending_mode=legacy`、楽譜だけの出力は従来どおりです。確定済みの演奏指示・音声化指示は再試行でも保持します。

指定尺の前後でモデルの終了信号を待ちます。幅は4秒と2小節の長い方を使い、最大8秒、指定尺の20%以内、曲全体で600秒以内です。最後の指示の開始を守り、指定したABCの長さを確保します。休止、打点、引用は配置を維持します。配置のみで終わる場合は実際のミックスを検査します。

終了信号が出て、末尾100ミリ秒のRMSが −40 dBFS 以下または直前の最大4.9秒から18 dB以上低下し、かつ最後の10ミリ秒のピークが −30 dBFS 以下なら合格です。減衰後の再発音は試聴用の警告です。時間上限に達した演奏を自然終了とは判定しません。

初回は通常の確率で生成します。未達の演奏は末尾の8小節、16秒、曲の半分のうち最短の範囲で最大2回再試行します。許容範囲に入ってから終了信号のロジットに順に6、8を加え、候補をサンプリングします。末尾の切り取り、無音の追加、自動フェードは行いません。未達なら候補のWAVと .aim を残して `partial` とします。候補の長さ、終了理由、シード、測定値は report.md と report.json の `ending` に残ります。

ここから下の例は [詳細入力 v1](COMPOSITION-V1.md) の `options` を示します。確定文、楽譜、先行・α、素材引用、打点配置の指定に使い、`options.design` とは併用しません。

### 確定文と固定状態

- `options.instructions` は任意の object 配列です。各要素の `instrument`（string）と `section`（integer）が必須です。合奏は `"合奏"`、楽器別は登録した楽器名を使います。`section` は構成の行番号で、先頭は0、全曲1組なら常に0、打点用素材だけは `"ドラム"` と −1 です。休止中の楽器、存在しない組、同じ組の重複は指定できません。
- 対象ごとに `ar` / `dit`（string）と `lockAr` / `lockDit`（boolean）を必要な側だけ上書きできます。`true` で固定する側には空でない文が必要です。`aiAr` / `aiDit`（任意の string、各2048文字以内）は元の提案を記録するときに使います。
- 同じ項目が複数の場所にある場合、`instructions`、`parts[楽器名]`、`structure` の行、`options` 直下の順に優先します。`parts` や演奏文を省くと、継承後も空の文は ACE が補う場合があります。明示した確定文は保持します。
- `author`（任意の string、`"ace"`）は全曲の指示を ACE に提案させる場合に使います。`plan_caption`（任意の string、1〜2048文字）は楽譜の下書きや既存の入力で使う共通文です。全曲の ABC や下書きで省略すると `prompt` がこの長さ制限を受けます。新規の音源用には方式に応じて `ar` と `dit` を分けます。

### 曲の途中で指示を切り替える2方式

`structure` の各行は曲順に並べます。小節数から秒数を求める式は `bars × 240 × 拍子の分子 ÷ 拍子の分母 ÷ bpm` です。合計は1〜600秒です。テンポを省くと prompt の BPM 表記、次に120を使い、拍子の既定は `4/4`、調の既定は `A minor` です。全曲の楽譜を `continuous` で使う場合と、楽器別の楽譜を使う場合は、構成の名前、順番、小節数、テンポ、拍子、調を揃えます。

| 任意項目 | JSON 型 | 使い方と制約 |
|---|---|---|
| `plan.source`、`concept`、`intent`、`theme`、`harmony`、`ending` | string | `plan` 内に必要な項目だけ各1〜2048文字で入れます。`plan.source` は構成案の出所です。既存音源の `options.source` と区別します |
| `plan.loop` | boolean | 既定は `false`。ループの意図を記録します |
| `plan.checks`、各行の `checks` | string[] | 各1〜24件、1件1〜240文字。曲全体または各行の確認項目です |
| 各行の `start_bar`、`start_seconds` | integer、number | 小節は1始まりで1〜120000、秒は0〜600。曲頭から隙間や重複を作らず、両方を指定する場合は同じ位置に揃えます。秒で境界を指定した場合、行の長さを小節単位で切り上げた値と `bars` を揃えます |
| 各行の `variation_of` | string | 前の行の名前を指定します。波形を引用するときは下記の専用手順を使います |
| 各行の `min_rise_db` / `min_drop_db` | number | 2行目以降で一方だけを0超〜120 dBで指定します |
| `parts[楽器名].cue`、`instruments[].cue` | string | 楽器別の補足を各2048文字以内で指定します。`rest=true` と同じ演奏欄に `cue` は置けません |
| 各行の `fill_beats`、`velocity` | number | 打点配置専用。フィルは0〜8拍で演奏の長さ以内、強さは0.05〜1。既定はそれぞれ0と0.9です |
| `plan.drum_ar`、`plan.drum_dit` | string | 打点用素材を作るときの演奏と音声化の指示です。各1〜2048文字で指定します |

行の `name` に `%`、縦棒、角括弧、二重引用符は使えません。通常の指示切り替えに、素材配置用の `quote_bars`、`effects`、`gain`、`end_gain`、`history` は併用できません。楽器別の生成で `instruments` を省き、`quote_bars` または `variation_of` と `drums` の組を渡すと、下記の素材引用に切り替わることがあります。

## 曲の途中で指示を切り替える

次は ACE に文の詳細化を依頼する入力です。skills では cue を踏まえて各行に ar と dit も書きます。

~~~JSON
{
  "prompt":"Original instrumental artcore, lyrical acoustic piano, clear stereo sound, no vocals.",
  "composition_mode":"continuous", "title":"凪の岸辺", "bpm":200, "meter":"4/4", "keyscale":"A minor", "seed":2012419,
  "structure":[
    {"name":"導入", "bars":4, "cue":"Intimate solo piano, no percussion."},
    {"name":"加速", "bars":4, "cue":"Keep the piano, bring in driving breakbeat drums and bass.", "alpha":1, "lead_bars":1},
    {"name":"余韻", "bars":4, "cue":"Return to solo piano. Let the final chord ring, no drums.", "alpha":0.65}
  ]
}
~~~

CLI では上の structure 配列だけを sections.json に保存し、次のように実行します。

~~~powershell
cuelody music 'Original instrumental artcore, lyrical acoustic piano, clear stereo sound, no vocals.' --composition-mode continuous --structure sections.json --bpm 200 --meter 4/4 --seed 2012419 --wait
~~~

- name は区間名、bars は小節数、cue は希望です。AR の文にプログラムが説明を継ぎ足す処理はありません。prompt を補足する theme、harmony、ending は plan で共有できます。
- lead_bars は既定0です。前の区間が2小節以上あるときは1にすると AR の指示を1小節早めます。α は0〜1、曲頭0、転換時の既定1です。例の2区間目では3.60秒で先行し、4.80〜5.80秒に補正します。次の指示や曲末が早い場合はそこで止めます。
- 音声化は元の境界で切り替えます。窓は前の音を含めて最大30.72秒です。過去10.24秒を使う場合は新たに20.48秒まで描画できます。長い区間は同じ文で内部的に分けます。音の入り・抜けや和声の一致は試聴してください。
- 全曲の ABC を score で指定できます。小節表、調、テンポ、拍子を揃えます。区間境界は25 Hzの最寄りの位置です。

## 楽器ごとに曲の途中で指示を切り替える

同じ小節表で楽器を順に生成します。各楽器で独立の履歴を使い、休止中は無音のまま時間を進めます。楽器別の楽譜は instruments の各要素を name、cue、score のオブジェクトにして渡せます。休止は楽譜内の休符で指定します。下の例は楽譜を使いません。

~~~
{
  "composition_mode":"arrangement", "prompt":"Open with quiet solo piano. Bring in acoustic drums on the downbeat of bar 5.",
  "bpm":120, "meter":"4/4", "keyscale":"A minor", "instruments":["ピアノ","ドラム"],
  "structure":[
    {"name":"導入","bars":4,"parts":{
      "ピアノ":{"ar":"Soft solo piano plays broken chords in A minor.","dit":"Warm upright piano in a quiet room."},
      "ドラム":{"rest":true}}},
    {"name":"主題","bars":4,"parts":{
      "ピアノ":{"ar":"Solo piano repeats the broken chords with sharp accents.","dit":"Bright close piano with a short decay.","lockDit":true},
      "ドラム":{"ar":"Solo kit with steady eighth notes and a snare backbeat.","dit":"Dry acoustic drum kit with a tight kick."}}}
  ]
}
~~~

ドラムの既定は drum_mode=ace です。正確に打点を置く場合は drum_mode=hits を指定し、parts からドラムを外して各行の drums を four、breakbeat、half、no_kick、hat、kick、off から選びます。打音の素材に使う文は plan.drum_ar と plan.drum_dit です。打点自体は Editor で編集できます。

## 明示した演奏素材を引用する場合

次の例は過去の演奏波形を切り出す専用経路です。instruments を省き、variation_of と quote_bars を指定します。以下の素材配置と採否検査はこの例に適用します。

```json
{
  "title":"Night Weir", "prompt":"Original chamber artcore, felt piano and viola. Instrumental only, no vocals.",
  "composition_mode":"arrangement", "bpm":160, "meter":"4/4", "keyscale":"D minor",
  "plan":{
    "source":"codex", "concept":"A short piece where a quick, intricate pulse marks the opening of a sluice gate.",
    "intent":"Bring in drums at bar 9 and stop them at bar 17.", "theme":"A brief upward leap followed by a pause.",
    "ending":"Settle into the low register over the final two bars and let the sound decay.", "loop":false,
    "drum_ar":"Dry solo breakbeat kit. Spaced deep kicks, sharp snare and closed hi hats, isolated hits only, no melody or voice.",
    "drum_dit":"Close studio drum recording, short tails, distinct low body and crisp highs. Percussion only.",
    "checks":["Drums start at 12 seconds and stop at 24 seconds.","The theme returns with a new answer.","The final chord fades naturally."]
  },
  "structure":[
    {"name":"Question","start_bar":1,"bars":8,"role":"theme","cue":"Pause after the high opening question.",
     "instruments":"felt piano","omit":"viola and drums","drums":"off","gain":-3,"end_gain":-1,
     "effects":{"reverb":0.08,"lowpass":[5400,16000]},
     "ar":"Solo felt piano in D minor at 160 BPM, a bright upward question then rests. No drums or vocals.",
     "dit":"Intimate piano, dry attacks and a short warm room, no percussion or voice.","checks":["Check the attack and the rests."]},
    {"name":"Current","start_bar":9,"bars":8,"role":"drive","cue":"Answer with long, low bowed notes.",
     "instruments":"viola and piano","omit":"synth","drums":"breakbeat","fill_beats":1,
     "gain":0,"end_gain":-1,"effects":{"duck":0.17,"delay":[0,0.06]},
     "ar":"Felt piano and low viola at 160 BPM, D minor. Long bowed answers over nimble keys. No drums or vocals.",
     "dit":"Detailed viola bow and piano transients, short room, no percussion or vocals.","checks":["The fill ends by 24 seconds."]},
    {"name":"Afterglow","start_bar":17,"bars":6,"role":"return","cue":"Repeat the opening two bars and close with a low answer.",
     "variation_of":"Question","quote_bars":2,"instruments":"felt piano","omit":"viola and drums",
     "drums":"off","gain":-2,"end_gain":-6,"effects":{"reverb":[0.06,0.14]},
     "ar":"A distinct low register answer on solo piano in D minor at 160 BPM. Broaden the rhythm and settle into a ringing cadence. No drums or vocals.",
     "dit":"Soft felt piano, clear bass resonance and natural decay, no percussion or vocals.","checks":["A different answer begins at 27 seconds.","The last notes decay naturally by 33 seconds."]}
  ]
}
```

### 構成委任の考え方

この例の区間配分を他の曲に固定しません。たとえば高速ハードコアでは開幕を主題と四つ打ちにし、半拍の予告とキックだけの休止、中音域から上がる応答の順に構成できます。静かな探索ループならドラムを全休止し、低弦の余韻へ鍵盤が重なる短い問いと、旋律の終端を次周の冒頭へつなぐ長い応答を設計できます。いずれも曲ごとに小節・強弱・効果・試聴項目を改めて決めます。

### 主題の後半を聴き比べる

variation_of と quote_bars を指定し、同じ行に後半の演奏を残すときは、history の既定値を4小節とします。最初の生成で、独立して作った応答をテイクAに残し、実際に並べた主題とその直前の音楽トークンを参照してテイクBを生成・採用します。応答の ar と dit を別々に設計し、回帰では α を使いません。参照の先頭が曲頭より前に出た分は使いません。history=0 は独立した応答だけを使う指定です。引用区間だけの行は再生成しません。

自分で起動した別のACEサービスが稼働中の場合は勝手に停止しません。応答を作成できないときは A と検査結果を保存し、該当区間を再生成できるようにします。テイクの選択後は、主題の反復の長さと応答とのつながりを実際に聴いて確認してください。

### 保存と採否

- 生成前の composition-plan.json に区間表、意図、条件、素材別の指示と seed を保存します。ACE の実セッションからWAVと25 Hzの音楽トークン、実際の条件を取り込みます。独立したキットの録音から打音を抽出し、48 kHz の曲頭基準で拍に配置します。主題素材の発音位置を測定し、切り出し、伸縮、重なりを使って接続します。
- 新曲の song.aim は演奏・キットの原音とトークン、切り出し範囲、英語プロンプト、打点、オートメーション、履歴、完成WAVを含みます。クリップや抽出した単音の由来は元の素材を参照します。ABC下書きにはWAVもプロジェクトもありません。
- report.md と structure.json の区間別RMS、低域比、発音候補、配置したキックの頭と末尾、主題の素材IDと応答を確認します。構成未達は partial です。破損、未完のACEセッション、トークン欠落などの実行失敗は failed です。
- 音源の頭、入り・抜き・復帰の前後とその数小節後、引用から応答への接続、拍感、終止を試聴します。候補打点と測定した発音は別の記録です。演奏にドラムが混入したか、抽出した打音の正体、音色、旋律やコードの整合は自動判定だけでは確定しません。未試聴は明記してください。
- 演奏素材を引用する例で先行指示やαの補正を使うのは、明示的なドラム追加の比較だけです。初回は外部打点を使用し、行の lead_bars（0または1）と alpha（0〜1）は追加用の再生成条件として記録します。通常は両方0。追加を試すときはまず1小節先行、遅れる場合に指定時刻から1秒以内の補正を比較します。抜き、置換、主題の回帰には使いません。[再生成と編集](PROJECT.md) を参照してください。

## 曲全体に指示を出す

|目的|新規の music に渡す options|確認できること|
|---|---|---|
|楽譜の直接指定|区間ごとの melody と chords、または score（ABC本文）か score_file（.abc のパス）|ACEが受け取った楽譜と入力を比較。採用理由も given か確認|
|区間表と楽譜の照合|standard では ABC または各小節の音符を渡して構成を指定。途中で文章の指示を切り替える場合は continuous を使用|楽譜と区間名・順序・小節数を比較|
|調、拍子、速さ、尺|keyscale、meter、bpm、duration|楽譜と照合。構成・ABC指定時には小節数から秒数を算出|
|説明の固定|plan_caption。構成・ABC・下書き付きでは省略時に prompt を採用|音源の生成条件として返された文章と照合|
|楽譜だけの下書き|mode=music と score_only=true。音符・ABCは渡さない|作曲段階で止めて音源を生成せずに確認。計画から外れた場合も下書きは残る|
|音量差の確認|2番目以降の区間に min_drop_db または min_rise_db|直前区間と比較して実際のWAVの平均レベルが目標量だけ変わったか確認|

ユーザーが音符やコードを明示した場合に楽譜を直接指定します。区間と演奏指示を文章だけで渡すと、指定が計画に残っても楽譜がその通りになる保証はありません。入力と内部楽譜が一致しても、実際の打楽器、音色、無音、発音時刻、音高は音源で確認します。

## 構成を作る

1. 曲ごとの聴きどころをひとつ決めます。フックの予告、主題、対照部、変奏、終止のどれを何小節に置くかを選びます。たとえばドロップでの長音への着地や、ブレイク明けの先取りで手触りを変えます。意図した反復・短いループも扱えます。
2. 最初の区間から最後まで、name（重複しない区間名）、bars（正の整数）、cue（どの楽器が何をするか）を書きます。全区間に音符を書く場合は keyscale と bpm を決め、melody と chords を各小節1要素ずつ書きます。指定漏れを複製で埋める処理はありません。
3. 主題を変奏して戻す箇所だけ variation_of に前の区間名を指定します。演奏する音を残しつつ、リズムや音域、句末などを実際に書き換えます。単に音色や伴奏を変えて同じ旋律を再現する場合には不要です。
4. ブレイクで音量を下げることが採用条件なら、その区間に min_drop_db を付けます。再突入を大きくしたい場合は min_rise_db を使えます。単位は正の dB、直前区間との比較です。ゲイン差の要件がない曲では省略します。音量と音楽的な盛り上がりは区別します。

全64区間まで。拍子の既定は4/4。四分音符を1拍とした BPM で、1小節の秒数は 240 × 拍子の分数 ÷ BPM です。構成指定時に duration を省略すると自動計算します。整数秒の指定がある場合は最寄りの秒への丸めを許し、小節に合う値を使います。1〜600秒の範囲です。複合拍子では付点四分音符のテンポと混同しないようにします。

## 入力例

次は入力方法を示す独自の8小節の短い例です。曲ごとに構成と音型を作ります。MCP submit_job の options に渡し、作業フォルダーの絶対パスと新規 request_id を別に指定します。

~~~json
{
  "title": "Glass Arc",
  "prompt": "Original instrumental artcore, instrumental only, no vocals. Muted piano, violin, broken drums and a deep bass.",
  "bpm": 160, "meter": "4/4", "keyscale": "Dm",
  "structure": [
    {"name":"Theme","bars":2,"cue":"Piano states the hook.",
     "melody":["z2 d2 f3 e d4 A4","B4 g2 f2 e4 z4"],"chords":["Dm","Gm7"]},
    {"name":"Break","bars":2,"cue":"Remove the kick. Hold a low string note.",
     "melody":["B,12 z4","A,8 z8"],"chords":["Bb","A7"]},
    {"name":"Reprise","bars":2,"cue":"Violin takes the opening with a rising answer.","variation_of":"Theme",
     "melody":["z2 d2 f3 e d4 A4","g2 b2 a4 ^c'2 e'2 d'4"],"chords":["Dm","A7"]},
    {"name":"End","bars":2,"cue":"Short final run, resolve and let the chord decay.",
     "melody":["a2 f2 d4 e2 ^c2 A4","D8 z8"],"chords":["A7","Dm"]}
  ]
}
~~~

melody 使用時の音価の基準は16分音符です。4/4の1小節は合計16単位、6/8なら12単位です。通常のABC音名とオクターブ記号、臨時記号、休符 z、長さを使えます。コード名は1小節1つで、旋律は Ins、コード名は Vocal の休符に添えます。Vocal という声部名は実際の歌唱を意味しません。

複雑な和声や細かい音価には score_file を使います。UTF-8、最大64 KiB のローカルファイルを受付時に読み込みます。検査できる範囲は、M:、L:、整数の四分音符テンポ Q:、長調・短調の K: を持つ直線的なABCです。K: の後に % と空白と区間名を記し、V: Ins などの声部は別の行に書き、音符の各行を小節線で閉じます。複数小節休符 Z3 は3小節です。反復記号、連符、途中のテンポ変更など未対応の記法は展開してから使います。structure も併記する場合は、区間名と小節数を合わせ、melody と chords は省きます。入力内容に反するテンポ変更や末尾の切り捨ては行いません。

CLI で同じ経路を使うには、区間配列だけのJSONを --structure、ABCファイルを --score で指定します。--keyscale、--plan-caption、music の --score-only も使えます。

~~~powershell
cuelody music "Original instrumental artcore, instrumental only, no vocals" --bpm 160 --keyscale Dm --structure form.json --wait
cuelody music "Original piano and strings, instrumental only, no vocals" --bpm 160 --duration 24 --score-only --wait
cuelody music "Original piano and strings, instrumental only, no vocals" --score reviewed.abc --wait
~~~

## 検査と再試行

- score.abc はACEの最終楽譜。ace-plan.json は採用された生成条件。structure.json と report.md に区間別の結果があります。出力のハッシュは manifest.json で管理します。
- 計算した小節境界で音源を区切り、RMS（dBFS）、低域の振幅スペクトル比（およそ50〜150 Hz）、1秒当たりの立ち上がり候補を測ります。曲頭のずれやテンポの揺れで境界がずれるため、前後も含めて試聴します。RMSは知覚音量の測定値ではありません。低域比だけでキックの有無は断定できません。
- 全声部が和音名なしの休符だけの区間でも、伴奏や残響が鳴ることがあります。RMS が −45 dBFS を超えた場合、または楽譜と推定 BPM が5%を超えて異なる場合は試聴を促します。ドラムだけのブレイクや倍取りもあるため、この警告だけで不採用にはしません。
- 同名の区間、または variation_of の元と先を並べ、少なくとも一方が有音の対応小節で音符表記を比べます。和音名は除外します。4小節以上で8割以上が同じなら警告します。変奏指定で対応する有音小節が全て同一なら修正対象です。転調、装飾音や別表記による同じ旋律までは検出できません。
- 構成・ABCの指定不一致や、指定した音量差の不足は partial となります。尺の許容幅は1小節か1秒の長い方です。下書きは必要な小節を点検・修正し、新しい request_id で score_file を指定して音源化します。元の条件を変えない再開では同じ検査が働きます。
- 通常の prompt のみの依頼は従来どおり作曲できます。構成指定のない旧版は構成上の懸念を警告として扱います。過去の実行は resume_job で inspect_only=true とし、元の音源と記録されたACEセッションが残っていれば再解析できます。別音源への差し替えには以前の楽譜を適用しません。

## 導入版での根拠

[公式API](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/docs/API.md) で、abc は楽譜を書くかどうか、music は音源まで進むかどうか、score は与えるABC本文です。plan_caption と plan_caption_prompt を併用すると、後段にも指定した説明を渡せます。曲説明は構成を含め2048文字までです。[生成処理](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/acemusic/lm/stages.py#L861-L878) では指定された楽譜がそのまま後段への入力になります。

[公式ガイド](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/docs/PROMPTING.md) にはタグだけで構成を示す例があります。同版の[入力処理](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/acemusic/lm/contract.py#L49-L76) とローカル実行では、歌詞欄が角括弧のタグだけの場合、言語モデルの入力で [Instrumental] にまとまります。区間指定は説明と楽譜の両方に反映します。
