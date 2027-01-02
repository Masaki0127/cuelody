"""ACE Music 専用。親との通信は標準入出力、推論は公式のループバック API のみ。"""
import http.client
import json
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import sys
import threading
import time

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
from i18n import tr
from common import APP, ROOT, STATE, alive, clean_env, config, identity, local, lock, read, sha
from mm_util import ACE_CLI_SHA, ACE_VERSION, ace_env, atomic
from song_form import capture

BASE = ROOT / "ace"
CLI = BASE / "acemusic.exe"
STATEFILE = STATE / "ace-service.json"
HALT = threading.Event()
INBOX = queue.Queue()
HOST = "127.0.0.1"


def send(event, **fields):
    try:
        print(json.dumps(dict(event=event, **fields), ensure_ascii=False), flush=True)
    except OSError:
        HALT.set()


def listen():
    try:
        # 親切断時は EOF。終了時に BufferedReader のロックを保持しない。
        pending = b""
        while chunk := os.read(sys.stdin.fileno(), 65536):
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                item = json.loads(line)
                if item.get("op") in {"stop", "cancel"}:
                    return
                INBOX.put(item)
    except OSError:
        pass
    finally:
        HALT.set()
        INBOX.put(None)


def endpoint(port, path, body=None, dest=None, timeout=6):
    # http.client でプロキシ・リダイレクトを使わず固定のループバックへ接続する。
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        if body is None:
            conn.request("GET", "/api/" + path)
        else:
            conn.request("POST", "/api/" + path, json.dumps(body).encode(),
                         {"Content-Type": "application/json"})
        reply = conn.getresponse()
        if reply.status not in (200, 201, 202):
            message = reply.read(512).decode("utf-8", "replace")
            raise RuntimeError(f"ACE {path} HTTP {reply.status} {message}")
        if dest is None:
            # A page can contain 256 progressively longer full ABC snapshots.
            return json.loads(reply.read((24 if "/events?" in path else 4) << 20))
        with dest.open("xb") as f:
            while chunk := reply.read(2 << 20):
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
        expected = reply.getheader("Content-Length")
        if expected and dest.stat().st_size != int(expected):
            raise OSError(tr("ACE の WAV 受信が中断されました。"))
        with dest.open("rb") as f:
            header = f.read(12)
        if not (header[:4] == b"RIFF" and header[8:] == b"WAVE"):
            raise ValueError(tr("ACE が WAV を返しませんでした。"))
    finally:
        conn.close()


def listeners():
    return {c.laddr.port: c.pid for c in psutil.net_connections("tcp4")
            if c.status == psutil.CONN_LISTEN and c.laddr.ip == HOST}


def fingerprint(port):
    pid = listeners().get(port)
    if not pid:
        return None
    info = identity(pid)
    exe = Path(info["executable"])
    if exe.name.lower() != "acemusic.exe" or sha(exe) != ACE_CLI_SHA:
        raise RuntimeError(tr("待受の実行ファイルが ACE {0} と異なります。停止しません。", ACE_VERSION))
    ident = endpoint(port, "identity")
    if ident.get("service") != "acemusic" or ident.get("version") != ACE_VERSION or not ident.get("build"):
        raise RuntimeError(tr("ACE の正規サービスを確認できません。停止しません。"))
    if not alive(info) or listeners().get(port) != pid:
        raise RuntimeError(tr("待受プロセスが変更されました。"))
    return dict(port=port, process=info, identity=ident)


def busy(info):
    return info.get("busy") is not False or info.get("running") != [] or info.get("queued") != []


class Service:
    def __init__(self):
        self.options = read(ROOT / "ace.json")
        self.models = local(self.options["models"])
        self.wait = config()
        self.port = None
        self.record = None
        self.managed = False
        self.launcher = None
        self.song = None
        self.device = None

    def cli(self, *args, background=False):
        env = clean_env()
        env.update(ace_env(BASE), ACEMUSIC_HOST=f"http://{HOST}:{self.port}",
                   ACEMUSIC_DOWNLOAD_SOURCE="official")
        cmd = [str(CLI), *args, "--json"]
        kwargs = dict(stdin=subprocess.DEVNULL, stderr=sys.stderr, cwd=BASE, env=env,
                      creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)
        if background:
            return subprocess.Popen(cmd, stdout=sys.stderr, **kwargs)
        return json.loads(subprocess.check_output(cmd, timeout=55, **kwargs))

    def check(self):
        if not self.record or fingerprint(self.port) != self.record:
            raise RuntimeError(tr("ACE の所有者、作成時刻、実行ファイルまたはサービス識別情報が変化しました。"))

    def restore(self):
        if not STATEFILE.exists():
            return False
        old = read(STATEFILE)
        if not alive(old["process"]):
            STATEFILE.unlink()
            return False
        if Path(old["process"]["executable"]) != CLI or fingerprint(old["port"]) != old:
            raise RuntimeError(tr("旧 ACE の所有者が不明です。切替を保留します。"))
        self.record = old
        self.port = old["port"]
        self.managed = True
        return True

    def find_external(self):
        # 他アプリのポートを探索しない。公式 CLI と同じバイナリの TCP 待受だけを調べる。
        for port, pid in listeners().items():
            try:
                p = psutil.Process(pid)
                if p.name().lower() != "acemusic.exe":
                    continue
                cmd = p.cmdline()
                if "serve" not in cmd or "--upstream-port" in cmd:
                    continue
                if "--port" in cmd and cmd[cmd.index("--port")+1] != str(port):
                    continue
                info = fingerprint(port)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if info:
                self.record, self.port = info, port
                return True
        return False

    def launch(self):
        if sha(CLI) != ACE_CLI_SHA:
            raise RuntimeError(tr("acemusic.exe のハッシュが違います。再検査してください。"))
        for row in read(APP / "ace-weights.json")["files"]:
            p = self.models / row["path"]
            if p.stat().st_size != row["size"]:
                raise OSError(tr("ACE のローカルモデルを再検査してください。{0}", p))
        with socket.socket() as s:
            s.bind((HOST, 0))
            self.port = s.getsockname()[1]
        self.launcher = self.cli("service", "start", "--port", str(self.port), "--model", "flash",
             "--models", str(self.models), "--out", str(BASE / "songs"), "--backend", "pytorch",
             "--lm-backend", "nanovllm", "--bits", "4", "--audio-device", "cuda:0", background=True)
        send("progress", stage=tr("起動要求受理"), launcher_pid=self.launcher.pid, port=self.port)
        end = time.monotonic() + min(75, self.wait["load_timeout"])
        delay = .12
        while time.monotonic() < end:
            try:
                found = fingerprint(self.port)
                if found:
                    proc = psutil.Process(found["process"]["pid"])
                    if proc.ppid() != self.launcher.pid or Path(proc.exe()) != CLI or "serve" not in proc.cmdline():
                        raise RuntimeError(tr("ACE の親子プロセスが一致しないため停止しません。"))
                    self.record, self.managed = found, True
                    atomic(STATEFILE, self.record)
                    return
            except (OSError, http.client.HTTPException, psutil.NoSuchProcess):
                pass
            if self.launcher.poll() is not None:
                break
            time.sleep(delay)
            delay = min(1.5, delay * 1.5)
        raise RuntimeError(tr("ACE の待受を確認できません。logs/ace.log と ace/config/acemusic/service.log を確認してください。"))

    def compatible(self, info):
        cfg = endpoint(self.port, "service/config")
        if (cfg.get("model", "flash") != "flash" or cfg.get("commands") or cfg.get("audiocpp")
            or cfg.get("lora") or cfg.get("dit-lora") or info.get("api_model")
            or any(cfg.get(k) for k in ("target", "dit", "decoder", "drafter"))
            or info.get("lm_backend") != "nanovllm" or info.get("audio_backend") != "pytorch"
            or info.get("audio_device") != "cuda:0" or cfg.get("bits") != "4"):
            raise RuntimeError(tr("既存の ACE はローカル Flash / ROCm / nanovllm / INT4 構成と一致しません。"))
        path = Path(cfg.get("models", ""))
        if not path.is_absolute() or not all(
                (self.models / r["path"]).samefile(path / r["path"])
                for r in read(APP / "ace-weights.json")["files"]):
            raise RuntimeError(tr("既存 ACE のモデル一式が異なります。元のサービスを保護します。"))
        if self.managed and not (BASE / "songs").samefile(Path(cfg.get("out", ""))):
            raise RuntimeError(tr("ACE のライブラリが異なります。"))
        # An externally started local Flash service may use a different library.
        self.library = local(cfg["out"])

    def wait_ready(self, deadline):
        delay = .2
        last = None
        while time.monotonic() < deadline and not HALT.is_set():
            if not alive(self.record["process"]):
                raise RuntimeError(tr("ACE が途中で終了しました。ace/config/acemusic/service.log を確認してください。"))
            try:
                info = endpoint(self.port, "info")
            except (OSError, http.client.HTTPException):
                info = {}
            state = info.get("readiness", tr("接続待ち"))
            if state == "failed":
                failure = info.get("failure")
                cause = failure.get("cause") if isinstance(failure, dict) else None
                reason = " ".join(cause.split())[:400] if isinstance(cause, str) else ""
                detail = f"{reason}　" if reason else ""
                raise RuntimeError(tr("ACE の読み込み失敗。{0}ace/songs/logs と ace/config/acemusic/service.log を確認してください。", detail))
            smaller = info.get("smaller")
            if state == "warming" and isinstance(smaller, dict) and smaller.get("retrying"):
                state = tr("ACE がメモリ消費を抑えた設定で再起動中")
            if state == "ready":
                if not busy(info):
                    self.check()
                    self.compatible(info)
                    return info
                state = tr("他の生成の完了待ち")
            if state != last:
                send("progress", stage=state)
                last = state
            HALT.wait(delay)
            delay = min(3, delay * 1.5)
        if not HALT.is_set():
            raise TimeoutError(tr("ACE の準備完了または使用中の処理を待つ期限を超えました。"))

    def start(self):
        deadline = time.monotonic() + self.wait["load_timeout"]
        if not self.restore() and not self.find_external():
            if HALT.is_set():
                return
            self.launch()
        owner = "managed" if self.managed else "external"
        send("progress", stage=tr("ポート開通・サービス識別済み"), owner=owner, **self.record)
        info = self.wait_ready(deadline)
        if not info:
            return
        ps = self.cli("ps")
        if not ps.get("running") or ps.get("readiness") != "ready" or ps.get("billed"):
            raise RuntimeError(tr("acemusic ps でローカル推論の準備完了を確認できません。"))
        self.device = info["audio_device"]
        if self.managed and (BASE / "gpu.json").exists():
            self.device += " / " + read(BASE / "gpu.json")["device"] + " (ROCm)"
        send("ready", **self.record, owner=owner, device=self.device, model="flash",
             lm=info["lm_backend"], backend=info["audio_backend"], precision=info["flash_precision"],
             readiness=info["readiness"], loads=int(self.launcher is not None))

    def generate(self, request):
        dst = local(request["output"])
        if dst.suffix.lower() != ".wav" or dst.exists():
            raise ValueError(tr("新規の WAV 保存先が必要です。"))
        params = dict(caption=request["prompt"], lyrics="", duration=request["duration"], seed=request["seed"])
        for key, name in (("bpm", "bpm"), ("meter", "timesignature"), ("keyscale", "keyscale"),
                          ("score", "score"), ("plan_caption", "plan_caption")):
            if request.get(key) is not None:
                params[name] = request[key]
        if request.get("performance"):
            # Keep the AR user prompt separate. The plan caption conditions the DiT.
            params.update(abc=False, music=True, plan_caption_prompt=False)
        elif "plan_caption" in params:
            params["plan_caption_prompt"] = True
        if request.get("score_only"):
            params.update(abc=True, music=False)
        deadline = time.monotonic() + self.wait["inference_timeout"]
        if not self.wait_ready(deadline) or HALT.is_set():
            return
        result = endpoint(self.port, "sessions", params, timeout=30)
        key = result["id"]
        if not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError(tr("ACE の曲 ID が不正です。"))
        self.song = "sessions/" + key
        send("progress", stage=tr("作曲中"), session_id=key)
        delay, last = .2, None
        seen, trace = 0, {}
        while not HALT.wait(delay):
            if time.monotonic() > deadline:
                raise TimeoutError(tr("ACE の作曲期限を超えました。"))
            delay = min(2.5, delay*1.4)
            snapshot = endpoint(self.port, self.song + f"/events?since={seen}&progress=1", timeout=20)
            events = snapshot.get("events", [])
            for evt in events:
                if evt.get("id", key) != key or evt["seq"] <= seen:
                    raise RuntimeError(tr("ACE の曲 ID またはイベントの順序が一致しません"))
                seen = evt["seq"]
                capture(trace, evt)
            status = snapshot["status"]
            if len(events) >= 256 and status in ("complete", "running"):
                delay = .01
                continue
            if status == "complete":
                break
            if status not in ("created", "queued", "running"):
                raise RuntimeError(tr("ACE セッション {0} が {1} で終了しました。", key, status))
            stage = (snapshot.get("progress") or {}).get("stage", status)
            if stage != last:
                send("progress", stage=stage, session_id=key)
                last = stage
        if HALT.is_set():
            return
        self.check()
        self.song = None
        if request.get("score_only"):
            send("done", session_id=key, device=self.device, seed=result["options"]["seed"], ace_trace=trace)
            return
        partial = dst.with_name(dst.name + "." + key + ".part")
        send("progress", stage=tr("WAV 保存中"), session_id=key)
        endpoint(self.port, "sessions/" + key + "/wav", dest=partial, timeout=90)
        partial.rename(dst)
        session_dir = getattr(self, "library", BASE / "songs") / "versions" / key
        send("done", session_id=key, session_dir=str(session_dir), device=self.device, output=str(dst), seed=result["options"]["seed"],
             ace_trace=trace)

    def close(self):
        if not self.record or not alive(self.record["process"]):
            return
        self.check()
        if self.song:
            info = endpoint(self.port, "info")
            if self.song.split("/")[1] in (info["running"] + info["queued"]):
                endpoint(self.port, self.song + "/stop", {})
        if not self.managed:
            return
        end = time.monotonic() + 21
        while True:
            info = endpoint(self.port, "info")
            if not busy(info) and info.get("readiness") in ("ready", "warming", "failed", "cold"):
                break
            if time.monotonic() > end:
                raise RuntimeError(tr("他の生成があるため ACE を停止しません。"))
            time.sleep(.4)
        self.check()
        proc = psutil.Process(self.record["process"]["pid"])
        family = [proc, *proc.children(recursive=True)]
        self.cli("service", "stop")
        _, pending = psutil.wait_procs(family, timeout=10)
        if pending or listeners().get(self.port) == proc.pid:
            raise RuntimeError(tr("ACE または子プロセスの終了確認を保留します。"))
        if self.launcher:
            self.launcher.wait(timeout=8)
        if STATEFILE.exists() and read(STATEFILE) == self.record:
            STATEFILE.unlink()
        print(tr("ACE 終了確認済み PID {0}", [p.pid for p in family]), file=sys.stderr)


def main():
    guard = lock("ace")
    if guard is None:
        raise RuntimeError(tr("別の ACE ワーカーが使用中です。"))
    service = Service()
    try:
        if sys.argv[1:] == ["--recover"]:
            service.restore()
            return
        threading.Thread(target=listen, daemon=True).start()
        service.start()
        while not HALT.is_set():
            req = INBOX.get()
            if req is None:
                break
            if req.get("op") != "generate":
                raise ValueError(tr("未知の ACE 操作です。"))
            os.environ["CUELODY_LANG"] = req.pop("language", "auto")
            service.generate(req)
    except Exception as e:
        send("error", error=str(e))
        raise
    finally:
        service.close()
        guard.close()


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
