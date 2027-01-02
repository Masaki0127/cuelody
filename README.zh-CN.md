[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Cuelody

在 Windows 电脑上作曲和编辑音乐。描述乐器的进出时间与乐曲变化，使用 [ACE Music](https://acemusic.ai) v1 Flash 在本地生成，然后直接在时间线上编辑。

> **开发预览**　当前代码支持英语、日语、简体中文和繁体中文。稳定版 `v2.2.0` 尚未包含这项改动。请参阅[安装与隔离](docs/SETUP.zh-CN.md)，在单独的环境中试用开发版。

![Cuelody 时间线和版本对比](docs/images/editor.zh-CN.png)

## 第一个项目

1. 打开编辑器，新建乐曲。试试“前八小节钢琴独奏，第九小节加入鼓声，然后轻柔地再现主题”。可以选择合奏或分轨。
2. 选择范围，更换演奏或用不同音色重新渲染相同音符。在同一位置比较版本。乐谱可用时可用它引导重新生成。
3. 分割、移动、伸缩片段，添加音轨，编辑淡入淡出、鼓点和效果。将音频、指示、版本和位置一起保存到 `.aim` 项目，导出 WAV 试听。

编辑器默认跟随系统显示语言。可在语言菜单中手动选择或切回自动。没有匹配语言时使用英语。曲名、已有指示和文件保持原样，无需翻译服务。

## 环境要求和安装

| 用途 | 要求 |
|---|---|
| 编辑和导出 WAV | Windows 11 x64 与 [uv](https://docs.astral.sh/uv/) |
| 构建编辑器 | 另需 [Node.js](https://nodejs.org/) 24 |
| 生成或重新生成 | AMD Radeon 和约 30 GB 可用空间。已测试 RX 9070 GRE（12 GB）。 |

请在**独立的开发用户环境**中，从仓库根目录按照[安装说明](docs/SETUP.zh-CN.md)操作。基础安装会部署引擎和命令。需要生成音乐时，请在单独安装 ACE 时阅读模型条款。

```powershell
uv run engine/setup.py --agents none
uv run engine/setup_ace.py
cd editor
npm.cmd ci
node node_modules/electron/install.js
npm.cmd start
```

## 命令行、Claude Code 与 Codex

```powershell
cuelody --lang zh-CN help
cuelody plan --example continuous
cuelody music "Original upbeat piano theme, no vocals" --bpm 160 --duration 90 --wait
```

注册智能体后，在 Codex 中使用 `$cuelody-compose` 和 `$cuelody-edit`，Claude Code 中用 `/`。可用任一支持的语言提出请求。技能会用英语为 ACE 撰写新的音乐指示。

## 使用手册

- [安装、更新和故障排除](docs/SETUP.zh-CN.md)
- [编辑器和快捷键](editor/README.zh-CN.md) · [生成与重新生成](editor/GENERATION-DESIGN.zh-CN.md)
- [技能和示例](engine/SKILLS.zh-CN.md) · [引擎与命令行](engine/README.zh-CN.md)
- [作曲接口 v2](engine/COMPOSITION-IF.zh-CN.md) · [项目操作](engine/PROJECT.zh-CN.md) · [ACE 版本](engine/ACE.zh-CN.md)

## 许可

代码和文档使用 [MIT 许可](LICENSE)。ACE Music 权重适用单独条款。商业使用或再分发前请阅读[第三方说明](THIRD_PARTY.zh-CN.md)。
