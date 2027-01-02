"""Isolated CPU fixtures. Do not contact an inference server or the installed queue."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import api
import common
import composition
import mmake
import mm_render
import pipeline
import production
import project_client
from mm_util import atomic
import test_session
from test_manager import click
from test_song_form import example

EXE = Path(os.environ["LOCALAPPDATA"])/"Cuelody/ffmpeg/bin/ffmpeg.exe"


def guide():
    return json.loads(Path(__file__).with_name("SONG-FORM.md").read_text("utf8").split(chr(96)*3+"json")[1].split(chr(96)*3)[0])


class Route(unittest.TestCase):
    def test_intent(self):
        for prompt in ("Original Artcore, 160 BPM, 4/4, piano and strings", "30秒で作って", "120 BPM、30秒、D minor", "ゲーム曲を30秒"):
            self.assertEqual(composition.prepare(dict(prompt=prompt))["composition_mode"],"standard")
        for prompt in ("Music Structureをちゃんと考えて","構成はお任せ","単調にならないように展開を考えて"):
            o = composition.prepare(dict(prompt=prompt,bpm=180,duration=30))
            self.assertEqual(o["composition_mode"],"continuous")
            self.assertNotIn("score",o)
            self.assertEqual(o["duration"],30)
            self.assertTrue(all("ar" not in r and "dit" not in r and r["checks"] for r in o["structure"]))
            self.assertNotIn("instructions",o["plan"])  # no synthetic copy before AI proposal
        self.assertEqual(composition.prepare(dict(prompt="構成はお任せ",composition_mode="standard"))["composition_mode"],"standard")
        self.assertEqual(composition.prepare(example()|dict(composition_mode="arrangement"))["composition_mode"],"standard")
        self.assertEqual(composition.prepare(dict(prompt="構成はお任せ",score_only=True))["composition_mode"],"standard")
        self.assertEqual(composition.prepare(dict(prompt="構成はお任せ 181 BPM",duration=4))["duration"],4)
        self.assertTrue(all("drums" not in r for r in
                            composition.prepare(dict(prompt="構成はお任せ ドラムなし"))["structure"]))

    def test_bar_clock(self):
        for bpm in (120,150,160,180,192,200):
            o = composition.prepare(dict(prompt="９小節目でドラムを入れ、１７小節目で抜く",bpm=bpm))
            rows = o["structure"]
            self.assertTrue(all("drums" not in r for r in rows))
            self.assertEqual([r["start_bar"] for r in rows],[1,9,17])
            for i in range(3):
                self.assertAlmostEqual(rows[i]["targetSeconds"],i*8*240/bpm)
                self.assertLessEqual(abs(rows[i]["start"]-rows[i]["targetSeconds"]),.020001)
        o = composition.prepare(dict(prompt="12秒からドラム、20秒でキックを抜く",bpm=174))
        self.assertEqual([r["start"] for r in o["structure"]],[0,12,20])
        self.assertIn("キックを抜く",o["structure"][-1]["cue"])
        self.assertRaises(ValueError,composition.prepare,dict(prompt="17小節目で抜く",duration=16))

    def test_guide(self):
        o = composition.prepare(guide())
        self.assertEqual(o["duration"],33)
        d = production.blueprint(o|dict(seed=31),o["title"])
        self.assertEqual(len(d["materials"]),4)
        self.assertEqual(d["materials"][-1]["id"],"kit")
        self.assertEqual(d["sections"][-1]["quote_bars"],2)
        self.assertEqual(d["plan"]["designSections"],d["sections"])
        self.assertIsNot(d["plan"]["designSections"][-1],d["sections"][-1])
        self.assertEqual(len({x["seed"] for x in d["materials"]}),4)
        for field, bad in (("lead_bars",1),("alpha",.8),("drums","unknown"),("gain",float("nan")),
                           ("effects",{"duck":2}),("checks",[]),("start_bar",11),("quote_bars",7)):
            obj = guide()
            obj["structure"][-1][field]=bad
            with self.subTest(key=field):
                self.assertRaises(ValueError,composition.prepare,obj)
        bad = guide()
        bad["structure"][0]["lead_bars"]=1
        self.assertRaises(ValueError,composition.prepare,bad)
        self.assertRaises(ValueError,composition.prepare,guide()|{"composition_mode":"other"})

    def test_worker_performance(self):
        import ace_worker
        worker=ace_worker.Service.__new__(ace_worker.Service)
        worker.wait_ready, worker.check = MagicMock(return_value=True), MagicMock()
        worker.wait, worker.port, worker.device = {"inference_timeout":4},1,"test"
        with tempfile.TemporaryDirectory() as td, patch.object(ace_worker,"send") as send, patch.object(ace_worker,"endpoint") as call:
            worker.library=Path(td)/"manual"
            sid="f"*32
            def serve(port, route, body=None,dest=None,**kw):
                if route=="sessions":return {"id":sid,"options":body}
                if route.endswith("/wav"):click(dest)
                return {"status":"complete"}
            call.side_effect=serve
            worker.generate(dict(prompt="original",plan_caption="dry sound",seed=2,performance=True,
                                 duration=3,output=str(Path(td)/"x.wav")))
            params=call.call_args_list[0].args[2]
            self.assertFalse(params["abc"] or params["plan_caption_prompt"])
            self.assertTrue(params["music"])
            self.assertEqual(params["caption"],"original")
            self.assertEqual(params["plan_caption"],"dry sound")
            self.assertEqual(Path(send.call_args.kwargs["session_dir"]),worker.library/"versions"/sid)

    def test_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            old,new=base/"before",base/"after"
            new.mkdir()
            atomic(base/"relocations.json",dict(version=1,roots=[dict(old=old,new=new)]))
            atomic(new/"manifest.json",dict(run_id="old",output_dir=old,audio="master.wav"))
            click(new/"master.wav")
            row = dict(id="old",result=common.dumps(dict(output_dir=old,audio=old/"master.wav")),
                       spec='{"mode":"music"}',stage="done",state="completed",created=1,started=1,ended=2,error=None)
            with patch.object(common,"STATE",base),patch.object(api,"job",return_value=row):
                self.assertEqual(api.previous("old")[0],new)
                self.assertEqual(Path(common.public(row)["audio"]),new/"master.wav")
                self.assertEqual(api.options_checked(base,dict(source=str(old/"master.wav")))["source"],str(new/"master.wav"))

    def test_lead(self):
        q=dict(track="keys",start=3.,end=8.,method="ar",ar="Add drums",lead_bars=1,alpha=1,
               model=dict(meter="4/4",bpm=120,prompts=[],automation=[],history=[]))
        self.assertRaises(ValueError, project_client._drum_request,q.copy())
        project_client._drum_request(q|dict(drum_add=True))
        points=q["model"]["automation"][0]["points"]
        self.assertEqual((points[1]["time"],points[-1]["time"]),(5,6))


class Jobs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ws = Path(temp.name)
        for mock in (patch.object(pipeline,"update"),patch.object(pipeline,"config",return_value={"ffmpeg":str(EXE)})):
            mock.start()
            self.addCleanup(mock.stop)
        self.mgr=MagicMock(j="ff0123456",events=[],model="ace")
        self.mgr.generate.side_effect=self.generate

    def generate(self, request):
        self.assertTrue((self.out()/"composition-plan.json").exists())
        wav=Path(request["output"])
        click(wav,460+request["seed"]%120)
        return test_session.fixture(wav,request,self.ws)

    def out(self):
        return self.ws/"outputs/cuelody/Example"/self.mgr.j

    def execute(self, mode, options, **kw):
        return pipeline.execute(self.mgr,dict(mode=mode,options=options,workspace_dir=str(self.ws),**kw))

    def new(self,partial=False):
        rows=[dict(name="A",bars=2,cue="Lead",drums="off"),
              dict(name="B",bars=2,cue="Drive",drums="four",effects=dict(lowpass=[5000,15000])),
              dict(name="A2",bars=3,cue="New answer",variation_of="A",drums="off")]
        if partial:rows[1]["min_drop_db"]=100
        for r in rows:r.update(ar=r["cue"],dit="Clear dry acoustic keys")
        o=composition.prepare(dict(title="Example",prompt="Original",seed=14,structure=rows,bpm=240,
                                   plan=dict(drum_ar="Solo drums",drum_dit="Isolated drum samples")))
        return self.execute("music",o)

    def test_end_to_end(self):
        self.assertEqual(self.new(),"completed")
        p = self.out()/"song.aim"
        data=api.project(str(self.ws),"open",dict(path=str(p),folder="editing"))
        model=common.read(data["model_file"])
        self.assertEqual(self.mgr.generate.call_count,4)
        self.assertTrue(all(a.get("tokens") for a in model["assets"] if a.get("session")))
        self.assertEqual({h["kind"] for h in model["drums"]},{"hat","snare","kick"})
        self.assertTrue(all(2<=h["time"]<4 for h in model["drums"]))
        intro,drive,quote,answer=model["clips"]
        self.assertEqual((intro["asset"],intro["in"]),(quote["asset"],quote["in"]))
        self.assertEqual(answer["start"],6.)
        self.assertNotEqual(quote["asset"],answer["asset"])
        self.assertTrue(intro["fadeOut"] and quote["fadeIn"])
        self.assertTrue(model["automation"])
        api.project(str(self.ws),"save",dict(folder="editing",path="copy.aim"))
        valid=api.project(str(self.ws),"validate",dict(path="copy.aim"))
        self.assertTrue(valid["validation"]["has_tokens"])
        api.project(str(self.ws),"render",dict(folder="editing",path="export.wav"))
        self.assertEqual(common.sha(self.ws/"export.wav"),common.sha(self.out()/"audio/audio.wav"))
        self.mgr.j="ff0123457"
        self.assertEqual(self.execute("inspect",dict(source=str(p))),"completed")
        self.assertEqual(self.mgr.generate.call_count,4)

    def test_partial_and_resume(self):
        self.assertEqual(self.new(partial=True),"partial")
        out=self.out()
        m=common.read(out/"manifest.json")
        self.assertTrue(m["form"]["errors"])
        self.assertTrue(any("RMS" in e for e in m["form"]["errors"]))
        self.mgr.j="ff0123457"
        with patch.object(pipeline,"previous",return_value=(out,m)):
            self.assertEqual(self.execute("resume",{},parent=m["run_id"]),"partial")
        self.assertEqual(self.mgr.generate.call_count,4)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_failed_ending_stays_partial_and_preserves_audio(self):
        from test_ending import Sampler,options
        import mm_continuous
        o=composition.prepare(options()|dict(title="Example"))
        gpu=Sampler([("length",True),("length",True),("stop",False)])
        with patch.object(mm_continuous,"run_gpu",gpu):
            self.assertEqual(self.execute("music",o),"partial")
            out=self.out()
            m=common.read(out/"manifest.json")
            self.assertFalse(m["ending"]["passed"])
            self.assertEqual(m["ending"],common.read(out/"report.json")["ending"])
            self.assertTrue((out/m["project"]).exists())
            self.assertTrue((out/m["audio"]).exists())
            self.assertIn("曲末は要確認です",(out/"report.md").read_text("utf8"))
            self.mgr.j="ff0123457"
            with patch.object(pipeline,"previous",return_value=(out,m)):
                self.assertEqual(self.execute("resume",{},parent=m["run_id"]),"partial")
            self.assertEqual(common.read(self.out()/"manifest.json")["audio_sha256"],m["audio_sha256"])
            self.assertEqual(len(gpu.requests),3)
            self.mgr.generate.assert_not_called()

    def test_final_reply_has_a_stop_without_touching_quote(self):
        import mm_response,mm_continuous
        from test_ending import Sampler
        gpu=Sampler([("length",True),("late",True)])
        def refine(m,folder,errors,endings):
            row=mm_response.pending(m)[-1]
            def run(phase,stage):
                if phase=="ar":gpu(self.mgr,stage)
            aid,stream=mm_response.ending_answer(m,folder,row,run)
            endings[aid]=stream
        self.mgr.refine_responses.side_effect=refine
        with patch.object(mm_continuous,"run_gpu",gpu):
            self.assertEqual(self.new(),"completed")
        m=mmake.open_project(self.out()/"song.aim",self.ws/"response")
        self.assertTrue(gpu.requests[0]["arContext"])
        self.assertEqual(gpu.requests[1]["arContext"],gpu.requests[0]["arContext"])
        self.assertEqual(m["plan"]["endingResult"]["selected"],2)
        self.assertEqual(m["sections"][-1]["responseTake"],"B")
        self.assertEqual(m["clips"][2]["asset"],m["clips"][0]["asset"])
        self.assertEqual(m["clips"][2]["start"],4.)
        self.assertFalse(m["clips"][3]["active"])
        self.assertEqual(m["clips"][4]["start"],6.)
        self.assertEqual(m["clips"][4]["end"],m["duration"])

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_silent_wave_is_partial(self):
        import numpy as np
        def render(model,folder,dest=None):
            model["peak"]=0
            return mm_render.write(dest or Path(folder)/model["master"], np.zeros((round(model["duration"]*48000),2)))
        with patch.object(mm_render,"render",side_effect=render):
            self.assertEqual(self.new(partial=True),"partial")
        m=common.read(self.out()/"manifest.json")
        self.assertTrue(m["audio_info"]["silent"])
        self.assertTrue(any("全編が無音" in err for err in m["form"]["errors"]))

    def test_no_audio_no_success(self):
        self.mgr.generate.return_value={}
        self.mgr.generate.side_effect=None
        with self.assertRaisesRegex(ValueError,"session_id"):
            self.execute("music",composition.prepare(dict(prompt="Plain",title="Example")))
        self.assertEqual(common.read(self.out()/"manifest.json")["state"],"failed")
        self.assertFalse((self.out()/"song.aim").exists())
        self.assertTrue((self.out()/"composition-plan.json").exists())


class EntryPoints(unittest.TestCase):
    def test_mcp_and_cli_project(self):
        from mcp import StdioServerParameters, ClientSession
        from mcp.client.stdio import stdio_client
        async def check(tmp):
            server = StdioServerParameters(command=sys.executable,cwd=tmp,
                args=["-I","-B","-X","utf8",str(common.APP/"cuelody.py"),"mcp"])
            async with stdio_client(server) as (r,w):
                async with ClientSession(r,w) as session:
                    await session.initialize()
                    names={t.name for t in (await session.list_tools()).tools}
                    self.assertTrue({"submit_job","job_status","resume_job","project"}<=names)
                    async def call(op,**opts):
                        result=await session.call_tool("project",dict(workspace_dir=tmp,op=op,options=opts))
                        self.assertFalse(result.isError,result.content)
                        return result.structuredContent or json.loads(result.content[0].text)
                    result=await call("import",path="test.wav",folder="work")
                    self.assertTrue(Path(result["model_file"]).is_file())
                    await call("save",folder="work",path="saved.aim")
                    self.assertFalse((await call("validate",path="saved.aim"))["validation"]["has_tokens"])
        with tempfile.TemporaryDirectory() as tmp:
            click(Path(tmp)/"test.wav")
            asyncio.run(check(tmp))
            output=subprocess.check_output([sys.executable,"-I","-B","-X","utf8",str(common.APP/"cuelody.py"),
                "project","open","saved.aim","--folder","again"],cwd=tmp,timeout=15)
            self.assertTrue(Path(json.loads(output)["model_file"]).is_file())


if __name__=="__main__":
    unittest.main()
