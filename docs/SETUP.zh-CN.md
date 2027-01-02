[English](SETUP.en.md) · [日本語](SETUP.md) · [简体中文](SETUP.zh-CN.md) · [繁體中文](SETUP.zh-TW.md)

# 在 Windows 上安装 Cuelody

在 Windows 11 x64 上以普通用户运行 PowerShell 5.1 或 7。安装 [Git](https://git-scm.com/)、[uv](https://docs.astral.sh/uv/) 以及构建编辑器所需的 [Node.js 24](https://nodejs.org/)。Python 由 uv 管理。生成音乐需预留约 30 GB 空间。

## 选择环境

**预览。** 使用独立 Windows 账户及包含本次修改的工作目录。下面的稳定版标签尚无语言选择功能。开发项目与正式项目请分开。开发版不要执行 `Register.cmd`。`CUELODY_HOME` 只选择编辑器连接的引擎。即使使用 `--agents none` 也会安装引擎和启动器到当前账户。

**稳定版。** 仅在需要之前的稳定版时执行以下命令。

```powershell
git clone --branch v2.2.0 https://github.com/Masaki0127/cuelody.git
cd cuelody
```

## 基础安装与语言

在仓库根目录运行。预览版省略第一行时跟随系统显示语言。可固定为 `en`、`ja`、`zh-CN` 或 `zh-TW`。恢复自动选择时设为 `auto`。

```powershell
$env:CUELODY_LANG = 'zh-CN'
uv run engine/setup.py --agents none
& "$HOME\.local\bin\cuelody.exe" doctor
```

引擎、管理用 Python 和 FFmpeg 位于 `%LOCALAPPDATA%\Cuelody`。将 `%USERPROFILE%\.local\bin` 添加到 PATH，或执行 `uv tool update-shell` 后重新打开 PowerShell。编辑和导出 WAV 只需要基础环境及编辑器。

## 注册智能体

从下列命令中选择一个。省略 `--agents` 会注册检测到的客户端。安装后重启对应客户端。可运行 `cuelody help` 并询问技能用法，无需作曲即可确认。注册冲突时请先检查已有项目。

```powershell
uv run engine/setup.py --agents claude
uv run engine/setup.py --agents codex
uv run engine/setup.py --agents claude codex
```

## 本地音乐生成

仅做编辑时可跳过 [ACE Music](https://acemusic.ai) v1 Flash v0.4.4。请参阅[固定版本与条款](../engine/ACE.zh-CN.md)，阅读安装程序提供的完整条款，同意后再继续。下载中断可再次执行相同命令。

```powershell
uv run engine/setup_ace.py
cuelody music "Original calm solo piano, no vocals" --duration 40 --wait
```

在 `outputs\cuelody` 中检查 `audio\audio.wav` 与 `song.aim`。状态为 `partial` 时请查看 `report.md`。测试显卡为 RX 9070 GRE（12 GB，gfx1201）。检测不到 GPU 时请检查驱动和目标架构。其他架构尚未验证。

## 构建与测试编辑器

```powershell
cd editor
npm.cmd ci
node node_modules/electron/install.js
npm.cmd test
npm.cmd start
```

PowerShell 禁止脚本时使用 `npm.cmd`。缺少 Electron 时请重试 install.js 步骤。执行 `npm.cmd run dist` 在本地生成 EXE 和 ZIP。当前版本的目录为 `editor\dist\Cuelody 2.2.0`。用 `Cuelody.exe` 或 `editor\Launch.cmd` 启动。仅在正式安装时，将发行包解压到仓库之外并使用其中的 `Register.cmd` 注册 .aim。

请在仓库根目录运行引擎测试。常规测试只需要基础环境，无需 GPU。

```powershell
& "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe" -B -X utf8 -m unittest discover -s engine
```

## 更新或移除

用 `cuelody status` 确认任务完成。执行 `cuelody stop --wait` 释放空闲模型。正式环境请在干净的工作目录中获取标签并切换至选定的稳定版。按原来的注册选项重新安装基础环境。ACE 固定版本变化时重新安装 ACE。正式编辑器需另行构建并重新注册。

使用 `uv run engine/setup.py --unregister` 取消注册。仅移除一个客户端时加 `--agents codex` 或 `--agents claude`。请在已注册的编辑器目录中执行以下命令以解除文件关联。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Register.ps1 -Remove
```

请先备份项目和未保存的恢复数据。完全移除还需删除 `%LOCALAPPDATA%\Cuelody` 中的引擎、模型与任务记录以及 `%APPDATA%\Cuelody` 中的编辑器设置和恢复数据。请保留“音乐”目录和工作目录内的输出。
