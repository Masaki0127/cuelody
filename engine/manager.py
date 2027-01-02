"""1ユーザー1キュー。モデルワーカーへの通信は親子の匿名パイプのみ。"""
import json
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from i18n import language, tr
sys.stderr.reconfigure(encoding="utf-8",errors="replace")
sys.stdout.reconfigure(encoding="utf-8",errors="replace")
from common import (APP, ROOT, STATE, alive, check_cancel, clean_env, config, connection, dumps, identity,
                    kick, lock, moved, read, record, runtime, sha, single, update)

def vram():
    try:
        import win32pdh as pdh
        name="GPU Adapter Memory"
        items=pdh.EnumObjectItems(None,None,name,pdh.PERF_DETAIL_WIZARD)[1]
        q=pdh.OpenQuery()
        try:
            c={i:pdh.AddCounter(q,pdh.MakeCounterPath((None,name,i,None,0,"Dedicated Usage"))) for i in items}
            pdh.CollectQueryData(q)
            return {i:pdh.GetFormattedCounterValue(v,pdh.PDH_FMT_LARGE)[1] for i,v in c.items()} or tr("取得不可")
        finally: pdh.CloseQuery(q)
    except Exception: return tr("取得不可")

def watch(pipe,messages):
    with pipe:
        for line in pipe:
            try:
                item=json.loads(line)
                if isinstance(item,dict): messages.put(item)
            except Exception: print(tr("ワーカーから形式外の行を受信"),flush=True)
    messages.put(None)

class Manager:
    def __init__(self):
        self.me=identity(os.getpid())
        self.cfg=config()
        self.model=self.proc=self.ident=self.j=None
        self.ready={}
        self.used=time.monotonic()
        self.events=[]
        self.phase="idle"
    def sync(self):
        record(manager=self.me,worker=self.ident,model=self.model,job_id=self.j,
               phase=self.phase,details=self.ready,vram_bytes=self.mem,updated=time.time())
    def event(self,kind,**d):
        self.mem=vram()
        item=dict(timestamp=time.time(),action=kind,model=self.model,worker=self.ident,vram_bytes=self.mem,**d)
        self.events.append(item)
        with (ROOT/"logs/runtime.jsonl").open("a",encoding="utf8") as f:
            f.write(dumps(dict(job_id=self.j,**item))+"\n")
        self.sync()
    def stage(self,name):
        update(self.j,stage=name)
        check_cancel(self.j)
    def receive(self,event,timeout):
        end=time.monotonic()+timeout
        delay=.08
        while True:
            check_cancel(self.j)
            if time.monotonic()>=end:
                raise TimeoutError(tr("ACE の{0}期限 {1} 秒を超過", tr('起動') if event == 'ready' else tr('推論'), timeout))
            try: item=self.q.get(timeout=delay)
            except queue.Empty:
                delay=min(1.5,delay*1.4)
                continue
            if item is None:
                raise RuntimeError(tr("ACE が途中で終了しました。logs/ace.log を確認"))
            if item.get("event")==event: return item
            if item.get("event")=="error":
                raise RuntimeError(str(item.get("error",tr("モデルエラー")))[:2000])
            if item.get("event")=="progress":
                self.stage("ace "+str(item.get("stage",tr("準備中"))))
                self.ready.update({k:v for k,v in item.items() if k not in {"event","prompt"}})
                self.sync()
    def send(self,payload):
        self.proc.stdin.write((dumps(payload)+"\n").encode("utf8"))
        self.proc.stdin.flush()
    def stop(self,reason="idle",cancel=False):
        if not self.proc: return
        p=self.proc
        t=time.monotonic()
        self.phase="stopping"
        self.event(tr("解放開始"),reason=reason,owner=self.ready.get("owner","managed"))
        if p.poll() is None:
            try: self.send({"op":"cancel" if cancel else "stop"})
            except OSError: pass
            try: p.stdin.close()
            except OSError: pass
            try: p.wait(timeout=self.cfg["stop_timeout"])
            except subprocess.TimeoutExpired:
                self.phase="release_pending"
                self.sync()
                raise RuntimeError(tr("終了を確認できません。所有者確認まで解放を保留します"))
        if self.reader: self.reader.join(timeout=3)
        if p.stdin and not p.stdin.closed: p.stdin.close()
        self.event(tr("ワーカー終了確認"),seconds=round(time.monotonic()-t,3),exit=p.returncode,
            owner=self.ready.get("owner","managed"),worker_alive=alive(self.ident))
        self.proc=self.ident=self.model=None
        self.ready={}
        self.phase="idle"
        self.sync()
        if p.returncode and not cancel:
            raise RuntimeError(tr("ACE の解放に失敗しました。logs/ace.log を確認してください"))
    def start(self):
        """Keep one ACE worker while its settings and its code are unchanged."""
        if not (ROOT/"ace.json").is_file():
            raise RuntimeError(tr("ACE Music が未導入です。docs/SETUP.md の手順で setup_ace.py を実行してください"))
        cfg=config()
        key=(sha(ROOT/"ace.json"),sha(APP/"ace_worker.py"))
        if self.proc and self.proc.poll() is None and self.key==key and self.phase=="ready":
            self.event(tr("再利用"),details=self.ready.copy())
            return
        if self.proc: self.stop(tr("設定の更新"))
        self.cfg=cfg
        self.key=key
        self.stage(tr("ace 起動中"))
        t=time.monotonic()
        self.model="ace"
        self.phase="starting"
        self.event(tr("起動開始"))
        self.reader=None
        self.q=queue.Queue()
        with (ROOT/"logs/ace.log").open("ab") as log:
            try:
                self.proc=subprocess.Popen([sys.executable,"-I","-u",str(APP/"ace_worker.py")],
                    cwd=ROOT,env=clean_env(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,
                    creationflags=subprocess.CREATE_NO_WINDOW,close_fds=True)
            except OSError:
                self.model=None
                self.phase="idle"
                raise
        self.ident=identity(self.proc.pid)
        self.reader=threading.Thread(target=watch,args=(self.proc.stdout,self.q),daemon=True)
        self.reader.start()
        self.sync()
        self.ready=self.receive("ready",cfg["load_timeout"])
        self.phase="ready"
        self.event(tr("準備完了"),seconds=round(time.monotonic()-t,3),details=self.ready.copy())
    def refine_responses(self,model,folder,errors,endings=None):
        import mm_response
        mm_response.refine(self,model,folder,errors,endings)

    def generate(self,payload):
        self.start()
        self.stage(tr("ace 推論中"))
        self.phase="generating"
        self.sync()
        t=time.monotonic()
        self.send(dict(op="generate",language=language(),**payload))
        item=self.receive("done",self.cfg["inference_timeout"])
        self.phase="ready"
        self.used=time.monotonic()
        # ABC and the plan are stored once with the run, not copied into the global runtime log.
        self.event(tr("推論完了"),seconds=round(self.used-t,3),
                   details={k:v for k,v in item.items() if k!="ace_trace"},device=self.ready.get("device"))
        return item
    def recover(self):
        with connection() as db:
            prev=runtime(db)
            rows=list(db.execute("SELECT * FROM jobs WHERE state='running'"))
        if alive(prev.get("worker")):
            # 前の親が消えたワーカーはパイプの EOF で自己終了する。外部プロセスを停止しない。
            limit=time.monotonic()+self.cfg["stop_timeout"]
            while alive(prev["worker"]) and time.monotonic()<limit: time.sleep(.5)
            if alive(prev["worker"]): raise RuntimeError(tr("前回のワーカーが終了するのを待っています"))
        if (STATE/"ace-service.json").exists():
            with (ROOT/"logs/ace.log").open("ab") as log:
                ret=subprocess.run([sys.executable,"-I","-u",str(APP/"ace_worker.py"),"--recover"],cwd=ROOT,
                    env=clean_env(),stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
                if ret.returncode: print(tr("ACEの所有権または利用状況が不明。停止を保留しました"))
        for r in rows:
            result=json.loads(r["result"] or "{}")
            state="cancelled" if r["cancel"] else "failed"
            err=tr("管理プロセス中断。完了済み工程を照合して resume で再開できます")
            if result.get("output_dir"):
                try:
                    d=moved(result["output_dir"])
                    m=read(d/"manifest.json")
                    if m["run_id"]==r["id"] and m["state"] in ("completed","partial") and all(
                       sha(d/k)==v for k,v in m["hashes"].items()) and (d/"report.json").is_file() and (d/"report.md").is_file():
                        state=m["state"]
                        err=None
                except Exception: pass
            update(r["id"],state=state,stage=tr("中断後の照合"),ended=time.time(),error=err)
        self.event(tr("管理開始"))
    def run(self):
        self.recover()
        while True:
            with connection() as db:
                r=single(db,"SELECT jobs.*, language FROM jobs LEFT JOIN job_languages USING(id) "
                            "WHERE state='queued' ORDER BY created,jobs.rowid LIMIT 1")
            if not r:
                idle=time.monotonic()-self.used
                if self.proc and (idle>=self.cfg["idle_seconds"] or self.proc.poll() is not None or self.phase!="ready"):
                    self.stop()
                if not self.proc and idle>=self.cfg["manager_idle_seconds"]: return
                time.sleep(.25)
                continue
            # This process consumes a single job at a time, including all child processes.
            os.environ["CUELODY_LANG"] = r["language"] or "auto"
            self.j=r["id"]
            self.events=[]
            spec=json.loads(r["spec"])
            self.sync()
            update(self.j,state="running",stage=tr("開始"),started=time.time())
            state="completed"
            error=None
            touched=False
            try:
                check_cancel(self.j)
                mode=spec["mode"]
                if mode=="start":
                    touched=True
                    self.start()
                    update(self.j,result=dumps({"model":self.model,"details":self.ready}))
                elif mode=="stop":
                    self.stop(tr("明示的な停止"))
                else:
                    import pipeline
                    state=pipeline.execute(self,spec)
            except Exception as e:
                error=str(e)[:2000] or repr(e)
                state="cancelled" if isinstance(e,InterruptedError) else "failed"
                traceback.print_exc()
                if self.phase in ("starting","generating","release_pending"):
                    try: self.stop(state,cancel=True)
                    except Exception: traceback.print_exc()
            finally:
                update(self.j,state=state,stage={"completed":tr("完了"),"partial":tr("部分成功"),"failed":tr("失敗"),"cancelled":tr("キャンセル")}[state],
                       ended=time.time(),error=error)
                if touched or self.events or not self.proc: self.used=time.monotonic()
                self.j=None
                self.sync()

if __name__=="__main__":
    handle=lock("manager")
    if handle:
        mgr=Manager()
        try:
            mgr.run()
        finally:
            try:
                mgr.stop(tr("管理終了"))
                with connection() as db:
                    rt=runtime(db)
                    if rt.get("manager")==mgr.me: record()
            finally:
                handle.close()
            with connection() as db:
                if db.execute("SELECT 1 FROM jobs WHERE state='queued'").fetchone() and not alive(runtime(db).get("worker")):
                    kick()
