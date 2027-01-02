"""Local bridge client. Long bridge requests run outside the serial inference manager."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parent))
from i18n import tr
from common import APP, ROOT, STATE, alive, clean_env, identity, local, moved, read
from mm_util import atomic, bar_seconds

OPS = ("open","import","validate","save","render","new","regenerate","add_track")
LONG = ("new","regenerate","add_track")


def _drum_request(q):
    """Preserve mixed-track automation. Split-track experiments require a drum addition."""
    lead = q.pop("lead_bars",0)
    addition = q.pop("drum_add",False)
    alpha = q.get("alpha",0)
    if (q["model"].get("mode")=="continuous" or q["model"].get("plan",{}).get("tracks")) and not (lead or addition):
        if "alpha" in q:
            if type(alpha) not in (int,float) or not 0<=alpha<=1:
                raise ValueError(tr("α は0〜1です"))
            q["overrideAlpha"]=alpha
        return
    if not (lead or alpha or addition):
        return
    if addition is not True or q.get("method","ar")!="ar" or not q.get("ar"):
        raise ValueError(tr("先行・αはドラム追加のAR再生成専用です。drum_add=true と追加用 ar を指定してください"))
    if type(lead) is not int or lead not in (0,1) or type(alpha) not in (int,float) or not 0<=alpha<=1:
        raise ValueError(tr("lead_bars は0か1、alpha は0〜1です"))
    m = q["model"]
    track,start,end = q["track"],q["start"],q["end"]
    target = start+lead*bar_seconds(m["meter"],m["bpm"])
    if target>=end:
        raise ValueError(tr("指定区間内に先行指示後のドラム追加位置がありません"))
    # Do not extend the edited interval. The first bar *of* the selection is the lead.
    for pr in m["prompts"]:
        if pr.get("track")==track and start<pr["start"]<end and pr.get("active",True):
            pr["draftAr"] = q["ar"]
    if alpha:
        if any(c["track"]==track and c["param"]=="alpha" for c in m["automation"]):
            raise ValueError(tr("既存のαカーブを保持しました。既存カーブを編集して実行してください"))
        points = [{"time":target-.001,"value":0}] if target>0 else []
        stop = min(end,target+1)
        points.extend([{"time":target,"value":alpha},{"time":max(target,stop-.001),"value":alpha},
                       {"time":stop,"value":0}])
        m["automation"].append(dict(track=track,param="alpha",points=points))
    m["history"].append(dict(action="drum_add",track=track,start=start,target=target,end=end,alpha=alpha))


def _prepare(ws, op, options, key):
    if op not in OPS or not isinstance(options,dict) or "op" in options:
        raise ValueError(tr("project の操作と options を確認してください"))
    q = dict(options,op=op)
    if "path" in q:
        path = local(q["path"],ws)
        if op in ("open","validate","import"):
            path = moved(path)
        elif path.is_relative_to(ROOT):
            raise ValueError(tr("ツールの導入先に保存できません"))
        q["path"] = str(path)
    elif op in ("open","import","validate","save"):
        raise ValueError(tr("project の path を指定してください"))
    if op=="validate":
        q.pop("folder",None)
        return q
    if "folder" not in q and op not in ("open","import","new"):
        raise ValueError(tr("編集作業用の folder を指定してください"))
    folder = local(q.get("folder",f"outputs/cuelody/{key}"),ws)
    if folder.is_relative_to(ROOT):
        raise ValueError(tr("専用の作業フォルダーを指定してください"))
    q["folder"] = str(folder)
    if op in ("save","render","regenerate","add_track"):
        if "model" not in q:
            file = local(q.pop("model_file",str(folder/"project-model.json")),ws)
            if file.suffix.lower()!=".json" or file.stat().st_size>64<<20:
                raise ValueError(tr("model_file に64 MiB以内のモデルJSONを指定してください"))
            q["model"] = read(file)
        if op=="regenerate":
            if "keep_score" in q and type(q["keep_score"]) is not bool:
                raise ValueError(tr("keep_score は真偽値です"))
            _drum_request(q)
    elif op=="new":
        opts = q.setdefault("options",{})
        opts["output_dir"] = str(local(opts.get("output_dir","outputs/cuelody"),ws))
        if "score_file" in opts:
            opts["score_file"]=str(local(opts["score_file"],ws))
    return q


def invoke(q, progress):
    folder = Path(q["folder"]) if "folder" in q else None
    include = q.pop("include_model",False)
    if q["op"] in ("open","import","new"):
        folder.mkdir(parents=True,exist_ok=True)
        if any(folder.iterdir()):
            raise ValueError(tr("新しい空の作業フォルダーを指定してください"))
    with tempfile.TemporaryDirectory(prefix="mm-bridge-") as tmp:
        req = Path(tmp)/"request.json"
        if folder is None:
            q["folder"] = str(Path(tmp)/"validation")
        atomic(req,q)
        result = None
        with (Path(tmp)/"bridge.log").open("w+b") as err:
            with subprocess.Popen([sys.executable,"-I","-B","-X","utf8",str(APP/"mm_bridge.py"),str(req)],
                    cwd=ROOT,env=clean_env(),creationflags=subprocess.CREATE_NO_WINDOW,
                    stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=err) as proc:
                for line in proc.stdout:
                    message = json.loads(line.decode("utf-8-sig"))
                    if "ok" in message:
                        result = message
                    elif "progress" in message:
                        progress(message)
            if not result:
                err.seek(0)
                raise RuntimeError(tr("mm_bridge.py から応答がありません　")+err.read()[-1000:].decode("utf8","replace"))
        if not result.get("ok") or proc.returncode:
            raise ValueError(result.get("error",tr("プロジェクト操作に失敗しました")))
        if folder and "model" in result:
            model = result["model"]
            dest = folder/"project-model.json"
            atomic(dest,model)
            result.update(folder=str(folder),model_file=str(dest),title=model.get("title"),duration=model.get("duration"))
            if not include:
                result.pop("model")
        elif not folder:
            result.pop("folder",None)
        return result


def _dir(j):
    if not re.fullmatch(r"project-[0-9a-f]{32}",j):
        raise ValueError(tr("project のジョブIDが不正です"))
    return STATE/"project-jobs"/j


def status(j,cancel=False):
    root = _dir(j)
    row = read(root/"status.json")
    if row["state"] in ("queued","running"):
        if cancel:
            (root/"cancel").touch()
        if (root/"worker.json").is_file() and not alive(read(root/"worker.json")):
            row = read(root/"status.json")
            if row["state"] in ("queued","running"):
                row.update(state="failed",error=tr("プロジェクト操作が中断されました"))
    return row


def request(ws, op, options, request_id):
    if op not in LONG:
        return invoke(_prepare(ws,op,options,uuid.uuid4().hex),lambda m:None)
    if not isinstance(request_id,str) or not re.fullmatch(r"[\w.:\-]{1,128}",request_id):
        raise ValueError(tr("新しい request_id を指定してください"))
    j = "project-"+hashlib.sha256(request_id.encode()).hexdigest()[:32]
    root = _dir(j)
    signature = hashlib.sha256(json.dumps([str(ws),op,options],sort_keys=True,allow_nan=False).encode()).hexdigest()
    if (root/"request.txt").exists():
        if (root/"request.txt").read_text("utf8")!=signature:
            raise ValueError(tr("同じ request_id で内容が異なります"))
        return status(j)
    q = _prepare(ws,op,options,j)
    root.mkdir(parents=True)
    q["cancelFile"] = str(root/"cancel")
    atomic(root/"request.json",q)
    atomic(root/"status.json",dict(job_id=j,run_id=j,mode="project",op=op,state="queued",stage=tr("受付済み")))
    atomic(root/"request.txt",signature)
    try:
        with (root/"log.txt").open("ab") as log:
            subprocess.Popen([sys.executable,"-I","-B","-X","utf8",str(APP/"project_client.py"),j],
                cwd=ROOT,env=clean_env(),stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP)
    except OSError as exc:
        atomic(root/"status.json",read(root/"status.json")|dict(state="failed",error=str(exc)))
    return status(j)


def worker(j):
    root = _dir(j)
    state = root/"status.json"
    row = read(state)
    def publish(**fields):
        row.update(fields)
        atomic(state,row)
    def progress(evt):
        publish(stage=evt["progress"],**({"music_job_id":evt["job_id"]} if evt.get("job_id") else {}))
    try:
        import os
        atomic(root/"worker.json",identity(os.getpid()))
        publish(stage=tr("プロジェクト処理中"),state="running")
        if (root/"cancel").is_file():
            raise InterruptedError(tr("キャンセル"))
        data = invoke(read(root/"request.json"),progress)
        final = "partial" if data.get("state")=="partial" else "completed"
        if data.get("job_id"):
            row["music_job_id"] = data["job_id"]
        publish(**(data|dict(job_id=j,run_id=j,state=final,stage=tr("部分成功") if final=="partial" else tr("完了"))))
    except Exception as exc:
        cancelled = (root/"cancel").is_file()
        publish(state="cancelled" if cancelled else "failed",stage=tr("中止") if cancelled else tr("失敗"),error=str(exc))
    finally:
        (root/"request.json").unlink(missing_ok=True)

if __name__=="__main__":
    worker(sys.argv[1])
