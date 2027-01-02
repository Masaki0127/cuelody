"""不変の版を作り、検査を通過した工程だけを再開に使う。"""
from i18n import tr
import re
import shutil
import tempfile
import time
from pathlib import Path

from api import OPTIONS, previous
from common import APP, ROOT, config, copy_checked, dumps, moved, read, sha, update
import arrangement_audit
import audio_check
import composition
import mmake
import production
import song_form
from mm_util import atomic

def versions():
    v={"pipeline":"2.1",**{k:sha(APP/(k+".py")) for k in
       ("song_form","composition","production","performance","arrangement_audit","mmake","mm_render",
        "mm_ending","mm_continuous","mm_ace","mm_plan","mm_windows","mm_response","mm_util","audio_check")}}
    path=ROOT/"ace.json"
    if path.exists():
        v["ace"]={k:x for k,x in read(path).items() if k in ("version","code_rev","weights_rev")}
        v["ace"].update(config_hash=sha(path),worker=sha(APP/"ace_worker.py"))
    return v
def safe_title(s):
    t=re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",s)[:60].strip(" .")
    return t if t and not Path(t).is_reserved() else "Untitled"
def check_ref(out,m,rel):
    p=moved(out/rel).resolve()
    if not p.is_relative_to(out) or not p.is_file() or sha(p)!=m["hashes"].get(rel):
        raise ValueError(tr("以前の検査結果とファイルが一致しません ")+rel)
    return p
def write_report(root,m):
    info=m.get("audio_info",{})
    lines=[f"# {m['title']}　{m['run_id']}","",tr("状態　{0}  ", m['state']),tr("保存先　{0}  ", root),
           tr("音源　{0}  ", m.get('audio', m.get('input', ''))),f"SHA-256　{m.get('audio_sha256',tr('未確定'))}  ",
           tr("指定 BPM　{0}　音源の推定 BPM　{1}  ", m['options'].get('bpm', tr('指定なし')), info.get('bpm') or tr('未計測')),
           tr("長さ　{0} ms　{1} Hz　ピーク {2} dBFS", info.get('duration_ms', '—'), info.get('sample_rate', '—'), info.get('peak_dbfs', '—')),
           "",*["- "+str(x) for x in info.get("warnings",[])],""]
    if m["options"].get("score_only"):
        lines=lines[:4]+[tr("内部楽譜の下書きのみ。WAV は生成しません。"),""]
    if m.get("project"):
        lines.extend([tr("Cuelody プロジェクト　[")+m["project"]+"]("+m["project"]+")",""])
    if m.get("plan"):
        lines.extend([tr("生成前の設計　[composition-plan.json](composition-plan.json)"),""])
    if m.get("ending"):
        import mm_ending
        lines.extend(mm_ending.summary(m["ending"]))
    elif info.get("tail") and m["mode"]=="inspect":
        tail=info["tail"]
        lines.extend([tr("## 曲末の波形"), "",
            tr("末尾100ms RMS {0} dBFS　末尾10ms ピーク {1} dBFS", f"{tail['rms100']:.2f}", f"{tail['peak10']:.2f}"),
            tr("波形からモデルの終了理由は判定できません。"),""])
    if m.get("form"):
        form=m["form"]
        lines.extend(arrangement_audit.summary(form) if form["mode"] in ("arrangement","continuous") else song_form.summary(form))
    lines+=[tr("## 確認事項"),"",*["- "+str(x) for x in m.get("warnings",[])]]
    if m.get("error"): lines+=["",m["error"]]
    if m.get("instructions"): lines+=["",m["instructions"]]
    if not m["options"].get("score_only"):
        lines+=["",tr("音源の先頭を0 msとします。音の立ち上がりとの距離やBPMは推定で、演奏意図によるずれを含みます。詳細は report.json を参照してください。")]
    atomic(root/"report.md","\n".join(lines)+"\n")
    atomic(root/"report.json",{k:m[k] for k in ("run_id","state","audio_info","form","score","project","design","plan","composition_mode","ending","warnings","error","instructions") if k in m})

def execute(mgr,spec):
    j=mgr.j
    mode=spec["mode"]
    ws=Path(spec["workspace_dir"])
    prev,parent={},None
    if spec.get("parent"): parent,prev=previous(spec["parent"])
    overrides=spec["options"]
    # Runs recorded by earlier versions can hold options that no longer exist.
    inherited=(OPTIONS|composition.CONTROL)-{"source","output_dir"}
    o={k:v for k,v in prev.get("options",{}).items() if k in inherited}|overrides
    if "source" in overrides:
        for key in composition.CONTROL: o.pop(key,None)
    o.setdefault("seed",int(j[-7:],16))
    o.setdefault("duration",30)
    o.setdefault("meter","4/4")
    if mode=="music" and not o.get("score_only") and not o.get("plan",{}).get("loop"):
        # A long-lived client may have submitted the job before it learned
        # about this option. Never change the mode of a resumed recording.
        o.setdefault("ending_mode","natural")
    src=moved(o["source"]) if o.get("source") else None
    title=safe_title(o.get("title") or prev.get("title") or (src.stem if src else "Untitled"))
    target=Path(o["output_dir"]) if "output_dir" in o else (parent.parent if parent else ws/"outputs"/"cuelody"/title)
    root=(target/j).resolve()
    if root.is_relative_to(ROOT) or root.drive.startswith("\\"): raise ValueError(tr("出力先を変更してください"))
    root.mkdir(parents=True,exist_ok=False)
    m=dict(run_id=j,mode=mode,parent=spec.get("parent"),workspace_dir=str(ws),output_dir=str(root),
           title=title,state="running",stages={},hashes={},versions=versions(),events=mgr.events,
           options=o,warnings=[],started=time.time(),input=str(src) if src else None)
    def save():
        atomic(root/"manifest.json",m)
    def stage(name):
        mgr.stage(name)
        m["stages"][name]="running"
        save()
    def complete(name):
        m["stages"][name]="completed"
        save()
    def hashed(p):
        m["hashes"][p.relative_to(root).as_posix()]=sha(p)
    if "design" in spec:
        m["design"] = "composition-design.json"
        atomic(root/m["design"], spec["design"])
        hashed(root/m["design"])
    def keep_project(path):
        m["project"]=path.relative_to(root).as_posix()
        hashed(path)
    def load_project(path):
        # Check every member and hash. Keep only the verified master for analysis.
        with tempfile.TemporaryDirectory(prefix="mm-open-") as tmp:
            model=mmake.open_project(path,Path(tmp))
            wav=root/"master.wav"
            shutil.copyfile(Path(tmp)/model["master"],wav)
        m["composition_mode"]=model.get("mode","import")
        if "source" in overrides:
            for key in ("bpm","meter","duration"):
                if key not in overrides:
                    o[key]=model[key]
        same=model.get("plan",{}).get("generationMasterHash")==sha(wav)
        if same and model["plan"].get("loop"):
            m["loop"]=True
        if same and model.get("plan",{}).get("endingResult"):
            m["ending"]=model["plan"]["endingResult"]
        form=arrangement_audit.project_form(model,same)
        if form:
            m["form"]=form
            if same and form["mode"]!="arrangement" and model["plan"].get("requested"):
                o["structure"]=model["plan"]["requested"]
        return wav
    def record_score(trace,session_id):
        if trace.get("abc"):
            m["score"]="score.abc"
            atomic(root/m["score"],trace["abc"]+"\n")
            hashed(root/m["score"])
        m["ace_session_id"]=session_id
        atomic(root/"ace-plan.json",{k:v for k,v in trace.items() if k!="abc"})
        hashed(root/"ace-plan.json")
        m["form"]=song_form.audit(o,trace)

    def finish_form():
        stage(tr("曲構成検査"))
        form=m["form"]
        if m.get("ending"):
            audit=m["ending"]
            form["ending"]=audit
            form["warnings"].extend(audit["warnings"])
            form["errors"].extend(tr("曲末　")+v for v in audit["errors"])
        m["warnings"].extend(form["warnings"])
        atomic(root/"structure.json",form)
        hashed(root/"structure.json")
        if form["errors"]:
            if m.get("ending",{}).get("passed") is False:
                m["instructions"]=tr("曲末は要確認です。採用候補と理由を report.md に保存しました。")
                return False
            m["instructions"]=(tr("曲構成が未達です。report.md の要修正区間を聴き、.aim で修正して再検査してください。")
                if form["mode"] in ("arrangement","continuous") else tr("曲構成が未達です。report.md の要修正箇所を確認し、構成またはABCを直して新しい依頼として再実行してください。"))
            return False
        complete(tr("曲構成検査"))
        return True

    def finish(state,error=None):
        m["state"]=state
        m["ended"]=time.time()
        for k,v in m["stages"].items():
            if v=="running": m["stages"][k]=state
        if error: m["error"]=str(error)
        write_report(root,m)
        hashed(root/"report.md")
        hashed(root/"report.json")
        save()
        update(j,result=dumps(dict(output_dir=root,report=root/"report.md",
            audio=(root/m["audio"]) if m.get("audio") else m.get("input"),
            **({"composition_mode":m["composition_mode"]} if "composition_mode" in m else {}),
            **({"ending":{k:m["ending"][k] for k in ("mode","target","actual","passed","selected","retries")}} if "ending" in m else {}),
            **({k:root/m[k] for k in ("design","plan","project") if m.get(k)}),
            **({"score":root/m["score"]} if m.get("score") else {}),
            **({"structure":root/"structure.json","structure_errors":m["form"]["errors"]} if "structure.json" in m["hashes"] else {}),
            **({"instructions":m["instructions"]} if m.get("instructions") else {}))))
        return state
    save()
    update(j,result=dumps(dict(output_dir=root)))
    try:
        ffmpeg=Path(config()["ffmpeg"])
        if not src and prev.get("audio"):
            src=check_ref(parent,prev,prev["audio"])
        if not src and prev.get("input"):
            src=moved(prev["input"])
            if prev.get("input_hash") and sha(src)!=prev["input_hash"]:
                raise ValueError(tr("入力が変わりました。--source で新しい音源を明示してください"))
        if src and src.suffix.lower()==mmake.PROJECT_EXTENSION:
            stage(tr("プロジェクト検証"))
            m["input_project"]=str(src)
            project=root/("song"+mmake.PROJECT_EXTENSION)
            copy_checked(src,project)
            src=load_project(project)
            keep_project(project)
            complete(tr("プロジェクト検証"))
        if src:
            m["input"]=str(src)
            m["input_hash"]=sha(src)
            # Only inherit score evidence for the identical recording, never for a replacement.
            if parent and "source" not in overrides and prev.get("audio_sha256")==m["input_hash"]:
                if prev.get("plan"):
                    m["plan"]="composition-plan.json"
                    shutil.copyfile(check_ref(parent,prev,prev["plan"]),root/m["plan"])
                    hashed(root/m["plan"])
                if prev.get("project") and not m.get("project"):
                    project=root/("song"+mmake.PROJECT_EXTENSION)
                    shutil.copyfile(check_ref(parent,prev,prev["project"]),project)
                    if sha(load_project(project))!=m["input_hash"]:
                        raise ValueError(tr("保存済みプロジェクトと検査済みWAVが一致しません"))
                    (root/"master.wav").unlink()
                    keep_project(project)
                session=prev.get("ace_session_id") or prev.get("ace_result",{}).get("session_id")
                if "ace-plan.json" in prev.get("hashes",{}):
                    trace=read(check_ref(parent,prev,"ace-plan.json"))
                    if prev.get("score"):
                        trace["abc"]=check_ref(parent,prev,prev["score"]).read_text("utf8").strip()
                    record_score(trace,session)
                elif session:
                    record_score(song_form.past_trace(ROOT/"ace/songs/versions",session),session)
        if mode=="inspect":
            if not src: raise ValueError(tr("検査対象がありません"))
            audio=src
        else:
            folder=root/"audio"
            if not o.get("score_only"): folder.mkdir()
            audio=folder/("audio"+(src.suffix.lower() if src else ".wav"))
            if src:
                stage(tr("音源確定"))
                copy_checked(src,audio)
                if sha(audio)!=m["input_hash"]: raise ValueError(tr("入力音源が変更されました"))
                complete(tr("音源確定"))
            else:
                if not o.get("prompt"):
                    raise ValueError(tr("確定音源を指定してください"))
                stage("ACE")
                import mm_plan
                mm_plan.finalize(o,mgr)
                design=production.blueprint(o,title)
                m["composition_mode"]=design["plan"]["mode"]
                m["plan"]="composition-plan.json"
                atomic(root/m["plan"],design)
                hashed(root/m["plan"])
                save()
                update(j,result=dumps(dict(output_dir=root,plan=root/m["plan"],composition_mode=m["composition_mode"])))
                tmp=root/"generating.wav"
                project=root/("song"+mmake.PROJECT_EXTENSION)
                if "runs" in design:
                    import mm_continuous
                    model=mm_continuous.generate(mgr,design,tmp,project,ffmpeg)
                    m["form"]=arrangement_audit.project_form(model)
                elif m["composition_mode"]=="arrangement":
                    model=production.arrange(mgr,design,tmp,project,ffmpeg,mgr.stage)
                    m["ace_sessions"]=[a["session"] for a in model["assets"] if "session" in a]
                    m["form"]=arrangement_audit.project_form(model)
                else:
                    spec_ace={k:o[k] for k in ("duration","seed","prompt","bpm","meter","keyscale","plan_caption","score","score_only") if k in o}
                    result=mgr.generate(dict(output=str(tmp),**spec_ace))
                    trace=result.get("ace_trace",{})
                    record_score(trace,result.get("session_id"))
                    if not o.get("score_only"):
                        model=production.standard(tmp,result,design,m["form"],project,mgr)
                if not o.get("score_only"):
                    if model["plan"].get("endingResult"):
                        m["ending"]=model["plan"]["endingResult"]
                    keep_project(project)
                    tmp.rename(audio)
                complete("ACE")
                if o.get("score_only"):
                    if not m.get("score"): raise ValueError(tr("ACEの楽譜が取得できませんでした"))
                    return finish("completed" if finish_form() else "partial")
        stage(tr("音源検査"))
        if src and src==root/"master.wav":
            if mode=="inspect":
                hashed(src)
            else:
                src.unlink()
                m["input"]=m["input_project"]
                m["input_hash"]=m["hashes"][m["project"]]
        try:
            info=audio_check.audio_info(audio,ffmpeg,m.get("form",{}).get("sections"))
        except audio_check.SilentAudio as exc:
            if not m.get("project") or not m.get("form"): raise
            meta=mmake.wav_info(audio)
            length=meta["duration"]
            m["form"]["errors"].append(tr("0.000〜{0}秒　{1}", f'{length:.3f}', exc))
            info=dict(duration_ms=round(length*1000),sample_rate=meta["rate"],warnings=[str(exc)],silent=True,
                      silence_ms=[[0,round(length*1000)]],onsets_ms=[],section_stats=[])
        if (mode=="inspect" and not m.get("ending") and info.get("tail")
                and not m.get("loop") and not m.get("form",{}).get("loop")):
            tail=info["tail"]
            if not tail["quiet"]:
                info["warnings"].append(tr("末尾に強い音が残っています。意図した終わり方か確認してください"))
            if tail["restartAt"] is not None:
                info["warnings"].append(tr("{0}秒付近　余韻の後の再発音を確認してください", f"{tail['restartAt']:.3f}"))
        m["audio_info"]={k:v for k,v in info.items() if k not in ("onsets_ms","section_stats")}
        m["audio_sha256"]=sha(audio)
        if mode!="inspect":
            m["audio"]=audio.relative_to(root).as_posix()
            hashed(audio)
        complete(tr("音源検査"))
        if m.get("form"):
            if m.get("ending"):
                m["form"]["ending"]=m["ending"]
            if m["form"]["mode"] in ("arrangement","continuous"):
                arrangement_audit.check_audio(m["form"],info)
            else:
                song_form.check_audio(m["form"],o,info)
            finish_form()
        return finish("partial" if m.get("form",{}).get("errors") else "completed")
    except Exception as exc:
        finish("cancelled" if isinstance(exc,InterruptedError) else "failed",exc)
        raise
