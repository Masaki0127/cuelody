"""中断後の再照合を、独立した台帳と実際のチェックサムで検査する。"""
import subprocess
import sys
import tempfile
import unittest
import shutil
from pathlib import Path
APP=Path(__file__).resolve().parent

class Recovery(unittest.TestCase):
    def test_reconcile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for d in ("app","logs","state"): (root/d).mkdir()
            for f in ("common.py","manager.py","mm_util.py","i18n.py"):
                shutil.copyfile(APP/f,root/"app"/f)
            code="""
import sys
sys.path.insert(0,str(__import__("pathlib").Path.cwd()/"app"))
from manager import *
from common import job
from mm_util import atomic
atomic(ROOT/"settings.json",{})
for name in ("ok","changed","incomplete"):
    out=ROOT/name
    out.mkdir()
    atomic(out/"report.json",{})
    atomic(out/"report.md","検査済み")
    audio=out/"audio.wav"
    audio.write_bytes(b"test")
    atomic(out/"manifest.json",dict(run_id=name,hashes={"audio.wav":sha(audio)},state="running" if name=="incomplete" else "completed"))
    if name=="changed": audio.write_bytes(b"modified")
    with connection() as db:
        db.execute("INSERT INTO jobs(id,spec,state,stage,result) VALUES(?,?,'running','test',?)",
                    (name,dumps(dict(mode="music")),dumps(dict(output_dir=out))))
Manager().recover()
assert job("ok")["state"]=="completed"
for name in ("incomplete","changed"):
    assert job(name)["state"]=="failed"
assert not (ROOT/"logs/ace.log").exists()
"""
            p=subprocess.run([sys.executable,"-I","-X","utf8","-c",code],cwd=root,capture_output=True,timeout=10)
            self.assertEqual(p.returncode,0,p.stderr.decode("utf8","replace"))
if __name__=="__main__": unittest.main()
