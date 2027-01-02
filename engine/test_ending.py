"""Offline tests for ending decisions, independent of the local GPU."""
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import numpy as np

import arrangement_audit
import composition
import mm_ace
import mm_continuous
import mm_ending
import mm_plan
import mm_render
import mm_windows
import mmake
import production
import song_form
import test_session


class Sampler:
    """Write the same evidence as the two workers. Use exactly representable PCM."""
    def __init__(self, options):
        self.options=iter(options)
        self.requests=[]

    def __call__(self,mgr,stage):
        r=mmake.read_json(stage/"request.json")
        self.requests.append(r)
        case=next(self.options)
        if isinstance(case,Exception):raise case
        reason,quiet=case
        end=r.get("ending",{})
        resume=r.get("resumeAt",0)
        n=end["maxFrames"] if reason=="length" else r["length"]
        if reason=="short":
            n=end["minFrames"]
            reason="stop"
        elif reason=="boundary":
            n=resume
            reason="stop"
        elif reason=="late":
            n=end["maxFrames"]-1
            reason="stop"
        values=r["past"]+[len(self.requests)]*(n-resume)
        (stage/"codes.json").write_bytes(mmake.encode(dict(rate=25,codes=values)))
        count=sum(t>0 for t in r["weights"][resume:n+1])
        starts=[s["index"] for s in r["schedule"] if s["index"]>resume]
        trace=dict(endReason=reason,actualFrames=n,correctedTokens=count,prefixTokens=[resume,*starts])
        (stage/"ar-trace.json").write_bytes(mmake.encode(trace))
        if n==resume:return
        if r.get("retainLatent"):
            np.save(stage/"latent.npy",np.ones((n,4),dtype="<f4"))
        data=np.full((n*1920,2),.03125*len(self.requests),dtype="<f4")
        if resume:
            data[:resume*1920]=np.fromfile(stage/"prefix.f32","<f4").reshape(-1,2)
            assert np.load(stage/"prefix.npy").shape==(resume,4)
        if quiet:data[-7680:]=0.
        data.tofile(stage/"render.f32")
        windows=[dict(w,locked=w["overlap"]-w["redo"]) for w in mm_windows.windows(n,r["ditSchedule"],resume)]
        (stage/"result.json").write_bytes(mmake.encode(dict(windows=windows,condition=dict(caption=r["dit"]),
            options={},ditSchedule=r["ditSchedule"])))


def options():
    return dict(title="Ending",prompt="A test",seed=92,bpm=120,meter="4/4",composition_mode="continuous",
        structure=[dict(name="A",bars=2,ar="A",dit="Dry"),dict(name="B",bars=2,ar="B",dit="Wet",lockAr=True)])


def design(**values):
    o=composition.prepare(options()|values)
    mm_plan.finalize(o,None)
    return production.blueprint(o,o["title"])


class Ending(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.wav=self.root/"song.wav"
        self.project=self.root/"song.aim"

    def generate(self,samples,**values):
        self.gpu=Sampler(samples)
        with patch.object(mm_continuous,"run_gpu",self.gpu):
            m=mm_continuous.generate(Mock(),design(**values),self.wav,self.project)
        self.assertEqual(m["plan"]["generationMasterHash"],mmake.sha(self.wav))
        loaded=mmake.open_project(self.project,self.root/"roundtrip")
        self.assertEqual(loaded["duration"],mmake.wav_info(self.wav)["duration"])
        self.assertEqual(loaded["plan"].get("endingResult"),m["plan"].get("endingResult"))
        return loaded

    def test_window_and_mandatory_end(self):
        p=dict(meter="4/4",bpm=222,duration=121.08)
        self.assertEqual(mm_ending.bounds(p),dict(minFrames=2927,maxFrames=3127,branch=2812,bonus=0))
        self.assertGreater(mm_ending.bounds(p,120)["minFrames"],3000)
        self.assertEqual(mm_ending.bounds(p,score=True)["minFrames"],3027)
        self.assertEqual(mm_ending.bounds(p|dict(duration=600))["maxFrames"],15000)
        self.assertEqual(mm_ending.bounds(p|dict(duration=100,bpm=30))["maxFrames"],2700)
        self.assertEqual(mm_ending.bounds(p|dict(duration=5))["minFrames"],100)

    def test_rms_and_restart(self):
        x=np.full((48000*7,2),.2,dtype="f")
        x[:,1]*=-1
        x[5*48000:6*48000]=0
        a=mm_ending.measure(x)
        self.assertFalse(a["quiet"])
        self.assertEqual(a["restartAt"],6)
        self.assertEqual(a["rms100"],-13.98)
        x[-4800:]=.014
        self.assertTrue(mm_ending.measure(x)["quiet"])
        x[-1]=.05
        self.assertFalse(mm_ending.measure(x)["quiet"])
        self.assertRaises(ValueError,mm_ending.measure,np.array([np.nan]))

    def test_eos_mapping_and_mask(self):
        lm=Mock()
        lm.pick.side_effect=lambda x,*args:int(np.argmax(x))
        class Tensor(np.ndarray):
            clone=np.ndarray.copy
        y=np.array([2.,3.,-10.,4.]).view(Tensor)
        def pick(bonus):return mm_ace.sample_row(lm,y,{},[],None,[11,12,100,101],[0,1],bonus)
        self.assertEqual([pick(None),pick(0),pick(6),pick(8)],[101,101,12,12])
        self.assertEqual(y.tolist(),[2,3,-10,4])
        trace={}
        song_form.capture(trace,dict(event="stage_end",stage="music",reason="stop"))
        self.assertEqual(trace["music_end"],"stop")

    def test_natural_clock_matches_native_spelling_only_for_new_ends(self):
        contract=SimpleNamespace(build_chat_prompt=lambda value:value,
            prepare_user_prompt=lambda cap,lyrics:cap,replace_cot_caption=lambda text,cap:text)
        tok=SimpleNamespace(encode=lambda text,**kw:SimpleNamespace(ids=text))
        r=dict(bpm=120,key="A minor",meter="4/4",duration=24.)
        with patch.dict(sys.modules,{"acemusic.lm":SimpleNamespace(contract=contract)}):
            old=mm_ace.text_ids(r,"Caption",tok)
            new=mm_ace.text_ids(r|dict(ending=dict(bonus=0)),"Caption",tok)
            fractional=mm_ace.text_ids(r|dict(duration=28.8,ending=dict(bonus=8)),"Caption",tok)
        self.assertIn("duration: 24.0\n",old)
        self.assertIn("timesignature: '4'\n",old)
        self.assertIn("duration: 24\n",new)
        self.assertIn("timesignature: 4\n",new)
        self.assertIn("duration: 28.8\n",fractional)

    def test_retry_can_resume_inside_a_lull(self):
        x=np.full((300*1920,2),.1,dtype="f")
        lim=dict(branch=130,minFrames=220,maxFrames=310)
        x[125*1920:140*1920]=0
        self.assertEqual(mm_ending.branch_at(x,lim),130)
        x[245*1920:252*1920]=0
        self.assertEqual(mm_ending.branch_at(x,lim),246)

    def test_early_complete(self):
        m=self.generate([("short",True)])
        self.assertEqual(m["duration"],6.4)
        self.assertEqual(m["sections"][-1]["end"],6.4)
        self.assertEqual(m["prompts"][-1]["end"],6.4)
        self.assertEqual(m["clips"][-1]["out"],6.4)
        self.assertEqual(m["clips"][-1]["fadeOut"],0)
        self.assertTrue(m["plan"]["endingResult"]["passed"])
        self.assertEqual(m["plan"]["endingResult"]["retries"],0)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_retry_keeps_pcm_codes_and_cues(self):
        m=self.generate([("length",True),("stop",False),("late",True)])
        requests=self.gpu.requests
        self.assertEqual([r["ending"]["bonus"] for r in requests],[0,6,8])
        self.assertEqual(len({r["seed"] for r in requests}),3)
        self.assertEqual([r["schedule"] for r in requests],[requests[0]["schedule"]]*3)
        self.assertEqual(requests[1]["past"],requests[2]["past"])
        self.assertEqual(len(requests[1]["past"]),100)
        a=m["assets"][0]
        codes=mmake.read_json(self.root/"roundtrip"/a["tokens"])["codes"]
        self.assertEqual(codes,[1]*100+[3]*139)
        self.assertTrue(np.all(mm_render.read(self.wav)[:192000]==.03125))
        self.assertTrue(m["prompts"][-1]["lockAr"])
        self.assertEqual(m["prompts"][-1]["start"],4)
        self.assertEqual(m["prompts"][-1]["end"],9.56)
        self.assertEqual(m["automation"][0]["points"][-1]["time"],9.56)
        result=m["plan"]["endingResult"]
        self.assertEqual((result["selected"],result["retries"],result["passed"]),(3,2,True))
        self.assertIn("上限到達","".join(mm_ending.summary(result)))

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_quiet_timeout_and_exhaustion(self):
        m=self.generate([("length",True),("length",False),RuntimeError("worker failed")])
        result=m["plan"]["endingResult"]
        self.assertFalse(result["passed"])
        self.assertEqual(result["selected"],1)
        self.assertIn("worker failed","".join(result["warnings"]))
        self.assertIn("終了信号","".join(result["errors"]))
        self.assertEqual(m["duration"],9.6)

    def test_multi_instrument_keep_success(self):
        m=self.generate([("short",True),("length",True),("late",True)],
                        composition_mode="arrangement",instruments=["Piano","Harp"])
        a,b=m["assets"]
        self.assertNotIn("tailSeed",a)
        self.assertEqual(b["tailSeed"],self.gpu.requests[-1]["seed"])
        self.assertEqual([a["duration"],b["duration"],m["duration"]],[6.4,9.56,9.56])
        self.assertEqual([p["end"] for p in m["prompts"]],[4,6.4,4,9.56])
        self.assertTrue(m["plan"]["endingResult"]["passed"])

    def test_explicit_rest(self):
        rows=options()["structure"]
        rows[1]["parts"]={"Piano":{"rest":True}}
        m=self.generate([("stop",False)],composition_mode="arrangement",instruments=["Piano"],structure=rows)
        self.assertNotIn("ending",self.gpu.requests[0])
        self.assertTrue(m["plan"]["endingResult"]["passed"])
        self.assertEqual(m["duration"],8.)
        form=arrangement_audit.project_form(m)
        arrangement_audit.check_audio(form,dict(duration_ms=8000,section_stats=[
            dict(measured_ms=4000,rms_dbfs=-20),dict(measured_ms=4000,rms_dbfs=-120)]))
        self.assertFalse(form["errors"])

    def test_last_drum_is_not_lost(self):
        m=mmake.base("hits",8.)
        m["plan"]["duration"]=8.
        m["assets"]=[dict(id="kick",duration=.4)]
        m["drums"]=[dict(time=7.9,asset="kick")]
        self.assertTrue(mm_ending.align(m,{}))
        self.assertEqual(m["duration"],8.3)
        m["drums"][0]["time"]=599.9
        self.assertFalse(mm_ending.align(m,{}))
        self.assertEqual(m["duration"],600.)

    def test_cancel_retry(self):
        with self.assertRaises(InterruptedError):
            self.generate([("length",False),InterruptedError("cancel")])
        self.assertFalse(self.project.exists() or self.wav.exists())

    def test_legacy_and_loop(self):
        self.assertEqual(composition.prepare(dict(prompt="A"))["ending_mode"],"natural")
        self.assertEqual(composition.prepare(dict(prompt="A",plan=dict(loop=True)))["ending_mode"],"legacy")
        self.assertRaises(ValueError,composition.prepare,dict(prompt="A",ending_mode="force"))
        self.assertEqual(design(ending_mode="legacy")["plan"]["ending_mode"],"legacy")
        m=self.generate([("stop",False)],plan=dict(loop=True))
        self.assertNotIn("ending",self.gpu.requests[0])
        self.assertNotIn("endingResult",m["plan"])

    def test_native_eos_at_limit_keeps_original(self):
        wav=np.full((48000*8,2),.03,dtype="f")
        wav[-9600:]=0
        mm_render.write(self.wav,wav)
        original=mmake.sha(self.wav)
        o=composition.prepare(dict(prompt="A",meter="4/4",duration=8,seed=39))
        result=test_session.fixture(self.wav,o,self.root)
        result["ace_trace"]=dict(music_end="length")
        session=Path(result["session_dir"])
        cp=session/mmake.read_json(session/"session.json")["checkpoint"]
        with np.load(cp) as z:doc=json.loads(z["metadata"].item())
        doc["state"]["prefix"]=[8,9]
        np.savez(cp,metadata=json.dumps(doc),latent=np.ones((200,4),dtype="f"))
        sampler=Sampler([("boundary",True)])
        with patch.object(mm_continuous,"run_gpu",sampler):
            m=production.standard(self.wav,result,production.blueprint(o,"A"),{},self.project,Mock())
        self.assertEqual(sampler.requests[0]["nativePrefix"],[8,9])
        self.assertEqual(mmake.sha(self.wav),original)
        self.assertTrue(m["plan"]["endingResult"]["passed"])
        self.assertEqual(m["plan"]["endingResult"]["retries"],0)


if __name__=="__main__":unittest.main()
