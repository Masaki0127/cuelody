"""Compare a scored retake with a new arrangement of the same score (Radeon).

Run with the Cuelody management Python. The inputs are read-only. The normal
Editor and queue never select these experimental arrangements automatically.
"""
from pathlib import Path
import hashlib
import shutil
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from i18n import Parser, tr
import mm_bridge as bridge
import mm_render as render
import mm_takes as takes
import mmake
from mm_util import ACE_VERSION, install_root, sha
from mmake import require


def passage(source, start, track, folder):
    """Take at most 20 s of ACE music tokens, with no waveform re-encoding."""
    require(mmake.number(start) and start >= 0, tr("参照の開始秒を確認してください"))
    if source.suffix.lower() == ".aim":
        project = mmake.open_project(source, folder)
        end = min(start + 20, project["duration"])
        require(start < end, tr("参照範囲が曲の外です"))
        codes, _ = takes.selected_codes(project, folder, track, start, end)
    else:
        require(source.suffix.lower() == ".json" and source.stat().st_size <= mmake.MAX_JSON,
                tr("参照には .aim または 25 Hz のトークン JSON を指定してください"))
        codes = mmake.read_codes(source)[round(start * 25):]
    require(codes, tr("参照範囲に演奏がありません"))
    return codes[:500]


def cover_request(req, style=None):
    """Start a new performance from bar one. Keep the original full score and plan."""
    require(req["score"] and "planDuration" in req, tr("カバーに使える楽譜が必要です"))
    require(len(req["schedule"]) == 1 and not any(req["weights"]),
            tr("比較には演奏の指示が1つで、α が 0 の範囲を選んでください"))
    stop = round(req["start"] * 25) + req["length"]
    require(stop <= 15000, tr("曲の頭から選択範囲の終わりまでを600秒以内にしてください"))
    ar = {k: req[k] for k in ("ar", "seed", "bpm", "meter", "key", "score", "planDuration")}
    ar.update(past=[], length=stop, duration=stop / 25, weights=[])
    if style is not None:
        ar["styleCodes"] = style
    return ar


def cover_slice(req, fresh, cover_lead):
    """Keep the edit on its original clock. Only the optional lead-in changes for DiT."""
    n, lead = req["length"], len(req["past"])
    require(len(fresh) == round(req["start"] * 25) + n, tr("カバーの演奏が不足しています"))
    if cover_lead:
        require(0 < lead <= len(fresh) - n, tr("カバーの直前に参照できる演奏がありません"))
        # Keep window boundaries and the suffix identical, including the 16-frame redraw.
        schedule = [dict(row, dit=req["dit"]) if row["index"] < lead else row for row in req["ditSchedule"]]
        req = dict(req, past=fresh[-n-lead:-n], context=[], ditSchedule=schedule)
    return req, req["past"] + fresh[-n:]


def compare(source, output, request, *, cover, style=None, cover_lead=False, notify=print):
    """Render a single trial, keeping the original project read-only."""
    require(cover or (style is None and not cover_lead), tr("スタイル参照と直前の差し替えにはカバーを選んでください"))
    require(output.suffix.lower() == ".wav", tr("出力には WAV を指定してください"))
    report = output.with_suffix(".json")
    require(not output.exists() and not report.exists(), tr("出力先に同名のファイルがあります"))
    require(mmake.read_json(install_root() / "ace.json")["version"] == ACE_VERSION,
            tr("ACE Music {0} の専用環境で実行してください", ACE_VERSION))
    with tempfile.TemporaryDirectory(prefix="cuelody-cover-") as tmp:
        folder, stage = Path(tmp) / "project", Path(tmp) / "worker"
        stage.mkdir()
        model = bridge.execute(dict(op="open", path=str(source), folder=str(folder)), notify)["model"]
        original = render.read(folder / model["master"])
        started = time.perf_counter()
        req = takes.prepare(model, folder, request, include_following=True)
        ar = cover_request(req, style) if cover else req
        times = {}
        with bridge.exclusive(request, notify):
            mmake.write_json(stage / "request.json", ar)
            t = time.perf_counter()
            bridge.worker("ar", stage, request, notify)
            times["ar"] = round(time.perf_counter() - t, 3)
            if cover:
                fresh = mmake.read_codes(stage / "codes.json")
                req, codes = cover_slice(req, fresh, cover_lead)
                mmake.write_json(stage / "codes.json", dict(rate=25, codes=codes))
                mmake.write_json(stage / "request.json", req)
            t = time.perf_counter()
            bridge.worker("dit", stage, request, notify)
            times["dit"] = round(time.perf_counter() - t, 3)
        result = takes.accept(model, folder, req, stage)
        master = bridge.mixdown(result, folder, notify)
        times["total"] = round(time.perf_counter() - started, 3)
        edit = render.read(master)
        a, b = render.frame(req["start"]), render.frame(req["end"])
        require(edit.shape == original.shape and np.array_equal(edit[:a], original[:a]) and
                np.array_equal(edit[b:], original[b:]), tr("選択範囲外の音が変わりました"))
        require(not np.array_equal(edit[a:b], original[a:b]), tr("選択範囲の音が変化しませんでした"))
        record = dict(version=ACE_VERSION, request=request, cover=cover, seconds=times,
                      sourceHash=sha(source), wavHash=sha(master), unchangedOutside=True,
                      codeHash=result["history"][-1]["tokenHash"], planDuration=req["planDuration"],
                      trace=mmake.read_json(stage / "ar-trace.json"), past=len(req["past"]),
                      following=len(req.get("following", [])), arGenerated=ar["length"],
                      styleFrames=len(style or []), windows=mmake.read_json(stage / "result.json")["windows"])
        if style:
            record["styleHash"] = hashlib.sha256(np.asarray(style, "<i4").tobytes()).hexdigest()
        if cover_lead:
            record["coverLead"] = True
        output.parent.mkdir(parents=True, exist_ok=True)
        with master.open("rb") as src, output.open("xb") as dest:
            shutil.copyfileobj(src, dest)
        with report.open("xb") as log:
            log.write(mmake.encode(record))
        return record


def main():
    parser = Parser(description=tr("楽譜を使った部分再生成とカバーを比較します。元の曲は変更しません。"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--track", default="main")
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--ar", required=True)
    parser.add_argument("--dit", required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--baseline", action="store_true", help=tr("元の演奏の前半を参照"))
    group.add_argument("--style", type=Path, help=tr("参照する .aim または25 Hzの codes.json"))
    parser.add_argument("--cover-lead", action="store_true", help=tr("音声化の直前部分に新しい演奏を使う"))
    parser.add_argument("--style-track", default="main")
    parser.add_argument("--style-start", type=float, default=0)
    args = parser.parse_args()
    if not args.style and (args.style_start or args.style_track != "main"):
        parser.error(tr("--style-start と --style-track には --style が必要です"))
    if args.baseline and args.cover_lead:
        parser.error(tr("--cover-lead と --baseline は併用できません"))
    q = dict(track=args.track, method="ar", keep_score=True, seed=args.seed, ditSeed=args.seed,
             start=args.start, end=args.end, ar=args.ar, dit=args.dit, history=4, fade=.055, alpha=0)
    with tempfile.TemporaryDirectory() as d:
        style = passage(args.style, args.style_start, args.style_track, Path(d)) if args.style else None
    compare(args.source, args.output, q, cover=not args.baseline, style=style, cover_lead=args.cover_lead)


if __name__ == "__main__":
    main()
