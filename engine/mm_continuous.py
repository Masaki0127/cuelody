"""One growing ACE prompt history, one 25 Hz music sequence and one stereo render."""
from __future__ import annotations
from i18n import tr
from copy import deepcopy
from collections import deque
import math
from pathlib import Path
import shutil
import tempfile

import mm_windows
from mm_util import ACE_MODEL,ace_running,sha

RATE = 25
def slot(seconds):
    return int(math.floor(seconds*RATE+.5))

def blueprint(plan,rows):
    from mm_plan import blueprint as build
    return build(plan,rows)


def request(design):
    from mm_plan import request as make_request
    return make_request(design)


def curve(weights):
    """Step changes at token times, with no linear ramp across the preceding section."""
    points=[dict(time=0.,value=weights[0])]
    for i,v in enumerate(weights[1:],1):
        if v!=weights[i-1]:
            points.extend([dict(time=round(i/RATE-.001,6),value=weights[i-1]),dict(time=i/RATE,value=v)])
    if weights[-1]:
        points.append(dict(time=round(len(weights)/RATE-.001,6),value=weights[-1]))
    points.append(dict(time=len(weights)/RATE,value=0.))
    return dict(track="main",param="alpha",points=points)


def run_gpu(mgr,stage,phases=("ar","dit")):
    import common,mm_bridge
    if mgr.ready.get("owner")=="external":
        raise RuntimeError(tr("別のACEサービスが稼働中です。手動生成を終えてサービスを停止してから再試行してください"))
    mgr.stop(tr("ACE の処理を切り替えます"))
    guard=common.lock("ace")
    if not guard:
        raise RuntimeError(tr("別のACE処理が進行中です"))
    with guard:
        if ace_running():
            raise RuntimeError(tr("別のACEサービスを停止してから再試行してください"))
        messages=deque(maxlen=1)
        def poll():
            if messages:
                mgr.stage(messages.popleft())
            else:
                common.check_cancel(mgr.j)
        for phase in phases:
            poll()
            mm_bridge.worker(phase,stage,{},messages.append,poll=poll)


def read_render(folder,req,*,gain=None):
    import mmake,numpy as np
    codes=mmake.read_codes(folder/"codes.json")
    result=mmake.read_json(folder/"result.json")
    data=np.fromfile(folder/"render.f32","<f4").reshape(-1,2)
    resume=req.get("resumeAt",0)
    n=req["length"]
    if "ending" in req:
        end=req["ending"]
        trace=mmake.read_json(folder/"ar-trace.json")
        n=trace["actualFrames"]
        if (not end["minFrames"]<=n<=end["maxFrames"] or n<=resume
                or trace["endReason"] not in ("stop","length")
                or trace["endReason"]=="length" and n!=end["maxFrames"]
                or codes[:resume]!=req["past"]):
            raise ValueError(tr("終止位置、終了理由または保持した演奏が一致しません"))
        starts=[s["index"] for s in req["schedule"] if s["index"]>resume]
        if trace["prefixTokens"]!=[resume,*starts] or trace["correctedTokens"]!=sum(
                v>0 for v in req["weights"][resume:min(n+1,end["maxFrames"])]):
            raise ValueError(tr("演奏の補正回数または参照履歴が設計と一致しません"))
    if (len(codes)!=n or len(data)!=len(codes)*1920 or not np.isfinite(data).all()
            or result["condition"]["caption"]!=req["dit"]
            or result.get("ditSchedule")!=req["ditSchedule"]):
        raise ValueError(tr("演奏の長さまたは音声化指示が設計と一致しません"))
    actual=result.get("windows",[])
    expected=list(mm_windows.windows(len(codes),req["ditSchedule"],resume))
    if [(w["start"],w["end"],w["locked"],w["redo"]) for w in actual]!=[
            (w["start"],w["end"],w["overlap"]-w["redo"],w["redo"]) for w in expected]:
        raise ValueError(tr("音声化の窓と重複が設計と一致しません"))
    if gain is None:gain=min(1.,.94/max(float(np.max(np.abs(data))),1e-8))
    data[resume*1920:]*=gain
    return data,gain,result


def voice_standard(mgr,m,folder,audio,item,latent_path=None):
    """Keep native ACE score and performance when only the audio prompt differs."""
    import mmake,mm_render
    a=m["assets"][0]
    path=folder/a["tokens"]
    n=len(mmake.read_codes(path))
    req=dict(length=n,ar=item["ar"],dit=item["dit"],seed=a["seed"],bpm=m["bpm"],
             key=m["key"],meter=m["meter"],duration=n/RATE,ditSchedule=[dict(index=0,dit=item["dit"])])
    with tempfile.TemporaryDirectory(prefix="mm-voice-") as temp:
        stage=Path(temp)
        shutil.copyfile(path,stage/"codes.json")
        if latent_path:req["retainLatent"]=True
        mmake.write_json(stage/"request.json",req)
        run_gpu(mgr,stage,("dit",))
        data,gain,result=read_render(stage,req)
        if latent_path:shutil.copyfile(stage/"latent.npy",latent_path)
    a.update(prompt=item["ar"],dit=item["dit"],ditSchedule=req["ditSchedule"],
             windows=result["windows"],condition=result["condition"],duration=n/RATE,gainRatio=gain)
    m["duration"]=n/RATE
    m["clips"][0].update(end=n/RATE,out=n/RATE)
    m["prompts"][0]["end"]=n/RATE
    mm_render.write(audio,data)
    for rel in (a["wav"],m["master"]):shutil.copyfile(audio,folder/rel)


def balance(tracks,levels):
    """Reduce large inter-stem level differences with editable faders only."""
    from statistics import median
    if len(levels)<2:return
    center=median(levels.values())
    for t in tracks:
        if t["id"] in levels:
            diff=center-levels[t["id"]]
            t["gain"]=math.copysign(min(6.,max(0.,abs(diff)-2.)),diff)


def render_stems(m,folder,design,render_run,notify,*,endings=None):
    """Append only the performances in this design. Leave the other tracks untouched."""
    import mmake,mm_render,mm_plan,mm_ending
    p=design["plan"]
    (folder/"tokens").mkdir(exist_ok=True)
    levels={}
    for inst in p["tracks"]:
        energy=0.
        samples=0
        track=inst["id"]
        m["tracks"].append(dict(id=track,name=inst["name"],kind="audio",gain=0,mute=False,solo=False,
                                instrument=inst["name"]))
        weights=[0.]*slot(p["duration"])
        for run in design["runs"]:
            if run["track"]!=track:continue
            aid=run["asset"]
            stage=folder/aid
            stage.mkdir()
            req=mm_plan.request(design,run)
            if endings is not None and run["last"]==len(weights):
                mm_ending.prepare_run(p,run,req)
            mmake.write_json(stage/"request.json",req)
            notify((tr("合奏") if inst["name"]==mm_plan.MIX else inst["name"])+tr(" の演奏を生成中"))
            render_run(stage)
            data,gain,result=read_render(stage,req)
            energy+=float((data*data).sum(dtype="float64"))
            samples+=data.size
            trace=mmake.read_json(stage/"ar-trace.json")
            if "ending" in req:
                endings[aid]=mm_ending.Stream(req,stage/"latent.npy",trace["endReason"],gain)
            elif (trace["correctedTokens"]!=sum(w>0 for w in req["weights"])
                    or trace["prefixTokens"]!=[r["index"] for r in req["schedule"]]):
                raise ValueError(tr("演奏の補正回数または参照履歴が設計と一致しません"))
            weights[run["first"]:run["last"]]=req["weights"]
            rel=f"audio/stems/{aid}.wav"
            tokens=f"tokens/{aid}.json"
            mm_render.write(folder/rel,data)
            shutil.copyfile(stage/"codes.json",folder/tokens)
            meta={k:req[k] for k in ("seed","ditSeed","dit","schedule","ditSchedule","score")}
            m["assets"].append(dict(**meta,id=aid,duration=len(data)/48000,wav=rel,tokens=tokens,
                **ACE_MODEL,prompt=req["ar"],condition=result["condition"],
                settings=result["options"],windows=result["windows"]))
            m["clips"].append(dict(id="clip-"+aid,track=track,asset=aid,active=True,gain=0,
                start=run["items"][0]["start"],end=run["items"][-1]["end"],locked=False,
                fadeIn=.005 if run["first"] else 0,fadeOut=.01 if run["last"]<len(weights) else 0,
                **{"in":0,"out":req["duration"]}))
            m["history"].append(dict(**meta,action="continuous",track=track,asset=aid,gainRatio=gain,
                                     tokenCount=len(data)//1920,**trace))
        if samples and energy/samples>1e-6:
            levels[track]=10*math.log10(energy/samples)
        m["automation"].append(dict(curve(weights),track=track))
    return levels


def generate(mgr,design,audio,project,ffmpeg=None):
    import mmake,mm_render,mm_plan,performance,mm_ending
    p=design["plan"]
    m=mmake.base(p["title"],p["duration"],p["bpm"],p["meter"],p["key"],p["mode"])
    m.update(plan=deepcopy(p),sections=deepcopy(design["sections"]),prompts=deepcopy(design["prompts"]))
    with tempfile.TemporaryDirectory(prefix="mm-continuous-") as td:
        folder=Path(td)
        endings={} if mm_ending.enabled(p) else None
        levels=render_stems(m,folder,design,lambda stage:run_gpu(mgr,stage),mgr.stage,endings=endings)
        balance(m["tracks"],levels)
        if p["drumMode"]=="hits":
            m["tracks"].append(dict(id="drums",name="ドラム",kind="drums",gain=-5,mute=False,solo=False))
            kit=next((item for item in p["instructions"] if item["section"]==-1),None)
            if kit:
                path=folder/"kit.wav"
                from production import session_path
                result=mgr.generate(dict(output=str(path),seed=mm_plan.seed_for(p["seed"],"kit"),
                    duration=12,bpm=p["bpm"],meter=p["meter"],keyscale=p["key"],performance=True,
                    prompt=kit["ar"],plan_caption=kit["dit"]))
                asset=mmake.add_session(m,folder,path,session_path(result),"kit")
                m["plan"]["assemblyWarnings"]=performance.cut_kit(m,folder,asset,ffmpeg)
                for row in m["sections"]:performance.hits(m,row)
                m["drums"].sort(key=lambda h:h["time"])
        mgr.stage(tr("ミックスとプロジェクトの保存"))
        master=(mm_ending.finish(m,folder,mgr,endings) if endings is not None else mm_render.render(m,folder))
        if endings is None and mm_render.trim_peak(m):
            master=mm_render.render(m,folder)
        m["plan"]["generationMasterHash"]=sha(master)
        mmake.save(m,folder,project)
        shutil.copyfile(master,audio)
        return m
