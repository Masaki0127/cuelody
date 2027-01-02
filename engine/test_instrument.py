"""Offline overdub coverage with deterministic 25 Hz codes and test PCM."""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import mm_bridge
import mm_instrument
import mm_render
import mmake
from test_continuous import fixture


class AddInstrumentTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.folder=self.root/"work"
        src=mm_render.write(self.root/"original.wav",np.full((3*48000,2),.2,dtype="f"))
        m=mmake.import_wav(src,self.folder,bpm=120,key="A minor")
        m["clips"][0]["locked"]=True
        m["prompts"][0].update(draftAr="keep draft",draftLockAr=True)
        m["plan"].update(prompt="Full band",harmony="Am Dm")
        m["sections"]=[dict(id=f"s{i}",start=i-1,end=i,name=f"Part {i}",cue="Previous piano") for i in range(1,4)]
        m["assets"][0]["tokens"]="tokens/original.json"
        (self.folder/"tokens").mkdir()
        (self.folder/"tokens/original.json").write_bytes(mmake.encode(dict(rate=25,codes=list(range(75)))))
        self.m=m
        self.inst=dict(name="Flute",ar="Long breath",dit="Dry",lockAr=True,seed=321)
        self.events=[]

    def run_worker(self,phase,path,*args):
        q=mmake.read_json(path/"request.json")
        self.events.append((phase,q))
        if phase=="describe":
            (path/"answers.json").write_bytes(mmake.encode([f"AI {i}" for i,_ in enumerate(q["queries"])]))
        if phase=="dit":fixture(None,path)

    def add(self,inst=None,m=None):
        with patch.object(mm_bridge,"exclusive",return_value=nullcontext()),patch.object(mm_bridge,"worker",self.run_worker):
            q=dict(op="add_track",model=m or self.m,folder=str(self.folder),instrument=inst or self.inst)
            return mm_bridge.execute(q,lambda *args:None)["model"]

    def files(self):
        return {p.relative_to(self.folder):mmake.sha(p) for p in self.folder.rglob("*") if p.is_file()}

    def test_new_track_only_and_roundtrip(self):
        snapshot=deepcopy(self.m)
        original=self.files()
        inst=self.inst|dict(parts={"s2":dict(ar="Legato",dit="Air")},range=dict(start=.251,end=1.82))
        m=self.add(inst)
        self.assertEqual(self.m,snapshot)
        for k in ("tracks","prompts","assets","clips","drums","automation","sections","history"):
            self.assertEqual(m[k][:len(snapshot[k])],snapshot[k])
        for path,h in original.items():
            if path.as_posix()!=m["master"]:self.assertEqual(mmake.sha(self.folder/path),h)
        self.assertEqual([k for k,q in self.events],["ar","dit"])
        req=self.events[0][1]
        self.assertEqual(req["past"],[])
        self.assertEqual(req["key"],"A minor")
        self.assertEqual(req["schedule"],[dict(index=0,ar="Long breath"),dict(index=19,ar="Legato")])
        self.assertEqual(req["ditSchedule"][1],dict(index=19,dit="Air"))
        self.assertEqual(req["weights"][:20],[0]*19+[1])
        self.assertEqual((m["clips"][-1]["start"],m["clips"][-1]["end"]),(.251,1.82))
        self.assertTrue(m["prompts"][-1]["lockAr"])
        old=mm_render.read(self.folder/m["assets"][0]["wav"])
        added=mm_render.read(self.folder/m["master"])
        self.assertTrue(np.array_equal(added[:12048],old[:12048]))
        self.assertFalse(np.array_equal(added,old))
        self.assertTrue(np.array_equal(added[87360:],old[87360:]))
        second=self.add(self.inst|dict(name="Banjo"),m)
        self.assertEqual(len(set(t["id"] for t in second["tracks"])),3)
        path=self.root/"again.aim"
        mmake.save(second,self.folder,path)
        restored=mmake.open_project(path,self.root/"reopened")
        for k in ("tracks","prompts","assets","clips","sections","history","plan"):
            self.assertEqual(restored[k],second[k])
        for t in restored["tracks"][1:]:t["mute"]=True
        self.assertTrue(np.array_equal(mm_render.master_mix(restored,self.root/"reopened"),old))

    def test_automatic_and_review(self):
        inst=dict(name="フルート",cue="gentle",parts={"s1":{"rest":True},"s3":{"cue":"up high"}})
        q=dict(op="propose",model=self.m,folder=str(self.root),instrument=inst,manual=True)
        cells=mm_bridge.execute(q)["instructions"]
        self.assertEqual([x["section"] for x in cells],[1,2])
        cells[0].update(ar="My edit",lockAr=True)
        m=self.add(inst|dict(instructions=cells))
        self.assertEqual([k for k,q in self.events],["describe","ar","dit"])
        qs=self.events[0][1]["queries"]
        self.assertEqual(len(qs),3)
        for query in qs:
            self.assertEqual(query["solo"],"flute")
            self.assertNotIn("Full band",query["input"])
            self.assertNotIn("Previous piano",query["input"])
            for s in ("Am Dm","gentle","A minor"):self.assertIn(s,query["input"])
        self.assertIn("up high",qs[-1]["input"])
        self.assertEqual(m["prompts"][-2]["ar"],"My edit")
        self.assertEqual(m["prompts"][-2]["dit"],"AI 0")
        self.assertEqual(m["clips"][-1]["start"],1)
        self.assertEqual(self.events[1][1]["length"],50)

    def test_rest_solo_and_gaps(self):
        self.m["tracks"][0]["solo"]=True
        self.m["sections"].pop(1)
        m=self.add(self.inst|dict(parts={"s3":dict(rest=True)}))
        self.assertEqual(m["clips"][-1]["end"],2)
        self.assertTrue(np.array_equal(mm_render.master_mix(self.m,self.folder),mm_render.master_mix(m,self.folder)))
        self.m["tracks"][0]["solo"]=False
        self.m["sections"]=[]
        m=self.add()
        self.assertEqual(m["clips"][-1]["end"],3)
        self.assertEqual(m["prompts"][-1]["start"],0)

    def test_middle_rest_only_generates_the_two_played_spans(self):
        m=self.add(self.inst|dict(parts={"s2":dict(rest=True)}))
        self.assertEqual([q["length"] for phase,q in self.events if phase=="ar"],[25,25])
        self.assertEqual([(c["start"],c["end"]) for c in m["clips"][1:]],[(0,1),(2,3)])
        self.assertFalse(mm_render.render_track(m,self.folder,m["tracks"][-1])[48000:96000].any())
        with self.assertRaisesRegex(ValueError,"0.08"):
            self.add(self.inst|dict(range=dict(start=.96),parts={"s2":dict(rest=True)}))

    def test_master_lock_survives_add_then_mute(self):
        m=self.m
        ref="takes/previous.wav"
        mm_render.write(self.folder/ref,np.full((3*48000,2),.275,dtype="f"))
        m["assets"].append(dict(id="master1",wav=ref,duration=3))
        m["regionLock"]=dict(master="master1",start=1,end=2,signature=mm_render.signature(m))
        before=mm_render.master_mix(m,self.folder)
        updated=self.add()
        actual=mm_render.master_mix(updated,self.folder)
        self.assertTrue(np.all(actual>before))
        updated["tracks"][-1]["mute"]=True
        self.assertTrue(np.array_equal(mm_render.master_mix(updated,self.folder),before))
        updated["tracks"][-1].update(solo=True,mute=False)
        self.assertLess(np.max(mm_render.master_mix(updated,self.folder)),.1)

    def test_failures_are_atomic(self):
        baseline=self.files()
        def fail(*args):raise RuntimeError("interrupted")
        with self.assertRaises(RuntimeError):
            mm_instrument.add(self.m,self.folder,self.inst,fail,lambda *_:None,lambda:None)
        self.assertEqual(baseline,self.files())
        def check():
            if len(list((self.folder/"tokens").glob("*.json")))>1:raise InterruptedError()
        with self.assertRaises(InterruptedError):
            mm_instrument.add(self.m,self.folder,self.inst,self.run_worker,lambda *_:None,check)
        self.assertEqual(baseline,self.files())

    def test_automatic_solo_review(self):
        import mm_ace
        self.assertEqual(mm_ace.backing_mentions("Solo bass guitar with light reverb.","electric bass guitar"),0)
        self.assertEqual(mm_ace.backing_mentions("Solo shakuhachi over piano chords.","shakuhachi"),1)
        self.assertEqual(mm_ace.backing_mentions("Solo flute accompanied by harp.","flute"),2)

    def test_invalid_requests(self):
        for opt in [dict(name=self.m["tracks"][0]["name"]),dict(name="合奏"),dict(name=" "),dict(seed=-1),dict(range=dict(end=3.2)),
                   dict(parts={"unknown":{}}),dict(parts={"s1":dict(rest=True,cue="conflict")}),
                   dict(parts={f"s{i}":dict(rest=True) for i in (1,2,3)}),dict(range=dict(start=2),parts={"s1":{}})]:
            with self.subTest(opt=opt),self.assertRaises(ValueError):self.add(self.inst|opt)
        self.assertEqual(self.events,[])


if __name__=="__main__":unittest.main()
