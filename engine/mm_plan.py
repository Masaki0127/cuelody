"""Shared score clock and the human / proposed / confirmed inputs to ACE."""
from __future__ import annotations
from i18n import tr
from copy import deepcopy
import hashlib
import math
import tempfile
from pathlib import Path

import song_form
from mm_continuous import slot, RATE
from mm_util import bar_seconds

MIX="合奏"
KIT="ドラム"
INSTRUMENT_LABELS={"ピアノ":"piano","弦":"strings","バイオリン":"violin","ヴァイオリン":"violin",
                   "ドラム":"drums","ベース":"bass","ギター":"guitar","主旋律":"lead melody",
                   "フルート":"flute","トランペット":"trumpet","サックス":"saxophone","チェロ":"cello",
                   "クラリネット":"clarinet","ハープ":"harp","オルガン":"organ","ホルン":"French horn",
                   "エレキギター":"electric guitar","エレキベース":"bass guitar","アコギ":"acoustic guitar"}
INSTRUMENT_LABELS.update({
    "钢琴":"piano", "鋼琴":"piano", "弦乐":"strings", "弦樂":"strings", "絃樂":"strings", "小提琴":"violin",
    "吉他":"guitar", "吉它":"guitar", "贝斯":"bass", "貝斯":"bass", "长笛":"flute", "長笛":"flute",
    "小号":"trumpet", "小號":"trumpet", "大提琴":"cello", "竖琴":"harp", "豎琴":"harp",
    "电吉他":"electric guitar", "電吉他":"electric guitar", "萨克斯":"saxophone", "薩克斯風":"saxophone",
    "架子鼓":"drums", "爵士鼓":"drums", "鼓组":"drums", "鼓組":"drums", "鼓":"drums",
})
FIELDS={"ar","dit","lockAr","lockDit","aiAr","aiDit"}
PARTS=FIELDS|{"cue","rest","alpha","lead_bars"}


def seed_for(seed,name):
    return (seed+int.from_bytes(hashlib.sha256(name.encode()).digest()[:4],"big"))%2147483648


def text(x,field,limit=2048):
    return song_form.one_line(x,limit,field) if x!="" else ""


def validate_cell(values):
    for key in ("lockAr","lockDit","rest"):
        if type(values.get(key,False))!=bool:raise ValueError(key+tr(" は真偽値です"))
    for key in ("ar","dit","aiAr","aiDit","cue"):
        if key in values:values[key]=text(values[key],key,4000 if key=="ar" else 2048)
    for key in ("ar","dit"):
        if values.get("lock"+key.title()) and not values.get(key):
            raise ValueError(tr("固定する文を入力してください"))


def prepare(o,plan,rows,core,bar,fallback_duration):
    from composition import _number,_checks,DRUMS
    split=o["composition_mode"]=="arrangement"
    if o.get("score_only"):raise ValueError(tr("楽譜だけを作る場合は「曲全体に指示を出す」を選択してください"))
    if not split and (o.get("instruments") or o.get("drum_mode") or {"drum_ar","drum_dit"}&plan.keys()):
        raise ValueError(tr("楽器の指定と打点配置には「楽器ごとに曲の途中で指示を切り替える」を選択してください"))
    hits=o.get("drum_mode")=="hits"
    if o.get("drum_mode","ace") not in ("ace","hits"):raise ValueError(tr("drum_mode は ace / hits"))
    instruments=o.get("instruments",["主旋律",KIT] if split else [MIX])
    if not isinstance(instruments,list) or not 1<=len(instruments)<=32:
        raise ValueError(tr("楽器を1〜32本指定してください"))
    tracks=[]
    for item in instruments:
        inst={"name":item} if isinstance(item,str) else item
        if not isinstance(inst,dict) or set(inst)-{"name","cue","score"}:raise ValueError(tr("楽器の指定を確認してください"))
        name=song_form.one_line(inst.get("name"),64,tr("楽器名"))
        if any(t["name"].casefold()==name.casefold() for t in tracks):raise ValueError(tr("同じ楽器名が重複しています"))
        drum=name.lower() in (KIT,"ドラムス","drums","drum","drum kit","鼓","架子鼓","爵士鼓","鼓组","鼓組")
        if hits and drum:continue
        tracks.append(dict(name=name,cue=text(inst.get("cue",""),tr("楽器の指示")),score=inst.get("score",""),drum=drum))
    if not tracks and not hits:raise ValueError(tr("楽器を指定してください"))
    if "score" in o:
        tracks[0]["score"]=o["score"]
    for inst in tracks:
        if not inst["score"]:continue
        parsed=song_form.read_score(inst["score"],strict=True)
        if (song_form.section_mismatch(core,parsed["sections"]) or
                any(o.get(k)!=parsed[k] for k in ("bpm","meter","keyscale"))):
            raise ValueError(inst["name"]+tr(" の楽譜と小節表、拍子、調、テンポを揃えてください"))
    events=0.
    sections=[]
    for i,(raw,base) in enumerate(zip(rows,core)):
        row=raw|base
        start=_number(row.get("start_seconds",events),0,600,"start_seconds")
        if (not i and start!=0) or abs((_number(row.get("start_bar",round(start/bar)+1),1,120000,"start_bar",True)-1)*bar-start)>1e-6 and "start_bar" in row:
            raise ValueError(tr("小節表に重複または空白があります"))
        end=start+row["bars"]*bar
        if i+1<len(rows):end=_number(rows[i+1].get("start_seconds",end),0,600,"start_seconds")
        elif fallback_duration is not None:end=fallback_duration
        a,b=slot(start),slot(end)
        if b<=a or math.ceil((end-start)/bar-1e-8)!=row["bars"]:raise ValueError(tr("小節と実時間が一致しません"))
        if set(raw)&{"quote_bars","effects","gain","end_gain","history"}:
            raise ValueError(tr("素材配置用の項目は指定できません。音量・効果は編集時に指定してください"))
        if not hits and set(raw)&{"drums","fill_beats","velocity"}:
            raise ValueError(tr("打点を指定する場合は drum_mode=hits を指定してください"))
        if hits:
            if row.setdefault("drums","four") not in DRUMS:raise ValueError(tr("ドラムのパターンが不正です"))
            _number(row.setdefault("fill_beats",0),0,min(8,(end-start)*o["bpm"]/60),"fill_beats")
            _number(row.setdefault("velocity",.9),.05,1,"velocity")
        parts=row.get("parts",{})
        if not isinstance(parts,dict) or set(parts)-{t["name"] for t in tracks}:
            raise ValueError(tr("区間で指定した楽器が見つかりません"))
        for cell in [row,*parts.values()]:
            if cell is not row and (not isinstance(cell,dict) or set(cell)-PARTS):raise ValueError(tr("楽器別の指示を確認してください"))
            validate_cell(cell)
            lead=_number(cell.get("lead_bars",0),0,1,"lead_bars",True)
            alpha=_number(cell.get("alpha",0),0,1,"alpha")
            if not i and (lead or alpha):raise ValueError(tr("曲頭で先行・補正は使えません"))
            if lead and slot(start-bar)<=sections[-1]["targetToken"]:raise ValueError(tr("先行分の演奏が短すぎます"))
            if cell.get("rest") and any(cell.get(k) for k in ("ar","dit","cue")):
                raise ValueError(tr("休止と演奏の指示を同時に指定できません"))
        if any(t["score"] and parts.get(t["name"],{}).get("rest") for t in tracks):
            raise ValueError(tr("楽譜付きの休止はABCの休符で指定してください"))
        row.update(id=f"s{i+1}",start=a/RATE,end=b/RATE,targetToken=a,targetSeconds=start,
                   start_bar=1+round(start/bar,7),alpha=row.get("alpha",0 if not i else 1),
                   lead_bars=row.get("lead_bars",0),checks=_checks(row.get("checks",plan["checks"])))
        sections.append(row)
        events=end
    if not 1-1e-7<=events<=600 or abs(events-o.get("duration",events))>.51:
        raise ValueError(tr("小節表は {0} 秒です。指定尺を確認してください", f'{events:.3f}'))
    plan.update(tracks=tracks,drumMode="hits" if hits else "ace",requestedDuration=events,tokenRate=RATE,bar=bar)
    o.update(structure=sections,plan=plan,duration=sections[-1]["end"])
    initial=cells(o)
    if all(c.get("ar") and c.get("dit") for c in initial):plan["instructions"]=initial
    return o


def _rows(o):
    # Native ACE uses one pair even when a supplied ABC score contains markers.
    if o.get("composition_mode","standard")=="standard":
        return [dict(name="全曲",cue="")]
    return o["structure"]


def cells(o):
    plan=o.get("plan",{})
    rows=_rows(o)
    tracks=plan.get("tracks",[dict(name=MIX,cue="")])
    result=[]
    for track in tracks:
        name=track["name"]
        for i,row in enumerate(rows):
            part=row.get("parts",{}).get(name,{})
            if part.get("rest"):continue
            cell=dict(instrument=name,section=i,name=row["name"])
            for k in FIELDS:
                value=part.get(k,row.get(k,o.get(k)))
                if value is not None:cell[k]=value
            if o.get("plan_caption"):cell.setdefault("dit",o["plan_caption"])
            result.append(cell)
    if plan.get("drumMode")=="hits" or plan.get("quotation"):
        if any(r.get("drums","off")!="off" for r in rows):
            result.append(dict(instrument=KIT,section=-1,name="打点用素材",
                               ar=plan.get("drum_ar",""),dit=plan.get("drum_dit","")))
    known={(c["instrument"],c["section"]):c for c in result}
    if not result:raise ValueError(tr("すべての楽器が休止しています"))
    overrides=o.get("instructions",[])
    if not isinstance(overrides,list):raise ValueError(tr("instructions は配列です"))
    for src in overrides:
        if not isinstance(src,dict) or set(src)-FIELDS-{"instrument","section","name"}:raise ValueError(tr("確定文の項目を確認してください"))
        key=src.get("instrument"),src.get("section")
        if key not in known:raise ValueError(tr("指示と楽器・区間が一致しません。再提案してください"))
        known.pop(key).update({k:v for k,v in src.items() if k in FIELDS})
    for cell in result:
        validate_cell(cell)
        for role in ("Ar","Dit"):cell.setdefault("lock"+role,False)
    return result


def _with_form(prompt, rows, index, instrument,limit=4096):
    """Keep the full bar map, current direction and rests even when distant cues must shrink."""
    current = rows[index]
    intro = (f"\nPlay only section {index + 1}/{len(rows)}, starting at bar {int(current['start_bar'])}."
             "\nSong form by bar (context only, do not play later entries early):")
    headings, notes = [], []
    for j, row in enumerate(rows):
        start = int(row["start_bar"])
        part = row.get("parts", {}).get(instrument, {})
        label = f"{start}-{start + row['bars'] - 1} {row['name']}"
        if row.get("variation_of"):
            label += " (var. of " + row["variation_of"] + ")"
        if instrument != MIX:
            label += " [rest]" if part.get("rest") else " [play]"
        headings.append(label)
        # Current and neighboring directions already appear in the full context.
        note = row.get("cue", "") if abs(j - index) > 1 else ""
        if instrument != MIX and j != index and part.get("cue"):
            note = " ".join(filter(None, [note, part["cue"]]))
        notes.append(note if not part.get("rest") else "")
    available = limit - len(prompt) - len(intro) - sum(len(s) + 1 for s in headings)
    if available < 0:
        raise ValueError(tr("区間 {0} / {1} の ACE 入力が {2} 文字超過します。prompt、plan、区間名または cue を短くしてください", current['name'], instrument, -available))
    # Share spare space across the outline, favoring the nearest changes on a tie.
    order = sorted((j for j, note in enumerate(notes) if note), key=lambda j: (len(notes[j]), abs(j-index)))
    for n, j in enumerate(order):
        size = available // (len(order)-n) - 2
        if size < 4:
            break
        value = notes[j] if len(notes[j]) <= size else notes[j][:size-3].rstrip() + "..."
        headings[j] += ": " + value
        available -= len(value) + 2
    return prompt + intro + "\n" + "\n".join(headings)


def queries(o,items,rethink=False):
    plan=o.get("plan",{})
    rows=_rows(o)
    tracks={t["name"]:t for t in plan.get("tracks",[])}
    for cell in items:
        i,name=cell["section"],cell["instrument"]
        r=rows[max(0,i)]
        for role,focus in (("Ar","performance, rhythm, register and phrasing"),("Dit","timbre, dynamics, recording space and texture")):
            field=role.lower()
            if cell["lock"+role] or (cell.get(field) and not rethink):continue
            # These labels are input to the planner. Only the returned caption goes to synthesis.
            context={"Song":r.get("songContext",o["prompt"]),"Key":o.get("keyscale"),"Harmony":plan.get("harmony"),
                "Theme":plan.get("theme"),"Ending":plan.get("ending"),"Focus":focus}
            if i<0:
                context["Isolated instrument"]="Drum kit samples, separated kick, hi-hat and snare hits"
            else:
                section_name = "Full song" if o.get("composition_mode") == "standard" else r["name"]
                context.update(Section=section_name,Bars=r.get("bars"),Direction=r.get("cue"),
                   Chords=r.get("harmony"),Previous=rows[i-1].get("cue") if i else None,
                   Next=rows[i+1].get("cue") if i+1<len(rows) else None,
                   Instruments=r.get("instruments"),Omit=r.get("omit"))
                if o.get("ending_mode")=="natural" and i==len(rows)-1 and not o.get("isolated"):
                    context["Closing phrase"]=("Resolve the final phrase and stop playing. No new phrase after the last note."
                        if role=="Ar" else "Leave time for the final resonance to decay naturally to silence.")
                if name!=MIX:
                    context["Isolated instrument"]=name
                    context["Instrument direction"]=tracks.get(name,{}).get("cue")
                    context["Part"]=r.get("parts",{}).get(name,{}).get("cue")
            other="Dit" if role=="Ar" else "Ar"
            if cell["lock"+other]:context["Approved "+other]=cell[other.lower()]
            # Instrument labels help the multilingual planner identify the requested stem.
            # They never replace the user's words or supply the final AR or DiT caption.
            label=INSTRUMENT_LABELS.get(name,name)
            if o.get("isolated"):
                # Replaying the original orchestration makes the planner duplicate the band.
                context={k:v for k,v in context.items() if k in ("Key","Harmony","Chords","Focus",
                        "Instrument direction","Part","Approved Ar","Approved Dit")}
            if o.get("take"):
                # Keep the brief verbatim and put it ahead of less important context.
                source=r["source"]
                context={k:v for k,v in context.items() if v!=source}
                if name==MIX:
                    hints=[v for k,v in INSTRUMENT_LABELS.items() if len(k)>1 and k in source]
                    if hints:context["Instrument names"]=", ".join(dict.fromkeys(hints))
            prompt="\n".join(f"{k}: {v}" for k,v in context.items() if v)
            if o.get("take"):prompt=source+"\n"+prompt
            if name!=MIX:prompt=f"Solo {label}. Unaccompanied {label} only.\n{prompt}\nSolo {label} recording."
            if o.get("songForm") and r.get("formIndex") is not None:
                # Leave space in a paired DiT request for the new AR result.
                prompt=_with_form(prompt,o["songForm"],r["formIndex"],name,3700 if role=="Dit" and not cell["lockAr"] else 4050)
            if o.get("take") and len(prompt)>4050:raise ValueError(tr("ACE に渡す文が長すぎます。元プロンプトを短くしてください"))
            if not (o.get("take") or o.get("isolated") or plan.get("quotation")):
                if i >= 0 and len(rows) > 1:
                    prompt = _with_form(prompt, rows, i, name)
                if len(prompt) > 4096:
                    raise ValueError(tr("{0} / {1} の ACE 入力が4096文字を超えます。prompt や plan を短くしてください", cell['name'], name))
            display = tr("合奏") if name==MIX else tr("ドラム") if i<0 else name
            title = tr("打点用素材") if i < 0 else cell["name"]
            if title in ("全曲","選択範囲"):
                title=tr(title)
            elif title.startswith("区間 ") and title[3:].isdecimal():
                title=tr("区間 {0}",title[3:])
            query=dict(name=f"{title} / {display} / {role}",input=prompt,
                       seed=seed_for(o["seed"],name+str(i)+role))
            if o.get("isolated"):query["solo"]=label
            yield cell,role,query


def resolve(o,run,rethink=False):
    return _resolve_items(o,cells(o),run,rethink)


def _resolve_items(o,items,run,rethink=False):
    import mmake
    todo=list(queries(o,items,rethink))
    if todo:
        if o.get("take"):
            for i,(cell,role,query) in enumerate(todo):
                if role=="Dit" and i and todo[i-1][0] is cell and todo[i-1][1]=="Ar":
                    query["performanceIndex"]=i-1
        with tempfile.TemporaryDirectory(prefix="mm-plan-") as tmp:
            folder=Path(tmp)
            request={k:o[k] for k in ("meter","bpm","duration","keyscale") if k in o}
            request.update(queries=[q for _,_,q in todo])
            mmake.write_json(folder/"request.json",request)
            run(folder)
            answers=mmake.read_json(folder/"answers.json")
            if len(answers)!=len(todo):raise ValueError(tr("ACEの提案が不足しています"))
            for (cell,role,_),answer in zip(todo,answers):
                cell[role.lower()]=cell["ai"+role]=song_form.one_line(answer,2048,role)
    return items


def resolve_take(model,take,run):
    """Plan the selected intervals in one ACE session, without re-quantizing to song bars."""
    import mmake
    mmake.check_model(model)
    track=next((t for t in model["tracks"] if t["id"]==take.get("track")),None)
    if not track or track.get("kind")=="drums":raise ValueError(tr("演奏トラックを選んでください"))
    rows,seed=take.get("rows"),take.get("seed")
    if not isinstance(rows,list) or not rows or type(seed)!=int or not 0<=seed<=4294967295:
        raise ValueError(tr("指示の範囲とシードを確認してください"))
    plan=model.get("plan",{})
    prompts=[p for p in model["prompts"] if p["track"]==track["id"] and p.get("active",True)]
    instrument=next((t for t in plan.get("tracks",[]) if t.get("id")==track["id"]),{})
    name=instrument.get("name") or next((p["instrument"] for p in prompts if p.get("instrument")),MIX)
    isolated=bool(track.get("overdub"))
    edited=plan.get("editedPrompt")
    if edited is not None:
        edited=text(edited.strip(),tr("全体プロンプト"),4000)
    bar=bar_seconds(model["meter"],model["bpm"])
    whole=take.get("wholeSong") and not isolated
    form=[]
    if whole:
        for sec in model["sections"]:
            start=round(sec["start"]/bar)
            direction=sec.get("cue","")
            if direction==(plan.get("prompt") or plan.get("intent")):direction=""
            form.append(dict(name=sec["name"],start_bar=start+1,bars=max(1,round(sec["end"]/bar)-start),
                             cue=direction,parts=deepcopy(sec.get("parts",{})),variation_of=sec.get("variation_of")))
    structure=[];items=[];last=0
    for i,row in enumerate(rows):
        a,b=row.get("start"),row.get("end")
        if not (mmake.number(a) and mmake.number(b) and last<=a<b<=model["duration"]+1e-6):
            raise ValueError(tr("元プロンプトの対象範囲が不正です"))
        last=b
        source=song_form.one_line(row.get("source"),4000,tr("元プロンプト"))
        sec=next((s for s in model["sections"] if s["start"]<=a<s["end"]),{})
        # Keep the original fallback in Section: for identical planner input in all locales.
        label=sec.get("name") or "選択範囲"
        prior=next((p for p in reversed(prompts) if p["start"]<=a<p["end"]),{})
        # Replace the direction being edited. Do not feed the superseded wording back to ACE.
        part=isolated or bool(prior.get("cue")) or (whole and bool(sec.get("parts",{}).get(name,{}).get("cue")))
        direction=sec.get("cue","")
        # Edited global context also applies to a local override in a cue-less section.
        if edited is not None:
            song=edited
            if direction==(plan.get("prompt") or plan.get("intent")):direction=""
        else:
            song=(plan.get("prompt") or plan.get("intent","")) if whole or direction or name!=MIX else ""
        form_index=model["sections"].index(sec) if form and sec else None
        if form_index is not None:
            entry=form[form_index]
            if part:entry["parts"].setdefault(name,{})["cue"]=source
            else:entry["cue"]=source if source!=song else ""
        structure.append(dict(name=label,bars=round((b-a)/bar,5),cue=direction if part else source,
                              harmony=sec.get("harmony"),source=source,songContext=song,formIndex=form_index))
        item=dict(section=i,instrument=name,name=label)
        for role in ("Ar","Dit"):
            field=role.lower()
            if field not in row or not (row[field] is None or isinstance(row[field],str)):
                raise ValueError(tr("演奏と音声化の指示を確認してください"))
            value=row[field]
            item["lock"+role]=value is not None
            item[field]=text(value,field,4096) if value is not None and value.strip() else ""
        items.append(item)
    # Song/track descriptions are context only when editing a more specific direction.
    context={k:plan[k] for k in ("harmony","theme","ending") if k in plan}
    if not isolated:context["tracks"]=plan.get("tracks",[])
    options=dict(composition_mode="arrangement",prompt="",take=True,isolated=isolated,plan=context,
                 bpm=model["bpm"],meter=model["meter"],keyscale=model.get("key") or "C major",
                 duration=model["duration"] if whole else last-rows[0]["start"],seed=seed,structure=structure,
                 songForm=form if len(form)>1 else None)
    return _resolve_items(options,items,run)


def finalize(o,mgr):
    """Resolve once before the plan is logged. A confirmed request never starts the planner."""
    import mm_continuous
    ordinary=o.get("composition_mode","standard")=="standard"
    if ordinary and (o.get("score_only") or (o.get("author")!="ace" and not any(o.get(k) for k in ("instructions","ar","dit")))):
        return
    items=resolve(o,lambda folder:mm_continuous.run_gpu(mgr,folder,("describe",)))
    plan=o.setdefault("plan",{})
    plan["instructions"]=items
    for cell in items:
        if cell["section"]<0:plan.update(drum_ar=cell["ar"],drum_dit=cell["dit"])
        elif plan.get("quotation"):
            o["structure"][cell["section"]].update(ar=cell["ar"],dit=cell["dit"])
    if (not ordinary and not plan.get("quotation") and len(items)==len(o["structure"])
            and len(plan["tracks"])==1 and items[0]["instrument"]==MIX
            and len({(c["ar"],c["dit"]) for c in items})==1):
        plan["requestedSections"]=o.pop("structure")
        o["composition_mode"]="standard"
        if plan["tracks"][0]["score"]:o["score"]=plan["tracks"][0]["score"]
        ordinary=True
    if ordinary:
        o["plan_caption"]=items[0]["ar"]
        o["dit"]=items[0]["dit"]


def blueprint(plan,rows,*,prefix=''):
    """Materialize the section grid. A rest starts a new contiguous run on that track."""
    sections=deepcopy(rows)
    lookup={(c["instrument"],c["section"]):c for c in plan["instructions"]}
    prompts=[]
    runs=[]
    for index,inst in enumerate(plan["tracks"]):
        name=inst["name"]
        track="main" if name==MIX and len(plan["tracks"])==1 else prefix+"part"+str(index+1)
        inst["id"]=track
        seed=plan["seed"] if track=="main" else seed_for(plan["seed"],name)
        current=None
        for j,row in enumerate(sections):
            cell=lookup.get((name,j))
            if not cell:
                current=None
                continue
            part=row.get("parts",{}).get(name,{})
            a=row["targetToken"]
            if current is None:
                aid="original" if track=="main" and not j else f"{track}-{j+1}"
                current=dict(track=track,asset=aid,first=a,items=[],seed=seed,score=inst.get("score",""))
                runs.append(current)
            current["last"]=slot(row["end"])
            prev=current["items"][-1] if current["items"] else None
            change=prev and prev["ar"]!=cell["ar"]
            lead=part.get("lead_bars",row["lead_bars"]) if change else 0
            alpha=part.get("alpha",row["alpha"]) if change else 0
            switch=slot(row["targetSeconds"]-lead*plan["bar"])
            item=dict(cell,id=f"{prefix}pr{index+1}-{j+1}",section=row["id"],track=track,asset=current["asset"],
                      start=row["start"],end=row["end"],target=row["start"],switchAt=switch/RATE,
                      switchToken=switch,targetToken=a,leadBars=lead,alpha=alpha,history=4,seed=seed,
                      prefixTokens=switch-current["first"],targetSeconds=row["targetSeconds"],cue=part.get("cue",""))
            current["items"].append(item)
            prompts.append(item)
    for run in runs:
        for k,item in enumerate(run["items"]):
            stop=next((p["switchToken"] for p in run["items"][k+1:] if p["ar"]!=item["ar"]),run["last"])
            a=item["targetToken"]
            item["correctionStop"]=(min(a+RATE,stop) if item["alpha"] else a)/RATE
            item["alphaSeconds"]=round(item["correctionStop"]-a/RATE,5)
            if run["track"]=="main":
                sec=next(r for r in sections if r["id"]==item["section"])
                sec.update({k:item[k] for k in ("ar","dit","switchAt","switchToken","alpha","correctionStop")})
    plan["designSections"]=deepcopy(sections)
    return dict(plan=plan,sections=sections,prompts=prompts,runs=runs)


def request(design,run=None):
    p=design["plan"]
    run=run or design["runs"][0]
    first=run["first"]
    total=run["last"]-first
    weights=[0.]*total
    schedule=[]
    audio=[]
    for r in run["items"]:
        a,b=r["targetToken"]-first,slot(r["correctionStop"])-first
        weights[a:b]=[r["alpha"]]*(b-a)
        if not schedule or schedule[-1]["ar"]!=r["ar"]:
            schedule.append(dict(index=r["switchToken"]-first,ar=r["ar"]))
        if not audio or audio[-1]["dit"]!=r["dit"] or schedule[-1]["index"]==r["switchToken"]-first:
            audio.append(dict(index=a,dit=r["dit"]))
    return dict(method="ar",bpm=p["bpm"],meter=p["meter"],key=p["key"],duration=total/RATE,
                seed=run["seed"],ditSeed=run["seed"],ar=schedule[0]["ar"],dit=audio[0]["dit"],
                length=total,weights=weights,schedule=schedule,ditSchedule=audio,past=[],score=run["score"])
