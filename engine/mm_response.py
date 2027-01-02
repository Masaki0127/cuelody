"""Continue a quoted phrase from its *placed* token history in the production queue."""
from __future__ import annotations
from i18n import tr
from collections import deque
from pathlib import Path
import math
import shutil
import tempfile

import common
import mmake
import mm_bridge
import mm_takes


def pending(model):
    return [s for s in model["sections"] if s.get("variation_of") and s.get("quote_bars")
            and s.get("history",4) and s.get("material") and s.get("responseStart",s["end"])<s["end"]-.07999]


def continue_phrase(model,folder,section,run):
    """Keep the independent answer as A. Select an answer using the actual preceding bars as B."""
    asset=next(a for a in model["assets"] if a["id"]==section["material"])
    req=mm_takes.prepare(model,folder,dict(start=section["responseStart"],end=section["end"],
        track="keys",method="ar",ar=asset["prompt"],dit=asset["dit"],seed=asset["seed"],
        history=section.get("history",4),fade=.055))
    if not req["past"]:
        raise ValueError(tr("主題に対応する音楽トークンがありません"))
    with tempfile.TemporaryDirectory(prefix="mm-response-") as temp:
        stage=Path(temp)
        mmake.write_json(stage/"request.json",req)
        for phase in ("ar","dit"):
            run(phase,stage)
        result=mm_takes.accept(model,folder,req,stage)
    # The first mix is still being built. Effects are free to decay past the phrase.
    result.pop("regionLock",None)
    row=next(s for s in result["sections"] if s["id"]==section["id"])
    event=result["history"][-1]
    if "responseAt" in row:
        row["independentResponseAt"]=row.pop("responseAt")
    row.update(responseAsset=event["asset"],responseHistoryTokens=event["contextTokens"],
               responseTake=event["take"])
    event["section"]=row["id"]
    event["purpose"]="theme-response"
    for item in result["clips"]:
        if item.get("asset")==event["asset"]:
            item["section"]=row["id"]
    model.clear()
    model.update(result)


def ending_answer(model,folder,section,run):
    """Generate only the final reply. Keep the placed quotation and take A intact."""
    import mm_continuous,mm_ending,mm_render
    start=section["responseStart"]
    source=section["material"]
    asset=next(a for a in model["assets"] if a["id"]==source)
    clip=next(c for c in model["clips"] if c["asset"]==source and c.get("active",True))
    prompt=next(p for p in model["prompts"] if p.get("asset")==source and p.get("active",True))
    q=mm_takes.prepare(model,folder,dict(start=start,end=section["end"],track="keys",method="ar",
        ar=asset["prompt"],dit=asset["dit"],seed=asset["seed"],history=section.get("history",4)))
    if not q["past"]:raise ValueError(tr("主題に対応する音楽トークンがありません"))
    # Take A and the drum grid still occupy the requested length.
    limits=mm_ending.bounds(model["plan"],start,score=True)
    limits["minFrames"]=max(2,math.ceil((section["end"]-start)*25-1e-7))
    limits["maxFrames"]=math.floor(limits["maxFrames"]-start*25+1e-7)
    limits["branch"]=max(0,2*math.ceil((limits["branch"]-start*25)/2))
    if limits["maxFrames"]<limits["minFrames"]:
        raise ValueError(tr("主題の応答を生成できる長さがありません"))
    req={k:q[k] for k in ("bpm","key","meter","duration","length","seed","ditSeed","ar","dit","score")}
    req.update(arContext=q["past"],past=[],weights=[0.]*q["length"],ending=limits,retainLatent=True,
               schedule=[dict(index=0,ar=q["ar"])],ditSchedule=[dict(index=0,dit=q["dit"])])
    aid=source+"-answer"
    stage=folder/aid
    stage.mkdir()
    mmake.write_json(stage/"request.json",req)
    for phase in ("ar","dit"):run(phase,stage)
    data,gain,result=mm_continuous.read_render(stage,req)
    reason=mmake.read_json(stage/"ar-trace.json")["endReason"]
    seconds=len(data)/mm_render.SR
    wav,tokens=f"audio/stems/{aid}.wav",f"tokens/{aid}.json"
    mm_render.write(folder/wav,data)
    shutil.copyfile(stage/"codes.json",folder/tokens)
    meta={k:req[k] for k in ("seed","ditSeed","dit","schedule","ditSchedule","score")}
    model["assets"].append(dict(**meta,id=aid,wav=wav,tokens=tokens,duration=seconds,prompt=q["ar"],
        model=asset["model"],version=asset["version"],windows=result["windows"],condition=result["condition"],
        settings=result["options"]))
    for row,key in ((clip,"clips"),(prompt,"prompts")):
        row.update(takeGroup=aid,take="A",active=False)
        later=dict(row,id=row["id"]+"-b",take="B",active=True,asset=aid,start=start,end=start+seconds)
        if key=="clips":
            later.update(gain=0,fadeOut=0,stretch=1,**{"in":0,"out":seconds})
        model[key].append(later)
    if "responseAt" in section:
        section["independentResponseAt"]=section.pop("responseAt")
    section.update(responseAsset=aid,responseHistoryTokens=len(q["past"]),responseTake="B")
    model["history"].append(dict(action="regenerate",purpose="theme-response",asset=aid,track="keys",
        takeGroup=aid,take="B",start=start,end=start+seconds,section=section["id"],seed=q["seed"],method="ar",
        contextTokens=len(q["past"]),reference=q["context"],gainRatio=gain,ar=q["ar"],dit=q["dit"]))
    return aid,mm_ending.Stream(req,stage/"latent.npy",reason,gain)


def refine(mgr,model,folder,errors,endings=None):
    """The caller already owns the manager lock. Never stop an external ACE instance."""
    sections=pending(model)
    if not sections or errors:
        return
    if mgr.ready.get("owner")=="external":
        errors.append(tr("外部ACEが稼働中のため主題の応答は独立テイクのみです。停止後に応答を再生成してください"))
        return
    mgr.stop(tr("主題のトークン履歴を参照して応答を作成"))
    guard=common.lock("ace")
    if not guard:
        errors.append(tr("ACEが使用中です。独立テイクを保存しました。主題の応答を再生成してください"))
        return
    with guard:
        for section in sections:
            name=section["name"]
            mgr.stage(tr("主題の応答　{0}（参照 {1} 小節）", name, section.get('history', 4)))
            messages=deque()
            def poll():
                if messages:
                    mgr.stage(tr("応答 {0} · {1}", name, messages.popleft()))
                else:
                    common.check_cancel(mgr.j)
            def run(phase,stage):
                mm_bridge.worker(phase,stage,{},messages.append,poll=poll)
            try:
                current=next(s for s in model["sections"] if s["id"]==section["id"])
                if endings is not None and current is model["sections"][-1]:
                    aid,stream=ending_answer(model,folder,current,run)
                    endings[aid]=stream
                else:
                    continue_phrase(model,folder,current,run)
            except (ValueError,RuntimeError,TimeoutError) as exc:
                errors.append(tr("{0}　履歴付き応答を作成できず独立テイクを保持しました。{1}", name, str(exc)[:280]))
