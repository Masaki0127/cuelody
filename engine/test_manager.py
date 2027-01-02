"""本物の推論を呼ばず、実プロセス、SQLite、匿名パイプを試す。"""
import unittest,sys,os,time,subprocess,json,wave,tempfile,shutil,concurrent.futures
from pathlib import Path
APP=Path(__file__).resolve().parent
FFMPEG=Path(os.environ["LOCALAPPDATA"])/"Cuelody/ffmpeg/bin/ffmpeg.exe"

FAKE='''
import sys, time,json,shutil
from pathlib import Path
sys.stdin.reconfigure(encoding='utf8')
sys.stdout.reconfigure(encoding='utf8')
def log(s):
    with open("events","a",encoding="utf8") as f: print("ace",s,file=f)
def send(**data): print(json.dumps(data),flush=True)
cfg=json.loads(Path("ace.json").read_text())
log("start")
if cfg.get("fail"):
    send(event="error",error="mock-failure")
    sys.exit(1)
if cfg.get("late"): time.sleep(1.5)
send(event="ready",owner="external" if cfg.get("external") else "managed",device="mock")
for line in sys.stdin:
    a=json.loads(line)
    if a["op"]!="generate": break
    log("generate")
    if a.get("prompt")=="slow": time.sleep(2)
    shutil.copyfile("click.wav",a["output"])
    if a.get("prompt")=="Rising keys":
        # The answer in a quote test must have a different waveform.
        with open(a["output"],"r+b") as f:
            f.seek(45)
            f.write(bytes([31]))
    sys.path.insert(0,str(Path(__file__).parent))
    from test_session import fixture
    send(event="done",ace_trace={"music_end":"stop"},**fixture(a["output"],a,Path.cwd()))
log("detach" if cfg.get("external") else "stop")
'''
def click(path,step=500):
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,16000,0,"NONE",""))
        f.writeframes((b"\x00\x28"*32+b"\0\0"*(step*16-32))*5)

class _Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=r=Path(cls.tmp.name)/"管理 環境"
        for p in ("app","state","logs"): (r/p).mkdir(parents=True)
        cls.w=Path(cls.tmp.name)/"呼び出し [A] & 100% !"
        cls.w.mkdir()
        for f in APP.glob("*.py"):
            if not f.name.startswith("test_") or f.name=="test_session.py":shutil.copyfile(f,r/"app"/f.name)
        shutil.copytree(APP/"locales", r/"app/locales")
        (r/"app/ace_worker.py").write_text(FAKE,encoding="utf8")
        (r/"ace.json").write_text("{}")
        (r/"settings.json").write_text(json.dumps(dict(idle_seconds=1.25,manager_idle_seconds=1.8,
            inference_timeout=6,load_timeout=1,stop_timeout=4,ffmpeg=str(FFMPEG))))
        click(r/"click.wav")
        click(cls.w/"曲.wav",400)
        click(cls.w/"別.wav",300)
        (cls.w/"json.py").write_text("raise RuntimeError()")
        (cls.w/".env").write_text("PYTHONPATH=.")
    @classmethod
    def tearDownClass(cls):
        time.sleep(2.3)
        cls.tmp.cleanup()
    def cli(self,*args,fail=False):
        r=subprocess.run([sys.executable,"-I","-X","utf8",str(self.root/"app/cuelody.py"),*args],
            cwd=self.w,env=dict(os.environ,CUELODY_LANG="ja"),capture_output=True,timeout=25)
        self.assertEqual(bool(r.returncode),fail,(args,r.stdout.decode("utf8","replace"),r.stderr.decode("utf8","replace")))
        return json.loads(r.stdout)
    def logs(self):return (self.root/"events").read_text()

class Runtime(_Fixture):
    def test_01_queue(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            jobs=list(pool.map(lambda _:self.cli("music","slow","--duration","3","--request-id","a"),range(5)))
        self.assertEqual(len(set(j["job_id"] for j in jobs)),1)
        j=jobs[0]["job_id"]
        self.cli("music","other","--request-id","a",fail=True)
        self.cli("stop",fail=True)
        cancelled=self.cli("music","no")
        self.cli("cancel",cancelled["job_id"])
        for _ in range(60):
            done=self.cli("status",j)
            if done["state"] not in ("queued","running"): break
            time.sleep(.1)
        self.assertEqual(done["state"],"completed")
        self.assertTrue(done["ending"]["passed"])
        self.assertEqual(self.cli("wait",cancelled["job_id"],fail=True)["state"],"cancelled")
        self.cli("start","--wait")
        self.assertEqual(self.logs().count("ace start"),1)
        self.assertEqual(self.logs().count("ace generate"),1)
        for _ in range(5):
            time.sleep(.3)
            self.cli("status")
        self.assertIn("ace stop",self.logs())
    def test_02_start_failure(self):
        cfg=self.root/"ace.json"
        for label in ("fail","late"):
            cfg.write_text(json.dumps({label:True}))
            s=self.cli("start","--wait",fail=True)
            self.assertIn("mock-failure" if label=="fail" else "期限",s["error"])
        cfg.write_text('{"external":true}')
        self.cli("start","--wait")
        self.cli("stop","--wait")
        self.assertIn("ace detach",self.logs())
        cfg.write_text("{}")
    def test_03_resume(self):
        a=self.cli("music","new","--duration","3","--seed","0","--wait")
        # An earlier version also stored chart options. They must not block a resume.
        out=Path(a["output_dir"])
        manifest=json.loads((out/"manifest.json").read_text("utf8"))
        manifest.update(mode="pipeline",options=manifest["options"]|dict(difficulties=["Hard"],hold_ratio=0))
        (out/"manifest.json").write_text(json.dumps(manifest),"utf8")
        b=self.cli("resume",a["run_id"],"--source","曲.wav","--wait")
        self.assertNotEqual(Path(a["audio"]).read_bytes(),Path(b["audio"]).read_bytes())
        self.cli("inspect","--run-id",b["run_id"],"--wait")
        before=self.logs().count("generate")
        c=self.cli("resume",a["run_id"],"--wait")
        self.assertEqual(self.logs().count("generate"),before)
        self.assertEqual(Path(a["audio"]).read_bytes(),Path(c["audio"]).read_bytes())
        kept=json.loads((Path(c["output_dir"])/"manifest.json").read_text("utf8"))
        self.assertEqual(kept["options"]["seed"],0)
        self.assertNotIn("difficulties",kept["options"])
    def test_language_is_per_job(self):
        # One resident manager, different clients. The language must not change deduplication.
        for lang, text in (("en", "Status ·"), ("zh-CN", "状态"), ("zh-TW", "狀態"), ("ja", "状態")):
            args = ("inspect", "曲.wav", "--request-id", "inspect-"+lang, "--wait")
            row = self.cli("--lang", lang, *args)
            self.assertIn(text, Path(row["report"]).read_text("utf8"))
            retry = self.cli("--lang", "en", *args)
            self.assertEqual(row["job_id"], retry["job_id"])

    def test_04_removed_modes(self):
        for args in (("chart","曲.wav"),("pipeline","new"),("edit","曲.wav","音量を下げて"),("music","new","--hold-ratio","0")):
            r=subprocess.run([sys.executable,"-I","-X","utf8",str(self.root/"app/cuelody.py"),*args],cwd=self.w,env=dict(os.environ,CUELODY_LANG="ja"),capture_output=True,timeout=25)
            self.assertEqual(r.returncode,2)
    def test_05_running_cancel(self):
        a=self.cli("music","slow")
        time.sleep(.65)
        self.cli("cancel",a["run_id"])
        self.assertEqual(self.cli("wait",a["run_id"],fail=True)["state"],"cancelled")
    def test_06_inference_timeout(self):
        time.sleep(2.3)
        p=self.root/"settings.json"
        cfg=json.loads(p.read_text())
        cfg["inference_timeout"]=.3
        p.write_text(json.dumps(cfg))
        r=self.cli("music","slow","--wait",fail=True)
        self.assertIn("推論期限",r["error"])

class Projects(_Fixture):
    def test_arrange_inspect_and_replace(self):
        form=[dict(name="Intro",cue="No drums",ar="Solo keys",dit="Clear keys",drums="off",bars=1),
              dict(name="Drive",cue="Lead rises",ar="Rising keys",dit="Bright",drums="four",bars=2,
                   variation_of="Intro",quote_bars=1,history=0)]
        (self.w/"plan.json").write_text(json.dumps(dict(drum_ar="Percussion",drum_dit="Dry kit")),"utf8")
        (self.w/"構成.json").write_text(json.dumps(form),"utf8")
        song=self.cli("music","Original","--composition-mode","arrangement","--bpm","160","--structure","構成.json","--plan","plan.json","--wait")
        self.assertEqual(song["state"],"completed",song)
        self.assertEqual(song["composition_mode"],"arrangement")
        self.assertEqual(self.logs().count("ace generate"),3)
        self.assertTrue(Path(song["plan"]).is_file())
        self.assertTrue(self.cli("project","validate",song["project"])["validation"]["has_tokens"])
        check=self.cli("inspect",song["project"],"--wait")
        self.assertEqual(check["state"],"completed",check)
        self.assertEqual(self.logs().count("ace generate"),3)
        again=self.cli("resume",song["run_id"],"--wait")
        self.assertEqual(self.logs().count("ace generate"),3)
        self.assertEqual(Path(again["audio"]).read_bytes(),Path(song["audio"]).read_bytes())
        replaced=self.cli("resume",song["run_id"],"--source","別.wav","--wait")
        self.assertNotIn("project",replaced)
        self.assertNotIn("structure",replaced)

    def test_bridge_worker_outside_manager(self):
        # Progress, partial propagation and idempotency without starting any model.
        bridge=self.root/"app/mm_bridge.py"
        saved=bridge.read_bytes()
        try:
            bridge.write_text('import json\nprint(json.dumps(dict(progress="wait",job_id="local")))\n'
                              'print(json.dumps(dict(ok=True,job_id="local",state="partial")))\n',"utf8")
            args=("project","new","--request-id","bridge-only","--wait")
            job=self.cli(*args)
            self.assertEqual(job["state"],"partial")
            self.assertEqual(job["music_job_id"],"local")
            self.assertEqual(job["job_id"],self.cli(*args)["job_id"])
        finally:
            bridge.write_bytes(saved)

if __name__=="__main__": unittest.main(verbosity=2)
