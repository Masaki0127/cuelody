"""Private GPU worker. Only called with an app-owned staging directory.
Uses the local ACE Music v1 Flash weights, never an online provider.
"""
import os, sys, json, argparse, re
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from i18n import tr
from mm_util import ACE_VERSION, OFFLINE, ace_env, install_root
from mm_windows import CONTEXT, windows

BASE=install_root()/"ace"
def configure():
    if not Path(sys.executable).samefile(BASE/"rocm/Scripts/python.exe"):
        raise RuntimeError(tr("ACE 専用環境で実行してください"))
    from importlib.metadata import version
    if version("acemusic")!=ACE_VERSION:
        raise RuntimeError(tr("ACE Music {0} が必要です。uv run engine/setup_ace.py を実行してください", ACE_VERSION))
    os.environ.update(**OFFLINE,**ace_env(BASE),PYTHONDONTWRITEBYTECODE="1",ACEMUSIC_LOOP_DEPTH="2",
        ACEMUSIC_WEIGHT_BITS="4",ACEMUSIC_NANOVLLM_BITS="4")
    from acemusic.host.logging_setup import configure as logs
    logs("dynamic")

def notify(line):
    print("MM:"+line, flush=True)

def text_ids(request, caption, tokenizer):
    from acemusic.lm import contract
    import yaml
    desc=dict(bpm=request["bpm"],keyscale=request["key"],timesignature=request["meter"].split("/")[0],
              duration=request.get("planDuration",request["duration"]),language='unknown',caption=caption)
    if request.get("ending") or "planDuration" in request:
        # Match ACE's own plan spelling for given fields. A quoted beat
        # count or a superfluous decimal is a different sequence to the LM.
        desc["timesignature"]=int(desc["timesignature"])
        for field in ("duration","bpm"):
            if float(desc[field]).is_integer():desc[field]=int(desc[field])
    thought='<think>\n'+yaml.safe_dump(desc,allow_unicode=True,sort_keys=True)+'</think>'
    score=request.get("score","").strip()
    text=contract.build_chat_prompt(contract.prepare_user_prompt(caption,"")+"\n\n# Reference\nnone\nuse_abc: "+str(bool(score)).lower())
    if "styleCodes" in request:
        # A style passage goes in ACE's reference slot, never in the performance prefix.
        style=request["styleCodes"]
        if (not isinstance(style,list) or not 1<=len(style)<=500 or
                any(type(v) is not int or not 0<=v<32768 for v in style)):
            raise ValueError(tr("スタイル参照は最大20秒の演奏トークンです"))
        text=contract.add_style(text,style,slot=True,turn=False)
    plan=contract.replace_cot_caption(thought,caption)
    if score:
        plan+="\n<abc>\n"+score+"\n</abc>"
    return tokenizer.encode(text+plan+"\n\n",add_special_tokens=False).ids

# Only used to rank ACE suggestions. Free-form instrument names and handwritten
# captions never have to match this vocabulary.
_OTHER_SOUND=re.compile(r"\b(?:piano|harp|guitar|violin|viola|cello|flute|saxophone|trumpet|clarinet|"
                        r"banjo|accordion|organ|synthesizer|synth|drums?|bass|orchestra|vocals?|choir)s?\b",re.I)
_BACKING=re.compile(r"\b(?:accompanied by|accompaniment|backing band|rhythm section|joined by|full band)\b",re.I)

def backing_mentions(value,subject):
    subjects={s.lower().rstrip("s") for s in _OTHER_SOUND.findall(subject)}
    others={s.lower().rstrip("s") for s in _OTHER_SOUND.findall(value)}-subjects
    return len(others)+len(_BACKING.findall(value))

def proposal(lm,r,item,folder,seed):
    from acemusic.options import validate_options
    caption=item["input"]
    options=validate_options(dict(caption=caption,lyrics="",bpm=r.get("bpm"),duration=r["duration"],
        seed=seed,timesignature=r["meter"],keyscale=r.get("keyscale"),abc=False,music=False))
    meta={}
    def receive(event,**fields):
        if event=="metadata":meta.update(fields.get("condition") or {})
        if event=="error":raise ValueError(fields["message"])
    job=dict(options=options,cancel=str(folder/"cancel"))
    if item.get("solo"):
        # Constrain the subject of the ACE plan. Human edits and confirmed
        # captions bypass planning completely.
        from acemusic.lm import contract
        chat=contract.build_chat_prompt(contract.prepare_user_prompt(caption,"")+"\n\n# Reference\nnone\nuse_abc: false")
        heading=f"<think>\nbpm: {r['bpm']}\ncaption: Unaccompanied solo {item['solo']}"
        job["state"]=dict(stage="plan",prefix=lm.encode(chat),ids=lm.encode(heading),music_tokens=[])
    lm.run(job,receive)
    value=" ".join(str(meta.get("caption") or "").split())
    if not value or value==caption or meta.get("caption_source")!="cot":
        raise ValueError(item["name"]+tr(" の説明を生成できませんでした。再提案または手入力してください"))
    if item.get("solo"):
        # Later sentences often describe the development of a whole band.
        value=re.split(r"(?<=[.!?])\s+",value,maxsplit=1)[0]
    return value

def with_performance(item,answers):
    if "performanceIndex" not in item:return item
    # The paired DiT plan can use the just-generated AR text without loading the LM again.
    room=4050-len(item["input"])
    context="\nPerformance: "+answers[item["performanceIndex"]]
    return dict(item,input=item["input"]+context[:room]) if room>40 else item

def describe(r,folder):
    """Run ACE's plan stage only. Never build music captions from keywords."""
    from acemusic.backend.pytorch.lm_nanovllm import AceMusicFlashNanoVLLMLM
    import torch
    answers=[]
    with torch.inference_mode():
        lm=AceMusicFlashNanoVLLMLM(BASE/"models/lm",device="cuda",eager=False)
        try:
            for i,item in enumerate(r["queries"]):
                item=with_performance(item,answers)
                notify(tr("ACE · 指示を提案中 {0}/{1}　{2}", i + 1, len(r['queries']), item['name']))
                value=proposal(lm,r,item,folder,item["seed"])
                if item.get("solo"):
                    score=backing_mentions(value,item["solo"])
                    for retry in (1,2):
                        if not score:break
                        notify(tr("ACE · 独奏の指示を再提案中　{0}", item['name']))
                        candidate=proposal(lm,r,item,folder,(item["seed"]+retry)%2147483648)
                        n=backing_mentions(candidate,item["solo"])
                        if n<score:value,score=candidate,n
                answers.append(value)
        finally:
            lm.close()
    (folder/"answers.json").write_text(json.dumps(answers,ensure_ascii=False),encoding="utf8")

def other_cache(owner,torch):
    # Two independent recurrent and attention caches; weights are shared.
    from copy import copy
    aux=copy(owner); aux.kv=copy(owner.kv); aux.gdn=copy(owner.gdn)
    for old,new,keys in [(owner.kv,aux.kv,("ctx","k","v","_slot")),(owner.gdn,aux.gdn,("conv","rec")),
                          (owner,aux,("_inputs","_positions"))]:
        for k in keys:setattr(new,k,torch.zeros_like(getattr(old,k)))
    aux._graph=aux._hidden=aux._before_verify=None
    return aux
def prefill(runner, inputs):
    runner.model.attach(runner.kv,runner.gdn)
    out=runner.prefill(inputs).float().clone()
    runner.capture()
    return out

def sample_row(lm, logits, recipe, history, generator, vocab, stops, bonus):
    # The projected head is sorted by tokenizer ID. Stop rows can precede
    # the music rows. Never interpret the sampled row number as a music code.
    if stops:
        logits=logits.clone()
        if bonus is None:
            logits[stops]=-float("inf")
        elif bonus:
            logits[stops]+=bonus
    return vocab[int(lm.pick(logits,"music",recipe,history,generator))]


def make_codes(r,options,trace):
    import torch
    from tokenizers import Tokenizer
    from acemusic.backend.pytorch.lm_nanovllm import AceMusicFlashNanoVLLMLM
    notify(tr("ACE · 演奏モデル読込中"))
    tok=Tokenizer.from_file(str(BASE/"models/lm/tokenizer.json"))
    with torch.inference_mode():
        lm=AceMusicFlashNanoVLLMLM(BASE/"models/lm",device="cuda",eager=False)
        runner=lm.runner
        try:
            ending=r.get("ending")
            resume=r.get("resumeAt",0)
            vocab=lm.stage_ids("music",not ending)
            if [z for z in vocab if z not in lm.stops]!=list(range(lm.first,lm.first+32768)):
                raise RuntimeError(tr("ACE の語彙と保存済みコードに互換性がありません"))
            lm.row_of={u:j for j,u in enumerate(vocab)}
            stops=[lm.row_of[x] for x in lm.stops] if ending else []
            if ending and (not stops or len(r["past"])!=resume):
                raise ValueError(tr("終了信号または演奏の再開位置が不正です"))
            runner.set_vocabulary(vocab)
            # Quoted bars condition the answer but remain separate, fixed
            # clips on the timeline. Never include them twice in the output.
            context=r.get("arContext",[])
            prefix=[lm.first+v for v in context+r["past"]]
            gen=torch.Generator(device=runner.device).manual_seed(r["seed"])
            rows=r.get("schedule") or [dict(index=0,ar=r["ar"])]
            prev=r.get("previous") or r["ar"]
            frames=ending["maxFrames"] if ending else r["length"]
            if ending:trace["endReason"]="length"
            other=None
            for i,row in enumerate(rows):
                start=max(row["index"],resume)
                # Permit a stop *after* the last admissible code, even at 600 s.
                stop=rows[i+1]["index"] if i+1<len(rows) else frames+int(bool(ending))
                cap=row["ar"]
                if stop<=start:
                    prev=cap
                    continue
                w=r["weights"][start:stop]
                w=w+[0.]*(stop-start-len(w))
                contrast=prev!=cap and any(w)
                trace["prefixTokens"].append(len(prefix)-len(context))
                ids=r.get("nativePrefix") or text_ids(r,cap,tok)
                if len(ids)+len(prefix)+(stop-start)+8>runner.context:
                    raise ValueError(tr("演奏区間と参照履歴がモデルの範囲を超えます"))
                if contrast:
                    if other is None:
                        other=other_cache(runner,torch)
                        other.set_vocabulary(vocab)
                    reference_ids=text_ids(r,prev,tok)
                    if len(reference_ids)+len(prefix)+len(w)+8>runner.context:
                        raise ValueError(tr("確率補正用の直前の指示と履歴がモデルの上限を超えます"))
                    ref=prefill(other,reference_ids+prefix)
                    last=max(j for j,wt in enumerate(w) if wt)
                logits=prefill(runner,ids+prefix)
                lm.ring=None
                for j in range(stop-start):
                    if (start+j)%25==0: notify(tr("ACE · 音楽トークン %d / %d")%(start+j,frames))
                    if contrast and w[j]:
                        z=logits+w[j]*(logits-ref)
                        trace["correctedTokens"]+=1
                    else:
                        z=logits
                    bonus=ending["bonus"] if ending and start+j>=ending["minFrames"] else None
                    value=sample_row(lm,z,options["sampling"]["music"],prefix,gen,vocab,stops,bonus)
                    if value in lm.stops:
                        trace["endReason"]="stop"
                        break
                    if start+j==frames:break
                    prefix.append(value)
                    if start+j+1<stop:
                        if contrast and j<last:
                            other.model.attach(other.kv,other.gdn)
                            ref=other.decode(value).float()
                            runner.model.attach(runner.kv,runner.gdn)
                        logits=runner.decode(value).float()
                prev=cap
            if ending:trace["actualFrames"]=len(prefix)-len(context)
            return [v-lm.first for v in prefix[len(context):]]
        finally:
            runner.model.attach(runner.kv,runner.gdn)
            lm.close()

def render_codes(codes,request):
    """The suffix belongs to DiT only. codes.json must remain the AR output."""
    following=request.get("following",[])
    if not isinstance(following,list) or len(following)>CONTEXT or len(codes)<2:
        raise ValueError(tr("音声化の後続トークンが不正です"))
    combined=codes+following
    if len(combined)>15000 or not all(type(v)==int and 0<=v<32768 for v in combined):
        raise ValueError(tr("音声化するトークンの長さまたは値が不正です"))
    return combined

def output_pcm(pcm,frames,kept):
    import numpy as np
    if len(pcm)!=frames*1920 or not np.isfinite(pcm).all():
        raise ValueError(tr("ACEの出力サンプル数・音量を確認してください"))
    output=pcm[:kept*1920]
    if float(np.max(np.abs(output)))<1e-5:
        raise ValueError(tr("ACEの出力サンプル数・音量を確認してください"))
    return output

def run(stage,folder):
    configure()
    from acemusic.options import validate_options
    import numpy as np
    r=json.loads((folder/"request.json").read_text("utf8"))
    if stage=="describe":return describe(r,folder)
    args=dict(caption=r["ar"],seed=r["seed"],bpm=r["bpm"],timesignature=r["meter"],keyscale=r["key"],
              duration=r["duration"],abc=False,streaming=True,fixed_window=True,redo=16)
    options=validate_options(args)
    if stage=="ar":
        trace={"correctedTokens":0,"prefixTokens":[]}
        codes=make_codes(r,options,trace)
        (folder/"ar-trace.json").write_text(json.dumps(trace),encoding="utf8")
        (folder/"codes.json").write_text(json.dumps({"rate":25,"codes":codes}),encoding="utf8")
        return
    from acemusic.backend import add_model_arguments,worker_commands
    from acemusic.pipeline import Pipeline
    from acemusic.audio_output import committed_pcm
    from acemusic.session import Session
    original=json.loads((folder/"codes.json").read_text("utf8"))["codes"]
    codes=render_codes(original,r)
    if r.get("ending") and len(codes)==r.get("resumeAt") and codes==r["past"]:
        # The first prediction after a native length limit can be EOS.
        # There are no new frames to synthesize in that case.
        return
    parser=argparse.ArgumentParser()
    add_model_arguments(parser)
    cfg=parser.parse_args(["--backend","pytorch","--lm-backend","nanovllm","--models",str(BASE/"models"),
                           "--audio-device","cuda:0","--bits","4"])
    commands=worker_commands(cfg)
    commands.pop("lm",None)
    notify(tr("ACE · 音声化モデル読込中"))
    from acemusic.timeline import Window
    p=Pipeline(commands,folder/"logs",quiet=True)
    try:
        for wk in dict.fromkeys(p.workers.values()):wk.wait_ready()
        options["duration"]=len(codes)/25
        options["seed"]=r.get("ditSeed",r["seed"])
        s=Session(folder,options)
        cond=dict(caption=r["dit"],lyrics="",duration_seconds=len(codes)/25,bpm=r["bpm"],
                  timesignature=r["meter"].split("/")[0],keyscale=r["key"],vocal_language="unknown",caption_source="given")
        s.state=dict(condition=cond,music_tokens=codes,lm_complete=True,music_limit=len(codes),stage="music")
        s.status="running"
        notify(tr("ACE · 固定トークンを音声化"))
        schedule=r.get("ditSchedule")
        resume=r.get("resumeAt",0)
        if resume:
            # The first resumed window reads the old acoustic context but
            # commits samples only from the branch point. No discarded tail.
            latent=np.load(folder/"prefix.npy",allow_pickle=False)
            audio=np.fromfile(folder/"prefix.f32","<f4").reshape(-1,2)
            if (latent.shape!=(resume,s.timeline.latent_dim) or len(audio)!=resume*1920
                    or not np.isfinite(latent).all() or not np.isfinite(audio).all()):
                raise ValueError(tr("保持する演奏と音声化の履歴が一致しません"))
            s.timeline.latent=latent
            s.timeline.committed=len(audio)
            s.timeline.retake=True
            s.append(0,audio,retained=True)
        if not schedule:
            p.prepare_dit_condition(cond,seed=options["seed"]).receive()
            p.render_ready(s,closed=True)
        else:
            previous=None
            for entry in windows(len(codes),schedule,resume):
                caption=entry.pop("dit")
                if caption!=previous:
                    s.state["condition"]={**cond,"caption":caption}
                    p.prepare_dit_condition(s.state["condition"],seed=options["seed"]).receive()
                    previous=caption
                notify(tr("ACE · 音声化 {0} / {1} 秒", f"{entry['end'] / 25:.2f}", f'{len(codes) / 25:.2f}'))
                p.render_window(s,Window(**entry))
            s.append(*s.timeline.finish())
        pcm=output_pcm(committed_pcm(s.pcm),len(codes),len(original))
        pcm.tofile(folder/"render.f32")
        if r.get("retainLatent"):
            np.save(folder/"latent.npy",s.timeline.latent,allow_pickle=False)
        (folder/"result.json").write_text(json.dumps(dict(options=options,condition=cond,ditSchedule=schedule,
            windows=[{k:e.get(k) for k in ("start","end","locked","redo","steps","sampler")}
                     for e in s.events if e["event"]=="dit"]),ensure_ascii=False),encoding="utf8")
        notify(tr("ACE · 音声化完了"))
    except RuntimeError as exc:
        # Read the failing worker's diagnostic while its temporary logs still exist.
        cause=p.why(exc)
        if cause and cause!=str(exc):raise RuntimeError(cause) from exc
        raise
    finally:p.close()

if __name__=="__main__":
    run(sys.argv[1],Path(sys.argv[2]).resolve())
