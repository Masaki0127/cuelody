"""CPU analysis of local ACE takes and construction of editable clips and drum hits."""
from __future__ import annotations
from i18n import tr
import math
from fractions import Fraction
from pathlib import Path
import wave
import numpy as np

import audio_check

RATE = 48000
STEP = .005


def decode(wav, exe, rate=12000, channels=1):
    raw = audio_check._run(Path(exe), ["-v", "error", "-nostdin", "-protocol_whitelist", "file",
        "-f", "wav", "-i", str(wav), "-vn", "-ac", str(channels), "-ar", str(rate),
        "-f", "f32le", "pipe:1"])
    data = np.frombuffer(raw, "<f4")
    if not data.size or not np.isfinite(data).all():
        raise ValueError(tr("演奏素材が空または非有限値です"))
    return data.reshape(-1, channels) if channels > 1 else data


def _features(x, rate):
    """Short-time positive spectral flux and energy, including the first attack."""
    hop = round(STEP * rate)
    size = hop * 6
    win = np.hanning(size).astype("float32")
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (size-hop, size)), size)[::hop]
    last = np.zeros(size//2+1, dtype="float32")
    chunks = []
    for start in range(0,len(frames),1024):
        spec = abs(np.fft.rfft(frames[start:start+1024]*win, axis=1))
        log = np.log1p(spec)
        flux = np.maximum(np.diff(log, axis=0, prepend=last[None, :]), 0).sum(axis=1)
        last = log[-1]
        chunks.append(np.stack((flux, np.linalg.norm(spec,axis=1)), axis=1))
    flux, energy = np.concatenate(chunks).T
    peak = np.flatnonzero((flux[1:-1] >= flux[:-2]) & (flux[1:-1] > flux[2:]))+1
    peak = peak[flux[peak] > max(float(np.quantile(flux,.67)), float(flux.max())*.035, 1e-5)]
    return np.maximum(0., (peak-2)*STEP), flux[peak], energy


def phrase(x, length, beat, ending=False):
    """Search a nearby pair of attacks and favor a natural decay for the final phrase."""
    seconds = len(x)/12000
    times, strength, energy = _features(x,12000)
    if not len(times) or not energy.max():
        return 0., min(seconds,length), None, None, tr("演奏素材に明瞭な発音がありません")
    strength = strength / strength.max()
    usable = times[(strength >= .11) & (times < seconds)]
    first = float(usable[0]) if len(usable) else 0.
    # A short amount of pre-roll avoids severing the attack. Never stretch an empty gap.
    head = max(0., first-.004)
    if ending:
        expected = seconds-length
        candidates = np.where((np.abs(times-expected) < min(beat,.075*length)) & (strength>.13))[0]
        if candidates.size:
            pick = candidates[np.argmax(strength[candidates]-.7*abs(times[candidates]-expected)/beat)]
            head = max(0., float(times[pick])-.004)
        elif expected >= head:
            head = expected
    elif head + length > seconds:
        head = max(0, min(head, seconds-length))
    stop = min(seconds,head+length)
    if not ending:
        window = min(length*.06, beat*.43, .23)
        candidates = np.where((abs(times-stop)<window) & (strength>.12))[0]
        if candidates.size:
            pick = candidates[np.argmax(strength[candidates]-.55*abs(times[candidates]-stop)/window)]
            stop = min(seconds,float(times[pick])-.004)
    ratio = (stop-head)/length
    issue = None
    if not .84 <= ratio <= 1.16:
        issue = tr("素材長が不足しています。伸縮比 {0}", f'{ratio:.3f}')
        head, stop = 0., min(length,seconds)
    body = x[round(head*12000):round(stop*12000)]
    rms = float(np.sqrt(np.mean(np.square(body,dtype=np.float64)))) if body.size else 0.
    attacks = usable[(usable >= head) & (usable < stop)]
    if rms < .001:
        issue = tr("実際の切り出し範囲がほぼ無音です")
    attack = round(float(attacks[0]-head),5) if attacks.size else None
    # Scale only the take. The composer's section gains go on a separate automation lane.
    trim = max(-16.,min(12.,20*math.log10(.105/max(.001,rms))))
    return head, stop, attack, round(trim,3), issue


def _shot(x, low, high, release):
    # Smooth band isolation in the original recording. No generated or stock samples.
    n = len(x)
    size = 1 << (n+511).bit_length()
    freq = np.fft.rfftfreq(size,1/RATE)
    band = np.clip((freq-low*.65)/(.35*low),0,1)*np.clip((high*1.15-freq)/(.15*high),0,1)
    data = np.fft.irfft(np.fft.rfft(x,size,axis=0)*band[:,None], size, axis=0)[:n]
    peak = abs(data).max()
    if peak < 1e-5:
        return None
    head = max(0,int(np.argmax(abs(data).max(axis=1)>.11*peak))-45)
    data = data[head:].copy()
    if len(data)<RATE*.015:
        return None
    t = np.arange(len(data))/RATE
    data *= (np.clip(np.minimum(t/.0008,(t[-1]-t)/min(.046,t[-1]*.4)),0,1)*np.exp(-release*t))[:,None]
    return data/max(1e-8,abs(data).max())*.92, head


def cut_kit(model, folder, asset, exe):
    """Locate separated transients and rank them by low, mid and high frequency energy."""
    sound = decode(folder/asset["wav"],exe,RATE,2)
    mono = sound.mean(axis=1)
    times, strength, _ = _features(mono,RATE)
    picks = {}
    for index in np.argsort(-strength)[:160]:
        start = max(0,round((times[index]-.006)*RATE))
        x = mono[start:start+round(.095*RATE)]
        if len(x) < .046*RATE:
            continue
        mag = np.square(abs(np.fft.rfft(x,8192)))
        low, mid, high = mag[6:26].sum(), mag[26:715].sum(), mag[715:3100].sum()
        total = float(low+mid+high+1e-8)
        power = float(strength[index]/max(1e-8,strength.max()))
        for kind, value in (("kick", low),("snare",mid),("hat",high)):
            score = (float(value)/total)**.78 * power**.22
            picks.setdefault(kind,[]).append((score,start))
    used = []
    failures = []
    for kind, duration, low, high, decay in (("kick",.23,32,3800,4),("snare",.185,145,15000,5),("hat",.105,5500,17700,9)):
        candidates = sorted(picks.get(kind,[]),reverse=True)
        sample = None
        for score,start in candidates:
            if any(abs(start-p)<.05*RATE for p in used):
                continue
            data = sound[start:start+round(duration*RATE)]
            sample = _shot(data,low,high,decay)
            if sample is not None:
                break
        if sample is None:
            failures.append(kind)
            continue
        used.append(start)
        y, offset = sample
        rel = f"drums/{kind}.wav"
        path = folder/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        with wave.open(str(path),"wb") as f:
            f.setparams((2,2,RATE,0,"NONE",""))
            f.writeframes(np.rint(y*32767).astype("<i2").tobytes())
        model["assets"].append(dict(id="hit_"+kind,wav=rel,duration=len(y)/RATE,sourceAsset=asset["id"],
            sourceIn=(start+offset)/RATE,sourceOut=(start+offset+len(y))/RATE,band=[low,high],
            transientScore=round(score,5),kind=kind))
    return failures


def hits(model, section):
    """Schedule in quarter-note beats, converting each absolute time to a sample once."""
    beat = 60/model["bpm"]
    width = float(Fraction(model["meter"]))*4
    start, end, style = section["start"], section["end"], section["drums"]
    if style == "off":
        return
    lo = start/beat
    size = (end-start)/beat
    fill = section["fill_beats"]
    available = {a["id"] for a in model["assets"]}
    def add(kind, pos, level):
        if pos >= size-1e-7 or pos < 0:
            return
        asset = "hit_"+("snare" if kind=="fill" else kind)
        if asset not in available:
            return
        sample = round((lo+pos)*beat*RATE)
        if sample >= round(end*RATE):
            return
        model["drums"].append(dict(id="h"+str(len(model["drums"])+1),track="drums",kind=kind,asset=asset,
            time=sample/RATE,velocity=round(level*section["velocity"],5),section=section["id"]))
    broken = ((0,1.5,2.5),(0,1.75,2.5,3.5),(0,.75,2.5),(0,1.5,2.25))
    for i in range(section["bars"]):
        bar = i*width
        kicks = (0.,) if style == "half" else range(math.ceil(width))
        if style == "breakbeat":
            kicks = broken[i % len(broken)]
        if style not in ("hat","no_kick"):
            for tick in kicks:
                if tick < width:
                    add("kick",bar+tick,.94 if tick==0 else .78 if tick%1==0 else .64)
        if style not in ("hat","kick"):
            for tick in ([min(2,width/2)] if style == "half" else range(1,math.ceil(width),2)):
                if tick<width and bar+tick < size-fill-1e-6:
                    add("snare",bar+tick,.61 if style=="breakbeat" else .48)
        if style != "kick":
            for sub in range(math.ceil(2*width)):
                if bar+sub/2 < size-fill-1e-6:
                    add("hat",bar+sub/2,(.13 if sub%2==0 else .21)*(1+.065*math.sin(i+sub)))
    for j in range(math.ceil(fill*4-1e-7)):
        add("fill",max(0,size-fill)+j/4,.25+.36*j/max(1,fill*4-1))


def automate(model):
    rows = model["sections"]
    lanes = {"gain":0,"lowpass":20000,"reverb":.05,"delay":0,"duck":.12}
    for param,default in lanes.items():
        points = {}
        for sec in rows:
            value = [sec["gain"],sec["end_gain"]] if param=="gain" else sec["effects"].get(param, default)
            x,y = value if isinstance(value,list) else (value,value)
            points[sec["start"]] = x
            points[sec["end"]-min(.028,(sec["end"]-sec["start"])*.2)] = y
        points[rows[-1]["end"]] = y
        if param in ("gain","duck","reverb") or any(z!=default for z in points.values()):
            model["automation"].append(dict(track="keys",param=param,
                points=[dict(time=round(t,9),value=v) for t,v in sorted(points.items())]))
