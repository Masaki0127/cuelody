---
name: cuelody-compose
description: Compose original music locally with Cuelody and ACE Music. Create a WAV, an editable .aim, sections, stems, ABC drafts or alternate takes. 用 Cuelody 和本地 ACE Music 创作原创音乐，生成 WAV 和可编辑的 .aim，支持分段、分轨、乐谱草稿和重新生成。 用 Cuelody 和本地 ACE Music 創作原創音樂，生成 WAV 和可編輯的 .aim，支援分段、分軌、樂譜草稿和重新生成。 Cuelody とローカルの ACE Music でオリジナル曲を作り、WAV と編集用の .aim を保存する。全曲・区間別・楽器別の作曲、ABC 下書き、作曲直後の楽器追加や部分再生成に使う。
---

## English

Respond in the user’s language. Use English for new ACE directions. Keep titles, fixed prompts, identifiers and paths verbatim. For examples only, call skill_help with topic="cuelody-compose" and lang="en", "ja", "zh-CN" or "zh-TW". Do not run examples. Use standard for one brief, continuous for a section timeline and arrangement for separate instruments. For a normal song submit one options.design. Never mix it with locked text, ABC or hit data. Preview requests stop at preview_design.

## 简体中文

请用用户的语言回答。新增的 ACE 音乐指示用英语撰写，保留原曲名、固定提示词、标识符和路径。只咨询用法时，调用 skill_help 并指定 lang="zh-CN"，不要生成或编辑。全曲用 standard，分段用 continuous，分轨用 arrangement。一般作曲只提交一次 options.design。固定指示、ABC 和鼓点另用详细格式。用户只要预览时执行 preview_design 后停止。

## 繁體中文

請用使用者的語言回答。新增的 ACE 音樂指示用英語撰寫，保留原曲名、固定提示詞、識別符號和路徑。只諮詢用法時，呼叫 skill_help 並指定 lang="zh-TW"，不要生成或編輯。全曲用 standard，分段用 continuous，分軌用 arrangement。一般作曲只提交一次 options.design。固定指示、ABC 和鼓點另用詳細格式。使用者只要預覽時執行 preview_design 後停止。

# 新曲の作成

操作は MCP サーバー `cuelody` のツールで行う。MCP が使えない場合だけ、同じ作業場所で `cuelody` コマンドを使う。

使い方・例・設計の相談だけなら `skill_help(topic="cuelody-compose")`、方式の説明は `skill_help(topic="composition")` を参照し、質問に答える。例の実行、モデル起動、投稿、編集はしない。既存の曲の変更だけなら `cuelody-edit` の対象。

## 作曲リクエストの JSON は英語で作成する

- 英語・日本語・簡体字中国語・繁体字中国語に対応する。説明・確認はユーザーの使用言語に合わせる。`options.design` の `prompt`、`plan` の説明、各区間・楽器・パートの `cue`、和声の説明は自然な英語で書く。依頼文の原文は会話に残す。原文用のキーは追加しない。
- 新しい区間名・楽器名は英語を基本とする。指定された曲名・表示名、確定文、識別子、パス、楽譜を翻訳しない。`variation_of` は前の区間名、`parts` のキーは楽器の登録名に一致させる。
- 通常の新曲は設計までを担当する。ローカル ACE が演奏用の AR と音声化用の DiT を作る。`design` に `ar`、`dit`、`author`、`instructions`、固定フラグを入れない。提案に失敗したら理由と対象を伝える。
- 先に曲の流れを決め、主題、和声、楽器の出入り、休止、終わり方を確認する。テンポ、拍子、調、小節数はユーザー指定を優先。構成を任されたら曲に合った区間を設計する。

| Editor の指示方法 | `design.composition_mode` | 入力 |
|---|---|---|
| 「曲全体に指示を出す」 | `standard` | 全曲の展開を `prompt` に含める。必要なら `duration` 秒 |
| 「曲の途中で指示を切り替える」 | `continuous` | 合奏1本。全区間の `name`、`bars`、その場の変化を示す `cue` を `structure` に曲順で並べる |
| 「楽器ごとに曲の途中で指示を切り替える」 | `arrangement` | 共通の `structure` と `instruments`。各行の `parts` で楽器別に `cue` または `{"rest":true}`。省略すると演奏対象 |

曲全体の音楽性は `prompt`、共通の主題・和声・終止は必要に応じて `plan.theme`、`plan.harmony`、`plan.ending` にまとめる。区間がある場合は `duration`、開始位置や別の全区間表を足さない。プログラムが小節と秒数を計算する。

## 通常の新曲を依頼する

`%LOCALAPPDATA%\Cuelody\app\COMPOSITION-IF.md`（3方式の入力仕様）に全項目と条件がある。`cuelody plan --example arrangement` などで3方式の `options` を取り出せる。`cuelody schema design` は設計、`cuelody schema request` は引数全体、`cuelody schema openapi` はAPI定義。

`submit_job` に `mode="music"` で1回だけ渡す。以下は引数全体の例。作業場所、ID、音楽設計は依頼ごとに用意する。

```json
{
  "workspace_dir": "C:/Music",
  "mode": "music",
  "request_id": "f42818d4-835c-47ff-8c9b-975e03e57b12",
  "options": {
    "design": {
      "composition_mode": "continuous",
      "prompt": "An intimate piano miniature in D minor. A brief pulse of acoustic drums gives way to a quiet answer.",
      "bpm": 120, "meter": "4/4", "keyscale": "D minor",
      "plan": {"theme": "Answer a rising three-note call with a descending phrase in the same rhythm."},
      "structure": [
        {"name": "Intro", "bars": 4, "cue": "Play the call twice on solo piano, then leave a beat of silence."},
        {"name": "Build", "bars": 4, "cue": "Lift the call an octave. Bring in closed hi-hat eighths and dry rim clicks, then stop on beat three of the final bar."},
        {"name": "Reprise", "bars": 4, "variation_of": "Intro", "cue": "Return to solo piano. Let the left hand answer the call and let the final low chord ring."}
      ]
    }
  }
}
```

- 入力の確認だけなら `preview_design(workspace_dir, mode, options)` か `cuelody plan .\request.json --ready` を使う。`design_ready=true` は設計の検査結果。`instructions_ready=false` は ACE 未実行のため正常。指示文そのものを事前に見たい場合は Editor の「指示を事前確認」を使い、承認前に生成を始めない。
- `title`、`seed`、`output_dir`、`ending_mode` は `design` と同じ階層。新曲に `source` を指定しない。MCP を使えず未受付なら同じ作業場所で `cuelody submit .\request.json --wait` を使える。受付有無が不明なら同じ ID と同じ内容で照合し、別ジョブを作らない。

## 特殊な入力と既存曲

- 確定文の復元、明示された AR・DiT、ABC、音符、打点配置、先行・α、素材引用は `%LOCALAPPDATA%\Cuelody\app` の `COMPOSITION-V1.md`（詳細入力）と `SONG-FORM.md`（楽譜・素材の条件）を参照し、`options.design` と混ぜない。手修正した側だけ `lockAr` ／ `lockDit` で固定する。ABC のみなら `score_only=true`。WAV や .aim は作られない。
- 既存 .aim の楽器追加・部分再生成を明示されたら同じフォルダーの `PROJECT.md` を参照。`project` で `open` 後、`add_track` か `regenerate`。新規の指示は英語で書き、既存の確定文は保つ。音色だけなら `method=dit`、演奏変更なら `method=ar`。別名で `save`、`validate`、`inspect` を行い、対象外の音声・テイクが変わっていないことを照合する。

## 完了確認

`workspace_dir` は呼び出し元の絶対パス。投稿や再開は新しい `request_id` を発行し、同じ内容の通信再送だけ同じ ID を使う。受付後は再投稿せず、`job_status(job_id)` で1秒から最大15秒まで間隔を延ばしながら終了まで追う。中止の依頼は対象の `cancel_job`。実行ID、成果物の実際のパス、検査結果、未達・失敗の理由と再開方法をユーザーの使用言語で伝える。

新曲の既定は `options.ending_mode="natural"`。終盤だけの再試行は同じジョブ内で最大2回。ループなら `design.plan.loop=true`、指定尺優先は `options.ending_mode="legacy"`。`partial` なら `report.md` の未達理由と該当する時刻を伝える。依頼のない再生成・切り取り・フェード・編集はしない。

通常は生成した WAV と `song.aim` をそのまま渡す。`composition-design.json`、`composition-plan.json`、検査結果を照合する。指定した切り替え位置と実際の発音、測定と試聴を区別し、未試聴なら明示する。失敗時に外部サービスや別モデルへ切り替えない。
