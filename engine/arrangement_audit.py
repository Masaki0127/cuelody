"""Keep timeline evidence separate from measurements on the rendered waveform."""
from i18n import tr
import bisect
from collections import Counter


def review_text(items):
    defaults = {"転換位置と演奏のつながり", "終止の余韻", "フレーズ頭と拍の位置", "編成と強弱の変化"}
    return [tr(item) if item in defaults else item for item in items]


def project_form(model, same_master=True):
    plan = model.get("plan") or {}
    if model.get("mode") not in ("arrangement","continuous") or not model.get("sections"):
        return plan.get("standardForm") if same_master else None
    out = dict(mode=model["mode"],bpm=model["bpm"],meter=model["meter"],keyscale=model.get("key",""),
               duration=model["duration"],sections=[],checks=review_text(plan.get("checks",[])),warnings=[],errors=[],
               timelineVerified=bool(same_master),review=[],loop=plan.get("loop",False))
    if same_master:
        out["warnings"].extend(plan.get("assemblyWarnings",[]))
        out["errors"].extend(plan.get("assemblyErrors",[]))
    else:
        out["warnings"].append(tr("編集後のマスターです。初回の素材検査と区間目標は引き継ぎません"))
    usable = {t["id"] for t in model["tracks"] if not t.get("mute") and (
        t.get("solo") or not any(u.get("solo") for u in model["tracks"]))}
    hits = [h for h in model["drums"] if h["track"] in usable and not h.get("mute")
            and not h.get("guide") and h.get("velocity",1)>0]
    clips = [c for c in model["clips"] if c["track"] in usable and c.get("active",True) and not c.get("mute")]
    for sec in model["sections"]:
        a,b = sec["start"],sec["end"]
        row = {k:sec[k] for k in ("name","bars","role","cue","checks","variation_of","quote_bars",
                "responseStart","drums","min_drop_db","min_rise_db","detectedAt","start_bar") if k in sec}
        row.update(start_ms=round(a*1000),end_ms=round(b*1000))
        if model["mode"]=="continuous":
            if same_master:
                row.update({k:sec[k] for k in ("switchAt","alpha","correctionStop","targetToken","switchToken") if k in sec})
            row["materials"]=[c["asset"] for c in clips if c["start"]<b and c["end"]>a]
            out["sections"].append(row)
            continue
        tag = tr("{0}（{1}〜{2}秒）", row['name'], f'{a:.3f}', f'{b:.3f}')
        expected = sec.get("drums")
        part = [h for h in hits if round(48000*a)<=round(48000*h["time"])<round(48000*b)]
        count = Counter(h["kind"] for h in part)
        row["hits"] = dict(count)
        kicks = sorted(h["time"] for h in part if h["kind"]=="kick")
        if kicks:
            row.update(firstKick=round(kicks[0],6),lastKick=round(kicks[-1],6))
        part_clips = [c for c in clips if a-.0001<=c["start"]<b-.0001]
        row["materials"] = [c["asset"] for c in clips if c["start"]<b and c["end"]>a]
        if (same_master and sec is model["sections"][-1] and expected in (None,"off")
                and plan.get("tracks") and not row["materials"] and not part
                and all(sec.get("parts",{}).get(t["name"],{}).get("rest") for t in plan["tracks"])):
            row["intentionalRest"]=True
        if same_master and expected:
            if expected == "off" and part or expected in ("no_kick","hat") and kicks:
                out["errors"].append(tag+tr("　休止指定に打点が残っています"))
            if expected != "off" and not part:
                out["errors"].append(tag+tr("　必要な打音を抽出できませんでした"))
            if expected in ("four","half","breakbeat","kick"):
                if not kicks or abs(kicks[0]-a) > .001:
                    out["errors"].append(tag+tr("　キックの入りが指定位置にありません"))
                if kicks and b-kicks[-1] > max(4,240/model["bpm"])*1.1:
                    out["warnings"].append(tag+tr("　後半のキックの定着を確認してください"))
            if expected in ("four","half","breakbeat","hat","no_kick") and not count["hat"] and not sec.get("fill_beats"):
                out["errors"].append(tag+tr("　ハットを配置できませんでした"))
            if expected in ("four","half","breakbeat","no_kick") and not (count["snare"] or count["fill"]) and b-a>120/model["bpm"]:
                out["errors"].append(tag+tr("　スネアがありません"))
            if sec.get("variation_of") and sec.get("quote_bars"):
                if not any(c.get("quoteOf")==sec["variation_of"] for c in part_clips):
                    out["errors"].append(tag+tr("　主題の引用がありません"))
                if sec.get("responseStart",b)<b-.0001 and len(set(row["materials"]))<2:
                    out["errors"].append(tag+tr("　引用後の別応答がありません"))
        out["sections"].append(row)
    return out


def _closest(events, target):
    i = bisect.bisect_left(events,target)
    near = events[max(0,i-1):i+1]
    return min(near,key=lambda x: abs(x-target)) if near else None


def check_audio(form, info):
    errors,warnings = form["errors"], form["warnings"]
    length = form["audio_ms"] = info["duration_ms"]
    if abs(length-form["duration"]*1000)>2:
        errors.append(tr("曲末 {0}秒　設計と実音の長さが異なります", f'{length / 1000:.3f}'))
    if info.get("clipped_samples") or info.get("over_samples"):
        errors.append(tr("{0}秒付近　クリッピング候補を確認してください", f"{(info.get('clip_times_ms') or [0])[0] / 1000:.3f}"))
    events = sorted(info.get("onsets_ms",[]))
    beat = 60000/form["bpm"]
    previous = None
    for i,row in enumerate(form["sections"]):
        a,b = row["start_ms"],row["end_ms"]
        label = tr("{0}（{1}〜{2}秒）", row['name'], f'{a / 1000:.3f}', f'{b / 1000:.3f}')
        stats = info.get("section_stats",[])
        row.update(stats[i] if i<len(stats) else {})
        if row.get("measured_ms",0) < .9*(b-a) or (row.get("rms_dbfs",-120) <= -60 and not row.get("intentionalRest")):
            errors.append(label+tr("　検査に必要な有音区間がありません"))
        near = _closest(events,a)
        if near is not None:
            row["nearestOnsetMs"] = near
            row["attackOffsetMs"] = near-a
        if "firstKick" in row and (near is None or abs(near-a) > min(110,beat*.35)):
            warnings.append(label+tr("　予定のキック付近に明瞭な立ち上がりがありません"))
        if "firstKick" in row and b-a>beat*4:
            probes = [p for p in events if a<=p<b]
            row["onsetsInSecondHalf"] = sum(p>=(a+b)/2 for p in probes)
            if not row["onsetsInSecondHalf"]:
                warnings.append(label+tr("　後半のビートが続くか確認してください"))
        if previous and "rms_dbfs" in previous and "rms_dbfs" in row:
            change = row["rms_change_db"] = round(row["rms_dbfs"]-previous["rms_dbfs"],2)
            for key, sign in (("min_drop_db",-1),("min_rise_db",1)):
                if form["timelineVerified"] and key in row:
                    row["rms_target_db"] = row[key]*sign
                    if change*sign < row[key]:
                        errors.append(tr("{0}　前区間からのRMS差 {1} dB、目標 {2} dB 未達", label, f'{change:+.2f}', f'{sign * row[key]:+g}'))
        checks = review_text(row.get("checks",[]))
        if row.get("variation_of"):
            checks.append(tr("主題回帰後の別応答と接続"))
        if i==len(form["sections"])-1:
            checks.append(tr("ループの継ぎ目") if form["loop"] else tr("終止と余韻"))
        form["review"].append(dict(start=a/1000,end=b/1000,name=row["name"],checks=checks))
        previous = row
    for a,b in info.get("silence_ms",[]):
        if a>0 and b<length-10 and b-a > max(1500,beat*4):
            errors.append(tr("{0}〜{1}秒　途中の長い無音を確認してください", f'{a / 1000:.3f}', f'{b / 1000:.3f}'))
    if info.get("bpm") and abs(info["bpm"]/form["bpm"]-1)>.05:
        warnings.append(tr("指定 BPM {0} と推定 {1} に差があります。倍拍・半拍も含めて拍感を確認してください", form['bpm'], info['bpm']))


def summary(form):
    if form["mode"]=="continuous":
        lines=[tr("## 曲の途中で指示を切り替える"),"",tr("演奏は単一トラックです。切替時刻はARへの入力時刻で、実際の曲調変化は試聴で確認してください。")
               if form["timelineVerified"] else tr("編集後の音声です。生成時の指示時刻は省略しています。"),"",
               tr("|区間|開始〜終了（秒）|指示切替（秒）|α|補正終了（秒）|RMS dBFS|"),
               "|---|---|---:|---:|---:|---:|"]
        for row in form["sections"]:
            lines.append(f"|{row['name']}|{row['start_ms']/1000:.3f}〜{row['end_ms']/1000:.3f}|"
                         f"{row.get('switchAt','—')}|{row.get('alpha','—')}|"
                         f"{row['correctionStop'] if row.get('alpha') else '—'}|{row.get('rms_dbfs','—')}|")
        lines.extend(["",tr("### 試聴区間"),"",*["- "+v for v in form["checks"]]])
        for item in form["review"]:
            lines.append(tr("- {0}〜{1}秒　{2}　", f"{item['start']:.3f}", f"{item['end']:.3f}", item['name'])+"、".join(item["checks"]))
        return lines+["",*[tr("- 要修正　")+error for error in form["errors"]],""]
    lines = [tr("## 楽器ごとに曲の途中で指示を切り替える"), "",
        tr("打点数は配置データ、RMSと境界近くの発音差は実音の測定値です。発音差から楽器の種類は特定できません。"),"",
        tr("|区間|開始〜終了（秒）|小節|ドラム|キック打数|RMS dBFS|発音差 ms|"),
        "|---|---|---:|---|---:|---:|---:|"]
    for row in form["sections"]:
        lines.append(f"|{row['name']}|{row['start_ms']/1000:.3f}〜{row['end_ms']/1000:.3f}|"
                     f"{row.get('bars','—')}|{row.get('drums','—')}|{row['hits'].get('kick',0)}|"
                     f"{row.get('rms_dbfs','—')}|{row.get('attackOffsetMs','—')}|")
    lines.extend(["",tr("### 試聴区間"),"",*["- "+v for v in form["checks"]]])
    for item in form["review"]:
        lines.append(tr("- {0}〜{1}秒　{2}　", f"{item['start']:.3f}", f"{item['end']:.3f}", item['name'])+"、".join(item["checks"]))
    lines.extend(["",*[tr("- 要修正　")+error for error in form["errors"]],""])
    return lines
