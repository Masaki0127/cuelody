"""Shared JSON Schema and OpenAPI declarations for the local new-song interface."""
from i18n import catalog, tr
from functools import lru_cache
import json
from pathlib import Path

from mm_util import NAME, VERSION

HERE = Path(__file__).resolve().parent
DOCS = (HERE.parent / "docs" if HERE.name == "engine" else HERE) / "composition-if-v2"
DRAFT = "https://json-schema.org/draft/2020-12/schema"
MODES = ("standard", "continuous", "arrangement")
ASSETS = ("design.schema.json", "request.schema.json", "openapi.json",
          "standard.json", "continuous.json", "arrangement.json", "artcore.json")


def read_doc(name):
    if name not in ASSETS:
        raise ValueError(tr("未登録の作曲仕様です"))
    data = json.loads((DOCS / name).read_text("utf8"))
    if name == "design.schema.json":
        translate_schema(data)
    return data


@lru_cache(maxsize=1)
def schema_keys():
    # The checked-in schema uses English. Only look up its fixed UI descriptions.
    return {text: key for key, text in catalog("en").items()}


def translate_schema(node):
    """Descriptions are UI. Never translate examples, defaults or field names."""
    if isinstance(node, list):
        for child in node:
            translate_schema(child)
    if isinstance(node, dict):
        for key, child in node.items():
            if key in ("title", "description") and isinstance(child, str):
                node[key] = tr(schema_keys().get(child, child))
            elif key not in ("examples", "default"):
                translate_schema(child)


def obj(properties, *required, description=None):
    result = dict(type="object", properties=properties, additionalProperties=False)
    if required:
        result["required"] = list(required)
    if description:
        result["description"] = description
    return result


def ref(name):
    return {"$ref": "#/$defs/" + name}


def references(value, prefix):
    """Move local JSON Schema references into the enclosing document."""
    if isinstance(value, list):
        return [references(item, prefix) for item in value]
    if isinstance(value, dict):
        return {k: v.replace("#/$defs/", prefix) if k == "$ref" else references(v, prefix)
                for k, v in value.items()}
    return value


WORKSPACE = dict(type="string", pattern=r"^[A-Za-z]:[\\/]", examples=["C:/Music"],
                 description=tr("呼び出し元の既存ローカルフォルダーの絶対パス。相対パスの起点。"))
REQUEST_ID = dict(type="string", minLength=1, maxLength=128, pattern=r"^[A-Za-z0-9_.:-]+$",
                  description=tr("新規依頼ごとに発行する ID。同じ内容の通信再送時だけ再利用する。"),
                  examples=["de4d012a-9c72-426b-a9a0-3a4f5757e110"])
MODE = dict(type="string", enum=["music"], description=tr("新曲の音源と編集用の .aim を作成する。"))
SEED = dict(type="integer", minimum=0, maximum=2147483647, examples=[42],
            description=tr("再現用シード。省略時は実行 ID から決定。0も有効。"))
EXECUTION = dict(
    title=dict(type="string", minLength=1, maxLength=65,
               pattern=r'^[^<>:"/\\|?*\x00-\x1f]*[^<>:"/\\|?*\x00-\x1f. ]$',
               description=tr("Windows のファイル名に使える曲名。指定された日本語は保持する。予約名は不可。")),
    seed=SEED,
    output_dir=dict(type="string", minLength=1, pattern=r"\S",
                    description=tr("保存先の親フォルダー。絶対パスまたは workspace_dir 基準。インストール先は指定不可。")),
    ending_mode=dict(type="string", enum=["natural", "legacy"], default="natural",
                     description=tr("natural は終止と余韻を待つ。legacy は指定尺を優先。plan.loop が true なら legacy。")))


def definitions():
    design = read_doc("design.schema.json")
    design.pop("$schema")
    defs = design.pop("$defs")
    options = obj(dict(design=ref("Design"), **EXECUTION), "design",
                  description=tr("通常の作曲では design に音楽設計を入れ、実行設定をその隣に書く。"))
    preview = obj(dict(workspace_dir=WORKSPACE, mode=MODE, options=ref("Options")),
                  "workspace_dir", "mode", "options", description=tr("構成と入力だけを検査する。ジョブもファイルも作らない。"))
    submit = dict(preview, properties=dict(preview["properties"], request_id=REQUEST_ID),
                  required=preview["required"] + ["request_id"],
                  description=tr("通常の新曲を1件だけ登録する。AR と DiT はローカル ACE が提案する。"))
    return dict(defs, Design=design, Options=options, PreviewRequest=preview, SubmitRequest=submit)


def request_schema(preview=False):
    defs = definitions()
    schema = defs.pop("PreviewRequest" if preview else "SubmitRequest")
    defs.pop("SubmitRequest" if preview else "PreviewRequest")
    return {"$schema": DRAFT, "title": NAME + " " + (tr("設計検査") if preview else tr("作曲依頼")) + " v2",
            **schema, "$defs": defs}


def schema(topic):
    if topic == "design":
        return read_doc("design.schema.json")
    if topic in ("request", "preview"):
        return request_schema(topic == "preview")
    if topic == "openapi":
        return openapi()
    raise ValueError(tr("openapi、design、request、preview から選んでください"))


def example(mode):
    if mode not in MODES:
        raise ValueError(tr("方式を指定してください"))
    return {"design": read_doc(mode + ".json")}


def openapi():
    """Build the portable contract. The local adapter is never started by discovery."""
    defs = definitions()
    defs["Preview"] = obj(dict(
        design_ready=dict(type="boolean", const=True, description=tr("構造、参照、尺と ACE 入力長の検査に合格。")),
        instructions_ready=dict(type="boolean", const=False, description=tr("確認だけでは ACE の提案は未作成。")),
        composition_mode=defs["Design"]["properties"]["composition_mode"],
        duration=dict(type="number", description=tr("音声生成前に計算した目安の秒数。")),
        ending_mode=EXECUTION["ending_mode"],
        structure=dict(type="array", description=tr("各区間の開始位置。standard では空配列。"),
                       items=obj(dict(name=dict(type="string", description=tr("区間名。")),
                                      bars=dict(type="integer", description=tr("区間の小節数。")),
                                      start_bar=dict(type="integer", description=tr("開始小節。1始まり。")),
                                      start_seconds=dict(type="number", description=tr("音楽トークン境界に丸めた開始秒。"))),
                                 "name", "bars", "start_bar", "start_seconds")),
        targets=dict(type="array", description=tr("休止を除いた ACE の提案対象。1件が AR と DiT の1組。"),
                     items=obj(dict(instrument=dict(type="string", description=tr("合奏または登録した楽器名。")),
                                    section=dict(type="integer", description=tr("0始まりの区間番号。"))),
                               "instrument", "section"))),
        "design_ready", "instructions_ready", "composition_mode", "duration", "ending_mode", "structure", "targets")
    defs["Job"] = dict(type="object", required=["job_id", "state", "stage"],
                       description=tr("受付時と追跡時の状態。完了した工程に応じて結果が追加される。"),
                       properties=dict(
                           job_id=dict(type="string", description=tr("追跡に使う受付 ID。")),
                           run_id=dict(type="string", description=tr("結果の参照、再検査、再開に使う実行 ID。")),
                           stage=dict(type="string", description=tr("処理中または終了した工程。")),
                           mode=dict(type="string", description=tr("依頼の処理種別。新曲は music。")),
                           elapsed_seconds=dict(type="number", minimum=0, description=tr("受付または実行開始からの経過秒数。")),
                           state=dict(type="string", enum=["queued", "running", "completed", "partial",
                                                          "failed", "cancelled"],
                                      description=tr("queued、running の間は追跡を継続。partial の場合は未達理由を確認する。")),
                           output_dir=dict(type="string", description=tr("実行結果のフォルダー。")),
                           design=dict(type="string", description=tr("再利用できる composition-design.json のパス。")),
                           plan=dict(type="string", description=tr("ACE が提案した実使用文を含む composition-plan.json のパス。")),
                           audio=dict(type=["string", "null"], description=tr("生成した音源のパス。未生成なら null の場合がある。")),
                           project=dict(type="string", description=tr("編集用 .aim のパス。")),
                           report=dict(type="string", description=tr("検査レポートのパス。")),
                           error=dict(type="string", description=tr("失敗した場合の理由。"))))
    defs["Error"] = obj(dict(error=dict(type="string", description=tr("問題の入力項目または失敗理由。"))), "error")

    def response(description, name):
        return dict(description=description, content={"application/json": {"schema": ref(name)}})

    def post(preview):
        examples = {}
        for name in MODES:
            body = dict(workspace_dir="C:/Music", mode="music", options=example(name))
            if not preview:
                body["request_id"] = "example-" + name
            examples[name] = {"value": body}
        payload = {"schema": ref("PreviewRequest" if preview else "SubmitRequest"), "examples": examples}
        return dict(operationId="preview_design" if preview else "submit_job",
                    summary=tr("作曲設計を検査する。推論・登録なし。") if preview else tr("設計から新曲を1件登録する。"),
                    requestBody=dict(required=True, content={"application/json": payload}),
                    responses={"200" if preview else "202": response(tr("設計の確認"), "Preview") if preview
                               else response(tr("受付済み。job_id で追跡する。"), "Job"),
                               "422": response(tr("入力を確認してください。"), "Error")})

    paths = {"/v2/preview": {"post": post(True)}, "/v2/jobs": {"post": post(False)},
             "/v2/jobs/{job_id}": {"get": dict(
                 operationId="job_status", summary=tr("作曲ジョブの進行状況と結果を取得する。"),
                 parameters=[{"in": "path", "name": "job_id", "required": True,
                              "schema": {"type": "string", "pattern": JOB_ID}}],
                 responses={"200": response(tr("現在の状態"), "Job"), "404": response(tr("該当する実行がありません。"), "Error")})}}
    return references(dict(openapi="3.1.0",
                           info=dict(title=NAME + tr(" 作曲 API"), version=VERSION,
                                     description=tr("ローカルの新曲用。operationId は cuelody MCP のツール名。HTTP は組み込み用で自動起動しない。")),
                           paths=paths, components=dict(schemas=defs)), "#/components/schemas/")


JOB_ID = r"^[0-9]{8}-[0-9]{6}-[a-f0-9]{10}$"


@lru_cache(maxsize=2)
def validator(preview):
    from jsonschema import Draft202012Validator
    return Draft202012Validator(request_schema(preview))


def validate(data, *, preview):
    """Structural checks only. Shared normalizers check names, references and the score clock."""
    if len(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()) > 524288:
        raise ValueError(tr("作曲リクエストは512 KiB以下にしてください"))
    error = next(validator(preview).iter_errors(data), None)
    if error is None:
        return
    location = error.json_path
    if error.validator == "oneOf" and location == "$.options.design":
        mode = data["options"]["design"].get("composition_mode")
        rules = {"standard": tr("duration は任意。structure と instruments は併用できません"),
                 "continuous": tr("structure が必須。duration、instruments、parts は併用できません"),
                 "arrangement": tr("structure と instruments が必須。duration は省いてください")}
        raise ValueError(f"{location} ({mode}) {rules.get(mode, tr('方式を確認してください'))}")
    if error.validator == "oneOf" and ".parts." in location:
        raise ValueError(tr("{0} には cue または rest=true の片方だけを指定してください", location))
    # jsonschema emits English diagnostics. Preserve the JSON path, field names and limits.
    check, expected = error.validator, error.validator_value
    if check == "required":
        detail = tr("必要な項目") + " " + ", ".join(k for k in expected if k not in error.instance)
    elif check == "additionalProperties":
        extra = set(error.instance) - set(error.schema.get("properties", {}))
        detail = tr("使用できない項目") + " " + ", ".join(sorted(extra)) if extra else tr("使用できない項目があります")
    elif check in ("type", "enum", "const"):
        detail = tr("データ型" if check == "type" else "指定できる値") + " " + str(expected)
    elif check in ("maximum", "minimum", "maxLength", "minLength", "minItems", "maxItems"):
        detail = tr("許容範囲") + f" {check} {expected}"
    elif check in ("not", "oneOf", "anyOf"):
        detail = tr("指定する項目の組み合わせを確認してください")
    else:
        detail = tr("形式を確認してください")
    raise ValueError(tr("{0} の入力が不正です", location) + " · " + detail[:280])


def mcp_options(*, legacy):
    """Inline refs for tool clients that do not resolve schema fragments outside a property."""
    defs = definitions()

    def inline(value):
        if isinstance(value, list):
            return [inline(x) for x in value]
        if not isinstance(value, dict):
            return value
        node = {k: inline(v) for k, v in value.items() if k not in ("examples", "$ref")}
        if "$ref" in value:
            return inline(defs[value["$ref"].split("/")[-1]]) | node
        return node

    options = inline(defs["Options"])
    if legacy:
        # Also advertise the existing flat inputs, without narrowing the established v1 API.
        options.pop("required")
        fields = options["properties"]
        design_keys = list(fields)
        fields.update(source=dict(type="string", description=tr("inspect で検査する既存の音源または .aim。")),
                      prompt=dict(type="string", description=tr("詳細入力 v1 の全体指示。通常は design.prompt に書く。")))
        options["additionalProperties"] = True
        options["oneOf"] = [{"required": ["design"], "propertyNames": {"enum": design_keys}},
                            {"required": ["source"], "not": {"required": ["design"]}},
                            {"required": ["prompt"], "not": {"required": ["design"]}}]
    return options
