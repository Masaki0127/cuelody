[English](PROJECT.en.md) · [日本語](PROJECT.md) · [简体中文](PROJECT.zh-CN.md) · [繁體中文](PROJECT.zh-TW.md)

# 编辑 Cuelody 项目（.aim）

v2 项目包含母带 WAV、原始演奏、段落、片段、鼓点、自动化、提示词和历史记录。ACE 演奏包含 25 Hz 音乐令牌。导入的 WAV 没有令牌或独立分轨。请保留原件。Cuelody 拒绝旧格式，不会覆盖它们。

## 检查和打开

~~~powershell
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
~~~

`validate` 检查文件结构和哈希值。`inspect` 测量已保存的声音，不重新作曲。MCP 使用 `submit_job`，指定 `mode="inspect"` 和 `options.source`。

~~~powershell
cuelody project open .\song.aim --folder .\take-work
cuelody project render .\preview.wav --folder .\take-work
cuelody project save .\revised.aim --folder .\take-work
cuelody project validate .\revised.aim
cuelody inspect .\revised.aim --wait
~~~

使用专用空目录。`open` 解压 .aim，`import` 从 WAV 开始。渲染或保存前仅修改返回的 `model_file` 中目标字段。保留未知字段和生成历史。使用其他模型 JSON 时传入 `--model-file`。媒体路径相对于解压目录。时间单位为秒，范围包含起点、不包含终点。片段 `in` 和 `out` 指来源位置，`start` 和 `end` 指曲内位置。增益单位为 dB。

## 添加乐器

将以下内容保存为 `add.json`。指定唯一的乐器名、指示及种子。省略 `range` 时覆盖全曲。用段落 ID 作为 `parts` 的键，指定局部指示或 `{"rest":true}`。现有音轨保留原位。将新轨静音后与原母带比较。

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

## 重新生成选区

另存为 `take.json`，将 `track` 和起止时间替换为实际项目值。使用 `open` 返回的工作目录。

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

- `method="dit"` 保持演奏令牌，重新渲染音色。省略 `keep_score`。
- `method="ar"` 配合 `keep_score=false` 允许改变旋律。按乐谱改变乐器或氛围时设为 `true`，不可用时请说明原因。省略时保持原有 API 行为。
- 来源须含 ABC 与令牌，在同轨原位置、原速度覆盖选区，可来自旧版本。开头拍号和 BPM 须一致，采用中的令牌须从曲首连续。ACE 获得完整乐谱、原调性和时长。`history` 控制渲染参考的前置小节数，无乐谱时也用于演奏。
- 两种方法均可额外渲染最多 256 帧后续令牌来引导结尾，然后丢弃该段。只修改选区。请重新打开保存的项目，验证并逐采样比较两侧。

`score`、`scoreStart`、`scoreDuration` 是可选素材字段。`keepScore`、`arContextTokens`、`contextTokens`、`followingTokens` 记录实际参考。片段与提示词的 `takeGroup`、`take`、`active` 要一致。各版本保留 `ar`、`dit`、`lockAr` 和 `lockDit`。对应的 `draft` 字段保存未应用修改。提前指示时，`start` 仍为目标，`switchAt` 记录切换时间。

## 编辑器的重新生成方式

编辑器重新生成演奏时会指定 `strategy`。有可用乐谱且选区结束时间在 600 秒内时，默认选择 `cover`。从曲首按原谱演奏到选区结束，只采用选区部分。`score` 参考曲首至选区前的原演奏，`free` 使用前段演奏但不使用乐谱。如指定 `keep_score`，其值须与方式一致。省略方式时，原有 CLI 行为不变。

`cover_style` 为翻奏添加风格参考，`style` 为常规重新生成添加风格参考。编辑器单独读取 .aim 或 25 Hz JSON，以 `style.start`（秒）和 `style.codes`（1 至 500 个令牌）传给 AR。历史记录保存 `strategy`，并按需记录生成总帧数 `arGenerated`、参考起点 `styleStart`、帧数 `styleTokens` 和摘要 `styleHash`。参考路径和参考令牌不会写入项目。

## 用命令行比较

在 Radeon 环境下用自己的乐谱素材比较原演奏参考（`--baseline`）、翻奏和带风格参考的翻奏。此脚本与编辑器共用翻奏逻辑，只替换选区。

~~~powershell
$python = "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe"
$common = @('--start','12','--end','20','--seed','1103','--ar','Electric guitar plays the main melody over bass and drums.','--dit','Clear guitar pick attacks, warm bass, tight drums.')
& $python -B -X utf8 tools/compare_cover.py song.aim baseline.wav @common --baseline
& $python -B -X utf8 tools/compare_cover.py song.aim cover.wav @common
& $python -B -X utf8 tools/compare_cover.py song.aim styled.wav @common --style guitar.aim --style-start 2
~~~

`--style` 接受 .aim 或 25 Hz 令牌 JSON。通过 `--track` 和 `--style-track` 选择音轨（默认 `main`）。`--cover-lead` 同时替换前段渲染参考，可能改变入口音色。请试听两侧衔接。

## MCP

`project` 工具接受 `workspace_dir`、`op`、`options`。按操作指定 `options.path` 与 `options.folder`。`new`、`regenerate` 和 `add_track` 需使用新的 `request_id`，通过 `job_status` 追踪。用对应 ID 调用 `cancel_job`。编辑后应重新检查渲染音频，原测量值不再适用。
