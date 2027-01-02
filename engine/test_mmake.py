"""CPU regression suite for portable editor projects and region regeneration."""
from __future__ import annotations
import sys,tempfile,json,zipfile,unittest,shutil,copy
from contextlib import nullcontext
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import mmake as mm
import mm_render as render
import mm_takes as takes
import mm_bridge as bridge
import mm_plan,mm_ace
import mm_windows
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import compare_cover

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
    def scored(self):
        self.fill()
        a=self.m["assets"][0]
        a.update(score='X:1\nM:4/4\nL:1/16\nQ:1/4=120\nK:Dm\n"Dm"d16|\nM:9/8\n"Gm"g18|',
                 condition=dict(keyscale="D minor",duration_seconds=48.))
        return self.q|dict(method="ar",keep_score=True,start=.813,history=.2)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_score_state_fixture(self):
        self.fill()
        data=mm.read_json(Path(__file__).resolve().parents[1]/"editor/test/fixture/score-state.json")
        for case in data["cases"]:
            with self.subTest(case=case["name"]):
                m=data["project"]|case["patch"]
                source,reason=takes.score_source(m,self.folder,**data["selection"])
                self.assertEqual(reason,case["reason"])
                self.assertEqual(bool(source),not reason)
                if source:self.assertEqual(len(source["prefix"]),20)

    def test_score_plan_and_non_bar_prefix(self):
        q=self.scored()
        req=takes.prepare(self.m,self.folder,q)
        self.assertEqual(req["score"],self.m["assets"][0]["score"])
        self.assertEqual(req["arContext"],list(range(10)))
        self.assertEqual(req["past"],list(range(10,20)))
        self.assertEqual(req["key"],"D minor")
        self.assertEqual(req["planDuration"],48)
        self.assertEqual(req["duration"],1.2)
        contract=SimpleNamespace(build_chat_prompt=lambda s:s,prepare_user_prompt=lambda s,lyrics:s,
                                 replace_cot_caption=lambda s,cap:s)
        tok=SimpleNamespace(encode=lambda s,**kw:SimpleNamespace(ids=s))
        with patch.dict(sys.modules,{"acemusic.lm":SimpleNamespace(contract=contract)}):
            text=mm_ace.text_ids(req,"caption",tok)
        for part in ("duration: 48\n","timesignature: 4\n","bpm: 120\n","keyscale: D minor\n",req["score"]):
            self.assertIn(part,text)
        for start in (0,.01,.813):
            r=takes.prepare(self.m,self.folder,q|dict(start=start,history=0))
            self.assertEqual(r["arContext"],list(range(round(start*25))))
            self.assertEqual(r["past"],[])
        no=self.m["assets"][0].pop("condition")
        self.assertEqual(takes.prepare(self.m,self.folder,q)["key"],"D minor")
        self.m["assets"][0]["condition"]=no|dict(keyscale="A minor")
        self.assertEqual(takes.prepare(self.m,self.folder,q)["key"],"A minor")

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_keep_score_legacy_opt_out_and_errors(self):
        import project_client
        self.scored()
        q=self.q|dict(method="ar")
        for whole in (False,True):
            opts=q|dict(start=0,end=2) if whole else q
            legacy=takes.prepare(self.m,self.folder,opts)
            self.assertEqual(legacy["score"],self.m["assets"][0]["score"] if whole else "")
            self.assertEqual(legacy["key"],"C major")
            self.assertFalse({"planDuration","arContext","following"}&legacy.keys())
            self.assertEqual(takes.prepare(self.m,self.folder,opts|dict(keep_score=False)),legacy|dict(score=""))
        for value in (None,0,1,"false"):
            opts=q|dict(keep_score=value)
            with self.assertRaisesRegex(ValueError,"keep_score"):takes.prepare(self.m,self.folder,opts)
            with patch.object(project_client,"ROOT",self.root/"installed"):
                with self.assertRaisesRegex(ValueError,"keep_score"):project_client._prepare(self.root,"regenerate",opts,"job")
        self.m["bpm"]=119
        with self.assertRaisesRegex(ValueError,"テンポ"):takes.prepare(self.m,self.folder,q|dict(keep_score=True))
        self.m["bpm"]=120
        self.m["assets"][0].pop("score")
        with self.assertRaisesRegex(ValueError,"楽譜"):takes.prepare(self.m,self.folder,q|dict(keep_score=True))

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_cover_uses_style_slot_and_no_original_performance(self):
        q=self.scored()
        req=takes.prepare(self.m,self.folder,q,include_following=True)
        ref=self.root/"reference.json"
        mm.write_json(ref,dict(rate=25,codes=list(range(600))))
        style=compare_cover.passage(ref,2,"main",self.root)
        self.assertEqual(style,list(range(50,550)))
        ar=compare_cover.cover_request(req,style)
        self.assertEqual((ar["length"],ar["past"],ar["score"],ar["planDuration"]),(40,[],req["score"],48))
        self.assertFalse({"arContext","following","ditSchedule"} & ar.keys())
        self.assertNotIn("styleCodes",compare_cover.cover_request(req))
        self.assertEqual(req["arContext"]+req["past"],list(range(20)))
        fresh=list(range(100,140))
        lead,codes=compare_cover.cover_slice(req,fresh,True)
        self.assertEqual(codes,list(range(110,140)))
        self.assertEqual(lead["past"],list(range(110,120)))
        self.assertEqual(req["past"],list(range(10,20)))
        self.assertEqual(lead["following"],req["following"])
        self.assertEqual(lead["ditSchedule"][-1],req["ditSchedule"][-1])
        self.assertEqual(lead["ditSchedule"][0]["dit"],q["dit"])
        with self.assertRaisesRegex(ValueError,"不足"):
            compare_cover.cover_slice(req,fresh[:-1],True)
        calls=[]
        def add_style(chat,values,**params):
            calls.append((values,params))
            return chat.replace("none","sample")
        contract=SimpleNamespace(build_chat_prompt=lambda s:s,prepare_user_prompt=lambda s,lyrics:s,
                                 replace_cot_caption=lambda s,cap:s,add_style=add_style)
        tok=SimpleNamespace(encode=lambda s,**kw:SimpleNamespace(ids=s))
        with patch.dict(sys.modules,{"acemusic.lm":SimpleNamespace(contract=contract)}):
            text=mm_ace.text_ids(ar,ar["ar"],tok)
            self.assertIn("# Reference\nsample\nuse_abc: true",text)
            self.assertIn(ar["score"],text)
            self.assertEqual(calls,[(style,{"slot":True,"turn":False})])
            for invalid in ([],[1]*501,[False],[32768],[-1],"wrong"):
                with self.assertRaisesRegex(ValueError,"スタイル"):
                    mm_ace.text_ids(ar|dict(styleCodes=invalid),ar["ar"],tok)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_cover_retains_only_the_selected_music_and_original_dit_context(self):
        self.scored()
        q={k:v for k,v in self.q.items() if k not in ("folder","model")}
        q.update(method="ar",keep_score=True,start=.8,history=.2)
        mm.save(self.m,self.folder,self.dst)
        original_hash=mm.sha(self.dst)
        ref=compare_cover.passage(self.dst,.4,"main",self.root/"style")
        self.assertEqual(ref,list(range(10,50)))
        mm.write_json(self.root/"ace.json",dict(version=compare_cover.ACE_VERSION))
        dest=self.root/"cover.wav"
        def worker(phase,stage,*args):
            req=mm.read_json(stage/"request.json")
            if phase=="ar":
                self.assertEqual(req["styleCodes"],ref)
                mm.write_json(stage/"codes.json",dict(rate=25,codes=[71]*20+[73]*20))
                mm.write_json(stage/"ar-trace.json",dict(prefixTokens=[0]))
                return
            self.assertNotIn("styleCodes",req)
            self.assertEqual(req["following"],list(range(40,50)))
            self.assertEqual(mm.read_codes(stage/"codes.json"),list(range(10,20))+[73]*20)
            np.full((30*1920,2),.02,dtype="<f4").tofile(stage/"render.f32")
            mm.write_json(stage/"result.json",dict(ditSchedule=req["ditSchedule"],windows=[]))
        with patch.object(compare_cover,"install_root",return_value=self.root), \
                patch.object(bridge,"exclusive",return_value=nullcontext()),patch.object(bridge,"worker",worker):
            report=compare_cover.compare(self.dst,dest,q,cover=True,style=ref,notify=lambda s:None)
            with self.assertRaisesRegex(ValueError,"同名"):
                compare_cover.compare(self.dst,dest,q,cover=True,style=ref)
        self.assertTrue(report["unchangedOutside"])
        self.assertEqual(report["wavHash"],mm.sha(dest))
        self.assertEqual(mm.sha(self.dst),original_hash)

    def test_editor_cover_switches_and_contrast_use_the_song_clock(self):
        q=self.scored()|dict(strategy="cover",start=.8,alpha=.65)
        first=self.m["prompts"][0]
        self.m["prompts"]=[dict(first,end=1.2),dict(first,id="next",start=1.2,ar="strings",dit="soft")]
        req=takes.prepare(self.m,self.folder,q,include_following=True)
        ar=takes.cover_request(req)
        self.assertEqual((ar["length"],ar["duration"],ar["planDuration"],ar["key"]),(40,1.6,48,"D minor"))
        self.assertEqual(ar["schedule"],[dict(index=0,ar=q["ar"]),dict(index=30,ar="strings")])
        self.assertEqual(ar["weights"],[0.]*20+[.65]*20)
        self.assertEqual((ar["past"],ar["previous"]),([],first["ar"]))
        self.assertFalse({"arContext","styleCodes","following","ditSchedule"} & ar.keys())
        self.assertEqual(req["schedule"][1]["index"],10)
        self.assertEqual(takes.cover_codes(req,list(range(50,90))),list(range(10,20))+list(range(70,90)))
        with self.assertRaises(ValueError):takes.cover_request(req|dict(start=600))
        beginning=takes.prepare(self.m,self.folder,q|dict(start=0))
        self.assertEqual(takes.cover_codes(beginning,list(range(40))),list(range(40)))

    def test_editor_style_source_reads_only_active_passages_without_splicing_a_gap(self):
        self.scored()
        c=self.m["clips"][0]
        self.m["clips"]=[takes.trim(c,0,.4),takes.trim(c,.4,.8),dict(takes.trim(c,.8,1.2),mute=True),
                         takes.trim(c,1.2,2),dict(takes.trim(c,0,2),active=False)]
        mm.save(self.m,self.folder,self.dst)
        source_hash=mm.sha(self.dst)
        def passages(path,sub):
            return bridge.execute(dict(op="style_source",path=str(path),folder=str(self.root/sub)))["passages"]
        parts=passages(self.dst,"ref")
        self.assertEqual([(p["start"],p["codes"]) for p in parts],[(0,list(range(20))),(1.2,list(range(30,50)))])
        self.assertEqual(mm.sha(self.dst),source_hash)
        f=self.root/"ref.json"
        mm.write_json(f,dict(rate=25,codes=[7,8,9]))
        self.assertEqual(passages(f,"json"),[dict(name="",start=0,codes=[7,8,9])])
        for bad in (dict(rate=50,codes=[7]),dict(rate=25,codes=[32768]),dict(rate=25,codes=[])):
            mm.write_json(f,bad)
            with self.assertRaises(ValueError):passages(f,"json")
        with self.assertRaises(ValueError):passages(self.raw,"wav")

    def test_editor_strategy_rejects_invalid_combinations_before_inference(self):
        self.scored()
        q=self.q|dict(method="ar")
        ref=dict(start=0,codes=[42])
        for opts in (dict(strategy=None),dict(strategy="unknown"),dict(strategy="cover",method="dit"),
                     dict(strategy="score",keep_score=False),dict(strategy="free",keep_score=True),
                     dict(strategy="cover",style=ref),dict(strategy="style"),dict(strategy="cover_style"),
                     dict(style=ref),dict(strategy="style",style=None)):
            with self.subTest(opts=opts),self.assertRaises(ValueError):
                takes.prepare(self.m,self.folder,q|opts)
        for bad in (dict(start=-1),dict(start=True),dict(codes=[]),dict(codes=[0]*501),
                    dict(codes=[False]),dict(codes=[32768]),dict(codes=[-1])):
            with self.assertRaises(ValueError):takes.prepare(self.m,self.folder,q|dict(strategy="cover_style",style=ref|bad))
        self.m["assets"][0].pop("score")
        for kind in ("cover","score","cover_style"):
            with self.assertRaises(ValueError):
                takes.prepare(self.m,self.folder,q|dict(strategy=kind)|({"style":ref} if kind=="cover_style" else {}))
        self.assertFalse(takes.prepare(self.m,self.folder,q|dict(strategy="style",style=ref))["score"])

    def test_editor_strategies_round_trip_with_private_style_and_exact_outside_audio(self):
        self.scored()
        original=render.read(self.raw)
        ref=dict(start=2,codes=[304]*500)
        for kind in ("cover","cover_style","style","free","score"):
            cover=kind in ("cover","cover_style")
            styled=kind in ("cover_style","style")
            scored=cover or kind=="score"
            q=self.q|dict(method="ar",strategy=kind,start=.8,history=.2)
            if styled:q["style"]=ref
            def worker(phase,stage,*args):
                req=mm.read_json(stage/"request.json")
                self.assertEqual(bool(req["score"]),scored)
                if phase=="ar":
                    self.assertEqual(req.get("styleCodes"),ref["codes"] if styled else None)
                    self.assertEqual(req["length"],40 if cover else 20)
                    self.assertEqual(req.get("arContext"),list(range(10)) if kind=="score" else None)
                    self.assertEqual(req["past"],[] if cover else list(range(10,20)))
                    mm.write_json(stage/"codes.json",dict(rate=25,codes=([71]*20 if cover else req["past"])+[73]*20))
                    return
                self.assertNotIn("styleCodes",req)
                self.assertEqual(req["following"],list(range(40,50)))
                self.assertEqual(mm.read_codes(stage/"codes.json"),list(range(10,20))+[73]*20)
                np.full((30*1920,2),.02,dtype="<f4").tofile(stage/"render.f32")
                mm.write_json(stage/"result.json",dict(ditSchedule=req["ditSchedule"],condition=dict(keyscale=req["key"])))
            with self.subTest(kind=kind),patch.object(bridge,"exclusive",return_value=nullcontext()),patch.object(bridge,"worker",worker):
                m=bridge.execute(q|dict(op="regenerate"),lambda s:None)["model"]
                mm.save(m,self.folder,self.root/(kind+".aim"))
                reopened=mm.open_project(self.root/(kind+".aim"),self.root/kind)
                event=reopened["history"][-1]
                self.assertEqual((event["strategy"],event["keepScore"],event.get("arGenerated")),(kind,scored,40 if cover else None))
                self.assertEqual(event.get("styleTokens"),500 if styled else None)
                self.assertEqual(event.get("styleStart"),2 if styled else None)
                self.assertEqual("styleHash" in event,styled)
                self.assertNotIn("styleCodes",str(reopened))
                master=render.read(self.root/kind/m["master"])
                self.assertTrue(np.array_equal(original[:38400],master[:38400]))
                self.assertTrue(np.array_equal(original[76800:],master[76800:]))
                self.assertFalse(np.array_equal(original[38400:76800],master[38400:76800]))
                if cover:
                    again=takes.prepare(reopened,self.root/kind,q)
                    self.assertEqual((again["score"],again["planDuration"]),(self.m["assets"][0]["score"],48))
                shutil.copyfile(self.raw,self.folder/self.m["master"])

    def test_following_only_contiguous_and_committed(self):
        self.fill()
        c=self.m["clips"][0]
        p=self.m["prompts"][0]
        self.m["clips"]=[takes.trim(c,0,1.72),takes.trim(c,1.72,1.92),takes.trim(c,1.94,2)]
        self.m["prompts"]+=[dict(p,id="b",start=1.8,dit="committed",draftDit="draft"),
                            dict(p,id="c",start=1.84,active=False,dit="unused")]
        for method in ("ar","dit"):
            opts=self.q|dict(method=method,dit=p["dit"])
            old=takes.prepare(self.m,self.folder,opts)
            req=takes.prepare(self.m,self.folder,opts,include_following=True)
            self.assertEqual(req,old|dict(following=list(range(40,48)),ditSchedule=old["ditSchedule"]+[
                dict(index=40,dit=p["dit"]),dict(index=45,dit="committed")]))
            windows=list(mm_windows.windows(48,req["ditSchedule"]))
            self.assertEqual((windows[-2]["end"],windows[-2]["redo"]),(45,16))
        self.m["clips"]=[c]
        self.m["duration"]=c["end"]=20.
        c["out"]=self.m["assets"][0]["duration"]=20.
        mm.write_json(self.folder/"tokens/codes.json",dict(rate=25,codes=list(range(500))))
        req=takes.prepare(self.m,self.folder,self.q,include_following=True)
        self.assertEqual(req["following"],list(range(40,296)))
        c["end"]=10.
        self.assertEqual(takes.following_codes(self.m,self.folder,"main",1.6)[0],list(range(80,336)))

    def test_no_following_preserves_entire_request(self):
        self.fill()
        c=self.m["clips"][0]
        self.m["assets"].append(dict(id="wav",duration=2,wav="audio/stems/other.wav"))
        for tail in (None,dict(asset="wav"),dict(mute=True),dict(start=1.61),dict(active=False),dict(track="other")):
            self.m["clips"]=[takes.trim(c,0,1.6)]
            if tail is not None:
                self.m["clips"].append(takes.trim(c,1.6,2)|tail)
            else:self.m["duration"]=self.m["prompts"][0]["end"]=1.6
            if tail and tail.get("track"):self.m["tracks"].append(dict(id="other"))
            for method in ("ar","dit"):
                q=self.q|dict(method=method)
                self.assertEqual(takes.prepare(self.m,self.folder,q,include_following=True),
                                 takes.prepare(self.m,self.folder,q))
            self.m["duration"]=self.m["prompts"][0]["end"]=2

    def test_bridge_crops_suffix_and_reopens_scored_take(self):
        q=self.scored()|dict(start=.8)
        def worker(phase,stage,*args):
            req=mm.read_json(stage/"request.json")
            self.assertEqual(req["following"],list(range(40,50)))
            if phase=="ar":
                mm.write_json(stage/"codes.json",dict(rate=25,codes=req["past"]+[73]*req["length"]))
                return
            codes=mm.read_codes(stage/"codes.json")
            extended=mm_ace.render_codes(codes,req)
            self.assertEqual(extended,codes+list(range(40,50)))
            pcm=np.full((len(extended)*1920,2),.02,dtype="<f4")
            pcm[len(codes)*1920:]=.8
            mm_ace.output_pcm(pcm,len(extended),len(codes)).tofile(stage/"render.f32")
            mm.write_json(stage/"result.json",dict(ditSchedule=req["ditSchedule"],
                condition=dict(duration_seconds=len(extended)/25,keyscale=req["key"])))
        with patch.object(bridge,"exclusive",return_value=nullcontext()),patch.object(bridge,"worker",worker):
            for opts in (self.q,q):
                m=bridge.execute(opts|dict(op="regenerate"),lambda s:None)["model"]
                out=render.read(self.folder/m["master"])
                original=render.read(self.raw)
                self.assertTrue(np.array_equal(original[:render.frame(opts["start"])],out[:render.frame(opts["start"])]))
                self.assertTrue(np.array_equal(original[76800:],out[76800:]))
                event=m["history"][-1]
                self.assertEqual(event["followingTokens"],10)
                self.assertEqual(event["keepScore"],opts["method"]=="ar")
                a=next(a for a in m["assets"] if a["id"]==event["asset"])
                raw=next(r for r in m["assets"] if r["id"]==a["sourceAsset"])
                self.assertLess(render.read(self.folder/raw["wav"]).max(),.03)
                self.assertEqual(len(mm.read_codes(self.folder/raw["tokens"])),event["contextTokens"]+len(mm.read_codes(self.folder/a["tokens"])))
                if opts is self.q:shutil.copyfile(self.raw,self.folder/self.m["master"])
        self.assertEqual((a["score"],a["scoreStart"],a["scoreDuration"]),(self.m["assets"][0]["score"],.8,48))
        self.assertEqual(event["arContextTokens"],10)
        # The new take must work on its own, even with the inactive source removed.
        m["clips"]=[c for c in m["clips"] if takes.active(c)]
        mm.save(m,self.folder,self.dst)
        opened=mm.open_project(self.dst,self.root/"again")
        req=takes.prepare(opened,self.root/"again",q|dict(start=1.2))
        self.assertEqual(req["arContext"]+req["past"],list(range(20))+[73]*10)
        self.assertEqual((req["score"],req["planDuration"],req["key"]),(a["score"],48,"D minor"))

    @patch.dict("os.environ", CUELODY_LANG="ja")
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

    def test_imported_and_unmarked_take_inputs_are_language_independent(self):
        take=dict(track="main",seed=3,rows=[dict(start=.2,end=1.2,source="gentle chords",ar=None,dit=None)])
        inputs=[]
        def run(folder):
            queries=mm.read_json(folder/"request.json")["queries"]
            inputs.append([(q["input"],q["seed"]) for q in queries])
            mm.write_json(folder/"answers.json",["ar","dit"])
        for lang in ("ja","en","zh-CN","zh-TW"):
            with patch.dict("os.environ",CUELODY_LANG=lang):
                model=mm.import_wav(self.raw,self.root/lang)
                mm_plan.resolve_take(model,take,run)
                model["sections"]=[]
                mm_plan.resolve_take(model,take,run)
        self.assertIn("Section: 全曲",inputs[0][0][0])
        self.assertIn("Section: 選択範囲",inputs[1][0][0])
        self.assertEqual(inputs,inputs[:2]*4)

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
