"""The .aim project file: portable media and immutable generation provenance."""
from __future__ import annotations
from i18n import tr
import hashlib, json, os, math, re, shutil, struct, zipfile, stat
from pathlib import Path, PureWindowsPath
import numpy as np
import mm_util
from mm_util import ACE_MODEL, bar_seconds, replacing, sha

VERSION = 2
PROJECT_EXTENSION = ".aim"

def project_path(value):
    path = Path(value)
    if path.suffix.lower() != PROJECT_EXTENSION:
        raise ValueError(tr("Cuelody プロジェクトの拡張子は .aim です"))
    return path
PARTS = {"arrangement.json": ("tracks","assets","clips"), "structure.json": ("sections",),
         "composition-plan.json": ("plan",), "prompts.json": ("prompts",),
         "automation.json": ("automation",), "drums/events.json": ("drums",),
         "history/events.json": ("history",)}
RAW = {"plan":{}, "sections":[], "traces":[], "prompts":[], "automation":[], "drums":[], "history":[]}
MAX_JSON = 32 << 20
MAX_PROJECT = 32 << 30
MAX_ENTRIES = 16000
def require(ok, msg):
    if not ok: raise ValueError(msg)
def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode("utf-8")
def read_json(p):
    require(Path(p).stat().st_size <= MAX_JSON, tr("JSON が大きすぎます"))
    return mm_util.read_json(p)
def write_json(p, data):
    Path(p).write_bytes(encode(data))
def member(path):
    require(isinstance(path,str) and 0 < len(path) <= 214 and "\\" not in path and ":" not in path
             and all(s and s not in (".","..") and not s.endswith((" ",".")) and not PureWindowsPath(s).is_reserved()
             and not any(ord(c)<32 or c in '<>?"|*' for c in s) for s in path.split("/")),
             tr("不正なプロジェクト内パスです"))
    return path
def media_path(folder, name, suffix=".wav"):
    name = member(name)
    require(name.startswith(("audio/","drums/","takes/","tokens/")) and name.lower().endswith(suffix),
             tr("素材のパスまたは種類を確認してください"))
    root = Path(folder).resolve()
    p = root / name
    require(p.resolve().is_relative_to(root), tr("作業フォルダー外の素材です"))
    return p
def number(x):
    return type(x) in (float,int) and math.isfinite(x)
def verify_codes(data):
    require(isinstance(data,dict),tr("トークン記録の形式が不正です"))
    codes = data.get("codes")
    require(data.get("rate")==25 and isinstance(codes,list) and 0<len(codes)<=1500000
             and all(type(i) is int and 0<=i<32768 for i in codes), tr("25 Hz の音楽トークンを確認してください"))
    return codes
def read_codes(p):
    return verify_codes(read_json(p))
def _map(rows):
    require(isinstance(rows,list) and all(isinstance(r,dict) and isinstance(r.get("id"),str) and r["id"] for r in rows),
             tr("素材またはトラックのIDが必要です"))
    ids = {r["id"]:r for r in rows}
    require(len(ids)==len(rows),tr("IDが重複しています"))
    return ids
def check_model(model):
    require(isinstance(model,dict) and model.get("version")==VERSION,tr("未対応の Cuelody プロジェクトのバージョンです"))
    length=model.get("duration")
    require(number(length) and 0<length<=3600 and number(model.get("bpm")) and 0 < model["bpm"] <= 999,tr("曲長またはBPMが不正です"))
    require(model.get("master")=="audio/master.wav",tr("マスター音源が必要です"))
    plan=model.get("plan",{})
    require(isinstance(plan,dict) and isinstance(plan.get("editedPrompt",""),str)
             and len(plan.get("editedPrompt",""))<=4000,tr("編集した全体プロンプトは4000文字以内で指定してください"))
    assets,tracks=_map(model["assets"]),_map(model["tracks"])
    files={model["master"]}
    for a in assets.values():
        require(number(a.get("duration")) and 0<a["duration"]<=3601,tr("素材の長さが不正です"))
        require(a["wav"]!=model["master"] and member(a["wav"]).startswith(("audio/","takes/","drums/"))
                 and a["wav"].lower().endswith(".wav"),tr("素材のファイル名を確認してください"))
        files.add(a["wav"])
        if a.get("tokens"):
            require(member(a["tokens"]).startswith("tokens/") and a["tokens"].endswith(".json"),tr("トークンのファイル名を確認してください"))
            files.add(a["tokens"])
    for c in model["clips"]:
        require(c["asset"] in assets and c["track"] in tracks,tr("クリップの素材やトラックがありません"))
        a=assets[c["asset"]]
        require(all(number(c.get(k)) for k in ("start","end","in","out")) and
                 0<=c["start"]<c["end"]<=length+.001 and 0<=c["in"]<c["out"]<=a["duration"]+.002,
                 tr("クリップの範囲を確認してください ") + str(c.get("id","")))
    for p in _map(model.get("prompts",[])).values():
        require(p.get("track") in tracks and (not p.get("asset") or p["asset"] in assets),
                 tr("指示に対応するトラックまたは素材がありません"))
        require(number(p.get("start")) and number(p.get("end")) and
                 0<=p["start"]<p["end"]<=length+.001,tr("指示の範囲が不正です"))
        require(all(isinstance(p.get(k,""),str) for k in ("ar","dit","draftAr","draftDit","aiAr","aiDit","sourcePrompt","draftSource","songAr","songDit"))
                 and all(type(p.get(k,False))==bool for k in ("lockAr","lockDit","draftLockAr","draftLockDit","draftAutoAr","draftAutoDit")),
                 tr("演奏・音声化の指示または固定状態が不正です"))
    for h in model.get("drums",[]):
        require(h["track"] in tracks and h.get("asset") in assets and number(h.get("time")) and
                 0<=h["time"]<=length,tr("ドラム音源または打点が不正です"))
    require(len(set(k.casefold() for k in files))==len(files),tr("大文字小文字の異なる同名ファイルです"))
    return files

def wav_info(wav):
    """Frame count, rate and format, including WAVE_FORMAT_EXTENSIBLE and float WAVs."""
    size = Path(wav).stat().st_size
    meta=None; frames=None
    with Path(wav).open("rb") as f:
        desc=f.read(12)
        require(desc[:4]==b"RIFF" and desc[8:12]==b"WAVE",tr("WAVのヘッダーが不正です"))
        for _ in range(2048):
            head=f.read(8)
            if len(head)!=8:break
            kind,n=struct.unpack("<4sI",head)
            off=f.tell()
            require(off+n<=size,tr("WAVファイルが途中で切れています"))
            if kind==b"fmt ":
                require(16<=n<=65536,tr("WAV形式を確認してください"))
                raw=f.read(n)
                fmt,ch,hz,_,stride,bits=struct.unpack_from("<HHIIHH",raw)
                if fmt==65534 and n>=40:fmt=struct.unpack_from("<H",raw,24)[0]
                require((fmt==1 and bits in (8,16,24,32) or fmt==3 and bits in (32,64)) and 1<=ch<=32 and
                    4000<=hz<=384000 and stride==bits*ch//8,tr("非対応のWAV形式です"))
                meta=dict(format=fmt,channels=ch,rate=hz,stride=stride,bits=bits)
            elif kind==b"data" and meta:
                require(n>0 and n%meta["stride"]==0,tr("WAVのデータが不正です"))
                frames=n//meta["stride"]
                return dict(**meta,offset=off,frames=frames,duration=frames/meta["rate"])
            f.seek(off+n+(n%2))
    raise ValueError(tr("WAVのデータがありません"))

def base(title, duration, bpm=120, meter="4/4", key="", mode="standard"):
    return dict(version=VERSION,title=str(title or "Untitled"),bpm=float(bpm or 120),meter=str(meter or "4/4"),
                key=str(key or ""),duration=float(duration),mode=mode,rate=48000,master="audio/master.wav",
                tracks=[],clips=[],assets=[],sections=[],prompts=[],plan={},drums=[],automation=[],history=[])

def _read_session(session_dir, wav):
    d=Path(session_dir).resolve()
    s=read_json(d/"session.json")
    uid,attempt=s.get("id"),s.get("attempt")
    require(uid==d.name and re.fullmatch("[0-9a-f]{32}",uid) and s["status"]=="complete"
             and re.fullmatch("[0-9a-f]{32}",attempt) and s["checkpoint"]==f"compute-{attempt}.npz",
             tr("完了したACEセッションとチェックポイントの組が必要です"))
    with zipfile.ZipFile(d/s["checkpoint"]) as zp:
        require(zp.getinfo("metadata.npy").file_size<128<<20, tr("セッション情報が大きすぎます"))
    with np.load(d/s["checkpoint"],allow_pickle=False) as z:
        doc=json.loads(z["metadata"].item())
    require(doc["id"]==uid and doc["attempt"]==attempt and s["samples"]==doc["committed"],tr("ACEの記録が一致しません"))
    st=doc["state"]
    tokens=verify_codes({"codes":st["music_tokens"],"rate":25})
    require(abs(wav_info(wav)["duration"]-s["samples"]/48000)<.05,tr("対象のWAVとセッションの時間が一致しません"))
    first=st["music_id_range"][0]
    require([v+first for v in tokens]==st["ids"][:len(tokens)],tr("ACE のトークンとIDが一致しません"))
    return doc

def add_session(model, folder, wav, session_dir, asset_id):
    doc=_read_session(session_dir,wav)
    st,opts=doc["state"],doc["options"]
    cond=st.get("condition") or {}
    path=f"audio/stems/{asset_id}.wav"
    dest=media_path(folder,path)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if Path(wav).resolve()!=dest: shutil.copyfile(wav,dest)
    rel=f"tokens/{asset_id}.json"
    ts=media_path(folder,rel,".json")
    ts.parent.mkdir(parents=True,exist_ok=True)
    write_json(ts,dict(rate=25,codes=st["music_tokens"]))
    a=dict(id=asset_id,wav=path,tokens=rel,duration=wav_info(dest)["duration"],seed=opts["seed"],ditSeed=opts["seed"],
           prompt=opts.get("caption",""),dit=cond.get("caption",opts.get("caption","")),**ACE_MODEL,
           session=doc["id"],condition=cond,sourcePlan=st.get("plan",""),score=st.get("abc",""),
           settings={k:opts[k] for k in ("sampling","steps","sampler","cfg_scale","redo","fixed_window","loop_depth",
             "duration","timesignature","keyscale","bpm") if k in opts})
    model["assets"].append(a)
    return a

def _one(model, folder, a):
    d=model["duration"]
    model["tracks"]=[dict(id="main",name=tr("演奏"),kind="audio",gain=0,mute=False,solo=False)]
    model["clips"]=[{"id":"clip1","track":"main","asset":a["id"],"start":0,"end":d,"in":0,"out":d,
                      "active":True,"gain":0,"locked":False,"fadeIn":0,"fadeOut":0}]
    bar=bar_seconds(model["meter"],model["bpm"])
    # Section names also enter the ACE planner prompt. Localize only the display label.
    model["sections"]=[dict(id="s1",name="全曲",start=0,end=d,bars=max(1,math.ceil(d/bar-1e-7)),cue=a.get("prompt",""))]
    model["prompts"]=[dict(id="pr1",track="main",start=0,end=d,ar=a.get("prompt",""),dit=a.get("dit",""),history=4,alpha=0,lockAr=False,lockDit=False,asset=a["id"])]
    model["plan"]={"prompt":a.get("prompt",""),"source":"ACE" if a.get("tokens") else "import"}
    model["history"]=[dict(action="generate" if a.get("tokens") else "import",seed=a.get("seed"))]
    src=media_path(folder,a["wav"])
    model["rate"]=wav_info(src)["rate"]
    shutil.copyfile(src,media_path(folder,model["master"]))
    return model

def from_session(wav, session_dir, folder, *, title="", prompt="", bpm=None, meter=None, key=None, seed=None):
    model=base(title or Path(wav).stem,wav_info(wav)["duration"])
    a=add_session(model,folder,wav,session_dir,"original")
    require(seed is None or int(seed)==int(a["seed"]),tr("指定されたシードとACEセッションが異なります"))
    cond=a["condition"]
    met=str(meter or a["settings"].get("timesignature") or cond.get("timesignature") or "4/4")
    model.update(bpm=float(bpm or cond.get("bpm") or 120),meter=met if "/" in met else met+"/4",
                 key=key or cond.get("keyscale",""))
    _one(model,folder,a)
    if prompt:model["plan"]["prompt"]=prompt
    return model

def import_wav(wav,folder,*,title="",bpm=120,meter="4/4",key=""):
    model=base(title or Path(wav).stem,wav_info(wav)["duration"],bpm,meter,key,"import")
    a=dict(id="original",wav="audio/stems/original.wav",duration=model["duration"],prompt="",dit="")
    dest=media_path(folder,a["wav"])
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest!=Path(wav).resolve():shutil.copyfile(wav,dest)
    model["assets"].append(a)
    return _one(model,folder,a)

def _bin_check(name,p):
    if name.endswith(".json"): read_codes(p)
    else: wav_info(p)
def _info(model,files):
    other={k:v for k,v in model.items() if k not in {key for keys in PARTS.values() for key in keys}}
    return {"format":"MusicMake","version":VERSION,"project":other,"sha256":files}
def save(model,folder,dest):
    dst=project_path(Path(dest).resolve())
    files=check_model(model)
    if dst.exists():
        # Reject legacy or unrelated targets even for Save As and autosave.
        with zipfile.ZipFile(dst) as old:
            require(old.getinfo("manifest.json").file_size<=MAX_JSON,tr("保存先を確認してください"))
            header=json.loads(old.read("manifest.json"))
            require(header.get("format")=="MusicMake" and header.get("version")==VERSION,
                     tr("旧形式の .aim は上書きできません。別名で保存してください"))
    dst.parent.mkdir(parents=True,exist_ok=True)
    with replacing(dst) as tmp:
        sums={}
        with zipfile.ZipFile(tmp,"x",allowZip64=True) as z:
            for name,fields in PARTS.items():
                obj={k:model.get(k,RAW.get(k,[])) for k in fields}
                data=encode(obj if len(fields)>1 else obj[fields[0]])
                require(len(data)<=MAX_JSON,tr("プロジェクト情報が大きすぎます"))
                z.writestr(name,data,compress_type=zipfile.ZIP_DEFLATED)
                sums[name]=hashlib.sha256(data).hexdigest()
            for name in sorted(files):
                p=media_path(folder,name,".json" if name.endswith(".json") else ".wav")
                _bin_check(name,p)
                sums[name]=sha(p)
                z.write(p,name,compress_type=zipfile.ZIP_DEFLATED if name.endswith(".json") else zipfile.ZIP_STORED)
            z.writestr("manifest.json",encode(_info(model,sums)),compress_type=zipfile.ZIP_DEFLATED)
        _read(tmp)
        with tmp.open("r+b") as f:os.fsync(f.fileno())
    return dst

def _read(path,folder=None):
    paths=[]
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist()
            require(1<=len(infos)<=MAX_ENTRIES and sum(i.file_size for i in infos)<=MAX_PROJECT,tr("プロジェクトが大きすぎます"))
            names=set()
            for item in infos:
                n=member(item.filename)
                require(not stat.S_ISLNK(item.external_attr>>16) and n.casefold() not in names and
                         item.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and not item.flag_bits&1
                         and (not n.endswith(".json") or item.file_size<=MAX_JSON),tr("不正なファイル ") + n)
                names.add(n.casefold())
            mf=json.loads(z.read("manifest.json"))
            require(mf["format"]=="MusicMake" and mf["version"]==VERSION,tr("未対応のプロジェクトです。Cuelody（Music Make v2）形式の .aim を選んでください"))
            model=mf["project"]
            for name,fields in PARTS.items():
                buf=z.read(name)
                require(hashlib.sha256(buf).hexdigest()==mf["sha256"][name],tr("編集情報の検証に失敗しました"))
                value=json.loads(buf)
                if len(fields)>1:
                    for field in fields:model[field]=value[field]
                else:model[fields[0]]=value
            files=check_model(model)
            require(set(z.namelist())==(files|set(PARTS)|{"manifest.json"}) and set(mf["sha256"])==(files|set(PARTS)),
                     tr("プロジェクトのファイル一覧が一致しません"))
            for name in sorted(files):
                h=hashlib.sha256()
                target=None
                if folder:
                    target=media_path(folder,name,".json" if name.endswith(".json") else ".wav")
                    target.parent.mkdir(parents=True,exist_ok=True)
                out=target.open("xb") if target else None
                if target:paths.append(target)
                try:
                    with z.open(name) as src:
                        while data:=src.read(1024*1024):
                            h.update(data)
                            if out:out.write(data)
                finally:
                    if out:out.close()
                require(h.hexdigest()==mf["sha256"][name],tr("素材の検証に失敗しました ") + name)
                if target:_bin_check(name,target)
                elif name.endswith(".json"):verify_codes(json.loads(z.read(name)))
        return model
    except BaseException:
        for path in paths:path.unlink(missing_ok=True)
        raise

def validate(path):
    m=_read(project_path(path))
    return dict(version=VERSION,title=m["title"],duration=m["duration"],tracks=len(m["tracks"]),assets=len(m["assets"]),
                has_tokens=any(a.get("tokens") for a in m["assets"]))
def open_project(path,folder):
    return _read(project_path(path), Path(folder).resolve())
