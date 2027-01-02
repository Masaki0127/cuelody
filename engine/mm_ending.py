"""End-of-song decisions for new compositions. Never trim, pad or fade a master."""
from __future__ import annotations
from i18n import tr

from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
import shutil

import numpy as np

import mmake
import mm_render
from mm_util import bar_seconds

RATE = 25
STRIDE = mm_render.SR // RATE
BONUSES = (0, 6, 8)


def enabled(plan):
    return plan.get("ending_mode") == "natural" and not plan.get("loop")


def bounds(plan, last_start=0, *, score=False):
    """Use absolute 25 Hz positions. A score and the last cue are hard constraints."""
    target = plan["duration"]
    bar = bar_seconds(plan["meter"], plan.get("bpm") or 120)
    slack = min(8, max(4, 2 * bar), target * .2)
    lower = max(1, target - slack, min(target, last_start + min(bar, .4)))
    if score:
        lower = target
    upper = min(600, target + slack)
    first = max(0, target - min(8 * bar, 16, target / 2))
    return dict(minFrames=math.ceil(lower * RATE - 1e-7),
                maxFrames=math.floor(upper * RATE + 1e-7),
                branch=2 * math.ceil(first * RATE / 2 - 1e-7), bonus=0)


def measure(pcm, rate=mm_render.SR, offset=0):
    """Measure the stereo tail without cancelling out-of-phase channels."""
    def db(x):
        return round(20 * math.log10(max(float(x), 1e-6)), 2)

    def rms(x):
        return math.sqrt(float(np.mean(x*x, dtype=np.float64))) if x.size else 0.

    x = np.asarray(pcm[-5*rate:], dtype=np.float32)
    if not len(x) or not np.isfinite(x).all():
        raise ValueError(tr("曲末の音声が空または不正です"))
    width = max(1,round(.1*rate))
    end = db(rms(x[-width:]))
    peak = db(np.max(np.abs(x[-max(1,round(.01*rate)):])))
    drop = round(db(rms(x[:-width])) - end, 2)
    # A rest before a deliberate final hit cannot by itself reject a song.
    width = max(1,round(.02*rate))
    quiet = 0
    restart = None
    for i in range(0, len(x)-width+1, width):
        level = db(rms(x[i:i+width]))
        if level <= -50:
            quiet += 1
        elif level > -28:
            if quiet >= 4:
                restart = round((offset + len(pcm) - len(x) + i)/rate, 3)
            quiet = 0
        elif quiet < 4:
            quiet = 0
    return dict(rms100=end, peak10=peak, dropDb=drop, restartAt=restart,
                quiet=(end <= -40 or drop >= 18) and peak <= -30)


@dataclass
class Stream:
    """Only retained for the lifetime of a new generation job."""
    request: dict
    latent: Path
    reason: str
    gain: float = 1.


def prepare_run(plan, run, req):
    """Only the final uninterrupted performance on a track may choose its end."""
    first = run["first"]
    lim = bounds(plan, run["items"][-1]["start"], score=bool(run.get("score")))
    for k in ("minFrames", "maxFrames"):
        lim[k] -= first
    lim["minFrames"] = max(lim["minFrames"], req["ditSchedule"][-1]["index"]+1,
                            req["schedule"][-1]["index"]+1, 2)
    lim["branch"] = max(0, lim["branch"]-first)
    req.update(ending=lim, retainLatent=True)


def native_stream(m, folder, directory, trace, a, voiced=None):
    """Reuse the native LM's exact chat/ABC prefix and the matching DiT checkpoint."""
    plan = m["plan"]
    state = mmake.read_json(directory/"session.json")
    checkpoint = directory/state["checkpoint"]
    with np.load(checkpoint, allow_pickle=False) as z:
        doc = json.loads(z["metadata"].item())
        if doc["id"] != a["session"] or doc["attempt"] != state["attempt"]:
            raise ValueError(tr("曲末の参照元セッションが一致しません"))
        st = doc["state"]
        if not voiced and "latent" in z:
            np.save(folder/"native.npy", z["latent"], allow_pickle=False)
    count = len(st["music_tokens"])
    rows = plan.get("requestedSections") or m.get("sections",[])
    start = rows[-1]["start"] if rows else 0
    clock = dict(plan, bpm=m["bpm"], meter=m["meter"])
    lim = bounds(clock, start, score=bool(plan.get("score")))
    req = dict(length=count, bpm=m["bpm"], meter=m["meter"], duration=plan["duration"],
               key=m["key"] or "C major", seed=a["seed"], ditSeed=a["ditSeed"],
               ar=a["prompt"], dit=a["dit"], past=[], weights=[0]*count,
               schedule=[dict(index=0, ar=a["prompt"])],
               ditSchedule=[dict(index=0, dit=a["dit"])], ending=lim,
               nativePrefix=st.get("prefix"), score=a.get("score",""))
    return Stream(req, voiced or folder/"native.npy", trace.get("music_end","unknown"),
                  a.get("gainRatio",1.))


def _read(folder, asset):
    return mm_render.read(mmake.media_path(folder,asset["wav"]))


def _asset(m, aid):
    return next(a for a in m["assets"] if a["id"] == aid)


def branch_at(pcm, lim):
    """Prefer a real lull in the permitted ending window, before a new attack.

    The retained prefix is only a starting point. Require fresh decoding and
    a separate model stop, even when the original is already quiet there.
    """
    first = max(lim["branch"],lim["minFrames"])
    n = min(len(pcm)//STRIDE,lim["maxFrames"])
    if n-first>=4:
        x=pcm[first*STRIDE:n*STRIDE].reshape(n-first,-1)
        quiet=np.mean(x*x,axis=1,dtype=np.float64)<=1e-5
        spans=np.flatnonzero(np.diff(np.r_[False,quiet,False])).reshape(-1,2)
        for lo,hi in reversed(spans):
            if hi-lo>=4 and first+lo+3<=lim["maxFrames"]-RATE:
                return (first+int(lo)+1)//2*2
    return min(lim["branch"],n,lim["minFrames"]-1)


def _retry(base, folder, stream, aid, round_no, run_gpu, *, extend=False):
    """Branch from the initial candidate, never from a rejected retry."""
    import mm_continuous
    import mm_plan
    asset = _asset(base, aid)
    codes = mmake.read_codes(folder/asset["tokens"])
    req = deepcopy(stream.request)
    lim = req["ending"]
    pcm = _read(folder,asset)
    at = len(codes) if extend else branch_at(pcm,lim)
    if not extend:
        lim["minFrames"]=max(lim["minFrames"],at+1)
    if at >= lim["maxFrames"] or at < 0 or not codes:
        raise ValueError(tr("終盤を生成できる範囲がありません"))
    seed = mm_plan.seed_for(req["seed"], "ending-"+str(round_no))
    lim["bonus"] = BONUSES[round_no]
    stage = folder/f"end-{aid}-{round_no}"
    stage.mkdir()
    req.update(seed=seed, ditSeed=seed, past=codes[:at], resumeAt=at, retainLatent=False)
    if at:
        if not stream.latent.is_file():
            raise ValueError(tr("音声化の再開履歴がありません"))
        latent = np.load(stream.latent, allow_pickle=False)
        if len(latent) < at:
            raise ValueError(tr("終盤の参照履歴が不足しています"))
        np.save(stage/"prefix.npy",latent[:at],allow_pickle=False)
        prefix = pcm[:at*STRIDE]
        prefix.tofile(stage/"prefix.f32")
    del pcm
    mmake.write_json(stage/"request.json",req)
    run_gpu(stage)
    trace = mmake.read_json(stage/"ar-trace.json")
    if extend and trace["actualFrames"]==at:
        if (trace["endReason"]!="stop" or at<lim["minFrames"] or trace["prefixTokens"]!=[at]
                or mmake.read_codes(stage/"codes.json")!=codes):
            raise ValueError(tr("元の演奏の直後の終了信号を確認できません"))
        return dict(asset,retainedFrames=at,tailSeed=seed,endReason="stop")
    data, _, result = mm_continuous.read_render(stage,req,gain=stream.gain)
    if at and not np.array_equal(data[:at*STRIDE],prefix):
        raise ValueError(tr("再試行で前半の波形が変化しました"))
    if np.max(np.abs(data[at*STRIDE:])) >= 1:
        raise ValueError(tr("終盤の音量が上限を超えました"))
    # Separate temp media let the selector discard a candidate without altering the parent.
    stem = f"ending-{aid}-{round_no}"
    wav, tokens = f"audio/stems/{stem}.wav", f"tokens/{stem}.json"
    mm_render.write(folder/wav,data)
    shutil.copyfile(stage/"codes.json",folder/tokens)
    changed = dict(asset, wav=wav, tokens=tokens, duration=len(data)/mm_render.SR,
                   windows=result["windows"], condition=result["condition"], settings=result["options"],
                   ditSchedule=req["ditSchedule"], schedule=req["schedule"],
                   retainedFrames=at, tailSeed=seed, endReason=trace["endReason"])
    if "session" in changed:
        changed["parentSession"] = changed.pop("session")
    return changed

def align(m, streams):
    """Resize only generated ends. Rests and sample placement belong to the score."""
    target = m["plan"]["duration"]
    ends = {}
    samples = {a["id"]: a["duration"] for a in m["assets"]}
    for c in m["clips"]:
        if c["asset"] in streams:
            c["out"] = samples[c["asset"]]
            c["end"] = round(c["start"] + c["out"] - c["in"], 9)
            ends[c["asset"]] = c["end"]
    last_hit = max((d["time"] + min(12.,samples[d["asset"]]) for d in m["drums"]
                    if not d.get("mute") and not d.get("guide") and d.get("velocity",1)>0), default=0.)
    final = max([*ends.values(), min(600.,last_hit), target if not streams else 0.])
    m["duration"] = round(final*mm_render.SR)/mm_render.SR
    # Section, clip and prompt starts are never moved. The original grid
    # (including bars) remains in the plan for inspection and reproduction.
    # An early stop in the native generator can precede a mandatory cue.
    # Keep the requested grid in the plan. A short fallback gets only the
    # actually available range and will be rejected by the bounds check.
    m["sections"]=[s for s in m["sections"] if s["start"]<m["duration"]]
    m["prompts"]=[p for p in m["prompts"] if p["start"]<ends.get(p.get("asset"),m["duration"])]
    if m["sections"]:
        last = m["sections"][-1]
        last["end"] = m["duration"]
        if "correctionStop" in last:
            last["correctionStop"] = min(last["correctionStop"], m["duration"])
    terminal = {p["asset"]:p for p in m["prompts"] if p.get("asset") in ends and p.get("active",True)}
    for p in m["prompts"]:
        if p.get("asset") in ends and p.get("active",True):
            end = ends[p["asset"]]
            if p is terminal[p["asset"]] or p["end"]>end:
                p["end"] = end
            if "correctionStop" in p:
                p["correctionStop"] = min(p["correctionStop"], end)
                p["alphaSeconds"] = round(max(0,p["correctionStop"]-p["start"]),5)
    by_track = {c["track"]:ends[c["asset"]] for c in m["clips"] if c["asset"] in ends}
    for lane in m["automation"]:
        if lane["param"]=="alpha":
            end = by_track.get(lane["track"],m["duration"])
            pts = [v for v in lane["points"] if v["time"]<end]
            if pts and pts[-1]["value"] and pts[-1]["time"]<end-.001:
                pts.append(dict(time=round(end-.001,6),value=pts[-1]["value"]))
            lane["points"] = pts + [dict(time=end,value=0.)]
    return last_hit <= 600.


def _assess(m, folder, streams, path, round_no, placement_ok):
    pcm=mm_render.read(path)
    master = measure(pcm)
    details = []
    errors = []
    if not np.any(pcm):
        errors.append(tr("合奏が全編無音です"))
    del pcm
    if not placement_ok:
        errors.append(tr("固定された打音の末尾が600秒を超えます"))
    for aid, stream in streams.items():
        a = _asset(m, aid)
        reason = a.get("endReason",stream.reason)
        n = round(a["duration"]*RATE)
        lim = stream.request["ending"]
        stats = measure(_read(folder,a))
        complete = lim["minFrames"] <= n <= lim["maxFrames"]
        details.append(dict(asset=aid, endReason=reason, seconds=a["duration"],
                            seed=a.get("tailSeed",a["seed"]),retainedFrames=a.get("retainedFrames",0),
                            inRange=complete, **stats))
        if not complete:
            errors.append(tr("{0} の曲末が最終区間または許容時間に収まりません", aid))
        if reason != "stop":
            errors.append(tr("{0} の終了信号を確認できません（{1}）", aid, reason))
        if not stats["quiet"]:
            errors.append(tr("{0} の演奏が減衰する前に終了しました", aid))
    if not master["quiet"]:
        errors.append(tr("合奏の末尾に強い音が残っています"))
    return dict(attempt=round_no+1, bonus=BONUSES[round_no], seconds=m["duration"],
                master=master, streams=details, errors=errors, passed=not errors)


def rank(row):
    streams = row["streams"]
    return (not row["errors"], all(x["inRange"] for x in streams),
            sum(x["endReason"]=="stop" for x in streams),
            sum(x["quiet"] for x in streams), row["master"]["quiet"],
            -row["master"]["rms100"], -row["master"]["peak10"])

def _replace(m, changed):
    old = _asset(m,changed["id"])
    old.clear()
    old.update(changed)


def failed_attempt(folder, assets, round_no, error):
    """Keep the seed and decoder result even when a render is discarded."""
    evidence=[]
    for aid in assets:
        stage=folder/f"end-{aid}-{round_no}"
        if not (stage/"request.json").is_file():continue
        request=mmake.read_json(stage/"request.json")
        trace=mmake.read_json(stage/"ar-trace.json") if (stage/"ar-trace.json").is_file() else {}
        evidence.append(dict(asset=aid,seed=request["seed"],retainedFrames=request["resumeAt"],
                             endReason=trace.get("endReason","unknown"),
                             seconds=trace["actualFrames"]/RATE if "actualFrames" in trace else None))
    return dict(attempt=round_no+1, bonus=BONUSES[round_no], seconds=None, master=None,
                streams=evidence,errors=[error],passed=False,discarded=True)


def finish(m,folder,mgr,streams,*,native=False):
    """Evaluate complete mixes before publishing a project. Retry failed stems only."""
    import mm_continuous
    play = lambda stage: mm_continuous.run_gpu(mgr,stage)
    master = folder/m["master"]
    plan = m["plan"]
    target = plan["duration"]
    base = deepcopy(m)
    for aid,stream in streams.items():
        _asset(base,aid)["endReason"] = stream.reason
    # Native ACE normally caps decoding right at the requested duration.
    # Give a length-limited song its unmodified, zero-bias continuation first.
    candidate = deepcopy(base)
    failures = []
    if native:
        for aid, stream in streams.items():
            count = round(_asset(base,aid)["duration"]*RATE)
            limits=stream.request["ending"]
            if ((stream.reason=="length" or count<limits["minFrames"]) and stream.request["nativePrefix"]
                    and stream.latent.exists() and count < limits["maxFrames"]):
                mgr.stage(tr("曲末の余韻と終了信号を待っています"))
                try:
                    change = _retry(base,folder,stream,aid,0,play,extend=True)
                    _replace(candidate,change)
                except (ValueError,RuntimeError,TimeoutError) as exc:
                    failures.append(tr("継続生成　{0}", str(exc)[:250]))
    attempts = []
    best = winner = None
    retries = 0
    for i in range(len(BONUSES)):
        mgr.stage(tr("曲末の検査　候補 {0}/3", i + 1))
        if i:
            # Retry from the same source every time. Keep already accepted
            # instruments byte-identical when a different instrument failed.
            candidate = deepcopy(winner)
            retry = [s["asset"] for s in best["streams"] if
                     s["endReason"]!="stop" or not s["quiet"] or not s["inRange"]]
            if not retry and not best["master"]["quiet"]:
                retry = list(streams)
            if not retry:break
            if native and any(not streams[key].request.get("nativePrefix") for key in retry):
                failures.append(tr("元の演奏指示の履歴がないため終盤を再生成できません"))
                break
            retries = i
            try:
                for aid in retry:
                    mgr.stage(tr("終盤のみ再生成　{0}/2　{1}", i, aid))
                    change = _retry(base,folder,streams[aid],aid,i,play)
                    _replace(candidate,change)
            except (ValueError,RuntimeError,TimeoutError) as exc:
                failures.append(tr("再試行{0}　{1}", i, str(exc)[:250]))
                attempts.append(failed_attempt(folder,retry,i,failures[-1]))
                continue
        # Recompute timing from the original score on every try. Do not
        # inherit shortened automation and correction ranges from a failed mix.
        for field in ("sections","prompts","automation","clips"):
            candidate[field]=deepcopy(base[field])
        placed = align(candidate,streams)
        path = folder/f"candidate-{i}.wav"
        if native and i==0 and not any(a.get("tailSeed") is not None for a in candidate["assets"]):
            shutil.copyfile(master,path)
        else:
            mm_render.render(candidate,folder,path)
            if i==0 and not native and mm_render.trim_peak(candidate):
                mm_render.render(candidate,folder,path)
            if i and candidate["peak"]>=1:
                failures.append(tr("再試行{0}　合奏のピークが上限を超えました", i))
                attempts.append(failed_attempt(folder,retry,i,failures[-1]))
                continue
        row = _assess(candidate,folder,streams,path,i,placed)
        attempts.append(row)
        if best is None or rank(row)>rank(best):
            best, winner, winning_path = row, candidate, path
        if row["passed"] or not streams:break
    result = dict(mode="natural",target=target,actual=winner["duration"],
                  selected=best["attempt"],passed=best["passed"],attempts=attempts,
                  errors=best["errors"],warnings=failures,retries=retries)
    restart = best["master"]["restartAt"]
    if restart is not None:
        failures.append(tr("{0}秒付近　余韻の後の再発音を確認してください", f'{restart:.3f}'))
    winner["plan"]["endingResult"] = result
    winner["rate"] = mmake.wav_info(winning_path)["rate"]
    winner["history"].append(dict(action="ending",selected=result["selected"],streams=best["streams"],
                                  target=target,seconds=winner["duration"],retries=retries))
    shutil.copyfile(winning_path,master)
    m.clear()
    m.update(winner)
    return master


def summary(result):
    status = tr("合格") if result["passed"] else tr("要確認")
    lines = [tr("## 自然なエンディング"), "",
             tr("{0}　指定 {1}秒　実際 {2}秒　採用候補 {3}　再試行 {4}回", status, f"{result['target']:.3f}", f"{result['actual']:.3f}", result['selected'], result['retries']), "",
             tr("|候補|秒|終了理由とシード|補正|末尾100ms RMS|末尾10ms ピーク|判定|"),
             "|---|---:|---|---:|---:|---:|---|"]
    labels = {"length":tr("上限到達"),"stop":tr("モデル終了"),"unknown":tr("未確認")}
    for row in result["attempts"]:
        reason = "、".join(f"{s['asset']} {labels.get(s['endReason'],tr('未確認'))} ({s['seed']})"
                          for s in row["streams"])
        if row.get("discarded"):
            lines.append(tr("|{0}|—|{1}|{2}|—|—|破棄　{3}|", row['attempt'], reason or tr('未生成'), row['bonus'], '、'.join(row['errors'])))
            continue
        reason = reason or tr("配置済みの素材")
        x = row["master"]
        lines.append(f"|{row['attempt']}|{row['seconds']:.3f}|{reason}|{row['bonus']}|"
                     f"{x['rms100']:.2f} dBFS|{x['peak10']:.2f} dBFS|{'、'.join(row['errors']) or tr('合格')}|")
    return lines+[""]
