"""Local JSONL IPC between the editor, the installed queue and the isolated ACE worker."""
from __future__ import annotations
import os, sys, time, uuid, shutil, tempfile, subprocess, traceback, contextlib
from pathlib import Path
from collections import deque
from threading import Thread
import psutil

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from i18n import tr
import mmake, mm_render, mm_takes
from mm_util import NAME, ace_running, dumps, install_root, replacing, sha

RT=install_root()
# New songs go to the Music folder. A checkout that already has a projects folder keeps using it.
PROJECTS=HERE.parent/"projects"
if HERE.name!="engine" or not PROJECTS.is_dir():PROJECTS=Path.home()/"Music"/NAME

def emit(**fields):
    print(dumps(fields,separators=(",",":")),flush=True)

def progress(text,**fields):emit(progress=text,**fields)
def aborted(q):return bool(q.get("cancelFile") and Path(q["cancelFile"]).is_file())
def cancellation(q):
    if aborted(q):raise InterruptedError(tr("キャンセルされました。前の版は維持されています。"))
def backend():
    # Development checkouts live next to the editor; jobs always go to the installed queue.
    sys.path.insert(0,str(RT/"app"))
    try:
        import common,api
        if common.APP.resolve()!=(RT/"app").resolve():
            raise RuntimeError(tr("導入済みの Cuelody エンジンが見つかりません。docs/SETUP.md の手順で導入してください"))
        return common,api
    finally:sys.path.pop(0)

def wait_job(q,job_id,notify=progress):
    common,_=backend()
    prev=None;cancelled=False
    while True:
        if aborted(q) and not cancelled:
            common.cancel(job_id);cancelled=True
        row=common.status(job_id)
        status=row["state"]
        if row.get("stage")!=prev:
            prev=row.get("stage")
            notify(str(prev or status),job_id=job_id)
        if status in ("completed","partial","cancelled","failed"):
            cancellation(q)
            if status not in ("completed","partial"):raise RuntimeError(row.get("error") or status)
            return row
        time.sleep(.7)

@contextlib.contextmanager
def exclusive(q,notify):
    """Release only an idle managed model. Queued work resumes when our lock is released."""
    common,api=backend()
    deadline=time.monotonic()+2400
    stop_requested=False; handle=None
    notify(tr("音楽生成の順番待ち"))
    try:
        while handle is None:
            cancellation(q)
            if time.monotonic()>deadline:raise TimeoutError(tr("GPU使用中のジョブを確認してください"))
            handle=common.lock("manager")
            if handle:break
            state=common.runtime_status()
            if not state["jobs"] and state["runtime"].get("model")=="ace" and not stop_requested:
                try:job=api.model_request("stop",uuid.uuid4().hex)
                except ValueError:continue
                wait_job(q,job["job_id"],notify)
                stop_requested=True
            time.sleep(.5)
        if ace_running():
            raise RuntimeError(tr("別のACEサービスが起動しています。手動生成を終えて停止後に再試行してください。"))
        with common.connection() as db:
            if db.execute("SELECT 1 FROM jobs WHERE ended IS NULL AND state<>'queued'").fetchone():
                raise RuntimeError(tr("別のモデル処理を確認してください。"))
        guard=common.lock("ace")
        if not guard:raise RuntimeError(tr("別のACE生成が進行中です。"))
        with guard:yield
    finally:
        if handle:
            handle.close()
            common.runtime_status()

def _terminate(p):
    try:group=psutil.Process(p.pid).children(recursive=True)
    except psutil.NoSuchProcess:group=[]
    for child in group:
        try:child.terminate()
        except psutil.NoSuchProcess:pass
    if p.poll() is None:p.terminate()
    p.wait(timeout=12)
    psutil.wait_procs(group,timeout=8)

def worker(stage,folder,q,notify,*,poll=None):
    exe=RT/"ace/rocm/Scripts/python.exe"
    cmd=[str(exe),"-I","-B","-X","utf8","-u",str(HERE/"mm_ace.py"),stage,str(folder)]
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf8",errors="replace",cwd=folder,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    lines=deque(maxlen=18)
    def listen():
        with proc.stdout:
            for text in proc.stdout:
                if text.startswith("MM:"):notify(text[3:].strip())
                elif text.strip():lines.append(text.strip()[:500])
    thread=Thread(target=listen,daemon=True)
    thread.start()
    finish=time.monotonic()+2400
    try:
        while proc.poll() is None:
            cancellation(q)
            if poll is not None:poll()
            if time.monotonic()>finish:raise TimeoutError("ACE worker timeout")
            time.sleep(.22)
    finally:
        if proc.poll() is None:_terminate(proc)
        thread.join(5)
    cancellation(q)
    if poll is not None:poll()
    if proc.returncode:
        print("\n".join(lines),file=sys.stderr)
        raise RuntimeError(tr("ACE 推論エラー ") + " ".join(list(lines)[-2:]))

def generate_take(model,folder,q,notify):
    req=mm_takes.prepare(model,folder,q,include_following=True)
    cover=req.get("strategy") in mm_takes.COVERS
    style=q["style"]["codes"] if "style" in q else None
    ar=req
    if cover:ar=mm_takes.cover_request(req,style)
    elif style:ar=dict(req,styleCodes=style)
    with tempfile.TemporaryDirectory(prefix="mmake-take-") as td:
        stage=Path(td)
        mmake.write_json(stage/"request.json",ar)
        with exclusive(q,notify):
            if req["method"]=="ar":worker("ar",stage,q,notify)
            else:mmake.write_json(stage/"codes.json",dict(rate=25,codes=req["past"]+req["frozen"]))
            cancellation(q)
            if cover:
                codes=mm_takes.cover_codes(req,mmake.read_codes(stage/"codes.json"))
                mmake.write_json(stage/"codes.json",dict(rate=25,codes=codes))
            if ar is not req:mmake.write_json(stage/"request.json",req)
            worker("dit",stage,q,notify)
        cancellation(q)
        return mm_takes.accept(model,folder,req,stage)

def generate_song(model,folder,q,notify):
    """Render the approved ranges into a private workspace and publish one complete mix."""
    files=mmake.check_model(model)
    runs=q.get("runs")
    if not isinstance(runs,list) or not runs:raise ValueError(tr("全曲の演奏範囲がありません"))
    if model["duration"]>1200:raise ValueError(tr("全曲の再生成は20分以内の曲に対応しています"))
    targets={t["id"]:t["name"] for t in model["tracks"] if t.get("kind")!="drums" and not t.get("overdub") and not t.get("mute")}
    ends={}
    jobs=[]
    for r in runs:
        track=r["track"]
        a,b=r["start"],r["end"]
        if (track not in targets or not all(mmake.number(r.get(k)) for k in ("start","end","seed","alpha","history","fade"))
                or not ends.get(track,0)<=a<b<=model["duration"]+.00001 or not .07999<=b-a<=600):
            raise ValueError(tr("全曲の再生成範囲を確認してください"))
        ends[track]=b
        clips=sorted((c for c in model["clips"] if c["track"]==track and c.get("active",True)
                      and mm_takes.within(c,a,b)),key=lambda c:c["start"])
        cursor=a
        for c in clips:
            if c.get("locked") or c.get("mute") or c["start"]>cursor+.000001:
                raise ValueError(tr("固定・ミュート・空白の範囲を含んでいます"))
            cursor=max(cursor,c["end"])
        if cursor<b-.000001:raise ValueError(tr("演奏のない範囲を含んでいます"))
        jobs.append(dict(method="ar",**{k:r[k] for k in ("track","start","end","seed","alpha","history","fade")}))

    def media(root,name):
        return mmake.media_path(root,name,".json" if name.startswith("tokens/") else ".wav")
    with tempfile.TemporaryDirectory(dir=folder.parent,prefix="whole-song-") as tmp:
        work=Path(tmp)
        # The source assets are read-only during synthesis. Never link the mutable master.
        for name in files-{model["master"]}:
            cancellation(q)
            src,dst=media(folder,name),media(work,name)
            dst.parent.mkdir(parents=True,exist_ok=True)
            try:os.link(src,dst)
            except OSError:shutil.copyfile(src,dst)
        with exclusive(q,notify):
            for i,job in enumerate(jobs,1):
                cancellation(q)
                label=f"{i}/{len(jobs)}　{targets[job['track']]}　"
                notify(label+tr("演奏を準備中"))
                req=mm_takes.prepare(model,work,job)
                with tempfile.TemporaryDirectory(dir=work,prefix="run-") as temp:
                    stage=Path(temp)
                    mmake.write_json(stage/"request.json",req)
                    for phase in ("ar","dit"):
                        cancellation(q)
                        worker(phase,stage,q,lambda msg:notify(label+msg))
                    cancellation(q)
                    model=mm_takes.accept(model,work,req,stage,whole_song=True)
        cancellation(q)
        master=mixdown(model,work,notify)
        additions=mmake.check_model(model)-files
        published=[]
        try:
            for name in additions:
                cancellation(q)
                dst=media(folder,name)
                dst.parent.mkdir(parents=True,exist_ok=True)
                if dst.exists():raise ValueError(tr("新しいテイクの保存先が重複しました"))
                media(work,name).rename(dst)
                published.append(dst)
            cancellation(q)
            master.replace(media(folder,model["master"]))
        except Exception:
            for dst in published:dst.unlink(missing_ok=True)
            raise
        return model

def mixdown(model,folder,notify):
    master=mmake.media_path(folder,model["master"])
    stamp=mm_render.signature(model)
    if (stamp!=model.get("_rendered") or not master.is_file()
        or sha(master)!=model.get("_renderedHash")):
        notify(tr("48 kHz ステレオでミックス中"))
        mm_render.render(model,folder)
        model["_rendered"]=stamp
        model["_renderedHash"]=sha(master)
    return master

def _export(src,out):
    if out.suffix.lower()!=".wav":raise ValueError(tr("書き出し先の拡張子は .wav です"))
    if src.resolve()==out.resolve():return
    out.parent.mkdir(exist_ok=True,parents=True)
    with replacing(out) as tmp:shutil.copyfile(src,tmp)

def execute(q,notify=progress):
    cancellation(q)
    op=q["op"]
    path=Path(q["path"]).resolve() if q.get("path") else None
    if op=="validate":return dict(ok=True,validation=mmake.validate(path),path=path)
    if not q.get("folder") or not Path(q["folder"]).is_absolute():raise ValueError(tr("編集用フォルダーを指定してください"))
    folder=Path(q["folder"]).resolve()
    folder.mkdir(exist_ok=True,parents=True)
    result=dict(ok=True,folder=folder)
    if op=="style_source":
        return dict(ok=True,passages=mm_takes.style_source(path,folder))
    if op=="propose":
        import composition,mm_plan
        def run(stage):
            with exclusive(q,notify):
                worker("describe",stage,q,notify)
        if "take" in q:
            return dict(ok=True,instructions=mm_plan.resolve_take(q["model"],q["take"],run))
        if "instrument" in q:
            import mm_instrument
            o=mm_instrument.prepare(q["model"],q["instrument"],review=True)
        else:
            o=composition.prepare(q["options"])
        if q.get("manual"):
            items=[{"ar":"","dit":"",**c} for c in mm_plan.cells(o)]
        else:
            items=mm_plan.resolve(o,run,bool(q.get("rethink")))
        return dict(ok=True,instructions=items)
    if op in ("new","open","import"):
        if op=="new":
            common,api=backend()
            opts=dict(q["options"])
            opts.setdefault("composition_mode","auto")
            opts["author"]="ace"
            PROJECTS.mkdir(parents=True,exist_ok=True)
            opts.setdefault("output_dir",str(PROJECTS))
            row=api.submit(str(PROJECTS),"music",opts,str(uuid.uuid4()))
            state=wait_job(q,row["job_id"],notify)
            path=state.get("project") or state.get("project_path")
            if not path:raise RuntimeError(state.get("error") or tr("プロジェクトが生成されませんでした。実行レポートを確認してください。"))
            path=Path(path).resolve()
            result.update(job_id=row["job_id"],state=state["state"])
            if state["state"]=="partial":
                result["review"]=state.get("structure_errors") or [state.get("error") or tr("検査結果を確認してください。")]
        notify(tr("素材と生成記録の照合"))
        if op=="import":
            model=mmake.import_wav(path,folder,title=q.get("title"),bpm=q.get("bpm",120),meter=q.get("meter","4/4"))
            path=None
        else:model=mmake.open_project(path,folder)
        model["_rendered"]=mm_render.signature(model)
        model["_renderedHash"]=sha(mmake.media_path(folder,model["master"]))
    elif op=="regenerate_song":
        model=generate_song(q["model"],folder,q,notify)
    elif op=="add_track":
        import mm_instrument
        with exclusive(q,notify):
            model=mm_instrument.add(q["model"],folder,q["instrument"],
                lambda phase,stage:worker(phase,stage,q,notify),notify,lambda:cancellation(q))
        result.update(track=model["tracks"][-1]["id"])
    elif op in ("save","render","regenerate"):
        model=q["model"]
        mmake.check_model(model)
        if op=="regenerate":
            model=generate_take(model,folder,q,notify)
            cancellation(q)
            path=None
        master=mixdown(model,folder,notify)
        if op=="save":
            notify(tr("プロジェクトを保存・検証中"))
            path=mmake.save(model,folder,path)
        if op=="render":
            if path:
                if path!=master and path.is_relative_to(folder):
                    if any(mmake.media_path(folder,a["wav"])==path for a in model["assets"]):
                        raise ValueError(tr("元の演奏は上書きできません"))
                _export(master,path)
            else:path=master
    else:raise ValueError(tr("未対応の操作です"))
    result.update(model=model,path=path)
    return result

def main():
    try:
        q=mmake.read_json(sys.argv[1])
        emit(**execute(q))
    except Exception as exc:
        if not isinstance(exc,InterruptedError):traceback.print_exc(file=sys.stderr)
        emit(ok=False,error=str(exc) or type(exc).__name__)
        return 1
    return 0
if __name__=="__main__":raise SystemExit(main())
