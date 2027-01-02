"""Offline contract checks for brief, skill and CLI. No inference or job submission."""
import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api
import composition_input as ci
import mm_plan
import cuelody


class InputTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)
        for name in ("api.enqueue", "cuelody.submit", "mm_continuous.run_gpu", "mm_plan.resolve"):
            guard = patch(name, side_effect=AssertionError(name))
            guard.start()
            self.addCleanup(guard.stop)
        self.examples = ci.examples()

    def check(self, data, ready=False):
        return ci.preview(str(self.ws), data, require_ready=ready)

    def cli(self, *args):
        with patch.object(sys, "argv", ["cuelody", "plan", *args]):
            return cuelody.cli(str(self.ws))

    def test_examples_match_the_prepared_instructions(self):
        for mode, expected in (("standard", 1), ("continuous", 2), ("arrangement", 3)):
            with self.subTest(mode=mode):
                opts = self.cli("--example", mode, "--legacy")
                original = copy.deepcopy(opts)
                out = self.check(opts, True)
                self.assertEqual(opts, original)
                self.assertEqual(out["composition_mode"], mode)
                self.assertEqual(len(out["targets"]), expected)
                self.assertTrue(out["ready"])
                job = api.prepare_submission(str(self.ws), "music", opts)
                cells = mm_plan.cells(job["options"])
                self.assertEqual(out["targets"], [
                    {k: c[k] for k in ("section", "instrument", "ar", "dit")} for c in cells])
                self.assertEqual(out, self.check(dict(mode="music", options=opts,
                                      workspace_dir="not-used", request_id="not-used"), True))
        self.assertEqual(list(self.ws.iterdir()), [])

    def test_copyable_brief_and_validation_cli(self):
        help_text = cuelody.skill_help("composition")
        for mode in self.examples:
            self.assertIn(mode, help_text)
        doc = (cuelody.HERE / "COMPOSITION-V1.md").read_text("utf8")
        data = json.loads(re.search(r"~~~text\n(.*?)\n~~~", doc, re.S)[1])
        path = self.ws / "曲の構成.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")
        out = self.cli(path.name)
        self.assertEqual([r["start_bar"] for r in out["structure"]], [1, 5, 9])
        self.assertEqual([r["start_seconds"] for r in out["structure"]], [0, 8, 16])
        self.assertEqual(out["structure"][-1]["variation_of"], "Intro")
        self.assertEqual(out["duration"], 24)
        self.assertFalse(out["ready"])
        self.assertEqual(out["missing"], [f"structure[{i}].{k}" for i in range(3) for k in ("ar","dit")])
        with self.assertRaisesRegex(ValueError, r"structure\[2\].dit"):
            self.cli(path.name, "--ready")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8-sig")), data)
        self.assertEqual(list(self.ws.iterdir()), [path])

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_global_context_and_partial_lock(self):
        opts = self.examples["standard"]
        opts.update(plan=dict(theme="導入の主題", harmony="A minor", loop=True),
                    instructions=[dict(instrument="合奏", section=0, ar="Approved", lockAr=True)])
        out = self.check(opts, True)
        self.assertEqual(out["plan"], opts["plan"])
        self.assertEqual(out["ending_mode"], "legacy")
        self.assertEqual(out["targets"][0], dict(instrument="合奏", section=0,
                         ar="Approved", lockAr=True, dit=opts["dit"]))
        self.assertEqual(out["structure"], [])
        opts["instructions"][0]["ar"] = ""
        with self.assertRaisesRegex(ValueError, "固定"):
            self.check(opts)

    def test_rest_part_context_and_missing_instrument_text(self):
        opts = self.examples["arrangement"]
        opts["instruments"][0] = dict(name="Piano", cue="低音を控えめに")
        first, second = opts["structure"]
        first["parts"]["Piano"]["cue"] = "右手だけで"
        del second["parts"]["Drums"]["dit"]
        out = self.check(opts)
        self.assertEqual(out["missing"], ['structure[1].parts["Drums"].dit'])
        self.assertEqual(out["instruments"][0]["cue"], "低音を控えめに")
        self.assertEqual(out["structure"][0]["parts"]["Piano"]["cue"], "右手だけで")
        del first["parts"]["Drums"]
        self.assertIn('structure[0].parts["Drums"].ar', self.check(opts)["missing"])
        first["parts"]["Drums"] = dict(rest=True, lockAr=False)
        with self.assertRaisesRegex(ValueError, "rest"):
            self.check(opts)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_bad_shapes_and_section_reference(self):
        for change in (dict(global_prompt="copy"), dict(structure=[]), dict(plan={"extra":"unused"}),
                       dict(drum_mode="ace"), dict(instructions=[dict(section=False, instrument="合奏")])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(self.examples["standard"] | change)
        opts = self.examples["continuous"]
        opts["structure"][0]["parts"] = {"合奏": {"cue":"duplicate"}}
        with self.assertRaisesRegex(ValueError, "parts"):
            self.check(opts)
        del opts["structure"][0]["parts"]
        opts["structure"][0]["variation_of"] = opts["structure"][1]["name"]
        with self.assertRaisesRegex(ValueError, "variation_of"):
            self.check(opts)
        with self.assertRaisesRegex(ValueError, "楽譜"):
            self.check(dict(prompt="abc", score_file="missing.abc"))
        with self.assertRaisesRegex(ValueError, "mode"):
            self.check(dict(mode="inspect", options=self.examples["standard"]))

    def test_auto_is_a_selection_and_hits_are_one_extra_pair(self):
        self.assertEqual(self.check(dict(prompt="ピアノ独奏"))["missing"], ["composition_mode","ar","dit"])
        opts = self.examples["arrangement"]
        opts.update(drum_mode="hits", instruments=["Piano"])
        for row in opts["structure"]:
            del row["parts"]["Drums"]
        out = self.check(opts)
        self.assertEqual(out["missing"], ["plan.drum_ar","plan.drum_dit"])
        self.assertEqual(out["targets"][-1], {"section":-1, "instrument":"ドラム"})
        opts["plan"] = dict(drum_ar="Isolated drum hits", drum_dit="Dry drum sound")
        self.assertTrue(self.check(opts, True)["ready"])


if __name__ == "__main__":
    unittest.main()
