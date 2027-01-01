"""Pinned downloads for the setup scripts. Standard library and Windows' own curl only."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from mm_util import sha

CURL = Path(os.environ["SystemRoot"]) / "System32/curl.exe"


def fetch(url, target, expected, size=None):
    """Download one file over HTTPS. A stopped transfer continues; a wrong file is never kept."""
    if target.is_file():
        if sha(target) != expected:
            raise ValueError(f"既存のファイルが配布版と一致しません。確認して移動または削除してください　{target}")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".partial")
    if size is None or not part.is_file() or part.stat().st_size != size:
        print("ダウンロード中", url, flush=True)
        done = subprocess.run([str(CURL), "-q", "--proto", "=https", "--proto-redir", "=https", "--retry", "4",
                               "--connect-timeout", "30", "-fL", "--progress-bar", "-C", "-", "-o", str(part), url])
        if done.returncode:
            raise OSError(f"ダウンロードできませんでした（curl {done.returncode}）。同じコマンドで続きから再開できます　{url}")
    if sha(part) != expected:
        part.unlink()
        raise ValueError(f"ダウンロードしたファイルのハッシュが一致しません。再実行してください　{url}")
    part.rename(target)
    return target


def unpack(archive, dest):
    """Extract an archive with one top folder. dest appears only after everything is in place."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=dest.name + ".") as tmp:
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        top, = Path(tmp).iterdir()
        shutil.move(top, dest)


def uv():
    """The uv that runs this script, or the one on PATH."""
    found = os.environ.get("UV") or shutil.which("uv")
    if not found:
        raise SystemExit("uv が見つかりません。https://docs.astral.sh/uv/ の手順で導入してください")
    return found
