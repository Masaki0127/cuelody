"""Small helpers shared by the queue, the editor bridge, the installers and the ACE worker.

Standard library only: ACE's private Python imports this file too.
"""
import contextlib
import hashlib
import json
import os
from fractions import Fraction
from pathlib import Path
import uuid

NAME = "Cuelody"
VERSION = "2.2.0"
ACE_VERSION = "0.4.4"
ACE_MODEL = dict(model="ACE Music v1 Flash", version=ACE_VERSION)
ACE_CLI_SHA = "cf5d87c6866172cfea4a942f40f95575cfbcc2a7defe31ac2bb952de9c9bb1f3"
# The ACE weights licence asks interfaces to show this name and link.
CREDIT = "Music generation: ACE Music (https://acemusic.ai)"
OFFLINE = dict(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", NO_PROXY="*",
               DO_NOT_TRACK="1", PYTHONUTF8="1", PYTHONNOUSERSITE="1")


def install_root():
    """The installed engine, its queue and its models. A source checkout uses the same one."""
    return Path(os.environ["LOCALAPPDATA"]) / NAME


def default_settings(root):
    return dict(idle_seconds=600, manager_idle_seconds=15, load_timeout=1200, inference_timeout=2400,
                stop_timeout=90, ffmpeg=str(root / "ffmpeg/bin/ffmpeg.exe"))


def ace_env(base):
    """Keep every ACE cache and the kernel compiler inside its own folder."""
    return dict(ACEMUSIC_PYTHON=str(base / "rocm/Scripts/python.exe"), XDG_CONFIG_HOME=str(base / "config"),
                XDG_DATA_HOME=str(base / "data"), HF_HOME=str(base / "hf"),
                TRITON_CACHE_DIR=str(base / "triton"), HIP_VISIBLE_DEVICES="0",
                CC=str(base / "rocm/Lib/site-packages/triton/runtime/tcc/tcc.exe"))


def ace_running():
    """True while any ACE service runs, including one started by hand."""
    import psutil
    return any((p.info["name"] or "").lower() == "acemusic.exe" for p in psutil.process_iter(["name"]))


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def dumps(obj, **options):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, default=str, **options)


@contextlib.contextmanager
def replacing(path):
    """Yield a private sibling file. It takes the place of path only when the block succeeds."""
    path = Path(path)
    tmp = path.with_name("." + uuid.uuid4().hex + ".partial")
    try:
        yield tmp
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def atomic(path, data):
    """Write bytes, text or JSON. Readers see the old file or the complete new one."""
    if not isinstance(data, bytes):
        data = (data if isinstance(data, str) else dumps(data)).encode("utf8")
    with replacing(path) as tmp, tmp.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def bar_seconds(meter, bpm):
    return 240 * float(Fraction(meter)) / bpm
