[English](COMPOSITION-IF.en.md) · [日本語](COMPOSITION-IF.md) · [简体中文](COMPOSITION-IF.zh-CN.md) · [繁體中文](COMPOSITION-IF.zh-TW.md)

# 作曲设计 v2

以 `mode="music"` 提交一个 `options.design`。客户端描述音乐，本地引擎计算时间线，ACE 提出 AR 和 DiT。固定提示词、乐谱、指定鼓点或素材引用请单独使用[详细输入 v1](COMPOSITION-V1.zh-CN.md)。

## 完整请求

将 `workspace_dir` 替换为已存在的本地绝对路径，生成新的 `request_id`，保存为 UTF-8 格式的 `request.json`。MCP 的 `preview_design` 省略 `request_id`。调用 `submit_job` 时提供全部四项。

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

## 选择范围

| `composition_mode` | 必填 | 省略 |
|---|---|---|
| `standard` | `prompt` | `structure`, `instruments` |
| `continuous` | `prompt`, `structure` | `duration`, `instruments`, `parts` |
| `arrangement` | `prompt`, `structure`, `instruments` | `duration` |

可以用四种语言与技能交流，新增音乐描述采用英语。指定名称、固定文本和标识符保持原样。API 不会自动翻译自由文本。请勿使用空字符串或控制标签。请求总长上限为 512 KiB。

## 设计字段

- `prompt` 为 1 至 4000 个字符，一次描述场景、风格、乐器和音色。`standard` 的 `duration` 为 1 至 600 秒，默认 30 秒。自然结束时可能浮动。
- `bpm` 是 1 至 300 的整数，按四分音符计算。分段时可从提示词读取 BPM，否则用 120。`meter` 默认 4/4，分子 1 至 99，分母 2、4、8 或 16。`keyscale` 示例为 `Dm`、`F# minor` 或 `Bb major`。分段默认 A minor。
- 可选的 `plan.theme`、`plan.harmony`、`plan.ending` 各为 1 至 2048 个字符。`plan.loop=true` 优先满足时长，请试听循环衔接。
- `structure` 按曲序列出 1 至 64 行，总长 1 至 600 秒。每行必填 `name`（1 至 48 字符，忽略大小写后唯一，禁用百分号、竖线、方括号和双引号）和 `bars`（1 至 512）。第一小节从零秒开始。
- 每行可提供 `cue`（最多 320 字符）、`harmony`（最多 2048 字符）及 `variation_of`（与较早段落名完全一致）。变奏说明主题关系，实际声音由 ACE 生成。
- `instruments` 注册 1 至 32 件乐器，使用名称（1 至 64 字符，忽略大小写后唯一）或 `{"name":"Piano","cue":"Keep the bass soft."}`。通用指示最多 2048 字符。`parts` 以完全一致的名称为键，指定局部 cue 或 `{"rest":true}`。省略的乐器照常演奏。

## 运行与验证

将 `title`（合法 Windows 文件名，1 至 65 字符）、`seed`（0 至 2147483647）、`output_dir` 和 `ending_mode` 放在 `design` 同级。默认 `natural`，`legacy` 优先满足时长。相对路径以 `workspace_dir` 为基准。`request_id` 使用 1 至 128 个 ASCII 英文字母、数字或 `_.:-`，仅相同请求重试时重用。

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

用 `cuelody plan .\request.json --ready` 验证。`design_ready=true` 且 `instructions_ready=false` 表示设计有效，尚未运行 ACE。使用 `cuelody submit .\request.json --wait` 提交任务。通过 `job_status` 和 `report.md` 查看进度与结果。参阅[示例与架构](../docs/composition-if-v2/README.zh-CN.md)。
