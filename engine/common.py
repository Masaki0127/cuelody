"""State shared by the command, the MCP server and the queue manager of one installation."""
from __future__ import annotations
from i18n import language, tr
import os, sys, json, re, sqlite3, time, uuid, subprocess, shutil, msvcrt, contextlib, functools
from pathlib import Path
import psutil
from mm_util import OFFLINE, default_settings, dumps, read_json as read, sha

APP = Path(__file__).resolve().parent
ROOT = APP.parent
STATE = ROOT / "state"
DB = STATE / "jobs.sqlite3"
AUDIO = {".wav",".ogg",".mp3",".flac",".m4a"}
CONFIG = default_settings(ROOT)

def config():
    return CONFIG | read(ROOT / "settings.json")

@functools.lru_cache(4)
def _relocations(path, stamp):
    table = read(path)
    if table["version"] != 1:
        raise ValueError(tr("移動先一覧のバージョンを確認してください"))
    entries = {}
    for row in table["roots"]:
        a, b = Path(row["old"]), Path(row["new"])
        if not a.is_absolute() or not b.is_absolute() or ".." in (*a.parts, *b.parts) or a in entries:
            raise ValueError(tr("移動先一覧のパスが不正です"))
        entries[a] = b
    return entries

def moved(path):
    """Follow state/relocations.json to a run folder that the user moved. Signed manifests stay as they are."""
    p, table = Path(path), STATE/"relocations.json"
    if p.is_absolute() and ".." not in p.parts and table.is_file():
        for old, new in _relocations(table, table.stat().st_mtime_ns).items():
            if p.is_relative_to(old):
                target = new / p.relative_to(old)
                if target.exists() or not p.exists():
                    return target
    return p

def copy_checked(src,dst):
    stamp=lambda: (src.stat().st_size,src.stat().st_mtime_ns)
    before=stamp()
    time.sleep(.35)
    tmp=dst.with_name(".partial-"+dst.name)
    with src.open("rb") as a,tmp.open("xb") as b:
        shutil.copyfileobj(a,b)
    if before!=stamp() or not before[0] or sha(tmp)!=sha(src):
        raise ValueError(tr("入力が空か書き出し中です。完成後に再開してください"))
    tmp.rename(dst)
def local(s, base=None):
    if not isinstance(s,str) or not s.strip() or re.search(r'[\x00-\x1f*?"<>|]',s):
        raise ValueError(tr("ファイル名を確認してください"))
    p=Path(s)
    if p.drive.startswith("\\") or ":" in s[2:] or p.is_reserved():
        raise ValueError(tr("ローカルの通常ファイルだけ指定できます"))
    if not p.is_absolute():
        if base is None or p.drive or p.root: raise ValueError(tr("workspace_dir の絶対パスが必要です"))
        p=base/p
    p=p.resolve()
    if p.drive.startswith("\\") or p.is_reserved(): raise ValueError(tr("ローカルパスを指定してください"))
    return p
def workspace(s):
    w=local(s)
    if not w.is_dir(): raise ValueError(tr("作業場所がありません {0}", w))
    return w

def clean_env():
    env={k:v for k,v in os.environ.items() if k.upper() in (
        "CUELODY_LANG","SYSTEMROOT","WINDIR","LOCALAPPDATA","APPDATA","PROGRAMDATA","USERPROFILE","HOMEDRIVE",
        "HOMEPATH","TEMP","TMP","PROGRAMFILES","PROGRAMFILES(X86)","COMSPEC","USERNAME","NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE","PUBLIC","USERDOMAIN","OS","SYSTEMDRIVE","ALLUSERSPROFILE")}
    win=Path(os.environ["SystemRoot"])
    env.update(PATH=os.pathsep.join(map(str,[win/"System32",win,win/"System32/WindowsPowerShell/v1.0",
        ROOT/"ffmpeg/bin",Path(sys.base_prefix),Path(sys.executable).parent])),
        NoDefaultCurrentDirectoryInExePath="1",**OFFLINE)
    return env

@contextlib.contextmanager
def connection():
    db=sqlite3.connect(DB,timeout=10,isolation_level=None)
    db.row_factory=sqlite3.Row
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS jobs(
          id TEXT PRIMARY KEY, req TEXT UNIQUE, spec TEXT, state TEXT, stage TEXT,
          created REAL, started REAL, ended REAL, result TEXT, error TEXT, cancel INTEGER DEFAULT 0)""")
        db.execute("CREATE TABLE IF NOT EXISTS runtime(k TEXT PRIMARY KEY,v TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS job_languages(id TEXT PRIMARY KEY, language TEXT NOT NULL)")
        yield db
    finally: db.close()
def single(db,sql,*args):
    r=db.execute(sql,args).fetchone()
    return dict(r) if r else None
def runtime(db):
    r=single(db,"SELECT v FROM runtime WHERE k='worker'")
    return json.loads(r["v"]) if r else {}
def record(**info):
    with connection() as db:
        db.execute("INSERT OR REPLACE INTO runtime VALUES('worker',?)",(dumps(info),))
def identity(pid):
    p=psutil.Process(pid)
    return dict(pid=p.pid,created=p.create_time(),executable=p.exe())
def alive(ident):
    try:
        return bool(ident and identity(ident['pid'])==ident)
    except (KeyError,psutil.NoSuchProcess,psutil.AccessDenied,OSError): return False
def lock(name):
    f=(STATE/(name+".lock")).open("a+b")
    f.seek(0)
    try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        f.close()
        return None
    return f
def kick():
    # ロックの取得者だけが次の管理プロセスを選ぶ。終了と投入が競合した場合は管理側も再確認する。
    probe=lock("manager")
    if not probe: return
    probe.close()
    with (ROOT/"logs/manager.log").open("ab") as log:
        subprocess.Popen([sys.executable,"-I","-u",str(APP/"manager.py")],cwd=ROOT,
          creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP,
          env=clean_env(),stdin=subprocess.DEVNULL,stdout=log,stderr=log,close_fds=True)
def job(j):
    with connection() as db: r=single(db,"SELECT * FROM jobs WHERE id=?",j)
    if not r: raise ValueError(tr("実行IDが見つかりません"))
    return r
def update(j,**fields):
    with connection() as db:
        db.execute("UPDATE jobs SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",(*fields.values(),j))
def check_cancel(j):
    if job(j)["cancel"]: raise InterruptedError(tr("指定されたジョブのキャンセル"))
def public(r):
    spec=json.loads(r["spec"])
    d=dict(job_id=r["id"],run_id=r["id"],state=r["state"],stage=r["stage"],mode=spec["mode"],
           elapsed_seconds=round((r["ended"] or time.time())-(r["started"] or r["created"]),2))
    if r["result"]:
        result=json.loads(r["result"])
        for key in ("output_dir","report","audio","score","structure","project","project_path","plan","design"):
            if isinstance(result.get(key),str):
                result[key]=str(moved(result[key]))
        d.update(result)
    if r["error"]:
        d.update(error=r["error"],recovery=tr("エラーを解消後 cuelody resume ")+r["id"]+tr("。音源が壊れている場合は --source 完成.wav を追加"))
    return d
def status(j):
    if str(j).startswith("project-"):
        import project_client
        return project_client.status(j)
    r=job(j)
    if not r["ended"]: kick()
    return public(r)

def enqueue(spec,request_id):
    if not isinstance(request_id,str) or not re.fullmatch(r"[\w.:\-]{1,128}",request_id):
        raise ValueError(tr("request_id には一意な英数字・ハイフン等を指定してください"))
    key=json.dumps(spec,sort_keys=True,ensure_ascii=False,allow_nan=False)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        r=single(db,"SELECT * FROM jobs WHERE req=?",request_id)
        if r:
            if r["spec"]!=key: raise ValueError(tr("同じrequest_idで内容が異なります"))
        else:
            if spec["mode"]=="stop" and db.execute("SELECT 1 FROM jobs WHERE ended IS NULL").fetchone():
                raise ValueError(tr("待機中または処理中の仕事があります。停止を拒否しました"))
            if spec["mode"]=="start":
                old=single(db,"SELECT * FROM jobs WHERE spec=? AND ended IS NULL",key)
                if old:
                    db.commit()
                    return public(old)
            j=time.strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:10]
            db.execute("INSERT INTO jobs(id,req,spec,state,stage,created) VALUES(?,?,?,?,?,?)",
                       (j,request_id,key,"queued",tr("受付済み"),time.time()))
            db.execute("INSERT INTO job_languages VALUES(?,?)", (j, language()))
            r=single(db,"SELECT * FROM jobs WHERE id=?",j)
        db.commit()
    if not r["ended"]: kick()
    return public(r)
def cancel(j):
    if str(j).startswith("project-"):
        import project_client
        return project_client.status(j,cancel=True)
    with connection() as db:
        db.execute("UPDATE jobs SET cancel=1 WHERE id=? AND ended IS NULL",(j,))
    return status(j)
def runtime_status():
    with connection() as db:
        rt=runtime(db)
        rows=list(db.execute("SELECT * FROM jobs WHERE ended IS NULL ORDER BY created"))
    if rows or (rt and not alive(rt.get("manager"))): kick()
    return {"manager_alive":alive(rt.get("manager")), "runtime":rt, "jobs":[public(r) for r in rows],
            "idle_seconds":config()["idle_seconds"]}
