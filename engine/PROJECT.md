[English](PROJECT.en.md) · [日本語](PROJECT.md) · [简体中文](PROJECT.zh-CN.md) · [繁體中文](PROJECT.zh-TW.md)

# Cuelody のプロジェクト（.aim）を扱う

.aim はマスターWAV、元の演奏、区間表、切り出し、打点、オートメーション、プロンプトと生成履歴をまとめたローカルのプロジェクトです。ACE生成分には実際の25 Hzトークン列があります。取り込んだWAVに生成トークンはありません。

Cuelody は v2 形式だけを読み書きします。旧形式への上書きは拒否します。新規作曲の入力は [構成ガイド](SONG-FORM.md) を参照してください。

## 検査

~~~powershell
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
~~~

validate はアーカイブのハッシュ・構造を照合します。inspect は保存されたマスターを取り出し、実音を測定します。再作曲は行いません。MCP は submit_job の mode=inspect、options.source に .aim を指定します。

## 既存プロジェクトの編集

~~~powershell
cuelody project open .\song.aim --folder .\take-work
cuelody project render .\preview.wav --folder .\take-work
cuelody project save .\revised.aim --folder .\take-work
cuelody project validate .\revised.aim
cuelody inspect .\revised.aim --wait
~~~

open には空の専用フォルダーを使います。省略時は作業場所の outputs/cuelody/ 以下に作ります。WAVからの開始は import と --folder を使います。各操作の結果に返る model_file は編集用の project-model.json です。編集は対象が一意で変更内容が具体的なときだけ行います。元の版を残して、指定されたトラック、区間、打点、音量など必要な値だけを変更します。未知の項目や生成記録を保持してください。時刻は曲頭からの秒、範囲は開始を含み終了を含みません。クリップの in / out は素材内の秒、start / end は曲全体の秒、gain は dB です。メディアの参照名は展開先を基準にした相対名です。別のモデルJSONを読むときは --model-file を指定します。保存と書き出しには親の mm_bridge.py がミックスした音源が使われます。

## 作曲後に楽器を追加する

Editor では「＋ 楽器を追加」から、曲全体または選択範囲に新しいトラックを重ねます。元の音が1本のトラックにまとまった曲や、取り込んだ WAV にも追加できます。既存の音声・トークン・テイク・指示・固定状態・音量を保ちます。追加トラックだけを独立して生成し、必要に応じてその音量だけを下げます。既存トラックのソロが有効な場合は解除してから聴き比べます。

CLI では open または import の後、UTF-8 の add.json に追加する楽器だけを指定します。下は8秒目から16秒目までフルートを重ねる例です。

~~~json
{
  "instrument": {
    "name": "Flute", "cue": "Sustain a gentle, legato line in the upper register.", "seed": 804,
    "range": {"start": 8, "end": 16},
    "ar": "Unaccompanied solo concert flute plays a restrained high melody with long, legato notes and quiet breaths.",
    "dit": "One isolated concert flute with airy attacks, gentle vibrato and a short, natural room sound."
  }
}
~~~

~~~powershell
cuelody project add_track --folder .\take-work --request .\add.json --wait
cuelody project save .\flute.aim --folder .\take-work
cuelody project validate .\flute.aim
cuelody inspect .\flute.aim --wait
~~~

- range を省くと全曲です。1回に1楽器、0.08～600秒、64行まで、既存分と合計32トラックまで指定できます。同じ楽器を重ねるときは「Flute 2」のように名前を分けます。
- 構成ごとの指定は instrument.parts のキーに project-model.json の sections の id を使います。たとえば `"parts":{"s1":{"rest":true},"s2":{"ar":"…","dit":"…"}}` とすると s1 は休止し、s2 はその指示で演奏します。指定範囲に含まれる行だけを渡します。未指定の行やラベルのない時間には楽器全体の指示を使います。
- スキルでは、元の指示、和声、テンポ・拍子・調と必要な役割を確認し、新しい楽器単独の cue、ar、dit を英語で作成します。人が修正した側を lockAr または lockDit で固定します。Editor では不足している側だけを ACE が提案します。元の音を聴いて和音を推定する機能はありません。
- 楽器追加の自動提案では、ACE に「無伴奏の独奏」と楽器名を冒頭で指定し、続く演奏や音色を ACE が考えます。伴奏が書き足されやすいので提案の最初の1文を使います。他の楽器や伴奏を示す一部の語が含まれたら最大2回再提案し、該当する語が少ない案を採用します。手入力や確定済みの文にはこの処理を行いません。出音の完全な分離は保証されません。
- MCP は project の op=add_track、options に folder と instrument を指定し、request_id を付けて job_status で完了を待ちます。保存前後で既存素材のハッシュを照合し、追加トラックをミュートして元の演奏と比較します。元のファイルは残し、別名で保存します。

## 演奏の作り直し

明示された範囲を対象にします。たとえば主題を残して、指定された応答だけを別の演奏に変更する場合、展開したモデルで対象のトラック ID と秒数を確認し、次のように UTF-8 の take.json を作ります。

~~~json
{
  "track":"keys", "start":15.0, "end":18.0, "method":"ar", "history":4,
  "seed":2014, "fade":0.055, "keep_score":false,
  "ar":"An original lower-register piano answer with broad intervals. No drums or vocals.",
  "dit":"Warm acoustic piano with clear left-hand attacks, natural short room, no percussion."
}
~~~

~~~powershell
cuelody project regenerate --folder .\take-work --request .\take.json --wait
cuelody project save .\take-B.aim --folder .\take-work
cuelody inspect .\take-B.aim --wait
~~~

method=ar は指定トラックの演奏履歴と区間ごとの指示を使います。method=dit は演奏トークンを変更せず DiT だけを再実行します。前の音を参照するときも選択範囲だけを採用します。固定された音声クリップは対象から外します。

`method="ar"` の `keep_score` は任意の真偽値です。以下は `strategy` を省略したときの互換動作です。

|指定|演奏を生成するときの参照|
|---|---|
|`true`|元の ABC 全体、生成時の調と曲の長さ、曲頭からの演奏。使えない場合は理由付きのエラー。|
|`false`|楽譜を使わず直前の演奏だけを参照。旋律も変えるときに指定。|
|省略|従来どおり、選択が曲全体のときだけ先頭の指示に対応する素材の楽譜を参照。|

楽譜とトークンを持つ同じトラックの素材が、元の位置と速さで選択全体を覆っている必要があります。未採用のテイクも候補です。曲のテンポ・拍子は ABC の先頭に合わせ、曲頭から選択直前まで採用中の演奏トークンが途切れていないことを確認します。楽譜の途中で拍子が変わっても、そのまま全体を渡します。`history` は音声化で参照する直前の小節数です。楽譜を使わない場合は演奏にも同じ小節数を適用します。

どの手法でも、選択直後にトークンが連続していれば最大256フレームを採用中の指示で音声化し、その部分を破棄します。追加の指定は不要です。選択外のマスターは保持します。音声化のみでは `keep_score` を省略してください。

楽譜を使ったテイクは素材に `score`、楽譜上の開始秒 `scoreStart`、元のプランの秒数 `scoreDuration` を保存します。生成履歴の `keepScore` で使用の有無、`arContextTokens` と `contextTokens` で演奏の参照数の内訳、`followingTokens` で後続の参照数を確認できます。これらの追加項目は任意で、形式は引き続き .aim v2 です。

prompts.json の各行はトラックと区間の実際の ar / dit、固定状態 lockAr / lockDit、テイクを持ちます。draftAr / draftDit と draftLockAr / draftLockDit は未適用の編集です。先行があるときも行の start は目標時刻で、演奏の切替は switchAt に記録します。複数区間にまたがる変更では必要な各行の下書きを編集し、単一の文で上書きしないでください。クリップとプロンプトの takeGroup、take、active を一致させます。

Editor の「元プロンプト」はテイクごとの sourcePrompt、編集途中の文は draftSource です。draftAutoAr / draftAutoDit は、その原文から ACE が提案した下書きの印です。Editor は再生成の実行前に必要な指示を提案し、既存の regenerate 処理へ渡します。CLI の regenerate では従来どおり演奏と音声化の指示を指定します。

## Editor の手法と履歴

Editor の「演奏から再生成」は `strategy` で手法を指定します。楽譜が使えて選択終了が600秒以内なら `cover` が初期値です。曲頭から選択終了まで演奏を作り直し、選択範囲だけを採用します。`score` は元の曲頭からの演奏を参照し、`free` は楽譜を使わず直前の演奏を参照します。`keep_score` を併記する場合は手法と一致させます。既存の CLI 依頼で手法を省略した場合の動作は変わりません。

`cover_style` はカバー生成に、`style` は通常の再生成に見本を加えます。Editor は参照用の .aim または25 Hzの JSON を別の作業領域で読み、指定した区間を `style.start`（秒）と `style.codes`（1〜500個の演奏トークン）で渡します。スタイル参照は AR 専用です。履歴に `strategy`、カバーで生成した総フレーム数 `arGenerated`、参照の開始秒 `styleStart`、トークン数 `styleTokens`、照合用の `styleHash` を必要に応じて保存します。参照ファイルのパスや見本のトークン列は保存しません。

## コマンドで手法を聴き比べる

[compare_cover.py](../tools/compare_cover.py) は Editor とカバーの演奏処理を共有しています。元の .aim は読み取り専用で開き、選択範囲だけを差し替えた曲全体の WAV と、同名の測定記録 JSON を新規に保存します。選択外の波形が元のマスターと一致しない場合は出力しません。

リポジトリの直下で、同じ楽譜・指示・シードを使って比較します。下の例は `song.aim` の12〜20秒を変更し、スタイル参照には別の演奏 `guitar.aim` の2秒目から最大20秒を使います。

~~~powershell
$python = "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe"
$common = @('--start','12','--end','20','--seed','1103','--ar','Electric guitar plays the main melody over bass and drums.','--dit','Clear guitar pick attacks, warm bass, tight drums.')
& $python -B -X utf8 tools/compare_cover.py song.aim baseline.wav @common --baseline
& $python -B -X utf8 tools/compare_cover.py song.aim cover.wav @common
& $python -B -X utf8 tools/compare_cover.py song.aim styled.wav @common --style guitar.aim --style-start 2
~~~

- `--baseline` は「楽譜＋元の演奏」と同じく、元の曲頭から選択直前までの演奏を参照します。
- カバーは元の楽譜全体、調、プランの長さを渡し、新しい指示で曲頭から選択の終わりまで演奏を生成します。採用するのは選択区間のトークンだけです。曲の後半を選ぶほど、演奏の生成に時間がかかります。
- `--style` は参照曲の演奏トークンを ACE のスタイル参照欄に加えます。自分の .aim や 25 Hz のトークン JSON が使えます。WAV からの変換は行いません。対象と参照元のトラック ID はそれぞれ `--track` と `--style-track` で指定でき、既定はどちらも `main` です。

比較には演奏の指示が1つで α が 0 の区間を選びます。音声化と境目の処理は3方式で共通です。楽譜に沿う度合いと楽器の変わり方は、シードをそろえて試聴してください。

直前の音色が強く残る場合は、カバーのコマンドに `--cover-lead` を加えると、音声化の直前部分も新しい演奏と指示に替えて試せます。選択開始時の音色差が大きくなる可能性があります。前後の参照部分はどちらも書き出した曲に含めません。

## MCP と API

MCP サーバー cuelody の project(workspace_dir, op, options, request_id) は CLI と同じブリッジを使います。workspace_dir は呼び出し元の絶対パス、options はオブジェクトです。

|op|options|結果|
|---|---|---|
|validate|path|validation の形式、素材・トラック数など|
|open / import|path、任意の folder。import は bpm、title、meter も指定可能|folder、model_file。include_model=true なら model 本文も返す|
|save / render|folder、出力 path、任意の model_file または model|path と更新後の model_file。render の path 省略時は作業用マスター|
|new|options に music の作曲条件、任意の folder|生成から展開までのジョブID|
|regenerate|folder と上記の区間指定、必要に応じて model_file または model|再生成ジョブID。終了後は別名で save|

new と regenerate は request_id に新規 UUID を使います。同じ依頼の再送だけ同じ ID を再使用します。通常の job_status(job_id)、cancel_job(job_id) または CLI の status / wait / cancel で追跡できます。独立したプロセスから mm_bridge.py を呼び、管理キューの中で別ジョブの完了を待ちません。CLI の new は --request で {"options":{...}} を読みます。新曲の通常の入口は submit_job の music です。

同一マスターの再検査は元の構成条件も再確認します。編集後は新しい実音、区間表、意図した変更前後を試聴します。元の音声の測定値をそのまま引き継ぎません。演奏区間とクリップの由来、打点一覧、切り替えた指示、聴こえ方を分けて報告します。
