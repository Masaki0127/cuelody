"""一時フォルダーの合成クリックだけを使う検査試験。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_check


FFMPEG = Path(os.environ["LOCALAPPDATA"]) / "Cuelody/ffmpeg/bin/ffmpeg.exe"


def click(path, silent=False):
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        hit = (b"\0\x40\0\xc0" if not silent else b"\0\0\0\0") * 120
        w.writeframes(b"\0" * 24000 + (hit + b"\0" * (24000-len(hit))) * 9)


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="試験 & [音源] ")
        self.addCleanup(tmp.cleanup)
        self.audio = Path(tmp.name) / "曲 & (試験) [1].wav"
        click(self.audio)

    def test_five_formats(self):
        for ext in ("wav", "ogg", "mp3", "m4a", "flac"):
            with self.subTest(ext=ext):
                path = self.audio.with_suffix("." + ext)
                if ext != "wav":
                    subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-i", self.audio,
                                    path], cwd=FFMPEG.parent, check=True)
                info = audio_check.audio_info(path, FFMPEG)
                self.assertAlmostEqual(info["duration_ms"], 5000, delta=100)
                self.assertAlmostEqual(info["leading_silence_ms"], 500, delta=50)
                self.assertAlmostEqual(info["bpm"], 120, delta=1)
                self.assertAlmostEqual(info["onsets_ms"][0], 500, delta=15)
                self.assertEqual(info["sample_rate"], 24000)
                self.assertEqual(len(info["sha256"]), 64)
                self.assertTrue(json.dumps(info, allow_nan=False))

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_bad_audio(self):
        click(self.audio, silent=True)
        with self.assertRaisesRegex(ValueError, "無音"):
            audio_check.audio_info(self.audio, FFMPEG)
        self.audio.write_bytes(self.audio.read_bytes()[:-100])
        with self.assertRaisesRegex(ValueError, "RIFF"):
            audio_check.audio_info(self.audio, FFMPEG)
        self.audio.write_bytes(b"not-a-wav")
        with self.assertRaisesRegex(ValueError, "デコード"):
            audio_check.audio_info(self.audio, FFMPEG)


if __name__ == "__main__":
    unittest.main()
