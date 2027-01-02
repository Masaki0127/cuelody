[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# 维护 Cuelody 技能

Claude Code 和 Codex 共用 [cuelody-compose](cuelody-compose/SKILL.md) 和 [cuelody-edit](cuelody-edit/SKILL.md)。每个技能都支持英语、日语、简体中文和繁体中文。每项任务只注册一个名称。[帮助页面](../SKILLS.zh-CN.md) 提供各种语言的示例。

请在此目录修改源文件。安装时运行 `uv run engine/setup.py` 更新已注册到 `%USERPROFILE%/.claude/skills` 或 `%USERPROFILE%/.agents/skills` 的副本。直接在安装位置修改过的技能会保留。开发时请使用隔离的用户环境。`skill_help` 通过 `lang` 选择帮助语言，默认跟随服务器。
