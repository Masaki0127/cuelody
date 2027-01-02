[English](SKILLS.en.md) · [日本語](SKILLS.md) · [简体中文](SKILLS.zh-CN.md) · [繁體中文](SKILLS.zh-TW.md)

# Cuelody 技能帮助

可以使用英语、日语、简体中文或繁体中文提问。请替换曲名、路径和运行 ID。Codex 中用 `$`，Claude Code 中用 `/`，也可直接提及 Cuelody。查看帮助不会启动任务。

- `$cuelody-compose` 用于创作原创乐曲、制作其他版本和添加乐器。
- `$cuelody-edit` 用于编辑现有的 .aim 或 WAV。

在 `cuelody help` 后加上 `cuelody-compose`、`cuelody-edit`、`modes`、`composition`、`files` 或 `all`。要临时切换系统默认的语言，请用 `cuelody --lang zh-CN help modes`。

## cuelody-compose • 创作新曲

请用自己熟悉的语言描述音乐。技能会用英语为 ACE 撰写新的音乐指示，保留指定的曲名、名称和固定文本。

~~~text
$cuelody-compose 创作一首 30 秒、180 BPM 的原创 Artcore 纯音乐，用清澈的钢琴和弦乐。
$cuelody-compose 写 12 小节 200 BPM、4/4 的乐曲。开头只有钢琴，第 5 小节加入碎拍，第 9 小节回到钢琴。仅在鼓声加入时使用 α 0.7。
$cuelody-compose 按乐器分轨创作 160 BPM、4/4 的乐曲。第 9 小节加入鼓声，第 17 小节移除，在第 24 小节前再现主题。
$cuelody-compose 在 Song.aim 第 9 到 16 小节加入缓慢的高音长笛。保留原音轨，另存新文件。
$cuelody-compose 仅重新生成 Song.aim 第 9 到 12 小节的钢琴乐句，保留鼓声和原版本。
$cuelody-compose 仅重新渲染 Song.aim 第 12 到 18 秒的钢琴。保留演奏令牌，改为柔和音色。
~~~

## cuelody-edit • 编辑已有乐曲

请指定文件、音轨、范围和所需效果。另存新文件以保留原件。

~~~text
$cuelody-edit 在 Song.aim 添加大提琴。前半段拉低音长音，后半段改成短音。保留现有声部并另存。
$cuelody-edit 只将 Song.aim 独立鼓轨第 9 到 12 小节的底鼓静音。另存 .aim 和试听 WAV。
$cuelody-edit 给 input/theme.wav 加上两秒淡入，导出另一个 WAV。
~~~

导入的 WAV 或合奏音轨无法按单件乐器编辑。希望改变编曲并保留旋律和和弦时，请在有乐谱时要求使用乐谱重新生成。

## modes • 选择指示方式

### 全曲指示

提供全曲指示，具体发展由 ACE 决定。

### 分段指示

在合奏音轨的指定小节或时间切换指示。请试听确认实际进入位置。

### 按乐器和段落指定

各乐器共享时间线，独立设置演奏和休止。以后可以单独编辑某件乐器。

### 自动

一般描述使用全曲指示。“从第 9 小节开始”等时间提示会选择分段。需要独立音轨时请指定乐器。

### AR 与 DiT

AR 生成演奏，DiT 渲染声音。只用 DiT 可以保留演奏令牌。手动修改会锁定相应文本。选择版本会恢复该版本的提示词和锁定状态。

## composition • 作曲请求

新曲使用 `mode="music"`。音乐设计放入 `options.design`，`title`、`seed`、`ending_mode` 和 `output_dir` 与 `design` 同级。ACE 在本地提出 AR 和 DiT。

新增的 `prompt`、`plan.theme`、`plan.harmony`、`plan.ending` 和 `cue` 描述用英语撰写。保留用户指定的显示名称和固定文本。

- `standard` 使用 `prompt` 和目标秒数 `duration`（默认 30）。
- `continuous` 在 `structure` 中按演奏顺序列出 `name`、`bars` 和 `cue`。用 `variation_of` 引用之前的段落名来再现主题。
- `arrangement` 增加 `instruments`。`parts` 的键须与注册名一致。提供 `cue` 或 `{"rest":true}`。未列出的乐器照常演奏。引擎计算开始位置，休止时不会生成提案。

用 `cuelody plan --example continuous` 查看示例，也可更换模式。提交前用 `cuelody plan .\request.json --ready` 或 `preview_design` 检查。ACE 运行前 `design_ready=true` 且 `instructions_ready=false` 属正常情况。

`cuelody schema` 接受 `openapi`、`design`、`request` 或 `preview`。固定文本、ABC 或鼓点使用 `cuelody plan --legacy --example standard` 展示的扁平格式。

## files • 保存位置和恢复

技能和 CLI 默认保存在工作目录的 `outputs/cuelody/<曲名>/<运行ID>/`。编辑器使用“音乐”中的 Cuelody 目录。恢复或更改路径后请检查 `output_dir`。

用 `song.aim` 编辑，用 `audio/audio.wav` 试听。查看生成的 `report.md`、`composition-plan.json` 和 `structure.json`。`partial` 表示需要确认。`failed` 时请先核对错误及运行 ID。

~~~text
$cuelody-compose 检查这个运行 ID 的状态和输出目录，不启动新任务。
~~~

使用 `cuelody status ID`、`cuelody resume ID --wait` 和 `cuelody project validate .\Song.aim`。参数请见 `cuelody music --help` 或 `cuelody project --help`。
