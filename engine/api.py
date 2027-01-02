"""Checks every request before it reaches the queue. Shared by the command, MCP and the editor."""
from i18n import tr
import json
import re
from pathlib import Path

from common import AUDIO, ROOT, enqueue, job, local, moved, read, workspace
import composition
import song_form

OPTIONS = {"source","output_dir","title","prompt","duration","seed","bpm","meter"}

def check_source_type(options):
    if "source" in options:
        from mmake import PROJECT_EXTENSION
        if Path(options["source"]).suffix.lower() not in AUDIO | {PROJECT_EXTENSION}:
            raise ValueError(tr("音源または Cuelody プロジェクト（.aim）を指定してください"))

def project(workspace_dir,op,options,request_id=None):
    import project_client
    return project_client.request(workspace(workspace_dir),op,options,request_id)

def model_request(mode, request_id):
    """Load or release the managed ACE service."""
    if mode not in ("start","stop"): raise ValueError(tr("start / stop を指定してください"))
    return enqueue(dict(mode=mode,model="ace"),request_id)

def previous(run_id):
    row=job(run_id)
    if not row["ended"] or not row["result"]: raise ValueError(tr("再開可能な実行ではありません"))
    out=moved(json.loads(row["result"])["output_dir"]).resolve()
    m=read(out/"manifest.json")
    if m["run_id"]!=run_id or moved(m["output_dir"]).resolve()!=out:
        raise ValueError(tr("台帳とmanifestが一致しません"))
    return out,m

def options_checked(ws, options, *, composing=False):
    if not isinstance(options,dict): raise ValueError(tr("options はオブジェクトです"))
    o=options.copy()
    unknown=set(o)-OPTIONS-(composition.CONTROL if composing else set())
    if unknown: raise ValueError(tr("未対応のオプション ")+",".join(unknown))
    for k in ("source","output_dir"):
        if k not in o: continue
        p=local(o[k],ws)
        if k=="source":
            p=local(str(moved(p)))
            if not p.exists(): raise ValueError(tr("ファイルがありません {0}", p))
        elif p==ROOT or p.is_relative_to(ROOT): raise ValueError(tr("インストール先への出力は禁止です"))
        o[k]=str(p)
    if "title" in o and (not isinstance(o["title"],str) or not re.fullmatch(r'[^<>:"/\\|?*\x00-\x1f]{1,65}',o["title"])
         or o["title"].endswith((" ",".")) or Path(o["title"]).is_reserved()): raise ValueError(tr("曲名を確認してください"))
    if "meter" in o and not re.fullmatch(r"[1-9]\d?/(2|4|8|16)",str(o["meter"])): raise ValueError(tr("拍子を確認してください"))
    if "prompt" in o and (not isinstance(o["prompt"],str) or not 1<=len(o["prompt"].strip())<=4000 or "\x00" in o["prompt"]):
        raise ValueError(tr("曲の説明を指定してください"))
    for k,(a,b) in dict(duration=(1,600),bpm=(1,300),seed=(0,2147483647)).items():
        if k in o and (type(o[k]) is not int or not a<=o[k]<=b):
            raise ValueError(tr("{0} の範囲・型を確認してください", k))
    return o

def prepare_submission(workspace_dir, mode, options, *, request_id=None):
    """Resolve the same inputs for a read-only preview and for submission."""
    ws=workspace(workspace_dir)
    design = None
    if isinstance(options, dict) and "design" in options:
        import composition_contract as contract
        request = dict(workspace_dir=workspace_dir, mode=mode, options=options)
        if request_id is not None:
            request["request_id"] = request_id
        contract.validate(request, preview=request_id is None)
        design = options["design"]
        options = {k: v for k, v in options.items() if k != "design"} | design | {"author": "ace"}
        # The legacy whole-song route bypasses the section normalizer.
        if "plan" in options:
            options["plan"] = {k: v if k == "loop" else song_form.one_line(v, 2048, "plan." + k)
                               for k, v in options["plan"].items()}
        song_form.one_line(options["prompt"], 4000, "prompt")
        for i, row in enumerate(options.get("structure", [])):
            if "harmony" in row:
                song_form.one_line(row["harmony"], 2048, f"structure[{i}].harmony")
    if mode not in ("music","inspect"): raise ValueError(tr("モードが不正です"))
    o=options_checked(ws,options,composing=mode=="music")
    if mode=="music":
        if not o.get("prompt") or "source" in o: raise ValueError(tr("新曲には prompt を指定してください。source は検査用です"))
        if "score_file" in o:
            p=local(o.pop("score_file"),ws)
            if "score" in o or p.suffix.lower()!=".abc" or not p.is_file() or p.stat().st_size>song_form.LIMIT:
                raise ValueError(tr("score_file には64 KiB以下の .abc ファイルを1つ指定してください。score とは併用できません"))
            o["score"]=p.read_text(encoding="utf-8-sig")
        o=composition.prepare(o)
    elif "source" not in o: raise ValueError(tr("音源を指定してください。実行IDからはresume_job"))
    check_source_type(o)
    spec = dict(mode=mode,workspace_dir=str(ws),options=o)
    if design is not None:
        import mm_plan
        # Prepare every caption up to the ACE boundary so a bad reference or an oversized
        # section is reported before the request enters the queue. No model is started.
        for _ in mm_plan.queries(o | {"seed": o.get("seed", 0)}, mm_plan.cells(o)):
            pass
        spec["design"] = design
    return spec

def submit(workspace_dir, mode, options, request_id):
    return enqueue(prepare_submission(workspace_dir,mode,options,request_id=request_id),request_id)


def preview_design(workspace_dir, mode, options):
    """Validate an options.design request without generating proposals or creating a job."""
    import mm_plan
    if not isinstance(options, dict) or "design" not in options:
        raise ValueError(tr("通常の作曲設計を options.design に指定してください"))
    o = prepare_submission(workspace_dir, mode, options)["options"]
    sections = [dict(name=r["name"], bars=r["bars"], start_bar=int(r["start_bar"]),
                     start_seconds=r["start"]) for r in o.get("structure", [])]
    targets = [dict(instrument=c["instrument"], section=c["section"]) for c in mm_plan.cells(o)]
    return dict(design_ready=True, instructions_ready=False, composition_mode=o["composition_mode"],
                duration=o.get("duration", 30), ending_mode=o["ending_mode"], structure=sections, targets=targets)

def resume(workspace_dir,run_id,options,request_id,inspect_only=False):
    ws=workspace(workspace_dir)
    out,m=previous(run_id)
    o=options_checked(ws,options)
    if m["options"].get("score_only"):
        raise ValueError(tr("楽譜下書きの音源化は、修正済みの .abc を新しい music の score_file に指定してください"))
    if "source" not in o and set(m["options"]) & (song_form.CONTROL|{"plan"}) and set(o) & {"duration","bpm","meter"}:
        raise ValueError(tr("構成を指定した実行の長さ・BPM・拍子を変える場合は新規に作曲してください"))
    if "prompt" in o: raise ValueError(tr("新規作曲は submit_job で指定してください"))
    check_source_type(o)
    if inspect_only and "source" in o: raise ValueError(tr("別の音源の検査は submit_job で行ってください"))
    return enqueue(dict(mode="inspect" if inspect_only else "resume",workspace_dir=str(ws),parent=run_id,options=o),request_id)
