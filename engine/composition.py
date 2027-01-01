"""Routing and a serializable, sample-aligned arrangement plan. No audio inference here."""
import json
import math
import re
import unicodedata

import song_form
from mm_util import bar_seconds

MODES = ("auto", "standard", "continuous", "arrangement")
CONTROL = song_form.CONTROL | {"composition_mode", "plan", "author", "instructions", "instruments", "drum_mode", "ar", "dit", "ending_mode"}
DRUMS = ("off", "four", "breakbeat", "no_kick", "hat", "kick", "half")
FX = {"lowpass": (20, 24000), "delay": (0, 1), "reverb": (0, 1), "duck": (0, 1)}
BASE_FIELDS = {"name", "bars", "cue", "variation_of", "min_rise_db", "min_drop_db"}
EXTRA_FIELDS = {"role", "instruments", "omit", "drums", "gain", "end_gain", "effects", "checks",
                "ar", "dit", "quote_bars", "history", "alpha", "lead_bars", "fill_beats",
                "velocity", "start_bar", "start_seconds", "intent"}
META_FIELDS = {"source", "concept", "intent", "checks", "drum_ar", "drum_dit", "loop", "theme", "ending"}
TIME_CUE = re.compile(r"(?:第\s*)?(\d+(?:\.\d+)?)\s*(小節目|秒目|小節(?=で|から|に|後|時|付近|[〜~\-:])|秒(?=から|に|後|時|付近|[〜~\-:]|で.{0,10}(?:入|抜|止|切|戻|変|再|加|鳴|転)))"
                      r"|(?:\bat\s+)?\b(bar|measure|second)\s+(\d+)\b", re.I)
DELEGATED = re.compile(
    r"music\s*structure|(?:曲?構成|展開|曲の流れ|曲の構造).{0,18}?(?:考え|お?任せ|お?まかせ|練っ|作っ|つけ|工夫|設計|重視|決め|付け)"
    r"|単調にならない|起承転結|(?:前半|後半|中盤|終盤|イントロ|サビ|ブレイク)(?:は|で|に|から|だけ)"
    r"|\b(?:design|plan|vary|develop)\b.{0,24}\b(?:structure|arrangement|sections)\b", re.I)


def _number(value, low, high, label, integer=False):
    if type(value) not in ((int,) if integer else (int, float)) or not low <= value <= high:
        raise ValueError(f"{label} は {low}〜{high}" + (" の整数です" if integer else " の数値です"))
    return value


def _text(value, label, length=400):
    return song_form.one_line(value, length, label)


def _checks(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 24:
        raise ValueError("checks は確認項目の配列です（1〜24件）")
    return [_text(s, "checks", 240) for s in value]


def wants_table(prompt):
    prompt = unicodedata.normalize("NFKC",prompt)
    return bool(DELEGATED.search(prompt) or TIME_CUE.search(prompt))


def timed_rows(o, prompt, bar):
    """Extract timing and verbatim user cues, without writing performance directions."""
    events={}
    matches=list(TIME_CUE.finditer(prompt))
    for i,m in enumerate(matches):
        value=float(m[1] or m[4])
        at=value if (m[2] or m[3]).lower().startswith(("秒","second")) else (value-1)*bar
        if at<0:raise ValueError("小節番号は1からです")
        events[at]=prompt[m.end():matches[i+1].start() if i+1<len(matches) else None].strip("、 ,。")
    duration=o.get("duration",max(30,max(events,default=0)+4*bar))
    if events and max(events)>=duration:raise ValueError("最後の転換が指定尺の範囲外です")
    if not events:
        bars=max(1,math.floor(duration/bar))
        events={round(i*bars/min(3,bars))*bar:"" for i in range(min(3,bars))}
    events.setdefault(0.,"")
    points=sorted(events)+[duration]
    return [dict(name=f"区間 {i+1}", start_seconds=a, cue=events[a],
                 bars=math.ceil((b-a)/bar-1e-8)) for i,(a,b) in enumerate(zip(points,points[1:]))],duration


def prepare(options):
    """Normalize timing once. AI proposal happens in the worker or the Editor preview."""
    from copy import deepcopy
    o=deepcopy(options)
    if o.get("ending_mode","natural") not in ("natural","legacy"):
        raise ValueError("ending_mode は natural / legacy です")
    meta=o.get("plan",{})
    if not isinstance(meta,dict) or type(meta.get("loop",False)) is not bool:
        raise ValueError("plan と loop の指定を確認してください")
    o["ending_mode"]="legacy" if meta.get("loop") or o.get("score_only") else o.get("ending_mode","natural")
    mode=o.get("composition_mode","auto")
    if mode not in MODES:raise ValueError("指示の出し方を確認してください")
    prompt=unicodedata.normalize("NFKC",o["prompt"])
    rows=o.get("structure",[])
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
        raise ValueError("structure は区間配列です")
    explicit="score" in o or o.get("score_only") or any("melody" in r or "chords" in r for r in rows)
    if explicit and mode!="continuous":
        o["composition_mode"]="standard"
        return song_form.prepare(o)
    if len(json.dumps(o,ensure_ascii=False,allow_nan=False).encode())>524288:
        raise ValueError("構成案は512 KiB以下です")
    if mode=="auto":
        if o.get("instruments") or o.get("drum_mode") or any("drums" in r or r.get("parts") for r in rows):
            mode="arrangement"
        elif rows or wants_table(prompt):mode="continuous"
        else:mode="standard"
    o["composition_mode"]=mode
    if mode=="standard":
        if rows or o.get("instruments"):raise ValueError("「曲の途中で指示を切り替える」または「楽器ごとに曲の途中で指示を切り替える」を選択してください")
        return song_form.prepare(o)
    match=re.search(r"(?:\bBPM\s*[=:]?\s*(\d{1,3})\b|(?<!\d)(\d{1,3})\s*BPM)",prompt,re.I)
    bpm=o.setdefault("bpm",int(match[1] or match[2]) if match else 120)
    _number(bpm,1,300,"bpm",True)
    meter=o.setdefault("meter","4/4")
    key=o["keyscale"]=song_form.key_names(o.get("keyscale","A minor"))[1]
    bar=bar_seconds(meter,bpm)
    fallback_duration=None
    if "structure" not in o:rows,fallback_duration=timed_rows(o,prompt,bar)
    if not rows or any(set(r)-BASE_FIELDS-EXTRA_FIELDS-{"parts","lockAr","lockDit","harmony"} for r in rows):
        raise ValueError("structure の区間項目を確認してください")
    meta=o.get("plan",{})
    if not isinstance(meta,dict) or set(meta)-META_FIELDS-{"harmony"}:raise ValueError("plan のキーを確認してください")
    plan=dict(source="user",checks=["転換位置と演奏のつながり","終止の余韻"],loop=False)
    for k,v in meta.items():
        if k=="checks":plan[k]=_checks(v)
        elif k=="loop":
            if type(v)!=bool:raise ValueError("loop は真偽値です")
            plan[k]=v
        else:plan[k]=_text(v,k,2048)
    core=song_form.plan_rows([{**{k:r[k] for k in BASE_FIELDS if k in r},"cue":r.get("cue") or r.get("name")} for r in rows])
    for r,base in zip(rows,core):
        if not r.get("cue"):base["cue"]=""
    # An explicit quotation needs the original sample placement path.
    quotation=mode=="arrangement" and not o.get("instruments") and any(
        r.get("quote_bars") or (r.get("variation_of") and "drums" in r) for r in rows)
    if not quotation:
        import mm_plan
        return mm_plan.prepare(o,plan,rows,core,bar,fallback_duration)
    if o.get("drum_mode","hits")!="hits":raise ValueError("素材の引用と独立ドラムには打点配置を指定してください")
    plan["quotation"]=True
    plan.setdefault("drum_ar","")
    plan.setdefault("drum_dit","")
    start = 0.
    prev = "off"
    result = []
    by_name = {}
    for i, (raw, base) in enumerate(zip(rows, core)):
        r = raw | base
        if "start_seconds" in r:
            start = _number(r["start_seconds"], 0, 600, "start_seconds")
        if "start_bar" in r and abs((_number(r["start_bar"], 1, 120000, "start_bar", True)-1)*bar-start) > 1e-6:
            raise ValueError("start_bar に重複または空白があります")
        if not i and start != 0:
            raise ValueError("最初の区間は曲頭から配置します")
        stop = start + r["bars"]*bar
        if i + 1 < len(rows) and "start_seconds" in rows[i+1]:
            stop = _number(rows[i+1]["start_seconds"], 0, 600, "start_seconds")
        elif i+1 == len(rows) and fallback_duration is not None:
            stop = fallback_duration
        if stop-start < .04 or math.ceil((stop-start)/bar - 1e-8) != r["bars"]:
            raise ValueError(f"{r['name']} の bars と実時間が一致しません")
        role = "return" if r.get("variation_of") else "theme" if not i else "ending" if i == len(rows)-1 else "contrast"
        r["role"] = _text(r.get("role", role), "role", 64)
        r["intent"] = _text(r.get("intent", r["cue"]), "intent")
        r["instruments"] = _text(r.get("instruments") or "演奏", "instruments")
        r["omit"] = _text(r.get("omit") or "ドラム", "omit")
        r["checks"] = _checks(r.get("checks", ["フレーズ頭と拍の位置", "編成と強弱の変化"]))
        r.setdefault("drums","off")
        if r["drums"] not in DRUMS:
            raise ValueError("drums は " + " / ".join(DRUMS))
        for k, lo, hi, default in (("gain",-48,12,0), ("end_gain",-48,12,r.get("gain",0)),
                                    ("velocity",.05,1,.9), ("fill_beats",0,min(8,(stop-start)*bpm/60),0),
                                    ("history",0,32,4), ("lead_bars",0,1,0), ("alpha",0,1,0)):
            r[k] = _number(r.get(k,default),lo,hi,k,k in {"lead_bars","history"})
        if r["drums"] == "off" and r["fill_beats"]:
            raise ValueError("完全休止中はフィルを置けません。直前の区間を分けてください")
        if r["lead_bars"] or r["alpha"]:
            if not (i and prev == "off" and r["drums"] != "off" and start >= bar-1e-8):
                raise ValueError("先行指示とαは休止後のドラム追加だけに使えます")
        prev = r["drums"]
        effects = r.setdefault("effects", {})
        if not isinstance(effects,dict) or set(effects)-FX.keys():
            raise ValueError("effects は lowpass / reverb / delay / duck")
        for k, value in effects.items():
            values = value if isinstance(value,list) else [value, value]
            if len(values) != 2:
                raise ValueError("効果は数値または [開始値,終了値] です")
            for v in values:
                _number(v, *FX[k], k)
        original = by_name.get(r.get("variation_of"))
        limit = min(r["bars"], original["bars"]) if original else 0
        quote = r.get("quote_bars", min(limit, 2, max(1, r["bars"]-1)))
        r["quote_bars"] = _number(quote, 1 if original else 0, limit, "quote_bars", True)
        if original and quote*bar > min(stop-start, original["end"]-original["start"]) + .00001:
            raise ValueError("引用する主題の長さが実際の区間を超えます")
        if not original and r["quote_bars"]:
            raise ValueError("quote_bars には variation_of が必要です")
        for key in ("ar","dit"):
            r[key]=_text(r[key],key,2048) if r.get(key) else ""
        r.update(id=f"s{i+1}", start=round(start, 9), end=round(stop, 9),
                 start_bar=round(start/bar, 7)+1)
        by_name[r["name"]] = r
        result.append(r)
        start = stop
    if not .999999 <= start <= 600.000001 or abs(start-o.get("duration",start)) > .51:
        raise ValueError(f"小節表の長さは {start:.3f} 秒です。duration と1〜600秒の範囲を確認してください")
    o.update(composition_mode="arrangement", structure=result, duration=round(start,9), plan=plan)
    return o
