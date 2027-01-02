[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# 作曲介面 v2

請結合[欄位說明和完整請求](../../engine/COMPOSITION-IF.zh-TW.md)、[設計架構](design.schema.json)、[請求架構](request.schema.json) 和 [OpenAPI 3.1](openapi.json) 使用。倉庫中的架構說明預設使用英語。用 `cuelody --lang zh-TW schema design` 或 `schema openapi` 閱讀相應語言的說明。

## 同一構思，三種範圍

範例描繪雨後站臺上的呼喚與稍遲的回答。三個例子均為 120 BPM、4/4 拍、D 小調，時長約 24 秒。這些檔案只包含設計。可在此目錄執行 `cuelody plan --design .\continuous.json` 檢查。

1. [standard](standard.json) 提供一條全曲指示，轉換時間由模型決定。
2. [continuous](continuous.json) 劃分三個各四小節的段落，生成三組合奏提示詞。
3. [arrangement](arrangement.json) 為鋼琴指定三個聲部段落，鼓聲在第一段和最後一段休止。另見 [Artcore](artcore.json)。

## 預覽和提交

客戶端選擇模式、順序、指示和樂器。引擎計算開始位置和前後關係。每次 ACE 提案會收到當前指示與精簡時間線，包括段落名、小節範圍、休止和變奏關係。含標題的輸入超過 4096 字元時請縮短文字。

MCP 提供 `cuelody://composition/openapi.json`、`cuelody://composition/design.schema.json` 和 `cuelody://composition/request.schema.json`。`preview_design` 驗證設計，不儲存檔案也不載入 ACE。`submit_job` 返回任務 ID，可用 `job_status` 跟蹤。比較 `composition-design.json` 和 `composition-plan.json`，並在預定轉換處試聽。可選 ASGI 介面提供 `POST /v2/preview`、`POST /v2/jobs` 和 `GET /v2/jobs/{job_id}`，不會自動啟動。
