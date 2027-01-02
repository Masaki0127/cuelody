[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody 引擎与命令行

编辑器、`cuelody` 命令和 MCP 服务器共用本地引擎。参阅[安装指南](../docs/SETUP.zh-CN.md)部署基础引擎。作曲、重新生成和生成提示词需要 [ACE Music](https://acemusic.ai)。Claude Code 和 Codex 的用法请看[技能与示例](SKILLS.zh-CN.md)。

## 语言

默认跟随系统显示语言。使用 `--lang auto`、`--lang en`、`--lang ja`、`--lang zh-CN` 或 `--lang zh-TW` 为单次命令覆盖 `CUELODY_LANG`。安装程序与 MCP 也可使用此环境变量。修改后重启服务器即可更新工具描述。单独查看某种语言的帮助时可调用 `skill_help(topic="composition", lang="zh-CN")`。

排队任务记录提交时的语言，用于进度及报告。仅切换显示语言并重用相同 ID 不会创建额外任务。JSON 字段、状态码、标识符、文件路径和用户输入保留原意。无需远程翻译 API。

## PowerShell 示例

请分别运行各示例。`plan` 与 `schema` 不生成声音。确认请求后再提交。省略 `--wait` 会立即返回任务 ID。

```powershell
cuelody --lang zh-CN help modes
cuelody doctor
cuelody plan --example arrangement
cuelody schema request
cuelody plan .\request.json --ready
cuelody submit .\request.json --wait
cuelody music "Original upbeat piano game theme, no vocals" --bpm 190 --duration 90 --wait
cuelody project validate .\song.aim
cuelody inspect .\song.aim --wait
```

请用实际 ID 替换 `RUN_ID`。`job_id` 和 `run_id` 标识同一次运行。省略 ID 的 `status` 显示共享队列。

```powershell
$id = 'RUN_ID'
cuelody status
cuelody status $id
cuelody wait $id
cuelody cancel $id
cuelody resume $id --wait
cuelody start --wait
cuelody stop --wait
```

只有通信中断后重试相同内容时才重用 `--request-id`。取消仅作用于指定任务，加载模型时请等待确认。恢复会创建新的运行并验证先前的哈希值。可用 `--output-dir` 修改父目录。start 预加载 ACE，stop 释放空闲的受管进程。

## 文件与结果

请查看 `output_dir`。命令和技能的默认保存位置为工作目录下的 `outputs\cuelody\<曲名>\<运行ID>`。文件因操作而异。

| 文件 | 用途 |
|---|---|
| `audio/audio.wav` | 检查后的音频 |
| `song.aim` | 含版本、令牌、提示词及位置的可编辑项目 |
| `composition-design.json`、`composition-plan.json` | 提交的设计与实际指示 |
| `structure.json` | 段落、时间、音量和起音 |
| `score.abc`、`ace-plan.json` | 可获取时的内部乐谱和生成条件 |
| `manifest.json` | 版本、种子、哈希值、耗时和恢复信息 |
| `report.md`、`report.json` | 检查结果和待确认时间 |

`completed` 表示通过检查。`partial` 时请在标记处试听。`failed` 或 `cancelled` 的中间文件不能当成成品。安装目录为 `%LOCALAPPDATA%\Cuelody`。`app` 存放代码与手册，`env` 为管理用 Python，`ffmpeg` 为音频工具，`ace` 和 `ace.json` 用于生成，`state` 保存任务记录，`logs` 保存诊断日志。

## 参考资料

- [创作新曲和 JSON v2](COMPOSITION-IF.zh-CN.md) · [详细输入 v1](COMPOSITION-V1.zh-CN.md)
- [曲式与乐谱](SONG-FORM.zh-CN.md) · [项目编辑](PROJECT.zh-CN.md) · [模型安装](ACE.zh-CN.md)
