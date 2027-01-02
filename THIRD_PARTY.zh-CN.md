[English](THIRD_PARTY.md) · [日本語](THIRD_PARTY.ja.md) · [简体中文](THIRD_PARTY.zh-CN.md) · [繁體中文](THIRD_PARTY.zh-TW.md)

# 第三方软件与模型

[MIT 许可](LICENSE) 适用于此仓库自身的代码和文档。下列组件在安装或构建过程中另行下载，适用各自的条款。

## 使用 [ACE Music](https://acemusic.ai) 生成音乐

ACE Music v1 Flash v0.4.4 代码和 CLI 使用 [Apache-2.0](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE)。模型权重另适用 TimeDomain, Inc. 的 [ACE Music v1 Flash 社区许可协议](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE)。使用或再分发前请阅读完整条款。以下为项目现有声明的摘要。

- 分发修改版时，在作曲与播放界面、CLI 帮助、文档及 README 中保留带链接的 [ACE Music](https://acemusic.ai) 标识。
- 含关联公司的年收入合计超过 50 万美元，或通过服务向他人提供生成功能时，可能需要另行许可。
- 将输出用于训练其他 AI 模型受到限制。

## 运行环境

| 组件 | 条款 | 用途 |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/legal.html) | LGPL | 使用共享库进行转换与伸缩 |
| CPython 3.12、3.14 | PSF License | 运行环境 |
| [ROCm](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html)、[AMD PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE) | 各组件许可 | GPU 生成 |
| [manager.lock](engine/manager.lock) | MIT、BSD、Apache-2.0、PSF、MPL-2.0（certifi） | 队列、MCP 和音频处理 |
| [ace.lock](engine/ace.lock) | MIT、BSD、Apache-2.0、ISC、PSF、MPL-2.0（tqdm 部分代码）等 | 生成 |

已安装的管理用软件包版本及许可见 `%LOCALAPPDATA%\Cuelody\app\manager-packages.json`。

## 编辑器

| 组件 | 条款 | 分发 |
|---|---|---|
| [Electron](https://github.com/electron/electron/blob/main/LICENSE) 和 Chromium | MIT 及各组件许可 | `LICENSE`、`LICENSES.chromium.html` |
| React, React DOM, Scheduler | MIT | `ThirdPartyNotices.txt` |
| [Lucide](https://lucide.dev/license) | ISC, MIT | `ThirdPartyNotices.txt` |
| 构建工具 | MIT、Apache-2.0、BlueOak-1.0.0、ISC | 不包含在发行包中 |
