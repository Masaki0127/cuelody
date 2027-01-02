"""Portable projects made from real, completed local ACE sessions."""
from __future__ import annotations
from i18n import tr
from copy import deepcopy
from pathlib import Path
import re
import shutil
import tempfile

from common import ROOT, local
from mm_util import bar_seconds, sha
import mmake
import mm_render
import mm_ending
import performance

def session_path(result):
    sid = result.get("session_id")
    if not isinstance(sid,str) or not re.fullmatch("[a-f0-9]{32}",sid):
        raise ValueError(tr("生成済みの ACE session_id がありません"))
    path = local(str(result.get("session_dir",ROOT/"ace"/"songs"/"versions"/sid)))
    if path.name != sid or not (path/"session.json").is_file():
        raise ValueError(tr("対応する ACE セッションを確認できません ") + sid)
    return path


def blueprint(o, title):
    """Everything needed to review the design *before* the first call to ACE."""
    mode = o.get("composition_mode","standard")
    plan = deepcopy(o.get("plan",{}))
    plan["ending_mode"]=o.get("ending_mode","legacy")
    plan.update(title=title,prompt=o["prompt"],mode=mode,seed=o["seed"],duration=o["duration"],
                bpm=o.get("bpm"),meter=o["meter"],key=o.get("keyscale",""))
    if mode == "continuous" or (mode=="arrangement" and not plan.get("quotation")):
        import mm_continuous
        return mm_continuous.blueprint(plan,o["structure"])
    if mode != "arrangement":
        plan["source"] = "ABC" if "score" in o else "ACE"
        return dict(plan=plan, sections=o.get("structure",[]), prompts=[
            dict(ar=o.get("plan_caption",o["prompt"]),dit=o.get("dit") or o.get("plan_caption"),seed=o["seed"])],
            **{k:o[k] for k in ("score","score_only") if k in o})
    tasks, prompts = [], []
    sections = deepcopy(o["structure"])
    def task(aid, duration, ar, dit):
        seed = (o["seed"] + 104729*len(tasks)) % 2147483648
        tasks.append(dict(id=aid,seed=seed,ar=ar,dit=dit,duration=round(min(600,duration),6)))
    bar = bar_seconds(o["meter"],o["bpm"])
    for i,row in enumerate(sections,1):
        length = row["end"]-row["start"]-row["quote_bars"]*bar
        if length > .00001:
            row["material"] = "p"+str(i)
            task(row["material"],max(4.,length+min(1.,bar*.5)),row["ar"],row["dit"])
        if row["drums"]!="off":
            prompts.append(dict(id=f"dr{i}",track="drums",start=max(0.,row["start"]-row["lead_bars"]*bar),
                end=row["end"],target=row["start"],ar=plan["drum_ar"],dit=plan["drum_dit"],history=row["history"],
                alpha=row["alpha"],alphaSeconds=min(1.,row["end"]-row["start"]) if row["alpha"] else 0.,
                leadBars=row["lead_bars"],scope="regeneration"))
    if any(s["drums"]!="off" for s in sections):
        task("kit",min(20.,max(9.,8*bar)),plan["drum_ar"],plan["drum_dit"])
    # Keep the initial design separate from the editable structure and take choices.
    plan["designSections"]=deepcopy(sections)
    return dict(plan=plan,sections=sections,materials=tasks,prompts=prompts)


def _write(model, folder, destination, audio):
    if not all(a.get("tokens") and a.get("prompt") and a.get("dit") for a in model["assets"]
               if not a.get("sourceAsset") and a.get("kind")!="previous-mix"):
        raise ValueError(tr("生成素材に実際の音楽トークンまたはプロンプトがありません"))
    model["plan"]["generationMasterHash"] = sha(audio)
    path = mmake.save(model,folder,destination)
    if sha(audio) != sha(folder/model["master"]):
        raise ValueError(tr("プロジェクトと出力マスターが一致しません"))
    return path


def standard(audio, result, design, form, destination, mgr=None):
    p = design["plan"]
    with tempfile.TemporaryDirectory(prefix="mm-") as temp:
        folder = Path(temp)
        m = mmake.from_session(audio,session_path(result),folder,title=p["title"],prompt=p["prompt"],
                               bpm=p["bpm"],meter=p["meter"],key=p["key"],seed=p["seed"])
        m["plan"].update(p)
        m["plan"]["standardForm"] = deepcopy(form)
        m["plan"]["requested"] = design.get("sections",[])
        if design.get("score"):
            m["plan"]["score"] = design["score"]
        asset = m["assets"][0]
        if asset.get("session") != result["session_id"]:
            raise ValueError(tr("ACE 素材のセッションが一致しません"))
        m["prompts"][0].update(ar=design["prompts"][0]["ar"],dit=asset["dit"],asset=asset["id"])
        voiced=None
        natural=mgr is not None and mm_ending.enabled(p)
        if p.get("instructions"):
            import mm_plan
            item=p["instructions"][0]
            m["prompts"][0].update({k:v for k,v in item.items() if k in mm_plan.FIELDS})
            if item["dit"]!=asset["dit"]:
                import mm_continuous
                if natural:voiced=folder/"voiced.npy"
                mm_continuous.voice_standard(mgr,m,folder,audio,item,voiced)
        # Keep the actual score boundaries separate from what was requested.
        sections = []
        for i, row in enumerate(form.get("sections",[])):
            begin, end = row["start_ms"]/1000,min(row["end_ms"]/1000,m["duration"])
            if begin >= end:
                break
            wanted = design["sections"][i] if i < len(design.get("sections",[])) else {}
            sections.append(dict(id=f"s{i+1}",name=row["name"],bars=row["bars"],start=begin,end=end,
                                 cue=wanted.get("cue",""),variation_of=wanted.get("variation_of","")))
        if p.get("requestedSections"):
            sections=deepcopy(p["requestedSections"])
            template=m["prompts"][0]
            m["prompts"]=[]
            for row,item in zip(sections,p["instructions"],strict=True):
                if not natural:
                    row["end"]=min(m["duration"],row["end"])
                if row["start"]>=row["end"]:raise ValueError(tr("ACE の出力が指定区間より短すぎます"))
                m["prompts"].append({**template,**item,"id":"pr-"+row["id"],"section":row["id"],
                                      "start":row["start"],"end":row["end"]})
        if sections:
            m["sections"]=sections
        m["history"].append(dict(action="session",session=asset["session"],asset=asset["id"]))
        if natural:
            stream=mm_ending.native_stream(m,folder,session_path(result),result.get("ace_trace",{}),asset,voiced)
            master=mm_ending.finish(m,folder,mgr,{asset["id"]:stream},native=True)
            shutil.copyfile(master,audio)
        _write(m,folder,destination,audio)
        return m


def _layout(model, folder, ffmpeg, design, errors, warnings):
    assets = {a["id"]:a for a in model["assets"]}
    bar = bar_seconds(model["meter"],model["bpm"])
    tracks = [dict(id="keys",name=tr("主題・演奏"),kind="audio",gain=-6,mute=False,solo=False)]
    if "kit" in assets:
        tracks.append(dict(id="drums",name="ドラム",kind="drums",gain=-5,mute=False,solo=False))
        missing = performance.cut_kit(model,folder,assets["kit"],ffmpeg)
        if missing:
            warnings.append(tr("分離できなかった打音　")+", ".join(missing))
    model["tracks"] = tracks
    original = {}
    pieces = []
    for row in model["sections"]:
        start, end = row["start"],row["end"]
        marker = tr("{0}（{1}〜{2}秒）", row['name'], f'{start:.3f}', f'{end:.3f}')
        cursor = start
        quote = row["quote_bars"]*bar
        parts = []
        if quote:
            ref = original[row["variation_of"]]
            for prev in ref:
                length = min(prev["end"]-prev["start"],start+quote-cursor)
                if length <= .00001:
                    break
                parts.append(prev | dict(start=cursor,end=cursor+length,quoteOf=row["variation_of"],
                                         section=row["id"],history=row["history"]))
                cursor += length
            if abs(start+quote-cursor) > .00001:
                errors.append(marker+tr("　主題の引用範囲が不足しています"))
        if row.get("material"):
            asset = assets[row["material"]]
            data = performance.decode(folder/asset["wav"],ffmpeg)
            last = row is model["sections"][-1] and not model["plan"]["loop"]
            head, stop, attack, trim, issue = performance.phrase(data,end-cursor,60/model["bpm"],last)
            stop = min(stop,asset["duration"])
            if issue:
                errors.append(marker+"　"+issue)
            if head >= stop:
                raise ValueError(marker+tr("　使える演奏範囲がありません"))
            speed = (stop-head)/(end-cursor)
            if attack is not None:
                row["responseAt" if quote else "detectedAt"] = round(cursor+attack/speed,6)
                if attack/speed > min(.45,60/model["bpm"]):
                    warnings.append(marker+tr("　演奏の立ち上がりが遅めです"))
            parts.append(dict(asset=asset["id"],start=cursor,end=end,head=head,speed=speed,
                              section=row["id"],history=row["history"],gain=trim or 0))
            if quote and any(sha(folder/assets[p["asset"]]["tokens"])==sha(folder/asset["tokens"]) or
                             sha(folder/assets[p["asset"]]["wav"])==sha(folder/asset["wav"]) for p in parts[:-1]):
                errors.append(marker+tr("　応答が引用元と同一素材です。応答を再生成してください"))
        if quote:
            row["detectedAt"] = start
            row["responseStart"] = round(start+quote,9)
        original[row["name"]] = parts
        pieces.extend(parts)
        performance.hits(model,row)
    model["drums"].sort(key=lambda hit:hit["time"])
    performance.automate(model)
    # Extend the previous clip into the next attack if there is real audio beyond the cut.
    previous_tail = 0.
    for i, part in enumerate(pieces):
        asset = assets[part["asset"]]
        length = part["end"]-part["start"]
        speed = part["speed"]
        natural_end = part["head"] + length*speed
        tail = 0.
        if i+1<len(pieces):
            nxt = pieces[i+1]
            tail = max(0.,min(.053,(asset["duration"]-natural_end)/speed,
                              length*.2,(nxt["end"]-nxt["start"])*.2))
        ending = i+1==len(pieces) and not model["plan"]["loop"]
        natural_end_clip = ending and mm_ending.enabled(model["plan"])
        c = dict(id=f"c{i+1}",asset=asset["id"],track="keys",section=part["section"],active=True,
                 start=part["start"],end=min(model["duration"],part["end"]+tail),gain=part["gain"],
                 fadeIn=previous_tail or .003,fadeOut=0 if natural_end_clip else min(.55,length*.25) if ending else tail or .004,
                 locked=False,stretch=round(speed,7))
        c.update({"in":part["head"],"out":min(asset["duration"],natural_end+tail*speed)})
        if "quoteOf" in part:
            c["quoteOf"] = part["quoteOf"]
        model["clips"].append(c)
        model["prompts"].append(dict(id=f"pr{i+1}",track="keys",asset=asset["id"],start=part["start"],
            end=part["end"],ar=asset["prompt"],dit=asset["dit"],history=part["history"],alpha=0))
        previous_tail = tail


def arrange(mgr, design, audio, destination, ffmpeg, progress):
    p = design["plan"]
    model = dict(version=mmake.VERSION,rate=48000,master="audio/master.wav",tracks=[],assets=[],clips=[],drums=[],
                 history=[],automation=[],plan=deepcopy(p),sections=deepcopy(design["sections"]),
                 prompts=deepcopy(design["prompts"]),**{k:p[k] for k in ("mode","duration","meter","title","bpm","key")})
    errors, warnings = [], []
    with tempfile.TemporaryDirectory(prefix="mm-") as temp:
        folder = Path(temp)
        for index, task in enumerate(design["materials"],1):
            aid = task["id"]
            progress(tr("ACE 素材 {0}/{1}　{2}", index, len(design['materials']), aid))
            wav = folder/(aid+".wav")
            request = dict(output=str(wav),seed=task["seed"],duration=task["duration"],bpm=p["bpm"],
                           meter=p["meter"],keyscale=p["key"],prompt=task["ar"],plan_caption=task["dit"],
                           performance=True)
            result = mgr.generate(request)
            asset = mmake.add_session(model,folder,wav,session_path(result),aid)
            if asset.get("session") != result["session_id"] or asset.get("seed") != task["seed"]:
                raise ValueError(tr("ACE の生成条件と素材が一致しません ") + aid)
            if asset["prompt"]!=task["ar"] or asset["dit"]!=task["dit"]:
                errors.append(aid+tr("　実際のARまたはDiT条件が設計と一致しません"))
            model["history"].append(dict(action="generate",session=asset["session"],asset=aid,seed=asset["seed"]))
            wav.unlink()
        progress(tr("実音の切り出し・主題の配置・ドラム抽出"))
        _layout(model,folder,ffmpeg,design,errors,warnings)
        natural = mm_ending.enabled(p)
        endings = {} if natural else None
        if any(r.get("quote_bars") and r.get("material") and r.get("history",4) for r in model["sections"]):
            mgr.refine_responses(model,folder,errors,endings)
        progress(tr("ミックスとプロジェクトの保存"))
        master = mm_ending.finish(model,folder,mgr,endings) if natural else mm_render.render(model,folder)
        if not natural and (trim := mm_render.trim_peak(model)):
            model["history"].append(dict(action="peak trim",gain=trim))
            master = mm_render.render(model,folder)
        model["plan"]["assemblyErrors"] = errors
        model["plan"]["assemblyWarnings"] = warnings
        model["plan"]["materials"] = design["materials"]
        shutil.copyfile(master,audio)
        _write(model,folder,destination,audio)
    return model

