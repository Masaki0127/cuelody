[English](THIRD_PARTY.md) · [日本語](THIRD_PARTY.ja.md) · [简体中文](THIRD_PARTY.zh-CN.md) · [繁體中文](THIRD_PARTY.zh-TW.md)

# Third-party software and models

The [MIT license](LICENSE) covers this repository's own code and documentation. The following components are downloaded separately during installation or building and remain subject to their respective terms.

## Music generation with [ACE Music](https://acemusic.ai)

ACE Music v1 Flash v0.4.4 code and CLI use [Apache-2.0](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE). The model weights have a separate [ACE Music v1 Flash Community License Agreement](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE) from TimeDomain, Inc. Read the complete terms before use or redistribution. The following summarizes the existing project notices.

- Keep the linked [ACE Music](https://acemusic.ai) credit in composition and playback interfaces, CLI help, documentation and the README when distributing modifications.
- Separate permission may be needed when combined annual revenue including affiliates exceeds USD 500,000 or a service provides generation to others.
- Use of output to train other AI models is restricted.

## Runtime

| Component | Terms | Use |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/legal.html) | LGPL | Shared build for conversion and stretching |
| CPython 3.12, 3.14 | PSF License | Runtime |
| [ROCm](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html), [AMD PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE) | Component licenses | GPU generation |
| [manager.lock](engine/manager.lock) | MIT, BSD, Apache-2.0, PSF, MPL-2.0 (certifi) | Queue, MCP and audio processing |
| [ace.lock](engine/ace.lock) | MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0 (parts of tqdm) and others | Generation |

See `%LOCALAPPDATA%\Cuelody\app\manager-packages.json` for installed versions and licenses.

## Editor

| Component | Terms | Distribution |
|---|---|---|
| [Electron](https://github.com/electron/electron/blob/main/LICENSE) and Chromium | MIT and component licenses | `LICENSE`, `LICENSES.chromium.html` |
| React, React DOM, Scheduler | MIT | `ThirdPartyNotices.txt` |
| [Lucide](https://lucide.dev/license) | ISC, MIT | `ThirdPartyNotices.txt` |
| Build tools | MIT, Apache-2.0, BlueOak-1.0.0, ISC | Excluded from binaries |
