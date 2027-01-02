"""ACE Music v1 Flash. Instrumental section plans and the linear subset of ABC it emits."""
from i18n import tr
import json
import re
from fractions import Fraction

CONTROL = {"structure", "keyscale", "plan_caption", "score", "score_file", "score_only"}
LIMIT = 65536
MARKERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|</?(?:abc|think)>|<\|[^|]*\|>", re.I)
NOTE = re.compile(r"""(?:\^{1,2}|_{1,2}|=)?[A-Ga-gz][,']*(\d{0,4})(?:/(\d{0,4}))?-?""")
QUOTED = re.compile(r'"[^"\n|]*"')


def key_names(value):
    match = re.fullmatch(r"([A-G])([#♯b♭]?)\s*(m|min|minor|maj|major)?", str(value).strip())
    if not match:
        raise ValueError(tr("調は Dm、D minor、B♭ major 等で指定してください"))
    note, accidental, mode = match.groups()
    root = note + accidental.replace("♯", "#").replace("♭", "b")
    minor = mode in {"m", "min", "minor"}
    return root + ("m" if minor else ""), root.replace("b", "♭") + (" minor" if minor else " major")


def one_line(s, maximum, field):
    if not isinstance(s, str) or MARKERS.search(s) or not 0 < len(s.strip()) <= maximum:
        raise ValueError(tr("{0} は1〜{1}文字のテキストで指定してください", field, maximum))
    return " ".join(s.split())


def unit_count(bar):
    """Linear monophonic bars only. No guesswork about tuplets, repeats or ornaments."""
    s = re.sub(r"\s+", "", QUOTED.sub("", bar))
    length, pos = Fraction(0), 0
    while pos < len(s):
        m = NOTE.match(s, pos)
        if not m:
            raise ValueError(tr("未対応のABC音符または反復記号"))
        num = int(m[1] or 1)
        den = 1 if m[2] is None else int(m[2] or 2)
        if not num or not den or den > 128:
            raise ValueError(tr("音価を確認してください"))
        length += Fraction(num, den)
        pos = m.end()
    return length


def has_notes(bar):
    return bool(re.search(r"[A-Ga-g]", QUOTED.sub("", bar)))


def plan_rows(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 64:
        raise ValueError(tr("structure は1〜64区間の配列です"))
    rows, names = [], set()
    for i, item in enumerate(value, 1):
        if not isinstance(item, dict) or set(item) - {"name", "bars", "cue", "variation_of", "melody", "chords",
                                                      "min_drop_db", "min_rise_db"}:
            raise ValueError(tr("structure 区間{0} の項目を確認してください", i))
        row = item.copy()
        name = row["name"] = one_line(row.get("name"), 48, "name")
        if re.search(r'[%|\[\]"]', name) or name.casefold() in names:
            raise ValueError(tr("区間名には重複のない名前を指定してください（{0}）", name))
        bars = row.get("bars")
        if type(bars) is not int or not 1 <= bars <= 512:
            raise ValueError(tr("{0} の bars は1〜512の整数です", name))
        row["cue"] = one_line(row.get("cue"), 320, "cue")
        if "variation_of" in row and row["variation_of"] not in [r["name"] for r in rows]:
            raise ValueError(tr("{0} の variation_of には前の区間名を指定してください", name))
        levels = row.keys() & {"min_drop_db", "min_rise_db"}
        if levels:
            value = row[next(iter(levels))]
            if i == 1 or len(levels) != 1 or type(value) not in (int, float) or not 0 < value <= 120:
                raise ValueError(tr("{0} の音量差は2区間目以降で増減の一方を0超〜120 dBで指定してください", name))
        for field in ("melody", "chords"):
            if field in row and (not isinstance(row[field], list) or len(row[field]) != bars):
                raise ValueError(tr("{0} の {1} は1小節1要素で {2} 個必要です", name, field, bars))
        names.add(name.casefold())
        rows.append(row)
    return rows


def compile_score(rows, bpm, meter, key):
    """Write the notes supplied by the composer. Do not fill missing phrases by looping."""
    units = int(16 * Fraction(meter))
    out = ["X:1", "T:", "M:" + meter, "L:1/16", f"Q:1/4={bpm}",
           'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"',
           'V: Ins clef=treble name="Ins Melody" snm="Inst."', "K:" + key_names(key)[0]]
    for row in rows:
        name, n = row["name"], row["bars"]
        if "melody" not in row or "chords" not in row:
            raise ValueError(tr("{0} にも melody と chords を指定してください。自動反復は行いません", name))
        out.append("% " + name)
        notes, harmony = [], []
        for j, (melody, chord) in enumerate(zip(row["melody"], row["chords"]), 1):
            melody = one_line(melody, 512, "melody")
            chord = one_line(chord, 24, "chords")
            if not re.fullmatch(r"(?:[A-G][a-zA-Z0-9+#b()/.-]*|N\.C\.)", chord):
                raise ValueError(tr("{0} 第{1}小節の和音を確認してください", name, j))
            if '"' in melody or unit_count(melody) != units:
                raise ValueError(tr("{0} 第{1}小節の長さを16分音符{2}個分にしてください", name, j, units))
            notes.append(melody)
            harmony.append(f'"{chord}"z{units}')
        for j in range(0, n, 4):
            out.extend(["V: Vocal", "|".join(harmony[j:j+4]) + "|",
                        "V: Ins", "|".join(notes[j:j+4]) + "|"])
    return "\n".join(out)


def read_score(text, strict=False, *, header_only=False):
    """Split the final ABC snapshot. Count voices separately, expanding Z<n> measure rests."""
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf8")) > LIMIT or MARKERS.search(text):
        raise ValueError(tr("ABC本文を確認してください（UTF-8、最大64 KiB）"))
    text = text.strip().lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if header_only:
        # Native scores can change meter separately for each voice after K:.
        # Retakes only need the opening clock, never a reconstruction of the bars.
        key_line = re.search(r"^K:.*$", text, re.M)
        if not key_line or "|" not in text[key_line.end():]:
            raise ValueError(tr("ABC は K: の後に完結した小節が必要です"))
        text = text[:key_line.end()]
    def header(tag, pattern):
        found = re.findall(rf"^{tag}:[ \t]*(.*)$", text, re.M)
        if len(found) != 1 or not (m := re.fullmatch(pattern, found[0].strip())):
            raise ValueError(tr("ABC の {0}: ヘッダーを確認してください", tag))
        return m[1]
    meter = header("M", r"([1-9]\d?/(?:2|4|8|16))")
    unit = header("L", r"(1/(?:1|2|4|8|16|32|64))")
    bpm = int(header("Q", r"(?:1/4\s*=\s*)?([1-9]\d{0,2})(?:\.0+)?"))
    if not 1 <= bpm <= 300:
        raise ValueError(tr("ABC の BPM が範囲外です"))
    key = key_names(header("K", r"(.+)"))[1]
    target = Fraction(meter) / Fraction(unit)
    head, body = re.split(r"^K:.*$", text, flags=re.M)
    if any(not re.match(r"^(?:[A-Za-z]:|%)", line) for line in head.splitlines() if line.strip()):
        raise ValueError(tr("ABC の音符は K: の後に記載してください"))
    if header_only:
        return dict(bpm=bpm, meter=meter, keyscale=key)
    body = body.strip()
    sections, issues, voice, total = [], [], "Ins", 0
    def start(name):
        sections.append({"name": name, "voices": {}})
    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("%"):
            start(s.lstrip("% ").strip() or "Untitled")
            continue
        if s.startswith("V:"):
            voice = s[2:].strip().split(" ", 1)[0]
            if not re.fullmatch(r"[\w-]{1,32}", voice):
                raise ValueError(tr("ABCの声部名を確認してください"))
            continue
        if not sections:
            start("Music")
        name = sections[-1]["name"]
        bars = sections[-1]["voices"].setdefault(voice, [])
        if not s.endswith(("|", "|]")) or re.search(r"[\[\]:%]", QUOTED.sub("", s.removesuffix("]"))):
            raise ValueError(tr("{0} の小節末や反復記号を確認してください。1行ごとに | で閉じます", name))
        for bar in s.removesuffix("]").strip("|").split("|"):
            bar = re.sub(r"\s+", "", bar)
            rest = re.fullmatch(r"Z(\d{0,3})", bar)
            n = int(rest[1] or 1) if rest else 1
            total += n
            if not bar or not n or total > 8192:
                raise ValueError(tr("空の小節、または小節数の上限超過です"))
            if not rest:
                try:
                    if unit_count(bar) != target:
                        raise ValueError(tr("拍数の過不足"))
                except ValueError as e:
                    if len(issues) < 12:
                        issues.append(tr("{0} {1} 第{2}小節　{3}", name, voice, len(bars) + 1, e))
            bars.extend(["Z"] * n if rest else [bar])
    if not sections or len(sections) > 256 or not body.endswith(("|", "|]")):
        raise ValueError(tr("ABC は K: の後に完結した小節が必要です"))
    for sec in sections:
        counts = {v: len(b) for v, b in sec["voices"].items()}
        if not counts:
            raise ValueError(tr("空の区間があります　{0}", sec['name']))
        if len(set(counts.values())) > 1:
            issues.append(tr("{0} の声部間で小節数が異なります　{1}", sec['name'], counts))
        sec["bars"] = max(counts.values())
    if strict and issues:
        raise ValueError(tr("ABC を修正してください　") + issues[0])
    return dict(bpm=bpm, meter=meter, keyscale=key, sections=sections, issues=issues)


def section_mismatch(rows, actual):
    expected = [(x["name"].casefold(), x["bars"]) for x in rows]
    observed = [(x["name"].casefold(), x["bars"]) for x in actual]
    return expected != observed


def prepare(options):
    """Validate and snapshot the composition before queueing, leaving legacy requests intact."""
    o = options.copy()
    if not CONTROL.intersection(o):
        return o
    if "score_only" in o and type(o["score_only"]) is not bool:
        raise ValueError(tr("score_only は真偽値です"))
    if "keyscale" in o:
        o["keyscale"] = key_names(o["keyscale"])[1]
    rows = plan_rows(o["structure"]) if "structure" in o else []
    if rows:
        o["structure"] = rows
    if any("melody" in r or "chords" in r for r in rows):
        if "score" in o or not o.get("bpm") or not o.get("keyscale"):
            raise ValueError(tr("区間別の音符指定には bpm と keyscale が必要です。score との併用はできません"))
        o["score"] = compile_score(rows, o["bpm"], o.get("meter", "4/4"), o["keyscale"])
    if "score" in o:
        if o.get("score_only"):
            raise ValueError(tr("楽譜を渡すときは score_only を外してください"))
        parsed = read_score(o["score"], strict=True)
        for k in ("bpm", "meter", "keyscale"):
            if o.setdefault(k, parsed[k]) != parsed[k]:
                raise ValueError(tr("ABCと指定した {0} が一致しません", k))
        o["score"] = o["score"].strip().lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        if rows and section_mismatch(rows, parsed["sections"]):
            raise ValueError(tr("ABCと構成案の区間名・順序・小節数が一致しません"))
        for pair in repeats(parsed["sections"], rows):
            if pair["variation"] and pair["same"] == pair["compared"]:
                raise ValueError(tr("区間{0} は変奏指定ですが {1} の有音小節が同じです", pair['second'], pair['voice']))
        rows = rows or parsed["sections"]
    if rows:
        if not o.get("bpm"):
            raise ValueError(tr("区間の秒数を計算するため bpm を指定してください"))
        seconds = round(sum(r["bars"] for r in rows) * bar_ms(o.get("meter", "4/4"), o["bpm"]) / 1000, 2)
        if not 1 <= seconds <= 600 or abs(o.get("duration", seconds) - seconds) > .51:
            raise ValueError(tr("小節数とBPMから計算した長さは {0} 秒です。duration との整合と1〜600秒の範囲を確認してください", seconds))
        o["duration"] = seconds
    if rows or "plan_caption" in o or o.get("score_only"):
        caption = one_line(o.get("plan_caption", o["prompt"]), 2048, "plan_caption")
        if caption.lower() in {"n/a", "none", "null"}:
            raise ValueError(tr("曲の説明を指定してください"))
        o["plan_caption"] = caption
    return o


def capture(trace, event):
    """Events carry snapshots, not deltas. Never concatenate ABC or retain audio tokens."""
    tag = event.get("event")
    if tag in {"abc", "abc_final"} and isinstance(event.get("text"), str):
        trace["abc"] = event["text"].strip().removesuffix("</abc>").strip()
    elif tag == "metadata":
        meta = event.get("metadata") or {}
        cond = event.get("condition") or {}
        trace["plan"] = {k: meta[k] for k in ("caption", "keyscale", "bpm", "timesignature", "duration", "language") if k in meta}
        trace["caption_source"] = cond.get("caption_source")
        trace["condition_caption"] = cond.get("caption")
    elif tag == "stage_end" and event.get("stage") == "abc":
        trace["score_source"] = event.get("reason")
    elif tag == "stage_end" and event.get("stage") == "music":
        trace["music_end"] = event.get("reason")
    elif tag == "warning" and event.get("message"):
        trace.setdefault("warnings", []).append(str(event["message"])[:400])


def past_trace(versions, session):
    """Read only an identified local session. Works offline, including before score export."""
    trace = {}
    if not isinstance(session, str) or not re.fullmatch(r"[0-9a-f]{32}", session):
        return trace
    path = (versions / session / "events.jsonl").resolve()
    if path.is_relative_to(versions.resolve()) and path.is_file():
        with path.open(encoding="utf8") as stream:
            for line in stream:
                evt = json.loads(line)
                if evt.get("id") == session:
                    capture(trace, evt)
    return trace


def aligned(a, b):
    """Compare notation at corresponding bar positions. Exclude pairs with no pitched notes."""
    matches = []
    for x, y in zip(a, b):
        x, y = QUOTED.sub("", x), QUOTED.sub("", y)
        if has_notes(x) or has_notes(y):
            matches.append(x == y)
    return sum(matches), len(matches)


def repeats(parts, rows):
    """Report repeated named sections. Only a requested variation makes sameness a defect."""
    found, last = [], {}
    for j, sec in enumerate(parts):
        name = sec["name"].casefold()
        varied = rows[j].get("variation_of") if rows else None
        earlier = last.get(varied.casefold() if varied else name)
        last[name] = j
        if earlier is None:
            continue
        prev = parts[earlier]
        for voice, bars in sec["voices"].items():
            same, total = aligned(prev["voices"].get(voice, []), bars)
            if total:
                found.append(dict(first=earlier+1, second=j+1, voice=voice, same=same, compared=total,
                                  variation=bool(varied)))
    return found


def bar_ms(meter, bpm):
    return 240000 * float(Fraction(meter)) / bpm


def timeline(rows, bpm, meter):
    ms = bar_ms(meter, bpm)
    result, bar = [], 0
    for row in rows:
        result.append(dict(name=row["name"], bars=row["bars"], bar=bar+1,
                           start_ms=round(bar*ms), end_ms=round((bar+row["bars"])*ms)))
        bar += row["bars"]
    return result


def audit(o, trace):
    """Evidence about the written score and conditioning only. No claims about heard notes."""
    rows = o.get("structure", [])
    direct = "score" in o
    locked = "plan_caption" in o
    strict = bool(direct or rows or o.get("score_only") or locked or "keyscale" in o)
    alerts, errors = list(trace.get("warnings", [])), []
    problems = errors if strict else alerts
    out = dict(mode="score" if direct else "form" if rows else "draft" if o.get("score_only") else "auto",
               caption_source=trace.get("caption_source"), score_source=trace.get("score_source"),
               plan=trace.get("plan", {}), warnings=alerts, errors=errors, sections=[], repeats=[])
    if rows:
        out["requested"] = timeline(rows, o["bpm"], o["meter"])
        for row, request in zip(rows, out["requested"]):
            request.update({k:row[k] for k in ("cue","variation_of","min_rise_db","min_drop_db") if k in row})
    if locked:
        out["caption_match"] = (trace.get("caption_source") == "given" and
                                trace.get("condition_caption") == o["plan_caption"])
        if not out["caption_match"]:
            problems.append(tr("指定した曲説明とACEの音源用条件が一致しないか、確認できません"))
    score = trace.get("abc", "")
    if direct:
        out["score_match"] = score == o["score"] and trace.get("score_source") == "given"
        if not out["score_match"]:
            errors.append(tr("指定ABCとACEの楽譜が一致しないか、直接採用を確認できません"))
    try:
        parsed = read_score(score)
    except ValueError as exc:
        problems.append(tr("ACE楽譜を解析できません　{0}", exc))
        return out
    problems.extend(parsed["issues"])
    parts = parsed["sections"]
    for k in ("bpm", "meter", "keyscale"):
        out[k] = parsed[k]
        if k in o and o[k] != parsed[k]:
            problems.append(tr("楽譜の {0} が指定と異なります　{1} → {2}", k, o[k], parsed[k]))
    out["sections"] = timeline(parts, parsed["bpm"], parsed["meter"])
    for part, section in zip(parts, out["sections"]):
        if not any(has_notes(b) or '"' in b for bars in part["voices"].values() for b in bars):
            section["all_rests"] = True
    out["score_ms"] = out["sections"][-1]["end_ms"]
    if o.get("duration") and abs(out["score_ms"]-o["duration"]*1000) > max(1000, bar_ms(out["meter"], out["bpm"])):
        problems.append(tr("指定尺 {0} 秒と楽譜 {1} 秒の差が許容幅を超えました", o['duration'], f"{out['score_ms'] / 1000:.2f}"))
    if rows and section_mismatch(rows, parts):
        errors.append(tr("設計とACE楽譜の区間名・順序・小節数が一致しません"))
        rows = []
    out["repeats"] = repeats(parts, rows)
    for pair in out["repeats"]:
        same, count = pair["same"], pair["compared"]
        if same == count or (count >= 4 and same >= .8*count):
            msg = (tr("区間{0}→{1} {2} の対応する有音小節で {3}/{4} の音符表記が同一です", pair['first'], pair['second'], pair['voice'], same, count))
            if pair["variation"] and same == count:
                errors.append(msg + tr("。指定した変奏を確認してください"))
            elif count >= 4:
                alerts.append(msg + tr("。意図した反復か試聴してください"))
    if len(parts) <= 2 and out["sections"][-1]["end_ms"] >= 60000:
        alerts.append(tr("1分以上の楽譜で区間は2つ以下です。主題の提示、対照、回帰を確認してください"))
    return out


def check_audio(out, o, info):
    length = info["duration_ms"]
    out["audio_ms"] = length
    if out["sections"]:
        score_ms = out["score_ms"]
        beat_bar = bar_ms(out["meter"], out["bpm"])
        ending=out.get("ending",{})
        within_tail=(ending.get("passed") and abs(ending["target"]*1000-score_ms)<=max(1000,beat_bar)
                     and abs(ending["actual"]*1000-length)<=1)
        if not within_tail and abs(length - score_ms) > max(1000, beat_bar):
            dest = out["errors"] if "structure" in o or "score" in o else out["warnings"]
            dest.append(tr("楽譜上の長さ {0} ms と音源 {1} ms の差が許容幅を超えました", score_ms, length))
        for part, stats in zip(out["sections"], info.get("section_stats", [])):
            part.update(stats)
            if part.get("all_rests") and stats.get("rms_dbfs", -120) > -45:
                out["warnings"].append(tr("{0}秒付近　{1} は楽譜の全声部が休符ですが音源のRMSは {2} dBFS です。伴奏や残響を確認してください", f"{part['start_ms'] / 1000:.2f}", part['name'], f"{stats['rms_dbfs']:.2f}"))
        if info.get("bpm") and abs(info["bpm"]/out["bpm"]-1) > .05:
            out["warnings"].append(tr("楽譜のBPM {0} と推定BPM {1} に差があります。拍の取り方で推定が変わるため、区間の時刻を試聴で確認してください", out['bpm'], info['bpm']))
        plan = o.get("structure", [])
        if plan and not section_mismatch(plan, out["sections"]):
            for i, row in enumerate(plan):
                for field, sign in (("min_rise_db", 1), ("min_drop_db", -1)):
                    if field not in row:
                        continue
                    before, after = out["sections"][i-1:i+1]
                    if any("rms_dbfs" not in x or x["measured_ms"] < .9*(x["end_ms"]-x["start_ms"])
                           for x in (before, after)):
                        out["errors"].append(tr("{0} の音量差を検証する音源が不足しています", row['name']))
                        continue
                    change = round(after["rms_dbfs"]-before["rms_dbfs"], 2)
                    after.update(rms_change_db=change, rms_target_db=sign*row[field])
                    if sign*change < row[field]:
                        out["errors"].append(tr("{0} の前区間からのRMS変化 {1} dB が目標 {2} dB に届きません", row['name'], f'{change:+.2f}', f'{sign * row[field]:+g}'))
        # A musical transition can keep its level. Flag for listening, never reject by loudness.
        for i, (a, b) in enumerate(zip(out["sections"], out["sections"][1:]), 1):
            if "rms_dbfs" not in a or "rms_dbfs" not in b:
                continue
            if (abs(a["rms_dbfs"]-b["rms_dbfs"]) < 1 and abs(a["onsets_per_second"]-b["onsets_per_second"]) < .8
                    and abs(a["bass_pct"]-b["bass_pct"]) < 3):
                out["warnings"].append(tr("{0}秒付近　区間{1}→{2}で音量・低域比・立ち上がり密度の差が小さめです", f"{b['start_ms'] / 1000:.2f}", i, i + 1))
    if not out.get("ending",{}).get("passed") and o.get("duration") and abs(length-o["duration"]*1000) > 2000:
        out["warnings"].append(tr("指定尺 {0} 秒に対して音源は {1} 秒です", o['duration'], f'{length / 1000:.2f}'))


def summary(out):
    lines = [tr("## ACE の曲構成"), "", tr("方式 {0}　説明 {1}　楽譜 {2}", out['mode'], out['caption_source'], out['score_source'])]
    if "caption_match" in out:
        lines.append(tr("曲説明の固定　") + (tr("一致") if out["caption_match"] else tr("未確認・不一致")))
    if "score_match" in out:
        lines.append(tr("直接指定したABC　") + (tr("一致") if out["score_match"] else tr("未確認・不一致")))
    if out.get("requested"):
        lines.append(tr("設計　") + " → ".join(tr("{0} {1}小節", r['name'], r['bars']) for r in out["requested"]))
    if out.get("score_ms"):
        lines.append(tr("楽譜上の長さ　{0} 秒", f"{out['score_ms'] / 1000:.2f}"))
    if out["sections"]:
        lines.extend(["", tr("楽譜のテンポから推定した位置です。境界・音高・音色の再現は試聴で確認してください。"), "",
                      tr("|開始秒|楽譜の区間|小節数|RMS dBFS|低域 %|立ち上がり/秒|"),
                      "|---:|---|---:|---:|---:|---:|"])
        for s in out["sections"]:
            name = s["name"].replace("|", "／")
            lines.append(f"|{s['start_ms']/1000:.2f}|{name}|{s['bars']}|{s.get('rms_dbfs','—')}|"
                         f"{s.get('bass_pct','—')}|{s.get('onsets_per_second','—')}|")
    for part in out["sections"]:
        if "rms_change_db" in part:
            lines.append(tr("\n{0} のRMS変化　実測 {1} dB　目標 {2} dB", part['name'], f"{part['rms_change_db']:+.2f}", f"{part['rms_target_db']:+g}"))
    lines += ["", *[tr("- 要修正　")+x for x in out["errors"]], ""]
    return lines
