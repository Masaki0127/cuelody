"""Check offline help through the command parser and the actual local MCP transport."""
import asyncio
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
sys.path.insert(0,str(Path(__file__).resolve().parent))
import install
import cuelody
import yaml

SKILLS=install.SRC/"skills"


class HelpTests(unittest.TestCase):
    def test_legacy_requests(self):
        """Validate the documented request bodies up to the ACE boundary, without submitting jobs."""
        import api
        import mm_plan
        import production

        text = (cuelody.HERE / "COMPOSITION-V1.md").read_text("utf8")
        examples = [json.loads(body) for body in re.findall(r"^```json\n(.*?)\n```", text, re.M | re.S)]
        modes = [ex["options"]["composition_mode"] for ex in examples]
        self.assertCountEqual(modes, ["standard", "continuous", "arrangement"])
        with tempfile.TemporaryDirectory() as ws, \
                patch.object(api, "enqueue", side_effect=lambda spec, rid: spec["options"]), \
                patch("mm_continuous.run_gpu", side_effect=AssertionError("Missing AR or DiT")):
            for request, mode in zip(examples, modes):
                with self.subTest(mode=mode):
                    self.assertEqual(request["mode"], "music")
                    self.assertTrue(Path(request["workspace_dir"]).is_absolute())
                    # Only the copyable examples use English throughout. Real names and locked text can be Japanese.
                    self.assertNotRegex(json.dumps(request["options"], ensure_ascii=False), r"[ぁ-んァ-ヶ一-龯]")
                    options = api.submit(**(request | {"workspace_dir": ws}))
                    options.setdefault("seed", 1)
                    options.setdefault("meter", "4/4")
                    options.setdefault("duration", 30)
                    mm_plan.finalize(options, None)
                    design = production.blueprint(options, "Example")
                    self.assertEqual(design["plan"]["mode"], mode)
                    self.assertEqual(design["plan"]["prompt"], request["options"]["prompt"])
                    self.assertTrue(design["prompts"])
                    for prompt in design["prompts"]:
                        self.assertTrue(prompt["ar"] and prompt["dit"])
                    for run in design.get("runs", []):
                        data = mm_plan.request(design, run)
                        self.assertTrue(data["schedule"] and data["ditSchedule"])
            self.assertFalse(list(Path(ws).iterdir()))

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_request_language_in_skills_and_help(self):
        source = (SKILLS/"cuelody-compose/SKILL.md").read_text("utf8")
        self.assertIn("作曲リクエストの JSON は英語で作成する", source)
        self.assertIn("英語", cuelody.skill_help("cuelody-compose"))
        self.assertIn("英語", cuelody.skill_help("composition"))

    def test_skill_registration_and_examples(self):
        for name in install.SKILLS:
            path=SKILLS/name/"SKILL.md"
            with self.subTest(skill=name):
                self.assertEqual(path.parent.name,name)
                meta=yaml.safe_load(path.read_text("utf8").split("---",2)[1])
                self.assertEqual(meta["name"],name)
                self.assertTrue(meta["description"].strip())
                examples=[s for s in cuelody.skill_help(name).splitlines() if s.startswith("$")]
                self.assertTrue(examples)
                self.assertTrue(all(s.startswith("$"+name+" ") for s in examples))

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_composition_labels(self):
        labels=["曲全体に指示を出す","曲の途中で指示を切り替える","楽器ごとに曲の途中で指示を切り替える"]
        headings=[line[4:] for line in cuelody.skill_help("modes").splitlines() if line.startswith("### ")]
        self.assertEqual(headings[:3],labels)
        source=(SKILLS/"cuelody-compose/SKILL.md").read_text("utf8")
        for label in labels:
            with self.subTest(label=label):self.assertIn("「"+label+"」",source)

    def test_console_never_submits_examples(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cuelody,"submit",side_effect=AssertionError), \
                patch.object(cuelody,"project",side_effect=AssertionError), \
                patch.object(cuelody,"model_request",side_effect=AssertionError), patch.object(cuelody,"resume",side_effect=AssertionError):
            for topic in ("","skills","modes","composition","files","all",*install.SKILLS):
                out=io.StringIO()
                with patch.object(sys,"argv",["cuelody","help"]+([topic] if topic else [])),redirect_stdout(out):
                    self.assertIsNone(cuelody.cli(tmp))
                text=out.getvalue()
                self.assertNotIn("~~~",text)
                self.assertTrue(text.strip())
                if topic in install.SKILLS:
                    self.assertIn("$"+topic+" ",text)
                    for mark in "$/":self.assertEqual(cuelody.skill_help(mark+topic),cuelody.skill_help(topic))
                elif topic in ("","skills","all"):
                    for name in install.SKILLS:self.assertIn("$"+name,text)
            with self.assertRaises(ValueError):cuelody.skill_help("../../README.md")
            with patch.object(sys,"argv",["cuelody","skills","cuelody-compose"]),redirect_stdout(io.StringIO()):
                self.assertIsNone(cuelody.cli(tmp))
            with patch.object(sys,"argv",["cuelody","music","--help"]),redirect_stdout(io.StringIO()),self.assertRaises(SystemExit) as e:
                cuelody.cli(tmp)
            self.assertEqual(e.exception.code,0)
            self.assertFalse(list(Path(tmp).iterdir()))

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_mcp_reads_the_same_guide(self):
        async def check(tmp):
            params=StdioServerParameters(command=sys.executable,args=["-I","-B","-X","utf8",str(cuelody.HERE/"cuelody.py"),"--lang","ja","mcp"],cwd=tmp)
            async with stdio_client(params) as (r,w):
                async with ClientSession(r,w) as session:
                    await session.initialize()
                    descriptions = {t.name: t.description for t in (await session.list_tools()).tools}
                    self.assertIn("英語", descriptions["submit_job"])
                    for topic in (None,*install.SKILLS,"modes","composition","files","all"):
                        result=await session.call_tool("skill_help",{} if topic is None else {"topic":topic})
                        self.assertFalse(result.isError,result.content)
                        self.assertEqual(result.content[0].text,cuelody.skill_help(topic or "skills"))
                    for lang in ("en","zh-CN","zh-TW"):
                        result=await session.call_tool("skill_help",{"topic":"composition","lang":lang})
                        self.assertFalse(result.isError,result.content)
                        self.assertEqual(result.content[0].text,cuelody.skill_help("composition",lang))
                    unknown=await session.call_tool("skill_help",{"topic":"no-such-topic"})
                    self.assertTrue(unknown.isError)
        with tempfile.TemporaryDirectory() as tmp:
            asyncio.run(check(tmp))
            self.assertFalse(list(Path(tmp).iterdir()))


if __name__ == "__main__":
    unittest.main()
