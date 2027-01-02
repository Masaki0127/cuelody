"""Offline coverage of the CLI, engine, MCP help and locale-independent music data."""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import composition
import cuelody
import i18n
import mm_plan
import song_form


class Languages(unittest.TestCase):
    def test_display_order_and_override(self):
        for tags, expected in [
            (["de-DE", "ja-JP", "en"], "ja"), (["en-GB", "zh"], "en"),
            (["zh"], "zh-CN"), (["zh-SG"], "zh-CN"), (["zh-Hans-TW"], "zh-CN"),
            (["zh-Hant"], "zh-TW"), (["zh_HK"], "zh-TW"), (["zh-MO"], "zh-TW"),
            (["zh-TW"], "zh-TW"), ([], "en"), (["ko-KR"], "en"),
        ]:
            self.assertEqual(i18n.resolve(tags), expected)
        with patch.object(i18n, "system_language", return_value="ja"), patch.dict(os.environ, CUELODY_LANG="auto"):
            self.assertEqual(i18n.language(), "ja")
            os.environ["CUELODY_LANG"] = "zh-Hant"
            self.assertEqual(i18n.language(), "zh-TW")
            self.assertEqual(i18n.tr("区間 {0}", "{1}"), i18n.tr("区間 {0}").replace("{0}", "{1}"))
            os.environ["CUELODY_LANG"] = "../../unknown"
            self.assertEqual(i18n.language(), "en")

    def test_catalogs_cover_engine_and_preserve_placeholders(self):
        english = i18n.catalog("en")
        self.assertTrue(english)
        for lang in ("en", "zh-CN", "zh-TW"):
            entries = i18n.catalog(lang)
            self.assertEqual(entries.keys(), english.keys())
            for key, text in entries.items():
                self.assertTrue(text.strip(), (lang, key))
                if "docs/SETUP.md" in key:
                    self.assertIn(f"docs/SETUP.{lang}.md", text)
                slots = r"\{\d+\}|%[sdf]"
                self.assertEqual(sorted(re.findall(slots, key)), sorted(re.findall(slots, text)), (lang, key))
        for path in [*HERE.glob("*.py"), HERE.parent/"tools/compare_cover.py"]:
            if path.name.startswith("test_"):
                continue
            for node in ast.walk(ast.parse(path.read_text("utf8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr":
                    if isinstance(node.args[0], ast.Constant):
                        self.assertIn(node.args[0].value, english, (path.name, node.lineno))
        with patch.dict(os.environ, CUELODY_LANG="zh-CN"), patch.object(i18n, "catalog", side_effect=lambda l: english if l=="en" else {}):
            self.assertEqual(i18n.tr("合奏"), "Ensemble")

    def test_cli_help_schema_and_errors(self):
        def cli(*args):
            return subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8", str(HERE/"cuelody.py"), *args],
                                           encoding="utf8", cwd=HERE.parent)
        for lang, heading, title in (("ja", "使い方", "作曲設計"), ("en", "usage", "composition design"),
                                     ("zh-CN", "用法", "作曲设计"), ("zh-TW", "用法", "作曲設計")):
            with self.subTest(lang=lang), patch.dict(os.environ, CUELODY_LANG="ja"):
                self.assertIn(heading, cli("--lang", lang, "--help"))
                guide = cli("--from", str(HERE.parent), "help", "cuelody-compose", "--lang", lang)
                self.assertIn("$cuelody-compose ", guide)
                self.assertNotIn("~~~", guide)
                self.assertNotIn("](SKILLS", guide)
                for topic in ("skills", "modes", "composition", "files", "cuelody-compose", "cuelody-edit"):
                    self.assertTrue(cuelody.skill_help(topic, lang).strip())
                schema = json.loads(cli("--lang="+lang, "schema", "design"))
                self.assertIn(title, schema["title"])
                self.assertEqual(schema["examples"], json.loads((HERE.parent/"docs/composition-if-v2/design.schema.json").read_text("utf8"))["examples"])
                os.environ["CUELODY_LANG"] = lang
                invalid = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                                          str(HERE/"cuelody.py"), "--lang", lang,
                                          "music", "test", "--duration", "INVALID"],
                                         capture_output=True, encoding="utf8")
                self.assertEqual(invalid.returncode, 2)
                self.assertIn(i18n.tr("整数で指定してください"), invalid.stderr)
                self.assertIn("--duration", invalid.stderr)
                with self.assertRaises(ValueError) as caught:
                    song_form.one_line("", 10, "title")
                self.assertEqual(str(caught.exception), i18n.tr("{0} は1〜{1}文字のテキストで指定してください", "title", 10))

    def test_manual_links_and_translated_requests(self):
        root = HERE.parent
        for name in ("README", "docs/SETUP", "editor/README", "editor/GENERATION-DESIGN",
                     "engine/README", "engine/skills/README", "engine/SKILLS", "engine/COMPOSITION-IF",
                     "engine/COMPOSITION-V1", "engine/SONG-FORM", "engine/PROJECT", "engine/ACE",
                     "docs/composition-if-v2/README", "THIRD_PARTY"):
            default = "en" if Path(name).name in ("README","THIRD_PARTY") else "ja"
            for lang in i18n.LANGUAGES:
                path = root / (name + ("" if lang == default else "."+lang) + ".md")
                text = path.read_text("utf8")
                for label in ("English", "日本語", "简体中文", "繁體中文"):
                    self.assertIn(label, text.splitlines()[0], path)
                for url in re.findall(r"\[[^\]\n]*\]\(([^)\n]*)\)", text):
                    if ":" not in url and not url.startswith("#"):
                        self.assertTrue((path.parent/url.partition("#")[0]).exists(), (path, url))
                if name == "engine/COMPOSITION-IF":
                    import composition_contract
                    example = re.search(r"^~~~json\n(.*?)\n~~~", text, re.M | re.S)
                    composition_contract.validate(json.loads(example[1]), preview=False)

    def test_timing_independent_of_ui(self):
        for prompt in ("9小節目からドラム、20秒目で戻す", "at bar 9 add drums, at second 20 return",
                       "从第９小节开始加入鼓声，在第20秒恢复", "從第九小節開始加入鼓聲，第20秒恢復"):
            for lang in i18n.LANGUAGES:
                with self.subTest(prompt=prompt, lang=lang), patch.dict(os.environ, CUELODY_LANG=lang):
                    o = composition.prepare(dict(prompt=prompt, bpm=120, duration=30))
                    self.assertEqual(o["composition_mode"], "continuous")
                    self.assertEqual([r["start"] for r in o["structure"]], [0, 16, 20])
                    self.assertEqual(o["prompt"], prompt)
        for cue, seconds in [("第十二小节", 22), ("第一百零三秒", 103), ("第十小節", 18), ("12.5秒から", 12.5)]:
            self.assertEqual(composition.cue_seconds(composition.TIME_CUE.search(cue), 2), seconds)
        self.assertFalse(composition.wants_table("创作一首30秒的钢琴曲"))
        self.assertTrue(composition.wants_table("請設計樂曲結構"))
        for name in ("鼓", "架子鼓", "爵士鼓", "鼓組", "Drums", "ドラム"):
            o = composition.prepare(dict(prompt="piano", instruments=["鋼琴", name], structure=[dict(name="開頭", bars=4)]))
            self.assertTrue(o["plan"]["tracks"][1]["drum"])
            self.assertEqual(o["plan"]["tracks"][0]["name"], "鋼琴")
        self.assertEqual(mm_plan.INSTRUMENT_LABELS["鋼琴"], "piano")

    def test_default_instruments_have_planner_labels_in_each_language(self):
        for lang in i18n.LANGUAGES:
            with self.subTest(lang=lang), patch.dict(os.environ, CUELODY_LANG=lang):
                names = [i18n.tr(key) for key in ("ピアノ", "弦", "ドラム")]
                opts = composition.prepare(dict(prompt="Soft", seed=0, instruments=names,
                                                structure=[dict(name="A", bars=4)]))
                inputs = [(cell["instrument"], q["input"].split(".")[0].lower())
                          for cell, role, q in mm_plan.queries(opts, mm_plan.cells(opts)) if role == "Ar"]
                self.assertEqual(inputs, list(zip(names, ("solo piano", "solo strings", "solo drums"))))

    def test_range_ends_are_not_new_cues(self):
        for prompt, quiet in (
            ("第1小節から第8小節は静かに、第9小節から力強く", "静かに"),
            ("第1小節から第8小節まで静かに、第9小節目で力強く", "静かに"),
            ("8小節目まで静かに、9小節目から力強く", "静かに"),
            ("15秒目まで静かに、16秒目から力強く", "静かに"),
            ("From bar 1 to bar 8 soft piano, at bar 9 add drums", "soft piano"),
            ("From bar 1 through bar 8 soft piano, at bar 9 add drums", "soft piano"),
            ("From second 0 until second 15 soft piano, at second 16 add drums", "soft piano"),
            ("从第1小节到第8小节安静，第9小节加入鼓", "安静"),
            ("从第1小节开始到第8小节安静，第9小节加入鼓", "安静"),
            ("從第1小節起至第8小節安靜，第9小節加入鼓", "安靜"),
            ("從第一小節至 第八小節安靜，第九小節加入鼓", "安靜"),
            ("第0秒〜第15秒は静かに、第16秒から力強く", "静かに"),
        ):
            with self.subTest(prompt=prompt):
                opts = composition.prepare(dict(prompt=prompt, bpm=120, duration=30))
                self.assertEqual([r["start"] for r in opts["structure"]], [0, 16])
                self.assertIn(quiet, opts["structure"][0]["cue"])
                self.assertEqual(opts["prompt"], prompt)
        for prompt in ("輕柔鋼琴，第9小節間奏加入鼓", "轻柔钢琴，第9小节间奏加入鼓", "静かに始め、第9小節は力強く",
                       "静かに始め、第9小節の頭からドラムを入れる", "第9小節の最初からドラム"):
            with self.subTest(prompt=prompt):
                opts = composition.prepare(dict(prompt=prompt, bpm=120, duration=30))
                self.assertEqual([r["start"] for r in opts.get("structure", [])], [0, 16])
                self.assertTrue(opts["structure"][1]["cue"])
        for prompt in ("第8小節の旋律を繰り返す", "第8小節まで静かに", "第30秒までは静かに"):
            self.assertFalse(composition.wants_table(prompt), prompt)

    def test_bar_references_stay_with_the_instruction(self):
        for direction in ("第1小節を繰り返す", "第1小節と同じ旋律に戻す", "第1小節のリズムを重ねる"):
            with self.subTest(direction=direction):
                opts = composition.prepare(dict(prompt="第9小節で"+direction, bpm=120, duration=30))
                rows = opts["structure"]
                self.assertEqual([r["start"] for r in rows], [0, 16])
                self.assertEqual(rows[0]["cue"], "")
                self.assertEqual(rows[1]["cue"], "で"+direction)

    def test_request_ids_do_not_depend_on_translated_defaults(self):
        for mode in ("continuous", "arrangement"):
            opts = dict(composition_mode=mode, prompt="Piano", bpm=120, seed=0,
                        structure=[dict(name="A", bars=4, cue="Start softly")])
            with patch.dict(os.environ, CUELODY_LANG="ja"):
                baseline = composition.prepare(opts)
            for lang in i18n.LANGUAGES:
                with patch.dict(os.environ, CUELODY_LANG=lang):
                    self.assertEqual(composition.prepare(opts), baseline)

    def test_language_is_not_a_model_parameter(self):
        queries = []
        for lang in i18n.LANGUAGES:
            with patch.dict(os.environ, CUELODY_LANG=lang):
                o = composition.prepare(dict(prompt="Keep {0} 曲名", composition_mode="standard", duration=16, seed=10))
                queries.append([(q["input"], q["seed"]) for _, _, q in mm_plan.queries(o, mm_plan.cells(o))])
        self.assertTrue(queries[0])
        self.assertEqual(queries, [queries[0]] * len(queries))
