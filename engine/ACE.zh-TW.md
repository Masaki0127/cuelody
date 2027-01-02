[English](ACE.en.md) · [日本語](ACE.md) · [简体中文](ACE.zh-CN.md) · [繁體中文](ACE.zh-TW.md)

# ACE Music v1 Flash 執行環境

安裝基礎環境後執行 `uv run engine/setup_ace.py`，在 `%LOCALAPPDATA%\Cuelody\ace` 建立專用環境。其他 Python 和 ACE 環境保持原樣。

## 固定元件

- [ACE Music v0.4.4](https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/tag/v0.4.4) · `bfce8631e4bb70566bf9a6b9f28dfa998af9cfde`
- [LM、DiT 與解碼器權重](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/tree/24af681c6be59f85cca8213a898de2e0b854ea04) · 17 個檔案，約 10.6 GB。
- CPython 3.14.11 · [AMD PyTorch](https://stable.repo.amd.com/rocm/whl-next/) 2.14.0+rocm10.1.0 · [ace.lock](ace.lock)

已在 Windows 11 和 Radeon RX 9070 GRE（12 GB，gfx1201）上測試。使用 4 位 nanovllm 和 PyTorch，在第一塊顯示卡（`cuda:0`）上執行。預設目標會檢查雜湊值。`--gpu-target gfx1100` 等其他架構尚未驗證，僅檢查套件版本。此環境不支援 NVIDIA 或純 CPU 生成。

## 條款與驗證

請閱讀[程式碼許可](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE)、[權重條款](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE)和 [ROCm 說明](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html)。安裝程式將模型條款儲存在 `ace\MODEL-LICENSE.txt`。

從 0.4.3 更新前請等待任務結束，關閉編輯器，執行 `cuelody stop --wait`。重新安裝基礎環境和 ACE。只會在驗證後替換已知的舊版 CLI。再次執行安裝程式可驗證環境和顯示卡。`--skip-gpu-check` 跳過 GPU 計算。硬連結的權重共享檔案內容，其他版本請單獨儲存。

## 執行

管理程序檢查服務版本和模型配置。可以複用相容的外部服務，停止權仍歸原啟動者。存在不相容服務時避免重複啟動。降低記憶體佔用的重試會在進度中顯示。區域性重新生成使用專用 Python 程序。日誌位於 `logs\ace.log`、`ace\config\acemusic\service.log` 和 `ace\songs\logs`。內部會話位於 `ace\songs`。
