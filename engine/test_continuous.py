"""Offline checks for the mixed-track generator and the .aim → take path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import Mock,patch

import numpy as np
import arrangement_audit
import composition
import mm_continuous as engine
import mm_takes
import mm_plan,mm_windows
import mmake
import production
import project_client


def example():
    return json.loads(Path(__file__).with_name("SONG-FORM.md").read_text("utf8").split("~~~JSON")[1].split("~~~")[0])


def design(o=None):
    values=composition.prepare(o or example())
    values.setdefault("seed",47)
    if values.get("structure"):
        for r in values["structure"]:
            r.setdefault("ar",r.get("cue") or r["name"])
            r.setdefault("dit",values.get("plan_caption",r["ar"]))
        mm_plan.finalize(values,None)
    return production.blueprint(values,values["title"])


def fixture(mgr,path):
    req=mmake.read_json(path/"request.json")
    n=req["length"]
    (path/"codes.json").write_bytes(mmake.encode(dict(codes=list(range(n)),rate=25)))
    windows=[dict(w,locked=w["overlap"]-w["redo"]) for w in mm_windows.windows(n,req["ditSchedule"])]
    (path/"result.json").write_bytes(mmake.encode(dict(condition=dict(caption=req["dit"]),options={},
        ditSchedule=req["ditSchedule"],windows=windows)))
    trace=dict(correctedTokens=sum(v>0 for v in req["weights"]),prefixTokens=[row["index"] for row in req["schedule"]])
    trace.update(actualFrames=n,endReason="stop")
    (path/"ar-trace.json").write_bytes(mmake.encode(trace))
    pcm=np.full((n*1920,2),.05,dtype="<f4")
    if "ending" in req:pcm[-9600:]=0
    pcm.tofile(path/"render.f32")


class ContinuousTest(unittest.TestCase):
    def test_timing_and_caption(self):
        d=design()
        q=engine.request(d)
        self.assertEqual(q["length"],360)
        self.assertEqual(q["past"],[])
        self.assertEqual([p["index"] for p in q["schedule"]],[0,90,240])
        self.assertEqual(q["weights"],[0]*120+[1]*25+[0]*95+[.65]*25+[0]*95)
        self.assertIn("breakbeat drums",q["schedule"][1]["ar"])
        self.assertEqual([x["index"] for x in q["ditSchedule"]],[0,120,240])
        self.assertEqual([p["dit"] for p in d["prompts"]],[s["cue"] for s in example()["structure"]])
        changed=example()
        changed["structure"][1]["dit"]="other caption"
        updated=engine.request(design(changed))
        self.assertEqual(updated["schedule"],q["schedule"])
        self.assertEqual(updated["ditSchedule"][1]["dit"],"other caption")
        alt=example()|dict(plan_caption="A warm and clear recording.")
        q2=engine.request(design(alt))
        self.assertNotEqual(q["dit"],q2["dit"])
        self.assertEqual(q["schedule"],q2["schedule"])
        for row in alt["structure"]:row["alpha"]=0
        self.assertFalse(any(engine.request(design(alt))["weights"]))

    def test_modes(self):
        self.assertEqual(composition.prepare(dict(prompt="Piano"))["composition_mode"],"standard")
        req=dict(bpm=180,prompt="Music Structureをちゃんと考えて",duration=30,seed=7,title="test")
        self.assertEqual(design(req)["plan"]["mode"],"continuous")
        c=design(req|dict(composition_mode="continuous"))
        self.assertEqual(c["plan"]["mode"],"continuous")
        self.assertGreater(len(c["sections"]),1)
        self.assertTrue(all("drums" not in row for row in c["sections"]))
        for bpm in (133,149,174,201,257):
            o=example()|dict(bpm=bpm)
            sections=design(o)["sections"]
            for i,row in enumerate(sections):
                self.assertLessEqual(abs(row["start"]-i*960/bpm),.020000001)

    def test_invalid_combinations(self):
        for i,extra in ((0,dict(alpha=1)),(0,dict(lead_bars=1)),(2,dict(alpha=-.1)),(1,dict(alpha=1.01)),
                        (1,dict(drums="four")),(1,dict(quote_bars=2)),
                        (1,dict(lead_bars=2)),(1,dict(alpha=True))):
            o=example()
            o["structure"][i].update(extra)
            with self.subTest(extra=extra),self.assertRaises(ValueError):design(o)
        for extra in [dict(score_only=True),dict(plan=dict(drum_ar="Kit"))]:
            with self.assertRaises(ValueError):design(example()|extra)

    def test_short_pulse(self):
        o=example()|dict(bpm=300)
        o["structure"][2]["bars"]=1
        q=engine.request(design(o))
        self.assertEqual(q["weights"][-21:],[0]+[.65]*20)
        self.assertEqual(engine.curve(q["weights"])["points"][-2]["value"],.65)

    @patch("mm_continuous.run_gpu",side_effect=fixture)
    def test_project_roundtrip(self,runner):
        with TemporaryDirectory() as td:
            root=Path(td)
            dest=root/"song.aim"
            audio=root/"mix.wav"
            d=design()
            engine.generate(Mock(),d,audio,dest)
            runner.assert_called_once()
            self.assertEqual(mmake.validate(dest)["tracks"],1)
            out=root/"opened"
            model=mmake.open_project(dest,out)
            self.assertEqual(model["drums"],[])
            self.assertEqual(len(model["clips"]),1)
            self.assertEqual(len(model["assets"]),1)
            self.assertEqual(mmake.sha(audio),mmake.sha(out/model["master"]))
            self.assertEqual(model["history"][0]["correctedTokens"],50)
            q=dict(track="main",start=0,end=model["duration"],method="ar",seed=2012419)
            again=mm_takes.prepare(model,out,q)
            for name in ("schedule","length","weights","dit","ditSchedule"):
                self.assertEqual(again[name],engine.request(d)[name])
            take=q|dict(start=4.8,end=9.6)
            r=mm_takes.prepare(model,out,take)
            self.assertEqual(r["previous"],again["schedule"][0]["ar"])
            self.assertEqual(r["weights"][:26],[1]*25+[0])
            for alpha in (0,.3):
                change=take|dict(model=model,alpha=alpha)
                project_client._drum_request(change)
                result=mm_takes.prepare(model,out,change)
                self.assertEqual(result["weights"][:26],[alpha]*25+[0])
            dit=mm_takes.prepare(model,out,take|dict(method="dit"))
            self.assertEqual(dit["frozen"],list(range(120,240)))
            self.assertEqual(dit["weights"],r["weights"])  # Retained as metadata. DiT skips the AR worker.
            form=arrangement_audit.project_form(model)
            arrangement_audit.check_audio(form,dict(duration_ms=14400,section_stats=[dict(measured_ms=4800,rms_dbfs=-20)]*3))
            self.assertFalse(form["errors"])
            self.assertIn("3.6","".join(arrangement_audit.summary(form)))

if __name__=="__main__":
    unittest.main()
