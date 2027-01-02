[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# 維護 Cuelody 技能

Claude Code 和 Codex 共用 [cuelody-compose](cuelody-compose/SKILL.md) 和 [cuelody-edit](cuelody-edit/SKILL.md)。每個技能都支援英語、日語、簡體中文和繁體中文。每項任務只註冊一個名稱。[說明頁面](../SKILLS.zh-TW.md) 提供各種語言的範例。

請在此目錄修改原始檔。安裝時執行 `uv run engine/setup.py` 更新已註冊到 `%USERPROFILE%/.claude/skills` 或 `%USERPROFILE%/.agents/skills` 的副本。直接在安裝位置修改過的技能會保留。開發時請使用隔離的使用者環境。`skill_help` 透過 `lang` 選擇說明語言，預設跟隨伺服器。
