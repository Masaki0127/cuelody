[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# スキルの編集場所

[cuelody-compose](cuelody-compose/SKILL.md) と [cuelody-edit](cuelody-edit/SKILL.md) は、Claude Code と Codex で同じ本文を使います。

編集後に `uv run engine/setup.py` を実行すると、登録済みの場所（Claude Code は `~/.claude/skills`、Codex は `~/.agents/skills`）へ反映します。配置先で直接編集したスキルは上書きしません。
