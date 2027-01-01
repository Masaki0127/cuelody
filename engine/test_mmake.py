"""CPU regression suite for portable editor projects and region regeneration."""
from __future__ import annotations
import sys,tempfile,json,zipfile,unittest,shutil,copy
from contextlib import nullcontext
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import mmake as mm
import mm_render as render
import mm_takes as takes
import mm_bridge as bridge
import mm_plan,mm_ace

class ProjectTest(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root=Path(self.dir.name)
        self.folder=self.root/"展開先"
        self.dst=self.root/"日本語 テスト.aim"
        self.raw=self.root/"音源.wav"
        self.x=np.random.default_rng(141).normal(0,.04,(96000,2)).astype("f")
        render.write(self.raw,self.x)
        self.m=mm.import_wav(self.raw,self.folder)
        self.m["plan"]["intent"]="保存テスト"
        self.m["prompts"][0].update(ar="AR caption",dit="DiT caption")
        self.m["_rendered"]=render.signature(self.m)
        self.q=dict(folder=str(self.folder),model=self.m,track="main",start=.40,end=1.60,method="dit",history=2,
                    seed=114,ar="New prompt",dit="New tone")
    def fill(self):
        a=self.m["assets"][0]
        a["tokens"]="tokens/codes.json"
        t=self.folder/a["tokens"]
        t.parent.mkdir(exist_ok=True)
        t.write_bytes(mm.encode(dict(rate=25,codes=list(range(50)))))
    def test_version_and_locks(self):
        self.fill()
        mm.save(self.m,self.folder,self.dst)
        with zipfile.ZipFile(self.dst) as original:
            content={n:original.read(n) for n in original.namelist()}
        doc=json.loads(content["manifest.json"])
        doc["version"]=1
        content["manifest.json"]=mm.encode(doc)
        with zipfile.ZipFile(self.dst,"w") as old:
            for name,data in content.items():old.writestr(name,data)
        before=mm.sha(self.dst)
        with self.assertRaisesRegex(ValueError,"未対応"):mm.open_project(self.dst,self.root/"old")
        with self.assertRaisesRegex(ValueError,"旧形式"):mm.save(self.m,self.folder,self.dst)
        self.assertEqual(before,mm.sha(self.dst))
        for field,value in (("lockDit",1),("track","unknown"),("start",2.5),("draftAr",False)):
            broken=copy.deepcopy(self.m)
            broken["prompts"][0][field]=value
            with self.assertRaises(ValueError):mm.check_model(broken)

    def test_prefix_uses_committed_tone_at_each_boundary(self):
        self.fill()
        p=self.m["prompts"][0]
        self.m["prompts"]=[dict(p,id=str(i),start=a,end=b,dit=str(i),draftDit="pending",leadBars=1)
                           for i,(a,b) in enumerate([(0,.4),(.4,1.2),(1.2,2)])]
        q=takes.prepare(self.m,self.folder,self.q|dict(start=1.2,end=2))
        self.assertEqual(q["ditSchedule"],[dict(index=0,dit="0"),dict(index=10,dit="1"),dict(index=30,dit="New tone")])
        self.assertEqual(q["applied"][0]["leadBars"],1)

    def test_multiple_tones_and_inactive_drafts(self):
        self.fill()
        first=self.m["prompts"][0]
        second=dict(first,id="second",start=1,ar="Notes 2",dit="Tone 2",draftDit="Hand fixed",draftLockDit=True)
        first.update(end=1,draftAr="Pending AR",draftLockAr=True)
        self.m["prompts"].append(second)
        q=takes.prepare(self.m,self.folder,self.q)
        self.assertEqual([p["ar"] for p in q["applied"]],["AR caption","Notes 2"])
        self.assertEqual([p["dit"] for p in q["applied"]],["New tone","Hand fixed"])
        self.assertTrue(q["applied"][1]["lockDit"])
        self.assertFalse(q["applied"][0].get("lockAr"))
        second.update(take="B",takeGroup="group",active=False)
        takes._partition(self.m,"prompts","main",0,2,"group","A",("Ar","Dit"))
        self.assertEqual(self.m["prompts"][1]["draftDit"],"Hand fixed")
        self.assertNotIn("draftAr",self.m["prompts"][0])

    def test_take_planning_batches_only_needed_roles(self):
        m=self.m
        m["plan"].update(prompt="whole song",harmony="G Am")
        m["sections"][0].update(cue="superseded")
        rows=[dict(start=.1,end=.52,source="明るいピアノ",ar=None,dit=None),
              dict(start=.52,end=1.2,source="soft room",ar="actual notes",dit=None),
              dict(start=1.2,end=1.6,source="more syncopation",ar=None,dit="pinned tone")]
        take=dict(track="main",rows=rows,seed=4294967295)
        before=copy.deepcopy(m)
        def run(folder):
            req=mm.read_json(folder/"request.json")
            self.assertAlmostEqual(req["duration"],1.5)
            queries=req["queries"]
            self.assertEqual([q["name"].split()[-1] for q in queries],["Ar","Dit","Dit","Ar"])
            self.assertIn(rows[0]["source"],queries[0]["input"])
            self.assertIn("whole song",queries[0]["input"])
            self.assertNotIn("superseded",queries[0]["input"])
            self.assertIn("G Am",queries[0]["input"])
            self.assertIn("new AR",mm_ace.with_performance(queries[1],["new AR"])["input"])
            self.assertNotIn("performanceIndex",queries[2])
            self.assertIn("actual notes",queries[2]["input"])
            self.assertIn("pinned tone",queries[3]["input"])
            (folder/"answers.json").write_bytes(mm.encode(["new AR","new DiT","room","syncopation"]))
        items=mm_plan.resolve_take(m,take,run)
        self.assertEqual([(i["ar"],i["dit"]) for i in items],
                         [("new AR","new DiT"),("actual notes","room"),("syncopation","pinned tone")])
        self.assertEqual(m,before)
        with self.assertRaises(ValueError):mm_plan.resolve_take(m,take|dict(rows=[rows[0]|dict(source="  ")]),run)

    def test_edited_song_combines_with_local_without_repeating_old_text(self):
        self.m["plan"].update(prompt="old global",editedPrompt="new global")
        row=dict(start=0,end=1,source="gentle chords",ar=None,dit=None)
        def run(folder):
            queries=mm.read_json(folder/"request.json")["queries"]
            for q in queries:
                text=q["input"]
                self.assertEqual(text.count("new global"),1)
                self.assertNotIn("old global",text)
                self.assertEqual("gentle chords" in text,row["source"]=="gentle chords")
            (folder/"answers.json").write_bytes(mm.encode(["ar","dit"]))
        plan=dict(track="main",rows=[row],seed=3)
        mm_plan.resolve_take(self.m,plan,run)
        self.m["sections"][0]["cue"]="old global"
        row["source"]="new global"
        mm_plan.resolve_take(self.m,plan,run)
        self.assertEqual(self.m["plan"]["prompt"],"old global")
        self.m["plan"]["editedPrompt"]=123
        with self.assertRaises(ValueError):mm.check_model(self.m)

    def test_take_planning_keeps_overdub_isolated(self):
        self.m["tracks"][0]["overdub"]=True
        self.m["plan"].update(prompt="big orchestra",editedPrompt="new orchestra",tracks=[dict(name="チェロ",id="main",cue="old instructions")])
        self.m["sections"][0]["cue"]="brass band"
        row=dict(start=.1,end=.94,source="warm bow strokes",ar="",dit=None)
        def run(folder):
            query,=mm.read_json(folder/"request.json")["queries"]
            self.assertEqual(query["solo"],"cello")
            self.assertIn("warm bow strokes",query["input"])
            self.assertNotIn("brass band",query["input"])
            self.assertNotIn("big orchestra",query["input"])
            self.assertNotIn("new orchestra",query["input"])
            self.assertNotIn("old instructions",query["input"])
            (folder/"answers.json").write_bytes(mm.encode(["tone"]))
        item,=mm_plan.resolve_take(self.m,dict(track="main",seed=3,rows=[row]),run)
        self.assertNotIn("aiAr",item)
        self.assertEqual(item["dit"],"tone")

    def test_brief_and_actual_text_survive_take_and_save(self):
        self.fill()
        self.m["plan"].update(prompt="original song",editedPrompt="updated song")
        p=self.m["prompts"][0]
        p.update(songAr="prior song",sourcePrompt="original",draftSource="new",draftAr="unused preview",draftAutoAr=True,
                 draftDit="new voice",draftAutoDit=True,aiDit="earlier")
        req=takes.prepare(self.m,self.folder,self.q|dict(dit="new voice"))
        stage=self.root/"worker"
        stage.mkdir()
        (stage/"codes.json").write_bytes(mm.encode(dict(rate=25,codes=req["past"]+req["frozen"])))
        (stage/"result.json").write_bytes(mm.encode({}))
        self.x[:76800].astype("<f4").tofile(stage/"render.f32")
        m=takes.accept(self.m,self.folder,req,stage)
        mm.save(m,self.folder,self.dst)
        saved=mm.open_project(self.dst,self.root/"saved")
        old,new=[next(p for p in saved["prompts"] if p.get("take")==label) for label in ("A","B")]
        self.assertEqual((old["sourcePrompt"],old["aiDit"]),("original","earlier"))
        self.assertEqual((new["sourcePrompt"],new["ar"],new["aiDit"]),("new","AR caption","new voice"))
        for item in [old,new]:self.assertFalse(any(k.startswith("draft") for k in item))
        self.assertEqual(saved["history"][-1]["prompts"][0]["sourcePrompt"],"new")
        self.assertEqual((saved["plan"]["prompt"],saved["plan"]["editedPrompt"]),("original song","updated song"))
        self.assertNotIn("songDit",old)
        self.assertEqual((new["songAr"],new["songDit"]),("prior song","updated song"))
        self.assertEqual(saved["history"][-1]["prompts"][0]["songDit"],"updated song")
        self.assertTrue(all(p["draftSource"]=="new" for p in saved["prompts"] if not p.get("take")))

    def test_take_updates_both_song_snapshots_and_can_restore_original(self):
        self.fill()
        self.m["plan"].update(prompt="initial",editedPrompt="changed")
        p=self.m["prompts"][0]
        p.update(draftAutoAr=True,draftAr="AR2",draftAutoDit=True,draftDit="DiT2")
        params=self.q|dict(method="ar",ar="AR2",dit="DiT2")
        row,=takes.prepare(self.m,self.folder,params)["applied"]
        self.assertEqual((row["songAr"],row["songDit"]),("changed","changed"))
        p.update(songAr="changed",songDit="changed")
        del self.m["plan"]["editedPrompt"]
        row,=takes.prepare(self.m,self.folder,params)["applied"]
        self.assertNotIn("songAr",row)
        self.assertNotIn("songDit",row)

    def test_whole_song_plan_uses_edited_brief_live_form_and_pins(self):
        self.m["plan"].update(prompt="old song",editedPrompt="fresh song")
        self.m["sections"]=[dict(id=str(i),name=name,start=a,end=b,cue="old song") for i,(name,a,b)
                            in enumerate([("A",0,.4),("B",.4,1.6),("C",1.6,2)])]
        rows=[dict(start=0,end=.4,source="quiet",ar=None,dit=None),
              dict(start=.4,end=1.6,source="brighter",ar="fixed AR",dit=None),
              dict(start=1.6,end=2,source="fade",ar=None,dit="fixed DiT")]
        def run(folder):
            queries=mm.read_json(folder/"request.json")["queries"]
            self.assertEqual(len(queries),4)
            for q in queries:
                self.assertIn("Song form by bar",q["input"])
                self.assertIn("fresh song",q["input"])
                self.assertNotIn("old song",q["input"])
            self.assertIn("fade",queries[0]["input"])
            self.assertEqual(queries[1]["performanceIndex"],0)
            self.assertIn("fixed AR",queries[2]["input"])
            self.assertIn("fixed DiT",queries[3]["input"])
            (folder/"answers.json").write_bytes(mm.encode(["ar1","dit1","dit2","ar3"]))
        planned=mm_plan.resolve_take(self.m,dict(track="main",rows=rows,seed=7,wholeSong=True),run)
        self.assertEqual([(p["ar"],p["dit"]) for p in planned],[("ar1","dit1"),("fixed AR","dit2"),("ar3","fixed DiT")])

    def test_whole_song_publishes_all_tracks_together_or_none(self):
        m=self.m
        m["plan"].update(prompt="song",editedPrompt="new tone")
        m["tracks"].append(dict(id="other",name="Piano",kind="audio"))
        m["clips"].append(dict(m["clips"][0],id="other",track="other",end=1,out=1))
        m["prompts"].append(dict(m["prompts"][0],id="other",track="other",end=1))
        for p in m["prompts"]:
            p.update(draftSource="local "+p["track"],draftAr="new AR",draftDit="new DiT",draftAutoAr=True,draftAutoDit=True)
        before=copy.deepcopy(m)
        def files():return {f.relative_to(self.folder):mm.sha(f) for f in self.folder.rglob("*") if f.is_file()}
        original=files()
        jobs=[dict(track=t,start=0,end=b,seed=i,history=0,alpha=0,fade=.02)
              for i,(t,b) in enumerate([("main",2),("other",1)])]
        stop=self.root/"stop"
        req=dict(op="regenerate_song",model=m,folder=str(self.folder),runs=jobs,cancelFile=str(stop))
        phases=[]
        def worker(phase,stage,*args):
            data=mm.read_json(stage/"request.json")
            phases.append((data["track"],phase))
            if data["track"]=="other" and fail:
                if fail=="cancel":stop.touch();return
                raise RuntimeError("failed second track")
            if phase=="ar":
                (stage/"codes.json").write_bytes(mm.encode(dict(rate=25,codes=list(range(data["length"])))))
            else:
                (stage/"result.json").write_bytes(mm.encode(dict(ditSchedule=data["ditSchedule"])))
                np.full((data["length"]*1920,2),.02,dtype="<f4").tofile(stage/"render.f32")
        with patch.object(bridge,"exclusive",return_value=nullcontext()),patch.object(bridge,"worker",worker):
            for fail,exc in (("fail",RuntimeError),("cancel",InterruptedError)):
                with self.assertRaises(exc):bridge.execute(req,lambda s:None)
                self.assertEqual(m,before)
                self.assertEqual(files(),original)
            stop.unlink()
            fail="";phases.clear()
            result=bridge.execute(req,lambda s:None)["model"]
        self.assertEqual(phases,[("main","ar"),("main","dit"),("other","ar"),("other","dit")])
        self.assertEqual(m,before)
        self.assertEqual(result["mode"],m["mode"])
        self.assertNotIn("regionLock",result)
        self.assertEqual(result["_renderedHash"],mm.sha(self.folder/result["master"]))
        mm.save(result,self.folder,self.dst)
        saved=mm.open_project(self.dst,self.root/"roundtrip")
        self.assertEqual(saved["sections"],m["sections"])
        self.assertEqual(len([p for p in saved["prompts"] if p["take"]=="A"]),2)
        self.assertEqual([(p["track"],p["sourcePrompt"],p["end"]) for p in saved["prompts"] if p["active"]],
                         [("main","local main",2),("other","local other",1)])
        self.assertTrue(all(p["wholeSong"] for p in saved["history"][-2:]))

    def test_portable(self):
        self.fill()
        mm.save(self.m,self.folder,self.dst)
        second=self.root/"backup"/"copied.aim"
        second.parent.mkdir()
        shutil.copy2(self.dst,second)
        self.raw.unlink()
        self.assertEqual(mm.open_project(second,self.root/"restored"),self.m)
        self.assertEqual(mm.sha(self.root/"restored"/self.m["master"]),mm.sha(self.folder/self.m["master"]))
        self.assertTrue(mm.validate(second)["has_tokens"])
    def test_aim_extension_and_archive(self):
        self.fill()
        upper=self.dst.with_suffix(".AIM")
        mm.save(self.m,self.folder,upper)
        self.assertTrue(mm.validate(upper)["has_tokens"])
        self.assertEqual(mm.open_project(upper,self.root/"aim-open"),self.m)
        wrong=upper.with_suffix(".zip")
        shutil.copyfile(upper,wrong)
        for operation in (lambda:mm.validate(wrong),lambda:mm.save(self.m,self.folder,wrong),
                          lambda:mm.open_project(wrong,self.root/"not-project")):
            with self.assertRaisesRegex(ValueError,r"\.aim"):operation()
        self.assertEqual(mm.sha(upper),mm.sha(wrong))
    def test_old_master_survives(self):
        mm.save(self.m,self.folder,self.dst)
        h=mm.sha(self.dst)
        self.m["assets"][0]["wav"]="../../fake.wav"
        with self.assertRaises(ValueError):mm.save(self.m,self.folder,self.dst)
        self.assertEqual(mm.sha(self.dst),h)
    def test_member_checks(self):
        for name in ("../bad","data//other","C:/foo","c:rel","/etc/name","audio/COM1.wav","audio//x","a\\..\\b","a/other:stream","a/."):
            with self.assertRaises(ValueError):mm.member(name)
        mm.save(self.m,self.folder,self.dst)
        with zipfile.ZipFile(self.dst,"a") as z:z.writestr("../test.dat",b"test")
        with self.assertRaises(ValueError):mm.open_project(self.dst,self.root/"broken")
        self.assertFalse((self.root/"test.dat").exists())
    def test_bad_hash(self):
        self.fill()
        mm.save(self.m,self.folder,self.dst)
        dest=self.root/"changed.aim"
        with zipfile.ZipFile(self.dst) as z,zipfile.ZipFile(dest,"w") as bad:
            for k in z.namelist():bad.writestr(k,z.read(k) if k!="tokens/codes.json" else b"{}")
        with self.assertRaises(ValueError):mm.open_project(dest,self.root/"other")
        self.assertFalse((self.root/"other/audio/master.wav").exists())
    def test_fixed_and_unavailable(self):
        with self.assertRaises(ValueError):takes.prepare(self.m,self.folder,self.q)
        req=takes.prepare(self.m,self.folder,self.q|dict(method="ar"))
        self.assertFalse(req["past"])
        self.m["clips"][0]["locked"]=True
        with self.assertRaises(ValueError):takes.prepare(self.m,self.folder,self.q|dict(method="ar"))
    def test_dit_and_swap(self):
        self.fill()
        req=takes.prepare(self.m,self.folder,self.q)
        self.assertEqual(req["past"],list(range(10)))
        self.assertEqual(req["frozen"],list(range(10,40)))
        codes=req["past"]+req["frozen"]
        stage=self.root/"worker"
        stage.mkdir()
        (stage/"codes.json").write_bytes(mm.encode(dict(rate=25,codes=codes)))
        (stage/"result.json").write_bytes(mm.encode({}))
        self.x[::-1][:76800].astype("<f4").tofile(stage/"render.f32")
        m=takes.accept(self.m,self.folder,req,stage)
        self.assertEqual(takes.selected_codes(m,self.folder,"main",.4,1.6)[0],req["frozen"])
        out=render.read(render.render(m,self.folder))
        raw=render.read(self.raw)
        self.assertTrue(np.array_equal(raw[:19200],out[:19200]))
        self.assertTrue(np.array_equal(raw[76800:],out[76800:]))
        self.assertFalse(np.array_equal(raw,out))
        self.assertEqual(len(m["history"]),2)
        mm.save(m,self.folder,self.dst)
        mm.open_project(self.dst,self.root/"next")
        codes[-1]+=1
        (stage/"codes.json").write_bytes(mm.encode(dict(rate=25,codes=codes)))
        with self.assertRaises(ValueError):takes.accept(self.m,self.folder,req,stage)
    def test_automation_and_lock(self):
        self.fill()
        self.m["automation"]=[dict(track="main",param=k,points=[dict(time=0,value=x),dict(time=2,value=y)])
           for k,x,y in [("gain",-6,0),("reverb",0,.25),("delay",0,.12),("lowpass",800,20000),("duck",.2,.1),("alpha",1,0)]]
        self.assertAlmostEqual(render.curve_value(self.m,"main","gain",1,0),-3)
        self.assertAlmostEqual(takes.prepare(self.m,self.folder,self.q)["weights"][0],.8)
        altered=render.mix(self.m,self.folder)
        self.assertEqual(altered.shape,self.x.shape)
        self.assertLess(np.std(altered[100:4000]),np.std(self.x[100:4000]))
        self.m["tracks"][0]["mute"]=True
        self.assertFalse(render.mix(self.m,self.folder).any())
    def test_production_response(self):
        import mm_response
        self.fill()
        m=self.m
        m["tracks"][0]["id"]="keys"
        m["clips"][0]["track"]=m["prompts"][0]["track"]="keys"
        asset=m["assets"][0]
        asset.update(seed=114,prompt="Answer in the low register",dit="Soft grand piano")
        m["sections"]=[dict(id="s",name="Return",variation_of="Theme",quote_bars=2,
                            start=0,end=2.,responseStart=.8,history=4,material=asset["id"])]
        def run(phase,stage):
            req=mm.read_json(stage/"request.json")
            self.assertEqual(req["past"],list(range(20)))
            self.assertEqual(req["ar"],asset["prompt"])
            if phase=="ar":
                (stage/"codes.json").write_bytes(mm.encode(dict(rate=25,codes=req["past"]+[73]*30)))
            else:
                (stage/"result.json").write_bytes(mm.encode({}))
                self.x[::-1].astype("<f4").tofile(stage/"render.f32")
        mm_response.continue_phrase(m,self.folder,mm_response.pending(m)[0],run)
        self.assertEqual(m["sections"][0]["responseHistoryTokens"],20)
        self.assertEqual(takes.selected_codes(m,self.folder,"keys",0.,2.)[0],list(range(20))+[73]*30)
        self.assertEqual(m["history"][-1]["purpose"],"theme-response")
        self.assertEqual(m["history"][-1]["take"],"B")
        self.assertTrue(any(c.get("take")=="A" and not c["active"] for c in m["clips"]))
        m["sections"][0]["history"]=0
        self.assertFalse(mm_response.pending(m))
        render.render(m,self.folder)
        mm.save(m,self.folder,self.dst)
        self.assertTrue(mm.validate(self.dst)["has_tokens"])
    def test_prefix_provenance(self):
        self.fill()
        self.m["clips"][0]["end"]=1.
        self.m["bpm"]=300
        req=takes.prepare(self.m,self.folder,self.q|dict(start=.8,end=1.,history=1,method="ar"))
        self.assertEqual(req["past"],list(range(20,40)))
        self.assertEqual(req["context"][0]["begin"],20)
        self.assertAlmostEqual(req["context"][0]["fromTime"],.4)
    def test_cancel_before_action(self):
        sentinel=self.root/"stop";sentinel.touch()
        with self.assertRaises(InterruptedError):bridge.execute(dict(self.q,op="regenerate",cancelFile=str(sentinel)))
    def test_moved_token_time(self):
        self.fill()
        self.m["clips"][0].update({"in":.8,"out":1.6,"start":1.2,"end":1.8})
        a,r=takes.selected_codes(self.m,self.folder,"main",1.2,1.5)
        self.assertEqual(a,list(range(20,30)))
        self.assertEqual(r[0]["end"],30)
    def test_ar_prompt_and_duration(self):
        self.fill()
        self.m["prompts"].append(dict(id="next",track="main",start=1.2,end=1.8,ar="Next",dit="Next"))
        q=takes.prepare(self.m,self.folder,self.q|dict(method="ar",alpha=1))
        self.assertEqual(q["schedule"][1],{"index":20,"ar":"Next"})
        self.assertEqual(sum(q["weights"]),25)
        self.assertEqual(q["length"],30)
if __name__=="__main__":unittest.main()
