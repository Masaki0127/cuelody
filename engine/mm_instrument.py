"""Plan one overdub from the live project, independent of the original production jobs."""
from __future__ import annotations
from i18n import tr

from copy import deepcopy
from itertools import groupby
import math
from pathlib import Path
import shutil
import tempfile
import uuid

import numpy as np

import mmake
import mm_continuous
import mm_plan
import mm_render
import song_form
from mm_continuous import slot
from mm_util import bar_seconds,sha


def layout(m,start,end):
    """Intersect the editable structure with the requested span, including unlabelled time."""
    cursor=start
    for row in sorted(m.get("sections",[]),key=lambda r:r["start"]):
        a,b=max(start,row["start"]),min(end,row["end"])
        if a>=b:continue
        if a<cursor-1e-6:raise ValueError(tr("曲の構成が重なっています。重なりを解消してください"))
        if slot(a)>slot(cursor):
            yield cursor,a,{}
        else:a=cursor
        if slot(b)<=slot(a):raise ValueError(tr("曲の構成に短すぎる部分があります。切り替え位置を確認してください"))
        yield a,b,row
        cursor=b
    if slot(cursor)<slot(end):yield cursor,end,{}


def prepare(m, instrument, *, review=False):
    """No regeneration of the current mix, no replay of old part instructions or drafts."""
    mmake.check_model(m)
    if not isinstance(instrument,dict) or set(instrument)-{"name","cue","seed","range","parts","instructions"}-mm_plan.FIELDS:
        raise ValueError(tr("追加する楽器の指定を確認してください"))
    if not review and len(m["tracks"])>=32:raise ValueError(tr("楽器は合計32トラックまでです"))
    name=song_form.one_line(instrument.get("name"),64,tr("楽器名"))
    if name==mm_plan.MIX:raise ValueError(tr("「合奏」以外の楽器名を指定してください"))
    if not review and any(t["name"].strip().casefold()==name.casefold() for t in m["tracks"]):
        raise ValueError(tr("同じ楽器名があります。別の名前を指定してください"))
    cue=mm_plan.text(instrument.get("cue",""),tr("楽器の指示"))
    seed=instrument.get("seed",0)
    if type(seed) is not int or not 0<=seed<=2147483647:raise ValueError(tr("シードを確認してください"))
    span=instrument.get("range",{})
    if not isinstance(span,dict) or set(span)-{"start","end"}:raise ValueError(tr("追加する演奏の範囲が不正です"))
    start,end=span.get("start",0),span.get("end",m["duration"])
    if not (mmake.number(start) and mmake.number(end) and 0<=start<end<=m["duration"]+1e-6
            and .08-1e-6<=end-start<=600.000001):
        raise ValueError(tr("追加する演奏は曲の中で0.08〜600秒の範囲を選んでください"))
    end=min(end,m["duration"])
    if m["duration"]>1200:raise ValueError(tr("20分以内の曲を選んでください"))
    if not 1<=m["bpm"]<=300:raise ValueError(tr("楽曲設定のテンポを1〜300 BPMにしてください"))
    meter=m["meter"]
    bar=bar_seconds(meter,m["bpm"])
    key=song_form.key_names(m["key"])[1] if m.get("key") else "C major"
    old=m.get("plan",{})
    parts=instrument.get("parts",{})
    if not isinstance(parts,dict):raise ValueError(tr("楽器の指示は曲の構成の ID ごとに指定してください"))
    rows=[]
    for i,(a,b,section) in enumerate(layout(m,start,end)):
        sid=section.get("id")
        part=deepcopy(parts.get(sid,{}))
        if not isinstance(part,dict) or set(part)-mm_plan.FIELDS-{"cue","rest"}:
            raise ValueError(tr("楽器の指示を確認してください"))
        mm_plan.validate_cell(part)
        if part.get("rest") and any(part.get(k) for k in ("ar","dit","cue")):
            raise ValueError(tr("休止する箇所に演奏の指示は指定できません"))
        label=section.get("name") or (tr("全曲") if a==0 and b==m["duration"] else tr("{0}〜{1}秒", f'{a:g}', f'{b:g}'))
        rows.append(dict(id=sid or f"gap-{i}",name=label,start=a,end=b,bars=round((b-a)/bar,5),
                         cue=section.get("cue",""),harmony=section.get("harmony",""),
                         targetSeconds=a,targetToken=slot(a),parts={name:part},alpha=1 if i else 0,lead_bars=0))
    if set(parts)-{s["id"] for s in rows}:raise ValueError(tr("対象範囲の外に楽器の指示があります"))
    if len(rows)>64:raise ValueError(tr("一度に64行まで選択できます"))
    # Re-entering after a rest starts a separate ACE run of at least two tokens.
    if rows:rows[-1]["end"]=end
    playing=False
    for rest,group in groupby(rows,key=lambda r:bool(r["parts"][name].get("rest"))):
        if rest:continue
        playing=True
        run=list(group)
        if not 2<=slot(run[-1]["end"])-run[0]["targetToken"]<=15000:
            raise ValueError(tr("休止の前後にはそれぞれ0.08秒以上の演奏が必要です"))
    if not playing:raise ValueError(tr("演奏する部分を1つ以上選んでください"))
    bpm=m["bpm"]
    plan=dict(harmony=old.get("harmony",""),tracks=[dict(name=name,cue=cue)],bar=bar,seed=seed,
              bpm=int(bpm) if bpm%1==0 else bpm,meter=meter,key=key,duration=m["duration"],drumMode="ace")
    opts={k:v for k,v in instrument.items() if k in mm_plan.FIELDS or k=="instructions"}
    return dict(opts,composition_mode="arrangement",plan=plan,isolated=True,prompt=cue or name,
                structure=rows,seed=seed,bpm=plan["bpm"],meter=meter,keyscale=key,duration=max(.08,end-start))


def initial_gain(bed,part):
    """Leave all existing faders at their current values. Reduce only the new track."""
    gain=1.
    for i in range(0,len(part),mm_render.SR*2):
        x=part[i:i+mm_render.SR*2]
        y=bed[i:i+len(x)]
        mask=np.abs(x)>1e-6
        if mask.any():
            available=(.999-np.sign(x[mask])*y[mask])/np.abs(x[mask])
            gain=min(gain,float(available.min()))
    # A hot master may already be at full scale. Keep the new part audible and report overloads.
    return 20*math.log10(max(.125,gain)) if gain<1 else 0.


def add(m,folder,instrument,run,notify,check):
    """Stage the new track and master, then publish together only after successful inference."""
    options=prepare(m,instrument)
    plan=options["plan"]
    plan["instructions"]=mm_plan.resolve(options,lambda path:run("describe",path))
    design=mm_plan.blueprint(plan,options["structure"],prefix="add-"+uuid.uuid4().hex[:12]+"-")
    track=plan["tracks"][0]
    result=deepcopy(m)
    result["mode"]="arrangement"
    result["plan"].setdefault("tracks",[]).append(track)
    result["prompts"].extend(design["prompts"])
    start,end=design["sections"][0]["start"],design["sections"][-1]["end"]
    with tempfile.TemporaryDirectory(prefix="mm-instrument-",dir=folder) as temp:
        stage=Path(temp)
        def render_run(path):
            for phase in ("ar","dit"):
                check()
                run(phase,path)
        mm_continuous.render_stems(result,stage,design,render_run,notify)
        check()
        added=result["tracks"][-1]
        added["overdub"]=True
        if lock:=result.get("regionLock"):
            lock.setdefault("originalAssets",[a["id"] for a in m["assets"]])
            lock.setdefault("overdubs",[]).append(added["id"])
        result["history"].append(dict(action="add_track",track=track["id"],instrument=track["name"],
            cue=track["cue"],start=start,end=end,seed=plan["seed"],instructions=plan["instructions"],
            parts=deepcopy(instrument.get("parts",{}))))
        mmake.check_model(result)
        notify(tr("追加した楽器の音量を調整中"))
        bed=mm_render.master_mix(m,folder)
        part=mm_render.render_track(result,stage,added)
        added["gain"]=initial_gain(bed,part)
        if not any(t.get("solo") for t in m["tracks"]):
            part*=mm_render.amp(added["gain"])
            bed+=part
        del part
        result["peak"]=float(np.max(np.abs(bed)))
        result["rate"]=mm_render.SR
        master=mm_render.write(stage/"mix.wav",bed)
        result["_rendered"]=mm_render.signature(result)
        result["_renderedHash"]=sha(master)
        created=[]
        try:
            for asset in result["assets"][len(m["assets"]):]:
                for key,suffix in (("wav",".wav"),("tokens",".json")):
                    check()
                    dest=mmake.media_path(folder,asset[key],suffix)
                    dest.parent.mkdir(exist_ok=True,parents=True)
                    with (stage/asset[key]).open("rb") as src,dest.open("xb") as dst:
                        created.append(dest)
                        shutil.copyfileobj(src,dst)
            check()
            master.replace(mmake.media_path(folder,m["master"]))
        except BaseException:
            for dest in created:dest.unlink(missing_ok=True)
            raise
    return result
