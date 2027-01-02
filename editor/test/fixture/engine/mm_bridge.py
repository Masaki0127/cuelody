"""CPU-only editor transport test. This file is outside the packaged app."""
import json, sys, time
from pathlib import Path

root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root / "engine"))
import mmake
import mm_bridge
import mm_takes


def run(req):
    op = req["op"]
    if op in ("open","save","style_source"):
        return mm_bridge.execute(req)
    if op=="propose" and "take" in req:
        from contextlib import nullcontext
        def plan(phase,folder,*args):
            assert phase=="describe"
            queries=mmake.read_json(folder/"request.json")["queries"]
            answers=[]
            for q in queries:
                section,_,role=q["name"].split(" / ")
                if req["model"]["plan"].get("editedPrompt"):
                    assert "Warm felt piano" in q["input"]
                    if req["take"].get("wholeSong"):
                        assert "Song form by bar" in q["input"] and "Part 5" in q["input"]
                        if section=="Part 3":assert "Double the motif in octaves." in q["input"]
                    else:assert "Introduce a quiet high motif." in q["input"]
                    assert "Solo piano" not in q["input"]
                if "音だけ" in q["input"]:
                    assert role=="Dit" and "Keys A" in q["input"] and "pending AR" not in q["input"]
                answers.append(role.lower()+" trial "+section)
            (folder/"answers.json").write_bytes(mmake.encode(answers))
        mm_bridge.exclusive=lambda *args:nullcontext()
        mm_bridge.worker=plan
        return mm_bridge.execute(req)
    if op=="regenerate_song":
        from contextlib import nullcontext
        import numpy as np
        def worker(phase,stage,*args):
            job=mmake.read_json(stage/"request.json")
            assert "following" not in job and "planDuration" not in job
            assert job["method"]=="ar" and all(r["ar"]=="ar trial "+r["dit"].removeprefix("dit trial ") for r in job["applied"])
            codes=job["past"]+list(range(job["length"]))
            if phase=="ar":(stage/"codes.json").write_bytes(mmake.encode(dict(rate=25,codes=codes)))
            elif phase=="dit":
                np.full((len(codes)*1920,2),.03,dtype="<f4").tofile(stage/"render.f32")
                (stage/"result.json").write_bytes(mmake.encode(dict(ditSchedule=job["ditSchedule"])))
            else:raise AssertionError(phase)
        mm_bridge.exclusive=lambda *args:nullcontext()
        mm_bridge.worker=worker
        return mm_bridge.execute(req)
    if op=="propose" and req.get("manual"):return mm_bridge.execute(req)
    if op=="propose":
        import composition,mm_plan,mm_instrument
        options=(mm_instrument.prepare(req["model"],req["instrument"],review=True) if "instrument" in req else composition.prepare(req["options"]))
        items=mm_plan.cells(options)
        for item in items:
            for key in ("ar","dit"):
                if not item.get("lock"+key.title()):item[key]=key+" trial "+item["name"]
        return dict(ok=True,instructions=items)
    if op=="add_track":
        if req["instrument"]["name"]!="Cancel":
            from contextlib import nullcontext
            from test_continuous import fixture
            def worker(phase,stage,*args):
                assert phase in ("ar","dit")
                if phase=="dit":fixture(None,stage)
            mm_bridge.exclusive=lambda *args:nullcontext()
            mm_bridge.worker=worker
            return mm_bridge.execute(req)
        mm_bridge.progress("PREPARED add_track")
    elif op == "regenerate":
        job = mm_takes.prepare(req["model"], req["folder"], req, include_following=True)
        assert job["length"] > 0 and job["ar"] and job["dit"]
        if req["method"]=="ar":
            assert type(req["keep_score"]) is bool
            assert req["keep_score"]==(req["strategy"] in ("score","cover","cover_style"))
            assert job["strategy"]==req["strategy"]
            if req["strategy"] in mm_takes.STYLED:
                assert req["style"]==dict(start=2,codes=list(range(50,125)))
            else:assert "style" not in req
            if req["keep_score"]:
                assert job["score"] and job["planDuration"]==43.2
                if req["strategy"] in mm_takes.COVERS:
                    assert "arContext" not in job
                    assert mm_takes.cover_request(job)["length"]==round(req["end"]*25)
                else:assert len(job["arContext"]+job["past"])==round(req["start"]*25)
            else:assert not job["score"]
        else:assert not ({"keep_score","style","strategy"} & req.keys())
        item=job["applied"][0]
        if req["model"]["plan"].get("editedPrompt"):
            assert item["songAr"]==item["songDit"]==req["model"]["plan"]["editedPrompt"]
            assert item["ar"]=="ar trial Part 2" and item["dit"]=="dit trial Part 2"
            assert req["model"]["plan"]["prompt"]=="Solo piano"
        if item.get("sourcePrompt")=="音だけ":
            assert item["ar"]=="Keys A" and item["dit"]=="dit trial Part 5" and "aiAr" not in item
        if item.get("sourcePrompt")=="まとめて変更":
            assert item["ar"]=="ar trial Part 5" and item["dit"]=="dit trial Part 5"
            assert item["ar"]==item["aiAr"] and item["dit"]==item["aiDit"]
        if job["method"] == "dit":
            assert len(job["frozen"]) == job["length"]
        mm_bridge.progress("PREPARED " + job["method"] + " " + job.get("strategy","") + " " + str(job["length"]))
    else:
        options = req["options"]
        assert options["prompt"] in ("local test","Instrumental artcore with lyrical grand piano and deep bass, no vocals.")
        import composition, production, mm_continuous
        mode = options["composition_mode"]
        assert mode in ("continuous","arrangement") and len(options["structure"]) == 3
        assert options["ending_mode"]==("natural" if mode=="continuous" else "legacy")
        assert "duration" not in options
        o=composition.prepare(options)
        import mm_plan
        o["plan"]["instructions"]=mm_plan.cells(o)
        for cell in o["plan"]["instructions"]:
            r=o["structure"][cell["section"]]
            cell.setdefault("ar",r["cue"] or r["name"])
            cell.setdefault("dit","test "+r["name"])
        design=production.blueprint(o,o["title"])
        if mode=="continuous":
            job=mm_continuous.request(design)
            assert len(job["schedule"])==3 and sum(v>0 for v in job["weights"])==50
            assert job["weights"][200]==0.75 and job["weights"][601]==1, (job["weights"][200],job["weights"][601])
            assert job["schedule"][1]["index"]==150 and job["schedule"][0]["ar"]=="My edited prompt"
            assert [c["index"] for c in job["ditSchedule"]]==[0,200,600]
        mm_bridge.progress("PREPARED "+("continuous" if mode=="continuous" else "new"))
    for _ in range(500):
        if mm_bridge.aborted(req):
            return {"ok": False, "error": "CANCEL_RECEIVED"}
        time.sleep(.03)
    raise RuntimeError("No cancellation received")


if __name__ == "__main__":
    request = mmake.read_json(sys.argv[1])
    mm_bridge.emit(**run(request))
