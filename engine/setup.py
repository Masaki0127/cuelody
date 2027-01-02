# /// script
# requires-python = ">=3.12"
# ///
"""Cuelody の基本環境を導入します。ACE Music 本体は setup_ace.py で別に導入します。

  uv run engine/setup.py
"""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from i18n import tr
from download import fetch, unpack, uv
from install import arguments
from mm_util import install_root

ROOT = install_root()
ENV = ROOT / "env"
PYTHON = "3.12.16"
# LGPL build with shared libraries. This is a month-end build: upstream deletes daily builds after two weeks.
FFMPEG = ("https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-31-12-43/"
          "ffmpeg-n8.1.4-54-gc9f829d653-win64-lgpl-shared-8.1.zip")
FFMPEG_SIZE = 83271685
FFMPEG_SHA = "a861de492ca5d21878357dace93e3d7392e4f08e89277cd5a7db07589914dce8"


def environment():
    python = ENV / "Scripts/python.exe"
    if not python.is_file():
        subprocess.run([uv(), "venv", "--no-project", "--python", PYTHON, str(ENV)], check=True)
    version = subprocess.check_output([str(python), "-I", "-c", "import platform;print(platform.python_version())"],
                                      text=True).strip()
    if version != PYTHON:
        raise SystemExit(tr("{0} は Python {1} です。このフォルダーを移動または削除してから再実行してください", ENV, version))
    subprocess.run([uv(), "pip", "sync", "--python", str(python), "--require-hashes", str(HERE / "manager.lock")],
                   check=True)
    return python


def ffmpeg():
    dest = ROOT / "ffmpeg"
    if not (dest / "bin/ffmpeg.exe").is_file():
        archive = fetch(FFMPEG, ROOT / "downloads" / FFMPEG.rsplit("/", 1)[1], FFMPEG_SHA, FFMPEG_SIZE)
        unpack(archive, dest)
        archive.unlink()
    subprocess.run([str(dest / "bin/ffmpeg.exe"), "-v", "error", "-version"], check=True, stdout=subprocess.DEVNULL)


def main():
    if sys.platform != "win32":
        raise SystemExit(tr("Cuelody は Windows 専用です"))
    args = arguments()
    python = ENV / "Scripts/python.exe"
    if not args.unregister:
        ROOT.mkdir(parents=True, exist_ok=True)
        python = environment()
        ffmpeg()
    done = subprocess.run([str(python), "-I", "-X", "utf8", str(HERE / "install.py"), *sys.argv[1:]])
    if done.returncode:
        raise SystemExit(done.returncode)
    if not args.unregister and not (ROOT / "ace.json").is_file():
        print(tr("\n作曲には ACE Music も必要です。規約を確認して導入してください\n  uv run engine/setup_ace.py"))


if __name__ == "__main__":
    main()
