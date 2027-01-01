"""Command line and MCP server of Cuelody."""
import argparse
import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Literal

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from api import model_request, preview_design as check_design, project, resume, submit
from common import APP, ROOT, cancel, config, dumps, local, read, runtime_status as queue_status, status, workspace
import composition
from mm_util import CREDIT, VERSION

def skill_help(topic: str = "skills") -> str:
    """Cuelody の使い方だけを表示。topic は skills（一覧）、cuelody-compose、cuelody-edit、modes（指示の出し方）、composition（3方式の入力仕様）、files（保存先・再開）または all。ジョブは作成しません。"""
    text = (HERE/"SKILLS.md").read_text(encoding="utf-8-sig").strip()
    intro, *sections = text.split("\n## ")
    pages = {"skills": intro.strip()}
    for section in sections:
        key = section.split(maxsplit=1)[0]
        pages[key] = "## " + section.strip()
    pages["all"] = text
    key = topic.strip().lstrip("$/").lower() or "skills"
    if key not in pages:
        raise ValueError("ヘルプの項目を選んでください　" + " / ".join(pages))
    return pages[key]

def print_skill_help(topic):
    # Keep the same examples in chat and in PowerShell, without Markdown syntax in the console.
    text = re.sub(r"(?m)^~~~(?:text)?\n?", "", skill_help(topic))
    print(re.sub(r"(?m)^#{1,3} ", "", text).replace("`","").strip())

def serve():
    from mcp.server.fastmcp import FastMCP
    from pydantic import WithJsonSchema
    from typing import Annotated, Any
    import composition_contract as contract
    server=FastMCP("cuelody",instructions="ローカルの作曲・曲の編集・音源の検査。workspace_dir は呼び出し元の絶対パス。編集は既存曲への具体的な変更依頼時のみ。"+CREDIT)
    server.tool()(skill_help)
    @server.resource("cuelody://composition/openapi.json", mime_type="application/json")
    def composition_openapi() -> str:
        """Cuelody 新曲用 OpenAPI 3.1。"""
        return dumps(contract.openapi())

    @server.resource("cuelody://composition/design.schema.json", mime_type="application/schema+json")
    def composition_design_schema() -> str:
        """options.design の3方式の JSON Schema。"""
        return dumps(contract.schema("design"))

    @server.resource("cuelody://composition/request.schema.json", mime_type="application/schema+json")
    def composition_request_schema() -> str:
        """新曲の submit_job 引数と実行設定。"""
        return dumps(contract.request_schema())

    DesignOptions = Annotated[dict, WithJsonSchema(contract.mcp_options(legacy=False))]
    JobOptions = Annotated[dict, WithJsonSchema(contract.mcp_options(legacy=True))]
    WorkspacePath = Annotated[str, WithJsonSchema(contract.WORKSPACE)]
    RequestId = Annotated[str, WithJsonSchema(contract.REQUEST_ID)]

    @server.tool()
    def preview_design(workspace_dir:WorkspacePath, mode:Literal["music"], options:DesignOptions) -> dict[str, Any]:
        """新曲の英語の options.design を送信前に検査する。開始小節・秒・演奏対象を返す。ジョブ登録、推論、保存なし。"""
        return check_design(workspace_dir,mode,options)
    @server.tool()
    def runtime_status() -> dict:
        """共有キュー、推論プロセスの所有者と機器、直近のVRAM標本。モデルは起動しない。"""
        return queue_status()
    @server.tool()
    def start_model() -> dict:
        """ACE Music の任意の先読み。処理中・準備済みは再利用。"""
        return model_request("start",uuid.uuid4().hex)
    @server.tool()
    def stop_model() -> dict:
        """未使用の ACE Music を解放。外部で起動したサービスは停止しない。"""
        return model_request("stop",uuid.uuid4().hex)
    @server.tool()
    def submit_job(workspace_dir:WorkspacePath, mode:Literal["music","inspect"], options:JobOptions, request_id:RequestId) -> dict:
        """新曲は mode=music、options.design に英語で作曲設計を指定。standard は全曲、continuous は structure、arrangement は structure と instruments。ACE が AR・DiT を作る。事前検査だけなら preview_design。確定文・楽譜・打点は従来のフラットな options。既存曲の検査は mode=inspect に source。workspace_dir は現在の作業場所の絶対パス。request_id は新規依頼ごとに発行し同一内容の通信再送時だけ再利用。job_id を job_status で追跡。"""
        return submit(workspace_dir,mode,options,request_id)
    @server.tool(name="project")
    def project_tool(workspace_dir:str, op:Literal["open","import","validate","render","save","new","regenerate","add_track"],
                     options:dict, request_id:str|None=None) -> dict:
        """曲のプロジェクト（.aim）の操作。options.path に .aim / WAV、folder に専用の作業フォルダー。open/import 後は model_file を編集し render/save。特定区間の明示的な編集だけ regenerate(track,start,end,method=ar/dit,ar,dit,seed 等)。既存曲への楽器の追加は add_track。options.instrument に name,cue,seed、任意で range={start,end} と parts={構成ID:{ar,dit または rest=true}} を渡す。既存楽器の再生成は行わない。new は options.options に新曲条件。new/regenerate/add_track は request_id 必須、job_status で追跡。"""
        return project(workspace_dir,op,options,request_id)
    @server.tool()
    def resume_job(workspace_dir:str, run_id:str, options:dict, request_id:str, inspect_only:bool=False) -> dict:
        """以前の実行を同じ条件で再開する。音源を差し替える場合は source。検査だけは inspect_only=true。編集はしない。"""
        return resume(workspace_dir,run_id,options,request_id,inspect_only)
    @server.tool()
    def job_status(job_id:str) -> dict:
        """完了まで段階的に間隔を延ばし状態を追跡する。"""
        return status(job_id)
    @server.tool()
    def cancel_job(job_id:str) -> dict:
        """指定したジョブだけをキャンセルする。"""
        return cancel(job_id)
    server.run(transport="stdio")

def request_json(ws,name,label):
    path=local(name,Path(ws))
    if path.suffix.lower()!=".json" or not path.is_file() or path.stat().st_size>524288:
        raise ValueError(label+" には512 KiB以下の .json を指定してください")
    return read(path)

def cli(ws):
    parser=argparse.ArgumentParser(prog="cuelody",description="ローカルでの作曲と曲の編集",
        epilog="依頼例は cuelody help、cuelody help cuelody-compose などで確認できます。"+CREDIT)
    parser.add_argument("--version",action="version",version="Cuelody "+VERSION+"\n"+CREDIT)
    sub=parser.add_subparsers(dest="mode",required=True)
    guide=sub.add_parser("help",aliases=["skills"],help="スキル一覧・依頼例・保存先",
        description="作曲や編集を開始せず、Claude Code と Codex での依頼例と使い方を表示します。")
    guide.add_argument("topic",nargs="?",default="skills",help="skills / cuelody-compose / cuelody-edit / modes / composition / files / all")
    docs=sub.add_parser("schema",help="OpenAPI と作曲用 JSON Schema を表示（生成なし）")
    docs.add_argument("topic",nargs="?",choices=("openapi","design","request","preview"),default="openapi")
    send=sub.add_parser("submit", help="v2 の作曲リクエスト JSON を1件登録")
    send.add_argument("file",help="workspace_dir、mode、options.design、request_id を含む JSON")
    send.add_argument("--wait",action="store_true")
    check=sub.add_parser("plan",help="新曲の入力例・構成・不足項目の確認（生成なし）",
        description="options または submit_job の引数を JSON で確認します。保存・投稿・モデルの起動は行いません。")
    selection=check.add_mutually_exclusive_group(required=True)
    selection.add_argument("file",nargs="?",help="作業フォルダー基準の UTF-8 JSON")
    selection.add_argument("--example",choices=composition.MODES[1:],help="設計入りの options を表示")
    check.add_argument("--legacy",action="store_true",help="--example で確定文付きの v1 例を表示")
    check.add_argument("--design",action="store_true",help="design 単体のファイルを検査する")
    check.add_argument("--ready",action="store_true",help="v2 は設計、v1 は確定文まで検査する")
    for mode in ("start","stop","status","cancel","wait","doctor","music","inspect","resume","project"):
        p=sub.add_parser(mode)
        if mode=="project":
            p.add_argument("op",choices=["open","import","validate","render","save","new","regenerate","add_track"])
            p.add_argument("path",nargs="?")
            p.add_argument("--folder",help="展開先または編集用の専用フォルダー")
            p.add_argument("--request",help="追加パラメータの UTF-8 JSON")
            p.add_argument("--model-file",help="編集したモデル JSON")
            p.add_argument("--request-id")
            p.add_argument("--wait",action="store_true")
        elif mode in ("cancel","wait","resume"): p.add_argument("run_id")
        elif mode=="status": p.add_argument("run_id",nargs="?")
        elif mode=="inspect":
            p.add_argument("source",nargs="?")
            p.add_argument("--run-id")
        elif mode=="music":
            p.add_argument("prompt")
            p.add_argument("--composition-mode",choices=composition.MODES,help="auto は自動、standard は「曲全体に指示を出す」、continuous は「曲の途中で指示を切り替える」、arrangement は「楽器ごとに曲の途中で指示を切り替える」")
            p.add_argument("--ar",help="確定済みの演奏指示")
            p.add_argument("--ending-mode",choices=("natural","legacy"),help="natural は自然な終止を待つ（既定）、legacy は従来の長さ指定")
            p.add_argument("--dit",help="確定済みの音声化指示")
            p.add_argument("--instruments",metavar="FILE.json",help="楽器の配列")
            p.add_argument("--instructions",metavar="FILE.json",help="確認済みの指示配列")
            p.add_argument("--drum-mode",choices=("ace","hits"))
            p.add_argument("--plan",metavar="FILE.json",help="曲別の意図・主題・チェック項目の UTF-8 JSON")
            p.add_argument("--keyscale")
            p.add_argument("--plan-caption")
            p.add_argument("--score",dest="score_file",metavar="FILE.abc")
            p.add_argument("--structure",metavar="FILE.json",help="区間配列を記載したUTF-8 JSON")
            p.add_argument("--score-only",action="store_true",default=None)
        if mode in ("start","stop"): p.add_argument("--wait",action="store_true")
        if mode not in ("music","inspect","resume"): continue
        p.add_argument("--request-id")
        p.add_argument("--output-dir")
        p.add_argument("--title")
        p.add_argument("--wait",action="store_true")
        if mode=="resume": p.add_argument("--source")
        for k in ("seed","duration","bpm"): p.add_argument("--"+k,type=int)
        p.add_argument("--meter")
    o={k:v for k,v in vars(parser.parse_args()).items() if v is not None}
    mode=o.pop("mode")
    if mode in ("help","skills"):
        print_skill_help(o["topic"])
        return None
    if mode=="schema":
        import composition_contract as contract
        return contract.schema(o["topic"])
    if mode in ("plan","submit"):
        import composition_input
        if "example" in o:
            if o["ready"] or o["design"]:check.error("--ready、--design には JSON ファイルを指定してください")
            if o["legacy"]:return composition_input.examples()[o["example"]]
            import composition_contract as contract
            return contract.example(o["example"])
        if o.get("legacy"):check.error("--legacy は --example と一緒に使ってください")
        data=request_json(ws,o["file"],"作曲条件")
        if mode=="plan":
            return composition_input.preview(ws,{"design": data} if o["design"] else data,require_ready=o["ready"])
        import composition_contract as contract
        contract.validate(data,preview=False)
        if workspace(data["workspace_dir"])!=Path(ws).resolve():
            raise ValueError("workspace_dir をコマンドの実行フォルダーに揃えてください")
        result=submit(**data)
        if o["wait"]:
            return wait_for_job(result)
        return result
    for key in ("structure","plan","instructions","instruments"):
        if key in o: o[key]=request_json(ws,o[key],key)
    if mode=="doctor":
        import platform
        needed=[Path(config()["ffmpeg"]),ROOT/"ace/acemusic.exe",ROOT/"ace.json",APP/"ace_worker.py"]
        return dict(version=VERSION,root=ROOT,workspace_dir=ws,python=sys.version,os=platform.platform(),
            free_gb=shutil.disk_usage(ROOT).free//(1024**3),settings=config(),
            paths={str(p):p.is_file() for p in needed},runtime=queue_status())
    j=o.pop("run_id",None)
    rid=o.pop("request_id",None) or uuid.uuid4().hex
    wait=o.pop("wait",False)
    if mode=="cancel": return cancel(j)
    if mode=="status": return status(j) if j else queue_status()
    if mode=="project":
        op=o.pop("op")
        extra=read(local(o.pop("request"),Path(ws))) if "request" in o else {}
        if not isinstance(extra,dict): raise ValueError("request はオブジェクトです")
        result=project(ws,op,extra|o,rid)
    elif mode in ("start","stop"): result=model_request(mode,rid)
    elif mode=="wait": result=status(j)
    elif mode=="resume" or mode=="inspect" and j: result=resume(ws,j,o,rid,mode=="inspect")
    else: result=submit(ws,mode,o,rid)
    return wait_for_job(result) if wait or mode=="wait" else result


def wait_for_job(result):
    delay=.25
    last=None
    while result.get("state") in ("running","queued"):
        if last!=result["stage"]:
            last=result["stage"]
            print(result["job_id"],last,file=sys.stderr,flush=True)
        time.sleep(delay)
        delay=min(5.,delay*1.5)
        result=status(result["job_id"])
    return result

if __name__=="__main__":
    if sys.argv[1:]==["mcp"]:
        os.chdir(ROOT)
        serve()
    else:
        ws=os.getcwd()
        if len(sys.argv)>=3 and sys.argv[1]=="--from":
            ws=sys.argv[2]
            del sys.argv[1:3]
        os.chdir(ROOT)
        if not sys.stdout.isatty(): sys.stdout.reconfigure(encoding="utf8")
        try:
            data=cli(ws)
            if data is None: sys.exit(0)
            if sys.argv[1:2] in (["plan"],["schema"]):
                print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
            else:
                print(dumps(data))
            sys.exit(1 if data.get("state") in ("failed","cancelled") else 0)
        except Exception as e:
            print(dumps({"error":str(e)}))
            sys.exit(2)
