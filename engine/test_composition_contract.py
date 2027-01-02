"""Offline contract checks for the same v2 request through MCP, OpenAPI and the CLI."""
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import httpx
from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api
import i18n
import composition_asgi
import composition_contract as contract
import install
import mm_plan
import cuelody


class ContractTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)
        for name in ("api.enqueue", "mm_continuous.run_gpu"):
            guard = patch(name, side_effect=AssertionError(name))
            guard.start()
            self.addCleanup(guard.stop)

    def request(self, mode="continuous"):
        return dict(workspace_dir=str(self.ws), mode="music", options=contract.example(mode))

    def test_editor_and_engine_versions_match(self):
        editor = Path(__file__).resolve().parents[1] / "editor"
        package = json.loads((editor / "package.json").read_text("utf8"))
        lock = json.loads((editor / "package-lock.json").read_text("utf8"))
        for metadata in (package, lock, lock["packages"][""]):
            self.assertEqual(metadata["version"], contract.VERSION)

    def test_schemas_and_examples(self):
        for topic, name in (("openapi", "openapi.json"), ("request", "request.schema.json")):
            actual = subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8",
                str(cuelody.HERE/"cuelody.py"), "--lang", "en", "schema", topic])
            self.assertEqual(json.loads(actual), contract.read_doc(name))
        for topic in ("design", "preview", "request"):
            Draft202012Validator.check_schema(contract.schema(topic))
        design = contract.schema("design")
        for item in design["examples"]:
            api.preview_design(str(self.ws), "music", {"design": item})
        for mode, expected in zip(contract.MODES, (1, 3, 4)):
            with patch.object(sys, "argv", ["cuelody", "plan", "--example", mode]):
                options = cuelody.cli(str(self.ws))
            self.assertEqual(options, contract.example(mode))
            self.assertNotRegex(json.dumps(options, ensure_ascii=False), r"[ぁ-んァ-ヶ一-龯]")
            req = self.request(mode)
            before = deepcopy(req)
            out = api.preview_design(**req)
            self.assertEqual(req, before)
            self.assertTrue(out["design_ready"])
            self.assertFalse(out["instructions_ready"])
            self.assertEqual(len(out["targets"]), expected)
            self.assertEqual(out["duration"], 24)
            self.assertEqual([r["start_bar"] for r in out["structure"]],
                             [] if mode == "standard" else [1, 5, 9])
            spec = api.prepare_submission(**req)
            self.assertEqual(spec["design"], req["options"]["design"])
            self.assertEqual(spec["options"]["author"], "ace")
            self.assertNotIn("instructions", spec["options"])
        self.assertEqual(list(self.ws.iterdir()), [])

    def test_skill_and_guide_examples(self):
        for name in ("cuelody-compose", "guide"):
            path = (cuelody.HERE/"COMPOSITION-IF.md" if name == "guide" else install.SRC/"skills"/name/"SKILL.md")
            match = re.search(r"^(?:~~~|```)json\n(.*?)\n(?:~~~|```)", path.read_text("utf8"), re.M | re.S)
            data = json.loads(match[1])
            contract.validate(data, preview=False)
            data.pop("request_id")
            self.assertNotRegex(json.dumps(data["options"], ensure_ascii=False), r"[ぁ-んァ-ヶ一-龯]")
            data["workspace_dir"] = str(self.ws)
            self.assertTrue(api.preview_design(**data)["design_ready"])

    def test_invalid_v2_never_falls_through_to_legacy(self):
        req = self.request("arrangement")
        design = req["options"]["design"]
        bad = [
            {"design": design, "ar": "manual"}, {"design": design, "source": "song.wav"},
            {"design": design, "difficulties": ["Hard"]}, {"design": design, "stars": 4.5}, {"design": design, "author": "ace"},
            {"design": design | {"plan": {"loop": 1}}}, {"design": design | {"prompt": "  "}},
            {"design": design | {"keyscale": "H major"}}, {"design": design | {"duration": 12}},
            {"design": design | {"structure": [{"name": "A", "bars": 1, "variation_of": "A"}]}},
            {"design": design | {"structure": [{"name": "A", "bars": 1, "parts": {"Drums": {"cue": "Play.", "rest": True}}}]}},
            {"design": design | {"structure": [{"name": "A", "bars": 1, "parts": {"Drums": {"rest": True}, "Piano": {"rest": True}}}]}},
            {"design": design | {"instruments": ["Piano"]}},
            {"design": design | {"instruments": ["Piano", "Drums", "piano"]}},
            {"design": design | {"structure": [{"name": "A", "bars": 512}]}},
            {"design": design | {"structure": [{"name": "A", "bars": 1, "cue": "x"*321}]}},
            {"design": {"composition_mode": "standard", "prompt": "x"*4000, "plan": {"theme": "x"*200}}},
        ]
        for i, options in enumerate(bad):
            with self.subTest(index=i):
                with self.assertRaises(ValueError):
                    api.submit(str(self.ws), "music", options, "sample")
                with self.assertRaises(ValueError):
                    api.preview_design(str(self.ws), "music", options)
        with self.assertRaises(ValueError):
            api.submit(**req, request_id="bad id")
        with self.assertRaises(ValueError):
            api.preview_design(str(self.ws), "chart", req["options"])

    def test_full_form_and_independent_stems(self):
        req = self.request("arrangement")
        o = api.prepare_submission(**req)["options"] | {"seed": 21}
        queries = list(mm_plan.queries(o, mm_plan.cells(o)))
        self.assertEqual(len(queries), 8)
        self.assertIn("9-12 Reprise (var. of Intro)", queries[0][2]["input"])
        for cell, role, q in queries:
            self.assertLessEqual(len(q["input"]), 4096)
            if cell["instrument"] == "Drums":
                self.assertEqual(cell["section"], 1)
                self.assertIn("1-4 Intro [rest]", q["input"])
                self.assertIn("5-8 Build [play]", q["input"])
                self.assertNotIn("left hand", q["input"])
        # An oversized distant cue may be shortened, but the last row must stay visible.
        rows = [{"name": f"S{i}", "bars": 1, "cue": "x"*320} for i in range(1, 65)]
        design = {"composition_mode": "continuous", "prompt": "Soft piano.", "structure": rows}
        o = api.prepare_submission(str(self.ws), "music", {"design": design})["options"] | {"seed": 7}
        for cell, role, q in mm_plan.queries(o, mm_plan.cells(o)):
            self.assertLessEqual(len(q["input"]), 4096)
            self.assertIn("64-64 S64", q["input"])
            self.assertIn("Direction: " + "x"*320, q["input"])

    def test_cli_preview_submit_and_saved_design(self):
        data = self.request("standard") | {"request_id": "one"}
        data["options"].update(title="窓越しの返事", seed=0)
        data["options"]["design"]["plan"]["loop"] = True
        path = self.ws/"request.json"
        path.write_text(json.dumps(data), "utf8")
        with patch.object(sys, "argv", ["cuelody", "plan", path.name, "--ready"]):
            self.assertEqual(cuelody.cli(str(self.ws))["ending_mode"], "legacy")
        with patch.object(sys, "argv", ["cuelody", "submit", path.name]), \
                patch.object(api, "enqueue", return_value={"state": "queued"}) as enqueue:
            self.assertEqual(cuelody.cli(str(self.ws))["state"], "queued")
            spec, rid = enqueue.call_args.args
        self.assertEqual(rid, "one")
        self.assertEqual(spec["options"]["seed"], 0)
        self.assertEqual(spec["options"]["title"], "窓越しの返事")
        self.assertEqual(spec["design"], data["options"]["design"])
        self.assertEqual(list(self.ws.iterdir()), [path])

    def test_execution_keeps_original_design_separate_from_proposed_text(self):
        import pipeline

        class ReachedAudioStage(Exception):
            pass

        def describe(manager, folder, phases):
            self.assertEqual(phases, ("describe",))
            queries = json.loads((folder/"request.json").read_text("utf8"))["queries"]
            self.assertEqual(len(queries), 8)
            answers = [f"Proposed text {i}" for i in range(len(queries))]
            (folder/"answers.json").write_text(json.dumps(answers), "utf8")

        req = self.request("arrangement")
        spec = api.prepare_submission(**req)
        mgr = MagicMock(j="20270101-120000-abcdef1234", events=[])
        with patch("mm_continuous.run_gpu", side_effect=describe), \
                patch("mm_continuous.generate", side_effect=ReachedAudioStage), \
                patch.object(pipeline, "config", return_value={"ffmpeg": "unused"}), \
                patch.object(pipeline, "update") as update, self.assertRaises(ReachedAudioStage):
            pipeline.execute(mgr, spec)
        result = json.loads(update.call_args.kwargs["result"])
        original = json.loads(Path(result["design"]).read_text("utf8"))
        self.assertEqual(original, req["options"]["design"])
        recorded = json.loads(Path(result["plan"]).read_text("utf8"))
        self.assertEqual(len(recorded["prompts"]), 4)
        self.assertTrue(all(p["ar"] and p["dit"] for p in recorded["prompts"]))
        mgr.generate.assert_not_called()

    async def test_openapi_operations(self):
        transport = httpx.ASGITransport(app=composition_asgi.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            spec = (await client.get("/openapi.json")).json()
            self.assertEqual(spec, contract.openapi())
            job = {"job_id": "20270101-120000-abcdef1234", "state": "queued", "stage": "受付済み"}
            for path in ("/v2/preview", "/v2/jobs"):
                body = spec["paths"][path]["post"]["requestBody"]["content"]["application/json"]
                for sample in body["examples"].values():
                    data = sample["value"] | {"workspace_dir": str(self.ws)}
                    expected = 202 if path.endswith("jobs") else 200
                    with patch.object(api, "enqueue", return_value=job) as enqueue:
                        result = await client.post(path, json=data)
                        self.assertEqual(result.status_code, expected, result.text)
                        self.assertEqual(enqueue.call_count, int(expected == 202))
                    name = "Job" if expected == 202 else "Preview"
                    Draft202012Validator({"$ref": "#/components/schemas/" + name, **spec}).validate(result.json())
                invalid = await client.post(path, json={"mode": "music", "options": {}})
                self.assertEqual(invalid.status_code, 422)
            with patch.object(composition_asgi, "status", return_value=job):
                self.assertEqual((await client.get("/v2/jobs/" + job["job_id"])).json(), job)
            self.assertEqual((await client.get("/v2/jobs/no-such-job")).status_code, 404)

    async def test_stdio_registration_and_preview(self):
        params = StdioServerParameters(command=sys.executable, cwd=str(self.ws),
                                       args=["-B", "-I", "-X", "utf8", str(cuelody.HERE/"cuelody.py"), "--lang", i18n.language(), "mcp"])
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
            await session.initialize()
            tools = {t.name: t.inputSchema for t in (await session.list_tools()).tools}
            resources = {str(r.uri) for r in (await session.list_resources()).resources}
            for name in ("openapi.json", "design.schema.json", "request.schema.json"):
                uri = "cuelody://composition/" + name
                self.assertIn(uri, resources)
                body = (await session.read_resource(uri)).contents[0].text
                self.assertEqual(json.loads(body), contract.schema(name.split(".")[0]))
            for tool in ("preview_design", "submit_job"):
                schema = tools[tool]
                Draft202012Validator.check_schema(schema)
                design = schema["properties"]["options"]["properties"]["design"]
                self.assertEqual(design["required"], ["composition_mode", "prompt"])
                self.assertIn("parts", design["properties"]["structure"]["items"]["properties"])
                data = self.request("arrangement")
                if tool == "submit_job":
                    data["request_id"] = "example"
                Draft202012Validator(schema).validate(data)
                data["options"]["ar"] = "manual"
                self.assertFalse(Draft202012Validator(schema).is_valid(data))
            result = await session.call_tool("preview_design", self.request("arrangement"))
            self.assertFalse(result.isError, result.content)
            self.assertEqual(len(result.structuredContent["targets"]), 4)
            req = self.request()
            req["options"]["design"]["structure"][0]["bars"] = 0
            self.assertTrue((await session.call_tool("preview_design", req)).isError)
        self.assertFalse(list(self.ws.iterdir()))


if __name__ == "__main__":
    unittest.main()
