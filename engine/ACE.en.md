[English](ACE.en.md) · [日本語](ACE.md) · [简体中文](ACE.zh-CN.md) · [繁體中文](ACE.zh-TW.md)

# ACE Music v1 Flash

`uv run engine/setup_ace.py` creates a dedicated environment under `%LOCALAPPDATA%\Cuelody\ace`. Start with the base installation. It leaves other Python and ACE installations alone.

## Pinned components

- [ACE Music v0.4.4](https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/tag/v0.4.4) · `bfce8631e4bb70566bf9a6b9f28dfa998af9cfde`
- [LM, DiT and decoder weights](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/tree/24af681c6be59f85cca8213a898de2e0b854ea04) · 17 files, about 10.6 GB.
- CPython 3.14.11 · [AMD PyTorch](https://stable.repo.amd.com/rocm/whl-next/) 2.14.0+rocm10.1.0 · [ace.lock](ace.lock)

Tested with Windows 11 and a Radeon RX 9070 GRE (12 GB, gfx1201). Generation uses 4-bit nanovllm and PyTorch on the first GPU (`cuda:0`). The installer checks hashes for the default target. An alternate target such as `--gpu-target gfx1100` is unverified and uses package version checks. This setup does not support NVIDIA or CPU-only generation.

## Terms and verification

Read the [code license](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE), [weight terms](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE) and [ROCm notices](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html). The installer saves the model terms in `ace\MODEL-LICENSE.txt`.

Wait for jobs to finish, close the Editor and run `cuelody stop --wait` before updating from 0.4.3. Rerun base and ACE setup. Only known previous CLI builds are replaced after verification. Repeating ACE setup verifies the environment and GPU. `--skip-gpu-check` skips GPU computation. Keep other versions separate because hard-linked weights share file contents.

## Operation

The manager checks the service version and model configuration. A compatible external service may be reused and remains under its owner's control. For incompatible services avoid starting another copy. Service retries with lower memory use appear in progress. Partial retakes use a dedicated Python process. See `logs\ace.log`, `ace\config\acemusic\service.log` and `ace\songs\logs`. Internal sessions are in `ace\songs`.
