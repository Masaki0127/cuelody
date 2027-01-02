"""Local, isolated tests. No model, music library, real queue or network calls."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api
import ace_worker
import pipeline
import song_form as form


def example():
    return dict(prompt="Original instrumental only, no vocals.", keyscale="Dm", bpm=160, meter="4/4",
                structure=[dict(name="Theme", cue="Solo piano", bars=2,
                                melody=["d4 z4 A4 B4", "A8 F8"], chords=["Dm", "Bb"]),
                           dict(name="Return", cue="High violin", bars=2, variation_of="Theme",
                                melody=["d4 z4 A4 B4", "a4 e4 d8"], chords=["Dm", "A7"])])


def given(o):
    return dict(abc=o["score"], score_source="given", caption_source="given",
                condition_caption=o["plan_caption"])


class FormTests(unittest.TestCase):
    def test_explicit(self):
        o = form.prepare(example())
        self.assertEqual(o["duration"], 6)
        self.assertIn("K:Dm\n% Theme", o["score"])
        self.assertIn('"Bb"z16', o["score"])
        self.assertEqual(o["plan_caption"],example()["prompt"])
        result = form.audit(o, given(o))
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["score_match"])
        self.assertTrue(result["caption_match"])
        self.assertEqual(result["sections"][1]["start_ms"], 3000)
        self.assertEqual(result["repeats"][0]["same"], 1)

    def test_text_only_and_legacy(self):
        plain = dict(prompt="original")
        self.assertEqual(plain, form.prepare(plain))
        rows = [dict(name="Break", bars=6, cue="thin texture")]
        o = form.prepare(dict(plain, bpm=120, meter="6/8", structure=rows))
        self.assertEqual(o["duration"], 9)
        self.assertNotIn("score", o)
        self.assertEqual(o["plan_caption"],plain["prompt"])
        self.assertTrue(form.audit(o, given(form.prepare(example())))["errors"])

    def test_bad_controls(self):
        for opts in [dict(structure=[]), dict(plan_caption="a"*2050), dict(plan_caption="</think>"),
                     dict(duration=23), dict(score_only="false"), dict(score_only=True),
                     dict(keyscale="K:foo"), dict(score="K:C\nC|")]:
            with self.subTest(keys=list(opts)), self.assertRaises(ValueError):
                form.prepare(example() | opts)
        for changes in [dict(bars=True), dict(bars=-2), dict(bars=4), dict(chords=["Dm"]),
                        dict(name="Return"), dict(variation_of="Return"), dict(melody=["d4", "F16"]),
                        dict(chords=["Dm","%"]), dict(melody=["d4|d12", "e16"])]:
            o = example()
            o["structure"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                form.prepare(o)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_wanted_repetition(self):
        o = example()
        a, b = o["structure"]
        b["melody"] = a["melody"]
        with self.assertRaisesRegex(ValueError, "変奏"):
            form.prepare(o)
        del b["variation_of"]
        ok = form.prepare(o)
        self.assertFalse(form.audit(ok, given(ok))["errors"])

    def test_bars(self):
        score = 'M:3/4\nL:1/8\nQ:1/4=120\nK:Bb\n% coda\nV: Vocal\nZ3|\nV: Ins\nz6|z6|c3/2 d/2 z4|]'
        o = form.prepare(dict(prompt="Original", score=score))
        self.assertEqual((o["meter"],o["duration"],o["keyscale"]), ("3/4",4.5,"B♭ major"))
        for edit in [dict(score=score+"A"), dict(score=score.replace("Z3","Z2")),
                     dict(score=score.replace("z6","z7")),dict(score=score.replace("z6","|:z6")),
                     dict(score=score.replace("z6","z1/0")),dict(keyscale="Bm"),dict(bpm=121),dict(meter="4/4")]:
            with self.assertRaises(ValueError):
                form.prepare(dict(prompt="New",score=score) | edit)

    def test_capture_and_repeat(self):
        t = {}
        form.capture(t, dict(event="abc", text="old"))
        form.capture(t, dict(event="abc", text="M:4/4\nL:1/8\nQ:1/4=180\nK:C\n% chorus\nV: Ins\n"
                                               "d8|a8|G8|F8|\n% chorus\nV: Ins\nd8|a8|G8|F8|\n</abc>"))
        self.assertNotIn("</abc>", t["abc"])
        a = form.audit({}, t)
        self.assertEqual(a["repeats"][0]["same"],4)
        self.assertTrue(a["warnings"])
        self.assertFalse(a["errors"])

    def test_evidence_required(self):
        o = form.prepare(example())
        for corrupt in [dict(caption_source="cot"),dict(score_source="stop"),dict(abc=""),dict(condition_caption="new")]:
            self.assertTrue(form.audit(o, given(o) | corrupt)["errors"])
        result = form.audit(o, given(o))
        form.check_audio(result, o, {"duration_ms":2600})
        self.assertTrue(result["errors"])

    def test_file_snapshot_and_routing(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(api,"enqueue",side_effect=lambda spec, _:spec):
            p = Path(folder)/"曲.abc"
            score = form.prepare(example())["score"]
            p.write_text(score,"utf8")
            opts = dict(prompt="Original",score_file=p.name)
            spec = api.submit(folder,"music",opts,"req")
            p.write_text("different","utf8")
            self.assertEqual(spec["options"]["score"],score)
            self.assertNotIn("score_file",spec["options"])
            for mode in ("inspect","chart"):
                self.assertRaises(ValueError,api.submit,folder,mode,opts,"bad")
            self.assertRaises(ValueError,api.submit,folder,"pipeline",dict(prompt="abc",score_only=True),"bad")

    def test_contrast_target(self):
        for target, actual, fail in [("min_drop_db",-17,False),("min_drop_db",-13,True),
                                     ("min_rise_db",-8,False),("min_rise_db",-14,True)]:
            data = example()
            data["structure"][1][target] = 3
            o = form.prepare(data)
            result = form.audit(o, given(o))
            form.check_audio(result,o,dict(duration_ms=6000,section_stats=[
                dict(rms_dbfs=db,bass_pct=4,onsets_per_second=3,measured_ms=3000) for db in (-12, actual)]))
            self.assertEqual(bool(result["errors"]),fail)
            self.assertEqual(result["sections"][1]["rms_change_db"],actual+12)
        for invalid in [True,0,-1,121,float("nan")]:
            data = example()
            data["structure"][1]["min_rise_db"] = invalid
            self.assertRaises(ValueError,form.prepare,data)
        for idx in (0,1):
            data = example()
            data["structure"][idx]["min_drop_db"] = 1
            if idx: data["structure"][idx]["min_rise_db"] = 2
            self.assertRaises(ValueError,form.prepare,data)

    def test_documented_example(self):
        guide = Path(__file__).with_name("SONG-FORM.md").read_text("utf8")
        o = form.prepare(json.loads(guide.split("~~~json")[1].split("~~~")[0]))
        self.assertEqual(o["duration"],12)
        self.assertFalse(form.audit(o,given(o))["errors"])

    def test_written_silence_is_not_assumed_in_audio(self):
        o = form.prepare(dict(prompt="Original",score="M:4/4\nL:1/8\nQ:1/4=120\nK:C\n% Pause\nV: Ins\nZ2|"))
        result = form.audit(o,given(o))
        form.check_audio(result,o,dict(duration_ms=4000,bpm=60,section_stats=[
            dict(measured_ms=4000,rms_dbfs=-18,bass_pct=18,onsets_per_second=9)]))
        self.assertTrue(result["sections"][0]["all_rests"])
        self.assertEqual(len(result["warnings"]),2)
        self.assertFalse(result["errors"])

    def test_offline_session(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            sid = "1"*32
            (root/sid).mkdir()
            events = [dict(id=sid,event="abc",text="score</abc>"),dict(id="x"*32,event="abc",text="other")]
            (root/sid/"events.jsonl").write_text("\n".join(map(json.dumps,events)),"utf8")
            self.assertEqual(form.past_trace(root,sid),dict(abc="score"))
            self.assertEqual(form.past_trace(root,"../other"),{})

    def test_events_pages_and_draft(self):
        server = ace_worker.Service.__new__(ace_worker.Service)
        server.wait_ready,server.check = MagicMock(return_value=True),MagicMock()
        server.wait, server.port, server.device = {"inference_timeout":3}, 1, "test"
        o = form.prepare(example())
        draft = form.prepare(dict(prompt="Original",score_only=True))
        with tempfile.TemporaryDirectory() as folder, patch.object(ace_worker,"send") as send, patch.object(ace_worker,"endpoint") as request:
            request.side_effect = [dict(id="a"*32,options=dict(seed=9)),
                dict(status="complete",events=[dict(seq=i+1,event="abc",text="part") for i in range(256)]),
                dict(status="complete",events=[dict(seq=257,event="abc",text=o["score"])])]
            dst = Path(folder)/"draft.wav"
            server.generate(dict(draft, seed=9, output=str(dst), duration=6))
            body = request.call_args_list[0].args[2]
            self.assertEqual((body["abc"],body["music"],body["lyrics"]),(True,False,""))
            self.assertTrue(body["plan_caption_prompt"])
            self.assertIn("since=256",request.call_args_list[-1].args[1])
            self.assertEqual(send.call_args.kwargs["ace_trace"]["abc"],o["score"])
            self.assertFalse(dst.exists())

    def test_mismatch_stays_partial_on_resume(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(pipeline,"update"), patch.object(pipeline,"config",return_value={"ffmpeg":"test"}), patch.object(pipeline.audio_check,"audio_info",return_value={"duration_ms":6000}):
            o = form.prepare(example())
            mgr = MagicMock(j="ff0123456",events=[])
            def render(payload):
                from test_manager import click
                from test_session import fixture
                click(payload["output"])
                return dict(ace_trace=given(o) | {"caption_source":"cot"},**fixture(payload["output"],payload))
            mgr.generate.side_effect = render
            state = pipeline.execute(mgr,dict(workspace_dir=folder,mode="music",options=o))
            self.assertEqual(state,"partial")
            out = Path(folder)/"outputs/cuelody/Untitled"/mgr.j
            saved = json.loads((out/"manifest.json").read_text("utf8"))
            self.assertTrue(saved["form"]["errors"])
            self.assertTrue((out/"score.abc").exists())
            mgr.j = "ff0123457"
            with patch.object(pipeline,"previous",return_value=(out,saved)):
                state = pipeline.execute(mgr,dict(parent=saved["run_id"],workspace_dir=folder,mode="resume",options={}))
            self.assertEqual(state,"partial")
            self.assertEqual(mgr.generate.call_count,1)


if __name__ == "__main__":
    unittest.main()
