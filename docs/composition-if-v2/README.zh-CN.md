[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# 作曲接口 v2

请结合[字段说明和完整请求](../../engine/COMPOSITION-IF.zh-CN.md)、[设计架构](design.schema.json)、[请求架构](request.schema.json) 和 [OpenAPI 3.1](openapi.json) 使用。仓库中的架构说明默认使用英语。用 `cuelody --lang zh-CN schema design` 或 `schema openapi` 阅读相应语言的说明。

## 同一构思，三种范围

示例描绘雨后站台上的呼唤与稍迟的回答。三个例子均为 120 BPM、4/4 拍、D 小调，时长约 24 秒。这些文件只包含设计。可在此目录执行 `cuelody plan --design .\continuous.json` 检查。

1. [standard](standard.json) 提供一条全曲指示，转换时间由模型决定。
2. [continuous](continuous.json) 划分三个各四小节的段落，生成三组合奏提示词。
3. [arrangement](arrangement.json) 为钢琴指定三个声部段落，鼓声在第一段和最后一段休止。另见 [Artcore](artcore.json)。

## 预览和提交

客户端选择模式、顺序、指示和乐器。引擎计算开始位置和前后关系。每次 ACE 提案会收到当前指示与精简时间线，包括段落名、小节范围、休止和变奏关系。含标题的输入超过 4096 字符时请缩短文本。

MCP 提供 `cuelody://composition/openapi.json`、`cuelody://composition/design.schema.json` 和 `cuelody://composition/request.schema.json`。`preview_design` 验证设计，不保存文件也不加载 ACE。`submit_job` 返回任务 ID，可用 `job_status` 跟踪。比较 `composition-design.json` 和 `composition-plan.json`，并在预定转换处试听。可选 ASGI 接口提供 `POST /v2/preview`、`POST /v2/jobs` 和 `GET /v2/jobs/{job_id}`，不会自动启动。
