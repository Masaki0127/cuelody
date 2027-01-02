[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Maintaining Cuelody skills

Claude Code and Codex share [cuelody-compose](cuelody-compose/SKILL.md) and [cuelody-edit](cuelody-edit/SKILL.md). Each skill covers English, Japanese, Simplified Chinese and Traditional Chinese. A single name per task avoids duplicate registrations. The [help pages](../SKILLS.en.md) include examples for each language.

Edit the source in this directory. For an intentional installation, `uv run engine/setup.py` updates registered copies in `%USERPROFILE%/.claude/skills` or `%USERPROFILE%/.agents/skills`. Locally modified skills are preserved. Use an isolated user profile for development. `skill_help` selects a guide with `lang`. The default follows the server language.
