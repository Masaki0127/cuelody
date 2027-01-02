"""Non-destructive CPU mixdown. Time is seconds in the model and frames in the mixer."""
from i18n import tr
from pathlib import Path
import math, wave, subprocess, hashlib
import numpy as np
import mmake
from mm_util import install_root, replacing

SR=48000
FFMPEG=install_root()/"ffmpeg/bin/ffmpeg.exe"

def frame(t):return round(float(t)*SR)
def amp(db):return 10**(max(-120,min(float(db),36))/20)
def run_filter(x,fx):
    args=[str(FFMPEG),"-loglevel","error","-nostdin","-f","f32le","-ar","48000","-ac","2","-i","pipe:0",
          "-filter:a",fx,"-f","f32le","-ac","2","-ar","48000","pipe:1"]
    result=subprocess.run(args,input=np.asarray(x,dtype="<f4").tobytes(),capture_output=True,
                          timeout=180,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode: raise RuntimeError(result.stderr.decode("utf8","replace")[-400:])
    return np.frombuffer(result.stdout,dtype="<f4").reshape(-1,2)

def read(path,start=0,end=None):
    info=mmake.wav_info(path)
    sr=info["rate"]
    a=max(0,round(sr*start)); b=min(info["frames"],round(sr*end) if end is not None else info["frames"])
    if a>=b: raise ValueError(tr("素材の範囲が空です"))
    if sr!=SR or info["channels"]>2:
        result=subprocess.run([str(FFMPEG),"-nostdin","-loglevel","error","-ss",str(a/sr),"-t",str((b-a)/sr),
                              "-protocol_whitelist","file","-f","wav","-i",str(path),"-f","f32le",
                              "-ac","2","-ar","48000","pipe:1"],timeout=180,capture_output=True,check=True,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        x=np.frombuffer(result.stdout,dtype="<f4").reshape(-1,2)
    else:
        with Path(path).open("rb") as f:
            f.seek(info["offset"]+a*info["stride"]); raw=f.read((b-a)*info["stride"])
        bits=info["bits"]
        if info["format"]==3:
            x=np.frombuffer(raw,dtype="<f"+str(bits//8)).astype(np.float32)
        elif bits==8:
            x=(np.frombuffer(raw,dtype=np.uint8).astype(np.float32)-128)/128
        elif bits==24:
            v=np.frombuffer(raw,dtype=np.uint8).reshape(-1,3).astype(np.int32)
            x=((v[:,0]+(v[:,1]<<8)+(v[:,2]<<16))^0x800000)-0x800000
            x=x.astype(np.float32)/8388608
        else:
            x=np.frombuffer(raw,dtype="<i"+str(bits//8)).astype(np.float32)/float(1<<(bits-1))
        x=x.reshape(-1,info["channels"])
        if x.shape[1]==1:x=x.repeat(2,axis=1)
    if not np.isfinite(x).all():raise ValueError(tr("音声に非有限値が含まれています"))
    return x

def write(path,x):
    path=Path(path)
    if path.suffix.lower()!=".wav": raise ValueError(tr("WAVの出力先が必要です"))
    path.parent.mkdir(parents=True,exist_ok=True)
    with replacing(path) as temp, wave.open(str(temp),"wb") as w:
        w.setnchannels(2);w.setsampwidth(3);w.setframerate(SR)
        for i in range(0,len(x),SR*2):
            block=x[i:i+SR*2]
            if not np.isfinite(block).all():raise ValueError(tr("ミックスの波形が不正です"))
            y=np.clip(np.rint(block*8388608),-8388608,8388607).astype("<i4")
            w.writeframesraw(np.ascontiguousarray(y).view("u1").reshape(-1,4)[:,:3].tobytes())
    return path.resolve()

def fit(x,n):
    if len(x)==n:return x
    if n<1 or len(x)<1:raise ValueError(tr("長さが0のクリップです"))
    ratio=len(x)/n
    if not .02<=ratio<=50:raise ValueError(tr("時間伸縮率が範囲外です"))
    if abs(len(x)-n)<64 or min(len(x),n)<2400:
        # Tiny adjustments at token/beat boundaries.
        return np.column_stack([np.interp(np.linspace(0,len(x)-1,n),np.arange(len(x)),c) for c in x.T]).astype("f")
    fx=[]
    while ratio<.5:fx.append("atempo=0.5");ratio*=2
    while ratio>2:fx.append("atempo=2.0");ratio/=2
    fx.append("atempo="+str(ratio))
    y=run_filter(x,",".join(fx))
    if len(y)<n:
        if not len(y):raise ValueError(tr("タイムストレッチするには素材が短すぎます"))
        # Redistribute the sub-window remainder instead of appending silence.
        y=np.column_stack([np.interp(np.linspace(0,len(y)-1,n),np.arange(len(y)),c) for c in y.T]).astype("f")
    return y[:n]

def fade(x,a,b):
    for k,r in ((a,x),(b,x[::-1])):
        n=min(len(x),max(0,frame(k or 0)))
        if n:r[:n]*=(np.sin(np.linspace(0,math.pi*.5,n,dtype="f"))**2)[:,None]

def _curves(model,track):
    curves={}
    for c in model.get("automation",[]):
        if c.get("track")!=track or not c.get("points"):continue
        pairs=sorted((float(p["time"]),float(p["value"])) for p in c["points"])
        if not all(math.isfinite(v) for row in pairs for v in row):raise ValueError(tr("オートメーションの値を確認してください"))
        curves[c["param"]]=tuple(zip(*pairs))
    return curves
def curve_value(model,track,param,t,default):
    x=_curves(model,track).get(param)
    return float(np.interp(t,*x)) if x else default
def _process(x,curves,model):
    if "gain" in curves:
        for i in range(0,len(x),SR):
            v=x[i:i+SR];d=np.interp((i+np.arange(len(v)))/SR,*curves["gain"])
            v*=np.power(10,np.clip(d,-120,36)/20)[:,None]
    if "lowpass" in curves:
        # Overlap-add a Hann-windowed, smoothly varying frequency response.
        hop=1024
        padded=np.pad(x,((hop,2*hop),(0,0)))
        x[:]=0
        win=np.sqrt(np.hanning(2*hop+1)[:-1])
        freq=np.fft.rfftfreq(2*hop,1/SR)
        for i in range(0,len(x)+hop,hop):
            cutoff=np.clip(np.interp(i/SR,*curves["lowpass"]),20,24000)
            response=1/np.sqrt(1+(freq/cutoff)**8)
            y=np.fft.irfft(np.fft.rfft(padded[i:i+2*hop]*win[:,None],axis=0)*response[:,None],axis=0)
            lo=max(0,i-hop);hi=min(i+hop,len(x));j=lo-i+hop
            x[lo:hi]+=y[j:j+hi-lo]*win[j:j+hi-lo,None]
    for name in ("delay","reverb"):
        if name not in curves:continue
        taps=([(.75*60/model["bpm"]*k,.54**k) for k in range(1,6)] if name=="delay"
              else [(t,.31*math.exp(-t*7)) for t in (.013,.019,.027,.033,.049,.059,.073,.091,.126,.181,.233,.286,.392,.471)])
        wet=np.zeros_like(x)
        for j,(seconds,strength) in enumerate(taps):
            k=frame(seconds)
            if 0<k<len(x):wet[k:]+=(x[:-k,::-1] if j%2 else x[:-k])*strength
        for i in range(0,len(x),SR):
            v=x[i:i+SR]
            v+=wet[i:i+len(v)]*np.clip(np.interp((i+np.arange(len(v)))/SR,*curves[name]),0,1)[:,None]
    if "duck" in curves:
        envelope=np.zeros(len(x),dtype="f")
        for e in model.get("drums",[]):
            if e["kind"]!="kick":continue
            start=frame(e["time"]); part=envelope[start:start+frame(.16)]
            a=np.arange(len(part),dtype="f")/SR
            np.maximum(part,np.minimum(1,a*250)*np.exp(-a*26),out=part)
        for i in range(0,len(x),SR):
            v=x[i:i+SR]; y=np.interp((i+np.arange(len(v)))/SR,*curves["duck"])
            v*=(1-envelope[i:i+len(v)]*np.clip(y,0,1))[:,None]

def render_track(model,folder,track):
    n=frame(model["duration"])
    x=np.zeros((n,2),np.float32)
    idx={a["id"]:a for a in model["assets"]}
    lookup=lambda aid:mmake.media_path(folder,idx[aid]["wav"])
    for c in model["clips"]:
        if c["track"]!=track["id"] or c.get("active",True)==False or c.get("mute"):continue
        i,j=frame(c["start"]),min(n,frame(c["end"]))
        if j<=i:continue
        raw=read(lookup(c["asset"]),c["in"],c["out"])
        y=fit(raw,j-i)*amp(c.get("gain",0))
        fade(y,c.get("fadeIn",0),c.get("fadeOut",0))
        x[i:j]+=y
    samples={}
    for e in model.get("drums",[]):
        if e["track"]!=track["id"] or e.get("mute") or e.get("guide"):continue
        asset=e["asset"]
        if asset not in samples:samples[asset]=read(lookup(asset),0,min(idx[asset]["duration"],12))
        snd=samples[asset];i=frame(e["time"]);v=x[i:i+len(snd)]
        pan=np.clip(e.get("pan",0),-1,1)
        v+=snd[:len(v)]*np.clip(e.get("velocity",1),0,2)*np.array([min(1,1-pan),min(1,1+pan)],np.float32)
    _process(x,_curves(model,track["id"]),model)
    x*=amp(track.get("gain",0))
    return x

def mix(model,folder,*,exclude=()):
    mmake.check_model(model)
    if model["duration"]>1200:raise ValueError(tr("20分以内のプロジェクトでレンダリングしてください"))
    x=np.zeros((frame(model["duration"]),2),np.float32)
    solo=any(t.get("solo") for t in model["tracks"])
    for track in model["tracks"]:
        if track["id"] in exclude or track.get("mute") or (solo and not track.get("solo")):continue
        x+=render_track(model,folder,track)
    return x

def signature(m):
    fields={"tracks":["id","gain","solo","mute"],"clips":["asset","start","end","track","active","in","out","gain","fadeIn","fadeOut","mute"],
            "assets":["id","wav"],"drums":["track","asset","time","velocity","mute","guide","pan","kind"]}
    o={k:[{key:row.get(key) for key in fields[k]} for row in m.get(k,[])] for k in fields}
    o.update(automation=[i for i in m.get("automation",[]) if i.get("param") not in ("alpha","history")],bpm=m["bpm"],duration=m["duration"])
    def normalize(v):
        if isinstance(v,dict):return {k:normalize(n) for k,n in sorted(v.items())}
        if isinstance(v,list):return [normalize(n) for n in v]
        return int(v) if isinstance(v,float) and v.is_integer() else v
    return hashlib.sha256(mmake.encode(normalize(o))).hexdigest()

def master_mix(model,folder):
    lock=model.get("regionLock")
    if not lock:return mix(model,folder)
    # A take locks the *previous* master outside the edit. Subsequent overdubs
    # sit on top of that mix, even when they are muted or their gain changes.
    base=model
    layers=set(lock.get("overdubs",[]))
    if layers:
        if any(t.get("solo") and t["id"] in layers for t in model["tracks"]):
            return mix(model,folder)
        base={**model,"tracks":[t for t in model["tracks"] if t["id"] not in layers]}
        ids=set(lock["originalAssets"])
        base["assets"]=[a for a in model["assets"] if a["id"] in ids]
        for key in ("clips","drums","automation"):
            base[key]=[r for r in model.get(key,[]) if r["track"] not in layers]
    if lock.get("signature")==signature(base):
        x=mix(model,folder,exclude=layers)
        ref=next(a for a in model["assets"] if a["id"]==lock["master"])
        bed=read(mmake.media_path(folder,ref["wav"]))
        if len(bed)!=len(x):raise ValueError(tr("固定したマスターの長さが合いません"))
        left,right=frame(lock["start"]),frame(lock["end"])
        x[:left]=bed[:left];x[right:]=bed[right:]
        if layers and not any(t.get("solo") for t in base["tracks"]):
            for t in model["tracks"]:
                if t["id"] in layers and not t.get("mute"):x+=render_track(model,folder,t)
        return x
    return mix(model,folder)

def render(model,folder,dest=None):
    dst=Path(dest).resolve() if dest else mmake.media_path(folder,model["master"])
    x=master_mix(model,folder)
    model["peak"]=float(np.max(abs(x)))
    if dest is None:model["rate"]=SR
    return write(dst,x)

def trim_peak(model):
    """Lower every fader when the last render came close to clipping. Returns the change in dB, if any."""
    if model.get("peak",0)<=.94:return None
    trim=20*math.log10(.92/model["peak"])
    for track in model["tracks"]:track["gain"]+=trim
    return trim
