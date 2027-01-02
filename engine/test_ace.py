"""ローカルモデル、サービス、ネットワークを一切起動しない ACE 契約試験。"""
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ace_worker as w
import setup_ace
from mm_util import sha


class InstallCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.exe = root / "acemusic.exe"
        self.archive = root / "release.zip"
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("bin/acemusic.exe", b"current")
        self.exe.write_bytes(b"current")
        current = sha(self.exe)
        self.exe.write_bytes(b"previous")
        pin = patch.multiple(setup_ace, ACE=root, ROOT=root, CLI_SHA_043=sha(self.exe),
                             ACE_CLI_SHA=current, fetch=MagicMock(return_value=self.archive))
        pin.start()
        self.addCleanup(pin.stop)

    def test_new_or_upgrade_and_repeat(self):
        for fresh in (False, True):
            with self.subTest(fresh=fresh):
                if fresh:
                    self.exe.unlink()
                    with zipfile.ZipFile(self.archive, "w") as z:
                        z.writestr("acemusic.exe", b"current")
                setup_ace.fetch.reset_mock()
                setup_ace.command_line()
                setup_ace.command_line()
                self.assertEqual(self.exe.read_bytes(), b"current")
                setup_ace.fetch.assert_called_once()

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_foreign_binary_is_not_replaced(self):
        self.exe.write_bytes(b"unrecognized")
        with self.assertRaisesRegex(ValueError, "上書きしません"):
            setup_ace.command_line()
        setup_ace.fetch.assert_not_called()
        self.assertEqual(self.exe.read_bytes(), b"unrecognized")

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_wrong_extracted_hash_keeps_previous(self):
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("acemusic.exe", b"wrong")
        with self.assertRaisesRegex(ValueError, "展開"):
            setup_ace.command_line()
        self.assertEqual(self.exe.read_bytes(), b"previous")
        self.assertFalse(list(self.exe.parent.glob("*.partial")))


class Contracts(unittest.TestCase):
    def setUp(self):
        self.s = w.Service.__new__(w.Service)
        self.s.record = {"port": 12345, "process": {"pid": 101}, "identity": {"build": "abc"}}
        self.s.wait = {"inference_timeout": 5}
        self.s.port, self.s.managed = 12345, False
        self.s.song, self.s.device = None, "test"
        self.s.cli = MagicMock()
        self.events = []
        for name, value in (("alive", lambda *_: True), ("fingerprint", lambda *_: self.s.record),
                            ("send", lambda *a, **k: self.events.append((a,k)))):
            p = patch.object(w, name, value)
            p.start()
            self.addCleanup(p.stop)
        w.HALT.clear()

    def test_external_close_cannot_stop(self):
        with patch.object(w, "endpoint") as api:
            self.s.close()
            self.s.cli.assert_not_called()
            api.assert_not_called()

    def test_replaced_listener_protected(self):
        self.s.managed = True
        with patch.object(w, "fingerprint", return_value=dict(self.s.record, process={"pid": 102})):
            self.assertRaises(RuntimeError, self.s.close)
            self.s.cli.assert_not_called()

    def test_cancel_only_our_session(self):
        self.s.song = "sessions/mine"
        with patch.object(w, "endpoint", return_value={"running":["mine","other"],"queued":["foreign"]}) as api:
            self.s.close()
            self.s.cli.assert_not_called()
            self.assertEqual(api.call_count, 2)
            api.assert_called_with(12345, "sessions/mine/stop", {})

    def test_queued_busy_unknown_protected(self):
        idle = dict(running=[], queued=[], busy=False, readiness="ready")
        self.assertFalse(w.busy(idle))
        for entry in ({"running":["foreign"]}, {"queued":["foreign"]}, {"busy":True}, {"busy":None}):
            self.assertTrue(w.busy(idle | entry))
        self.assertTrue(w.busy({}))
        with patch.object(w, "endpoint", return_value=idle | {"queued":["foreign"]}):
            self.assertRaises(TimeoutError, self.s.wait_ready, time.monotonic()+.01)
            self.s.cli.assert_not_called()

    def test_readiness_failure(self):
        with patch.object(w, "endpoint", return_value={"readiness":"failed"}):
            self.assertRaises(RuntimeError, self.s.wait_ready, time.monotonic()+2)

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_smaller_retry_and_failure_cause(self):
        with patch.object(w, "endpoint", side_effect=[
                {"readiness":"warming", "smaller":{"retrying":True}},
                {"readiness":"failed", "failure":{"kind":"graphics", "cause":"GPU out of memory"}}]):
            with self.assertRaisesRegex(RuntimeError, "GPU out of memory"):
                self.s.wait_ready(time.monotonic()+2)
        self.assertIn("再起動中", self.events[0][1]["stage"])

    def test_generate_input_and_reuse(self):
        self.s.wait_ready = MagicMock(return_value=True)
        records = []
        def fake(port, route, body=None, dest=None, **kw):
            if route == "sessions":
                records.append(body)
                return {"id":"a"*32, "options":body}
            if route.endswith("/wav"):
                dest.write_bytes(b"not real audio")
            else:
                return {"status":"complete"}
        with tempfile.TemporaryDirectory() as d, patch.object(w, "endpoint", fake):
            for index in range(2):
                p = Path(d) / f"日本語 [{index}] &.wav"
                data = dict(prompt="原曲", seed=0, duration=24, bpm=180, meter="4/4", output=str(p))
                self.s.generate(data)
                self.assertEqual(p.read_bytes(), b"not real audio")
                self.assertRaises(ValueError, self.s.generate, data)
            self.assertEqual(records, [dict(caption="原曲", seed=0, lyrics="", duration=24, bpm=180,
                                            timesignature="4/4")]*2)
            self.assertEqual(sum(a == ("done",) for a,k in self.events), 2)

    def test_failed_generation_not_saved(self):
        self.s.wait_ready = MagicMock(return_value=True)
        with tempfile.TemporaryDirectory() as d, patch.object(w, "endpoint",
                side_effect=[{"id":"c"*32}, {"status":"failed"}]):
            p = Path(d) / "fail.wav"
            self.assertRaises(RuntimeError, self.s.generate, dict(prompt="x",seed=1,duration=24,output=str(p)))
            self.assertFalse(p.exists())


if __name__ == "__main__":
    unittest.main()
