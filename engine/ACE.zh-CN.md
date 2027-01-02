[English](ACE.en.md) · [日本語](ACE.md) · [简体中文](ACE.zh-CN.md) · [繁體中文](ACE.zh-TW.md)

# ACE Music v1 Flash 运行环境

安装基础环境后运行 `uv run engine/setup_ace.py`，在 `%LOCALAPPDATA%\Cuelody\ace` 创建专用环境。其他 Python 和 ACE 环境保持原样。

## 固定组件

- [ACE Music v0.4.4](https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/tag/v0.4.4) · `bfce8631e4bb70566bf9a6b9f28dfa998af9cfde`
- [LM、DiT 与解码器权重](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/tree/24af681c6be59f85cca8213a898de2e0b854ea04) · 17 个文件，约 10.6 GB。
- CPython 3.14.11 · [AMD PyTorch](https://stable.repo.amd.com/rocm/whl-next/) 2.14.0+rocm10.1.0 · [ace.lock](ace.lock)

已在 Windows 11 和 Radeon RX 9070 GRE（12 GB，gfx1201）上测试。使用 4 位 nanovllm 和 PyTorch，在第一块显卡（`cuda:0`）上运行。默认目标会检查哈希值。`--gpu-target gfx1100` 等其他架构尚未验证，仅检查软件包版本。此环境不支持 NVIDIA 或纯 CPU 生成。

## 条款与验证

请阅读[代码许可](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE)、[权重条款](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE)和 [ROCm 说明](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html)。安装程序将模型条款保存在 `ace\MODEL-LICENSE.txt`。

从 0.4.3 更新前请等待任务结束，关闭编辑器，运行 `cuelody stop --wait`。重新安装基础环境和 ACE。只会在验证后替换已知的旧版 CLI。再次运行安装程序可验证环境和显卡。`--skip-gpu-check` 跳过 GPU 计算。硬链接的权重共享文件内容，其他版本请单独保存。

## 运行

管理进程检查服务版本和模型配置。可以复用兼容的外部服务，停止权仍归原启动者。存在不兼容服务时避免重复启动。降低内存占用的重试会在进度中显示。局部重新生成使用专用 Python 进程。日志位于 `logs\ace.log`、`ace\config\acemusic\service.log` 和 `ace\songs\logs`。内部会话位于 `ace\songs`。
