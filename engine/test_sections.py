"""Offline invariants for the v2 planner, model schedule and editor transport."""
from tempfile import TemporaryDirectory
import json, unittest
from unittest.mock import Mock
import composition, mm_bridge, mm_plan, mm_windows, production

def song(n=3,**opts):
    return dict(prompt="静かに始め、少しずつ強く",title="Study",bpm=120,meter="4/4",seed=12,
                composition_mode="continuous",structure=[
                    dict(name=str(i+1),bars=8,cue="区間"+str(i)) for i in range(n)])|opts

def confirmed(o):
    o=composition.prepare(o)
    mm_plan.finalize(o,None)
    return production.blueprint(o,o["title"])


class WindowTest(unittest.TestCase):
    def test_lengths(self):
        for lengths in ([1,1,1],[5,768,7],[768],[769],[400,600,900],[20,3010,9],
                        [15000],[400]*3,[1,1279],[254,1025],[256,1024],[257,1025]):
            index=0
            schedule=[]
            ends=[]
            for i,n in enumerate(lengths):
                schedule.append(dict(index=index,dit=str(i)))
                index+=n
                ends.append(index)
            windows=list(mm_windows.windows(index,schedule))
            cursor=0
            for w in windows:
                self.assertEqual(w["start"]+w["overlap"],cursor)
                self.assertLess(w["start"],w["end"])
                self.assertLessEqual(w["end"]-w["start"],768)
                self.assertEqual(w["overlap"],min(256,cursor))
                self.assertEqual(w["redo"],min(16,cursor))
                self.assertGreater(w["end"],cursor)
                self.assertLessEqual(w["end"],ends[int(w["dit"])])
                cursor=w["end"]
            self.assertEqual(cursor,index)
            self.assertEqual([w["end"] for w in windows if w["final"]],[index])
            self.assertLessEqual(set(ends),{w["end"] for w in windows})
            if lengths==[768]:self.assertEqual(len(windows),1)
            if lengths==[400,600,900]:self.assertEqual([w["end"] for w in windows][:3],[400,700,1000])

    def test_invalid(self):
        for offsets in ([],[1],[0,0],[0,101],[0,13,12],[0,1.25]):
            with self.assertRaises(ValueError):
                list(mm_windows.windows(100,[dict(index=i,dit="x") for i in offsets]))


class Prompts(unittest.TestCase):
    def test_manual_retry_and_locks(self):
        req=song(composition_mode="auto",instruments=["Piano","Drums"])
        req["structure"][0]["parts"]={"Drums":dict(rest=True)}
        with TemporaryDirectory() as folder:
            cells=mm_bridge.execute(dict(op="propose",manual=True,folder=folder,options=req))["instructions"]
        self.assertEqual(len(cells),5)
        self.assertTrue(all(not (c["ar"] or c["dit"]) for c in cells))
        cells[0].update(ar="approved",lockAr=True)
        cells[1].update(dit="dry sound",lockDit=True,ar="prior")
        o=composition.prepare(req|dict(instructions=cells))
        def answer(folder):
            todo=json.loads((folder/"request.json").read_text("utf8"))["queries"]
            self.assertEqual(len(todo),8)
            self.assertIn(req["prompt"],todo[0]["input"])
            self.assertIn("approved",todo[0]["input"])
            (folder/"answers.json").write_text(json.dumps(["AI"+str(i) for i in range(8)]))
        with self.assertRaises(RuntimeError):mm_plan.resolve(o,Mock(side_effect=RuntimeError),True)
        self.assertEqual(cells[0]["ar"],"approved")
        items=mm_plan.resolve(o,answer,True)
        self.assertEqual((items[0]["ar"],items[0]["dit"]),("approved","AI0"))
        self.assertEqual((items[1]["ar"],items[1]["dit"]),("AI1","dry sound"))
        no_inference=Mock(side_effect=AssertionError)
        self.assertEqual(mm_plan.resolve(o|dict(instructions=items),no_inference),items)
        no_inference.assert_not_called()

    def test_same_input_native(self):
        for n in (1,3):
            d=confirmed(song(n,ar="solo",dit="soft"))
            self.assertEqual(d["plan"]["mode"],"standard")
            self.assertEqual(len(d["plan"]["requestedSections"]),n)
            self.assertEqual(d["prompts"],[{"ar":"solo","dit":"soft","seed":12}])

    def test_48_seconds(self):
        o=song()
        for i,r in enumerate(o["structure"]):
            r.update(ar="ar"+str(i),dit="dit"+str(i),lead_bars=int(i==1),alpha=.75 if i==1 else 0)
        a=mm_plan.request(confirmed(o))
        b=mm_plan.request(confirmed(o|dict(composition_mode="arrangement",instruments=["合奏"])))
        self.assertEqual(a,b)
        self.assertEqual([s["index"] for s in a["schedule"]],[0,350,800])
        self.assertEqual([i for i,x in enumerate(a["weights"]) if x],list(range(400,425)))
        self.assertEqual([s["index"] for s in a["ditSchedule"]],[0,400,800])
        windows=list(mm_windows.windows(a["length"],a["ditSchedule"]))
        self.assertEqual([(w["start"],w["end"]) for w in windows],[(0,400),(144,800),(544,1200)])

    def test_balance(self):
        from mm_continuous import balance
        rows=[dict(id=i,gain=0) for i in range(4)]
        balance(rows,{0:-29.,1:-18.,2:-19.})
        self.assertEqual([r["gain"] for r in rows],[6.,0.,0.,0.])

    def test_instrument_order_and_silence(self):
        def render(names):
            opts=song(composition_mode="arrangement",instruments=names)
            for i,row in enumerate(opts["structure"]):
                row["parts"]={t:dict(ar=t+str(i),dit=t) for t in names}
                if i==1:row["parts"]["Drums"]={"rest":True}
            d=confirmed(opts)
            return {(run["items"][0]["instrument"],run["first"]):mm_plan.request(d,run) for run in d["runs"]}
        a=render(["Piano","Drums","Strings"])
        self.assertEqual(a,render(["Strings","Piano","Drums"]))
        self.assertEqual(a["Drums",800]["length"],400)
        self.assertEqual(a["Drums",800]["schedule"],[dict(index=0,ar="Drums2")])
        self.assertEqual(a["Strings",0]["length"],1200)
        self.assertNotEqual(a["Piano",0]["seed"],a["Strings",0]["seed"])
