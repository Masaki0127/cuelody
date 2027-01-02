"""Turn a selected region into reversible takes. No inference runs on import."""
from __future__ import annotations
from i18n import tr
from copy import deepcopy
import time, math, uuid, hashlib
import numpy as np
import mmake
import mm_windows
import song_form
from mmake import require
from mm_util import ACE_MODEL,bar_seconds,sha
from mm_render import SR,frame,render_track,curve_value,_curves,fade,fit,write,read,signature,mix

def _id():return uuid.uuid4().hex[:15]
def active(e):return e.get("active",True) and not e.get("mute",False)
def within(e,start,end):return e["start"]<end-1e-7 and e["end"]>start+1e-7
def _source(c,t):return c["in"]+(c["out"]-c["in"])*(t-c["start"])/(c["end"]-c["start"])
def trim(c,start,end):
    row=dict(c,id=_id(),start=start,end=end)
    if "in" in c:
        row.update({"in":max(c["in"],_source(c,start)),"out":min(c["out"],_source(c,end))})
        if start>c["start"]+.00001:row["fadeIn"]=0
        if end<c["end"]-.00001:row["fadeOut"]=0
    return row

def _code_slice(folder,a,c,t0,t1):
    codes=mmake.read_codes(mmake.media_path(folder,a["tokens"],".json"))
    rate=25*a.get("tokenDuration",a["duration"])/a["duration"]
    i=max(0,round(_source(c,t0)*rate))
    stop=_source(c,t1)*rate
    return codes,i,stop

def selected_codes(m,folder,track,start,end,strict=True,*,prefix=False):
    assets={a["id"]:a for a in m["assets"]};parts=[];rows=[];last=start
    for c in sorted(m["clips"],key=lambda row:row["start"]):
        if not active(c) or c["track"]!=track or not within(c,start,end):continue
        a=assets[c["asset"]]
        if strict:
            require(a.get("tokens"),tr("元の音楽トークンがありません。音声化のみは選べません。"))
            require(c["start"]<=last+.0001,tr("トークンのない隙間を含む範囲です"))
        elif c["start"]>last+.04:
            parts=[];rows=[]
        if not a.get("tokens"):
            parts=[];rows=[];last=c["end"];continue
        t0=max(start,c["start"],last); t1=min(end,c["end"])
        if t0>=t1:continue
        codes,i,stop=_code_slice(folder,a,c,t0,t1)
        j=min(len(codes),round(stop))
        if strict:require((j>i or prefix and round(stop)==i) and stop<=len(codes)+1,tr("トークンのない区間があります"))
        if j>i:
            parts.extend(codes[i:j])
            rows.append(dict(asset=a["id"],begin=i,end=j,fromTime=t0,toTime=t1))
        last=t1
    if strict:require(last>=end-.0001 and (parts or prefix),tr("対象全体の音楽トークンが必要です"))
    elif last<end-.04:return [],[]
    return parts,rows

def _covers(clips,start,end):
    cursor=start
    for c in clips:
        if c["start"]>cursor+.0001:break
        cursor=max(cursor,c["end"])
        if cursor>=end-.0001:return True
    return False

def score_source(m,folder,track,start,end):
    """Find one intact score, including split clips or an unselected take.

    The performance prefix always comes from the *current* take on the track.
    """
    groups={}
    for c in sorted(m["clips"],key=lambda c:c["start"]):
        if c["track"]==track and within(c,start,end):
            groups.setdefault(c["asset"],[]).append(c)
    reason=tr("選択範囲全体に対応する楽譜と演奏トークンがありません。")
    candidates=[a for a in reversed(m["assets"]) if a["id"] in groups and a.get("score") and a.get("tokens")]
    candidates.sort(key=lambda a:not any(active(c) for c in groups[a["id"]]))
    for a in candidates:
        clips=groups[a["id"]]
        if not _covers(clips,start,end):continue
        origin=a.get("scoreStart",0)
        if not mmake.number(origin) or not _covers(
                (c for c in clips if abs(c["start"]-origin-c["in"])<=.0001
                 and abs(c["end"]-origin-c["out"])<=.0001),start,end):
            reason=tr("移動・複製・伸縮した演奏は楽譜と位置が合いません。")
            continue
        try:header=song_form.read_score(a["score"],header_only=True)
        except ValueError:
            reason=tr("元の楽譜の先頭を読み取れません。")
            continue
        if header["bpm"]!=m["bpm"] or header["meter"]!=m["meter"]:
            reason=tr("曲のテンポまたは拍子が楽譜の先頭と異なります。")
            continue
        try:
            prefix,_=selected_codes(m,folder,track,0,start,prefix=True)
        except ValueError:
            return None,tr("曲の頭から選択範囲までの演奏トークンが途切れています。")
        condition=a.get("condition") or {}
        settings=a.get("settings") or {}
        duration=next(d for d in (a.get("scoreDuration"),condition.get("duration_seconds"),
                      settings.get("duration"),a["duration"]) if mmake.number(d) and d>0)
        key=condition.get("keyscale") or settings.get("keyscale") or header["keyscale"]
        return dict(score=a["score"],planDuration=duration,key=key,prefix=prefix),""
    return None,reason

def _position(rows,sec):
    # Preserve the actual token positions of stretched clips.
    return sum(max(0,min(s["end"]-s["begin"],round((s["end"]-s["begin"])*
               (sec-s["fromTime"])/(s["toTime"]-s["fromTime"])))) for s in rows)

def _prompt_at(prompts,sec):
    return next((p for p in reversed(prompts) if p["start"]<=sec<p["end"]),{})

def _tones(rows,prompts,fallback):
    """Committed DiT captions only. Drafts never change the sound outside the edit."""
    beginning,stop=rows[0]["fromTime"],rows[-1]["toTime"]
    points=sorted({beginning,*[p["start"] for p in prompts if beginning<p["start"]<stop]})
    audio=[]
    length=sum(r["end"]-r["begin"] for r in rows)
    for point in points:
        ix=_position(rows,point)
        if ix>=length:break
        tone=_prompt_at(prompts,point+.000001).get("dit") or fallback
        if audio and audio[-1]["index"]==ix:audio.pop()
        if not audio or audio[-1]["dit"]!=tone:
            audio.append(dict(index=ix,dit=tone))
    return audio

def following_codes(m,folder,track,start,limit=mm_windows.CONTEXT):
    """Read at most one DiT overlap. Stop at the first gap or unvoiced source."""
    assets={a["id"]:a for a in m["assets"]}
    parts=[];rows=[];last=start
    for c in sorted(m["clips"],key=lambda c:c["start"]):
        if len(parts)>=limit:break
        if not active(c) or c["track"]!=track or c["end"]<=last+1e-7:continue
        a=assets[c["asset"]]
        if c["start"]>last+.0001 or not a.get("tokens"):break
        t0=max(last,c["start"])
        codes,i,stop=_code_slice(folder,a,c,t0,c["end"])
        j=min(round(stop),len(codes),i+limit-len(parts))
        if j>i:
            parts.extend(codes[i:j])
            t1=t0+(c["end"]-t0)*(j-i)/(round(stop)-i)
            rows.append(dict(asset=a["id"],begin=i,end=j,fromTime=t0,toTime=t1))
        if j<round(stop):break
        last=c["end"]
    if not parts:return [],[]
    prompts=[p for p in m["prompts"] if p["track"]==track and active(p)]
    first=assets[rows[0]["asset"]]
    return parts,_tones(rows,prompts,first.get("dit") or first.get("prompt"))

COVERS=("cover","cover_style")
STYLED=("style","cover_style")

def style_source(path,folder):
    """Snapshot continuous passages of the selected takes, in the original token clock."""
    if path.suffix.lower()==".json":
        return [dict(name="",start=0,codes=mmake.read_codes(path))]
    require(path.suffix.lower()==".aim",tr("参照には .aim または 25 Hz のトークン JSON を指定してください"))
    model=mmake.open_project(path,folder)
    assets={a["id"]:a for a in model["assets"]}
    parts=[]
    total=0
    for track in model["tracks"]:
        if track.get("kind")=="drums":continue
        last=None
        for clip in sorted((c for c in model["clips"] if c["track"]==track["id"] and active(c)),
                           key=lambda c:c["start"]):
            asset=assets[clip["asset"]]
            if not asset.get("tokens"):
                last=None
                continue
            start=clip["start"]
            codes,i,stop=_code_slice(folder,asset,clip,start,clip["end"])
            values=codes[i:round(stop)]
            if not values:continue
            total+=len(values)
            require(total<=1500000,tr("参照する曲が長すぎます。短い範囲を選んでください。"))
            if last is None or abs(last-start)>.0001:
                parts.append(dict(name=str(track.get("name") or track["id"]),start=start,codes=[]))
            parts[-1]["codes"].extend(values)
            last=clip["end"] if abs(clip["end"]-start-len(values)/25)<.04 else None
    require(parts,tr("参照範囲に演奏がありません"))
    return parts

def cover_request(req,style=None):
    """AR starts at frame zero. Later changes and contrast stay on the selection's clock."""
    require(req["score"] and "planDuration" in req,tr("カバーに使える楽譜が必要です"))
    offset=round(req["start"]*25)
    stop=offset+req["length"]
    require(stop<=15000,tr("曲の頭から選択範囲の終わりまでを600秒以内にしてください"))
    ar={k:req[k] for k in ("ar","seed","bpm","meter","key","score","planDuration","previous")}
    schedule=[dict(row,index=row["index"]+offset if i else 0) for i,row in enumerate(req["schedule"])]
    ar.update(past=[],length=stop,duration=stop/25,schedule=schedule,weights=[0.]*offset+req["weights"])
    if style is not None:ar["styleCodes"]=style
    return ar

def cover_codes(req,fresh):
    """Only the new selection enters DiT. Its lead-in still comes from the active take."""
    n=req["length"]
    require(len(fresh)==round(req["start"]*25)+n,tr("カバーの演奏が不足しています"))
    return req["past"]+fresh[-n:]

def prepare(m,folder,q,*,include_following=False):
    mmake.check_model(m)
    start,end,track,method=q["start"],q["end"],q["track"],q["method"]
    require(method in ("ar","dit"),tr("再生成方法を確認してください"))
    require("keep_score" not in q or type(q["keep_score"]) is bool,tr("keep_score は真偽値です"))
    require(not q.get("keep_score") or method=="ar",tr("楽譜は「演奏から再生成」で使用できます。"))
    strategy=q.get("strategy")
    keep_score=q.get("keep_score")
    if "strategy" in q:
        require(method=="ar" and strategy in (*COVERS,"score","free","style"),tr("再生成方法を確認してください"))
        uses_score=strategy in (*COVERS,"score")
        require(keep_score is None or keep_score==uses_score,tr("再生成方法を確認してください"))
        keep_score=uses_score
    require(("style" in q)==(strategy in STYLED),tr("スタイル参照の設定を確認してください。"))
    if strategy in STYLED:
        style=q["style"]
        require(isinstance(style,dict) and mmake.number(style.get("start")) and style["start"]>=0 and
                isinstance(style.get("codes"),list) and 1<=len(style["codes"])<=500 and
                all(type(v) is int and 0<=v<32768 for v in style["codes"]),tr("スタイル参照は最大20秒の演奏トークンです"))
    require(mmake.number(start) and mmake.number(end) and 0<=start<end<=m["duration"]+.00001 and
             .07999<=end-start<=600,tr("再生成は0.08〜600秒の範囲です"))
    t=next((t for t in m["tracks"] if t["id"]==track),None)
    require(t and t.get("kind")!="drums",tr("演奏トラックを選んでください"))
    cuts=[c for c in m["clips"] if c["track"]==track and active(c) and within(c,start,end)]
    require(cuts and not any(c.get("locked") for c in cuts),tr("固定された区間を外し、演奏のある範囲を選んでください"))
    active_prompts=[p for p in m["prompts"] if p["track"]==track and active(p)]
    def prompt_at(sec):
        return _prompt_at(active_prompts,sec)
    initial=prompt_at(start+.000001)
    seed=int(q.get("seed",0))
    require(0<=seed<=4294967295,tr("seed の範囲を確認してください"))
    # Only an explicitly provided first-row override can replace a stored caption.
    # DiT-only takes inherit the actual performance, never an unused AR edit.
    def resolve(p,role,first):
        if role=="ar" and method=="dit":return p.get("ar","")
        value=(q.get(role) if first else None) or p.get("draft"+role.title()) or p.get(role)
        if value is None and role=="ar":value=m["plan"].get("prompt","")
        if not value and role=="dit":value=p.get("ar") or q.get("ar")
        require(isinstance(value,str) and 0<len(value.strip())<=4096,tr("演奏・音声化のプロンプトが必要です"))
        return value.strip()
    ar=resolve(initial,"ar",True)
    dit=resolve(initial,"dit",True)
    bars=float(curve_value(m,track,"history",start,q.get("history",4)))
    require(0<=bars<=32,tr("参照履歴は0〜32小節です"))
    bar=bar_seconds(m["meter"],m["bpm"])
    length=max(2,round(25*(end-start)))
    frozen=None;sources=[]
    if method=="dit":
        frozen,sources=selected_codes(m,folder,track,start,end)
        length=len(frozen)
    require(2<=length<=15000,tr("対象の長さが音声化の範囲を超えます"))
    past,history=selected_codes(m,folder,track,max(0,start-bars*bar),start,False) if bars else ([],[])
    keep=min(15000-length,round(25*bar*bars))
    # A stretched phrase can contain more IDs than the permitted prefix.
    # Trim the displayed references to the actual IDs sent to ACE as well.
    cut=max(0,len(past)-keep)
    past=past[cut:]
    while cut and history:
        ref=history[0]
        n=ref["end"]-ref["begin"]
        if cut>=n:
            history.pop(0)
            cut-=n
        else:
            ref["fromTime"]+=(ref["toTime"]-ref["fromTime"])*cut/n
            ref["begin"]+=cut
            break
    prior=prompt_at(start-.0001).get("ar") or initial.get("ar",ar)
    alpha=float(q.get("alpha",0))
    require(0<=alpha<=1,tr("α は 0〜1 です"))
    schedule=[]
    audio=_tones(history,active_prompts,dit) if past else []
    applied=[]
    boundaries=sorted({start,end,*[p["start"] for p in active_prompts if start<p["start"]<end]})
    def offset(sec):
        return _position(sources,sec) if method=="dit" else round((sec-start)*25)
    for i,(a,b) in enumerate(zip(boundaries,boundaries[1:])):
        p=prompt_at(a+.000001) or initial
        caption=resolve(p,"ar",not i)
        tone=resolve(p,"dit",not i)
        ix=offset(a)
        require(ix<offset(b) and ix<length,tr("区間が短すぎます。25 Hz の境界を確認してください"))
        lead=p.get("leadBars",0) if a==p.get("start") else 0
        switch=round(((p.get("targetSeconds",a) if abs(p.get("targetSeconds",a)-a)<.021 else a)-start-lead*bar)*25)
        if not lead or switch<0 or not i or switch<=schedule[-1]["index"]:
            lead=0
            switch=ix
        change=not schedule or caption!=schedule[-1]["ar"]
        if change:schedule.append(dict(index=switch,ar=caption))
        if not audio or audio[-1]["dit"]!=tone or change:
            audio.append(dict(index=len(past)+ix,dit=tone))
        item={k:p[k] for k in ("section","instrument","aiAr","aiDit","cue","alpha","alphaSeconds","songAr","songDit") if k in p}
        source=p.get("draftSource",p.get("sourcePrompt"))
        if source and source.strip():item["sourcePrompt"]=source.strip()
        item.update(start=a,end=b,ar=caption,dit=tone,leadBars=lead,switchAt=start+switch/25,
                    target=a,history=bars)
        if method=="dit":
            for k in ("switchAt","leadBars","target","targetSeconds","targetToken","switchToken","correctionStop"):
                if k in p:item[k]=p[k]
        for role in ("Ar","Dit"):
            lock="lock"+role
            override=q.get(role.lower()) if not i else None
            used=role=="Dit" or method=="ar"
            if used and p.get("draftAuto"+role) and p.get("draft"+role)==item[role.lower()]:
                item["ai"+role]=item[role.lower()]
                # Each caption keeps its own brief. A DiT-only take inherits the prior AR.
                if not t.get("overdub") and "editedPrompt" in m["plan"]:
                    item["song"+role]=m["plan"]["editedPrompt"]
                else:
                    item.pop("song"+role,None)
            lock_state=p.get("draftLock"+role,p.get(lock,False)) if used else p.get(lock,False)
            if used and override and override!=(p.get("draft"+role) or p.get(role)):
                lock_state=True
            item[lock]=lock_state
        applied.append(item)
    score=""
    key=m.get("key") or "C major"
    extra={}
    if strategy:extra["strategy"]=strategy
    if strategy in STYLED:
        extra.update(styleStart=style["start"],styleTokens=len(style["codes"]),
                     styleHash=hashlib.sha256(np.asarray(style["codes"],"<i4").tobytes()).hexdigest())
    if keep_score:
        source,reason=score_source(m,folder,track,start,end)
        require(source,reason)
        score,key,prefix=source["score"],source["key"],source["prefix"]
        extra["planDuration"]=source["planDuration"]
        if strategy in COVERS:
            require(end<=600,tr("曲の頭から選択範囲の終わりまでを600秒以内にしてください"))
        else:
            # make_codes appends past to arContext. Do not repeat those bars.
            split=len(prefix)-len(past)
            require(split>=0 and prefix[split:]==past,tr("曲頭からの演奏と直前の参照が一致しません。"))
            extra["arContext"]=prefix[:split]
    elif keep_score is None and start==0 and abs(end-m["duration"])<.00001:
        score=next((a.get("score","") for a in m["assets"] if a["id"]==initial.get("asset")),"")
    if include_following and end<m["duration"]:
        offset_frames=len(past)+length
        following,tones=following_codes(m,folder,track,end,min(mm_windows.CONTEXT,15000-offset_frames))
        if following:
            extra["following"]=following
            # Force a window boundary even if the next caption is identical.
            audio.extend(dict(index=offset_frames+t["index"],dit=t["dit"] or dit) for t in tones)
    curve=_curves(m,track).get("alpha")
    # Keep the automation snapshot on DiT-only takes too. Only AR samples from it.
    if curve:
        times=np.round(start+np.arange(length)/25,9)
        values=np.interp(times,*curve)
        if q.get("overrideAlpha") is not None:
            # A direct project command can change the pulse strength on this take only.
            values=np.where(values>0,alpha,0.) if np.any(values>0) else np.where(np.arange(length)<25,alpha,0.)
        wt=np.clip(values,0,1).tolist()
    else:
        wt=[alpha if i<25 else 0. for i in range(length)]
    fade_sec=float(q.get("fade",.055))
    require(math.isfinite(fade_sec) and 0<=fade_sec<=2,tr("接続の長さを確認してください"))
    return dict(ditSchedule=audio,applied=applied,score=score,method=method,track=track,start=start,end=end,bpm=m["bpm"],meter=m["meter"],key=key,
         seed=seed,ar=ar,dit=dit,ditSeed=int(q.get("ditSeed",seed)),previous=prior,length=length,duration=(len(past)+length)/25,
         frozen=frozen,sourceRanges=sources,past=past,context=history,schedule=schedule,weights=wt,alpha=alpha,history=bars,
         fade=min(fade_sec,(end-start)/2),**extra)

def _partition(m,key,track,start,end,group,original,applied_roles=()):
    changed=[]
    for c in m[key]:
        if c.get("track")!=track or not within(c,start,end) or (not active(c) and c.get("takeGroup")!=group):
            changed.append(c);continue
        if c["start"]<start-1e-7:changed.append(trim(c,c["start"],start))
        if c["end"]>end+1e-7:changed.append(trim(c,end,c["end"]))
        piece=trim(c,max(c["start"],start),min(c["end"],end))
        if key=="prompts" and active(c):
            piece.pop("draftSource",None)
            for role in applied_roles:
                piece.pop("draft"+role,None)
                piece.pop("draftLock"+role,None)
                piece.pop("draftAuto"+role,None)
            if piece.get("draftAutoAr") and not piece.get("draftLockAr"):
                # An unused AR preview belongs to the discarded draft brief, never to take A.
                for k in ("draftAr","draftLockAr","draftAutoAr"):piece.pop(k,None)
        piece.update(takeGroup=group,take=c["take"] if c.get("takeGroup")==group and c.get("take") else original,active=False)
        changed.append(piece)
    m[key]=changed

def _ref(m,a,b):
    return [c for c in m["clips"] if c.get("takeGroup") and within(c,a,b) and active(c)]

def accept(model,folder,req,stage,*,whole_song=False):
    m=deepcopy(model)
    total=mmake.read_codes(stage/"codes.json")
    require(total[:len(req["past"])]==req["past"],tr("参照トークンが一致しません"))
    generated=total[len(req["past"]):]
    require(len(generated)==req["length"] and (req["method"]!="dit" or generated==req["frozen"]),tr("固定トークンが変わりました"))
    raw=np.fromfile(stage/"render.f32","<f4").reshape(-1,2)
    require(len(raw)==len(total)*1920,tr("サンプル数が合いません"))
    start,end,track=req["start"],req["end"],req["track"]
    n=frame(end)-frame(start)
    y=fit(raw[len(req["past"])*1920:],n).copy()
    bed=render_track(dict(model,automation=[]),folder,dict(id=track,gain=0))[frame(start):frame(end)]
    level=lambda a:math.sqrt(float(np.mean(a*a)))
    ratio=max(.1,min(4,level(bed)/max(.00001,level(y)))) if level(bed)>.0001 else 1
    f=req["fade"]
    blend=np.ones((n,1),dtype=np.float32)
    fade(blend,f if start>0 else 0,f if end<m["duration"] else 0)
    edited=bed+(y*ratio-bed)*blend
    # Keep lossless references for both the exact generated take and the overdub.
    aid="take-"+_id()
    tokenfile="tokens/"+aid+".json"
    dest=mmake.media_path(folder,tokenfile,".json")
    dest.parent.mkdir(exist_ok=True,parents=True)
    mmake.write_json(dest,dict(rate=25,codes=generated))
    wav="takes/"+aid+".wav"
    write(mmake.media_path(folder,wav),edited)
    full=aid+"-raw"
    true_path="takes/"+full+".wav"
    write(mmake.media_path(folder,true_path),raw)
    raw_tokens="tokens/"+full+".json"
    mmake.write_json(mmake.media_path(folder,raw_tokens,".json"),dict(rate=25,codes=total))
    data=mmake.read_json(stage/"result.json")
    if data.get("ditSchedule") is not None:
        require(data["ditSchedule"]==req["ditSchedule"],tr("音声化の区間指示が一致しません"))
    meta=dict(ditSchedule=req["ditSchedule"],schedule=req["schedule"],score=req.get("score",""),
              windows=data.get("windows",[]),seed=req["seed"],ditSeed=req["ditSeed"],prompt=req["ar"],dit=req["dit"],**ACE_MODEL,
              settings=data.get("options"),condition=data.get("condition"))
    if "planDuration" in req:
        meta.update(scoreStart=max(0,start-len(req["past"])/25),scoreDuration=req["planDuration"])
    m["assets"].append(dict(**meta,id=full,wav=true_path,duration=len(total)/25,tokens=raw_tokens))
    if "planDuration" in req:meta["scoreStart"]=start
    m["assets"].append(dict(**meta,id=aid,wav=wav,duration=n/SR,tokens=tokenfile,sourceAsset=full,
                            sourceIn=len(req["past"])/25,sourceOut=len(total)/25,tokenDuration=len(generated)/25))
    rows=[c for c in _ref(model,start,end) if c["track"]==track]
    group=rows[0]["takeGroup"] if rows and all(c["takeGroup"]==rows[0]["takeGroup"] for c in rows) else None
    if group:
        span=[c for c in model["clips"] if c.get("takeGroup")==group]
        if abs(min(c["start"] for c in span)-start)>.00001 or abs(max(c["end"] for c in span)-end)>.00001:group=None
    group=group or _id()
    # Applied edits belong to the new take. A must still show its own actual inputs.
    roles=("Ar","Dit") if req["method"]=="ar" else ("Dit",)
    for k in ("clips","prompts"):_partition(m,k,track,start,end,group,"A",roles)
    taken={c.get("take") for c in m["clips"] if c.get("takeGroup")==group}
    take=next((chr(i) for i in range(66,91) if chr(i) not in taken),f"T{len(taken)+1}")
    span=dict(track=track,start=start,end=end,takeGroup=group,take=take,active=True)
    m["clips"].append(dict(**span,**{"in":0,"out":n/SR},asset=aid,id=_id(),gain=0,fadeIn=0,fadeOut=0,locked=False))
    for row in req["applied"]:
        m["prompts"].append({**span,**row,"id":_id(),"asset":aid,"seed":req["seed"]})
    if whole_song:
        # All stems are remixed together after the final run. Keep the old take media.
        m.pop("regionLock",None)
    else:
        # Preserve the previous mix outside the selected interval, including long effect tails.
        oldmaster=mmake.media_path(folder,model["master"])
        frozen=m.get("_rendered")==signature(model) and oldmaster.exists() and (
            not m.get("_renderedHash") or sha(oldmaster)==m["_renderedHash"])
        original=read(oldmaster) if frozen else mix(model,folder)
        base=aid+"-before"; path="takes/"+base+".wav"
        write(mmake.media_path(folder,path),original)
        m["assets"].append(dict(id=base,wav=path,duration=len(original)/SR,kind="previous-mix"))
        if m.get("mode")!="continuous":m["mode"]="arrangement"
        m["regionLock"]={"master":base,"start":start,"end":end,"signature":signature(m)}
    m["history"].append(dict(**span,action="regenerate",method=req["method"],asset=aid,seed=req["seed"],
        ditSeed=req["ditSeed"],ar=req["ar"],dit=req["dit"],sourceRanges=req["sourceRanges"],reference=req["context"],
        prompts=deepcopy(req["applied"]),ditSchedule=req["ditSchedule"],schedule=req["schedule"],
        contextTokens=len(req["past"]),alpha=req["alpha"],fade=f,gainRatio=ratio,
        tokenHash=hashlib.sha256(np.asarray(generated,"<i4").tobytes()).hexdigest(),timestamp=int(time.time())))
    if whole_song:m["history"][-1]["wholeSong"]=True
    else:
        event=m["history"][-1]
        event.update(sourceMaster=base,keepScore=req["method"]=="ar" and bool(req.get("score")))
        for field in ("strategy","styleStart","styleTokens","styleHash"):
            if field in req:event[field]=req[field]
        if req.get("strategy") in COVERS:event["arGenerated"]=round(start*25)+req["length"]
        if "arContext" in req:event["arContextTokens"]=len(req["arContext"])
        if "following" in req:event["followingTokens"]=len(req["following"])
    return m
