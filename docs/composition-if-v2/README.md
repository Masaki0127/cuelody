[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

# Composition interface v2

Use [the field guide and full request](../../engine/COMPOSITION-IF.en.md) with the [design schema](design.schema.json), [request schema](request.schema.json) and [OpenAPI 3.1](openapi.json). The checked-in documents use English. To read descriptions in your language, use `cuelody --lang en schema design` or `schema openapi`.

## One idea, three scopes

The examples describe a musical call and a delayed answer on a station platform after rain. Each uses 120 BPM, 4/4 and D minor, around 24 seconds. These files contain the design itself. They can be checked with `cuelody plan --design .\continuous.json` from this directory.

1. [standard](standard.json) gives one brief and lets the model choose the timing.
2. [continuous](continuous.json) defines three four-bar sections and generates three pairs of ensemble prompts.
3. [arrangement](arrangement.json) gives the piano three parts and leaves drums silent in the first and last sections. See also [Artcore](artcore.json).

## Preview and submission

The client chooses the scope, order, directions and instruments. The engine computes starts and previous/next relationships. Each ACE proposal includes the current direction and a compact timeline of section names, bar ranges, rests and variations. Shorten text if the input, including headings, exceeds 4096 characters.

MCP exposes `cuelody://composition/openapi.json`, `cuelody://composition/design.schema.json` and `cuelody://composition/request.schema.json`. `preview_design` validates without saving or loading ACE. `submit_job` returns a job ID for `job_status`. Check `composition-design.json` against `composition-plan.json` and listen at the planned transitions. The optional ASGI interface provides `POST /v2/preview`, `POST /v2/jobs` and `GET /v2/jobs/{job_id}`. It is not started automatically.
