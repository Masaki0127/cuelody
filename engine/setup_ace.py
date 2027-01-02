# /// script
# requires-python = ">=3.12"
# ///
"""ACE Music v1 Flash を AMD Radeon（Windows の ROCm）用に導入します。

  uv run engine/setup_ace.py

途中で止まった場合は同じコマンドで続きから再開します。旧版は更新し、同じ版なら照合と GPU の検査を行います。
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from i18n import Parser, tr
from download import fetch, uv
from mm_util import ACE_CLI_SHA, ACE_VERSION, OFFLINE, ace_env, atomic, install_root, read_json, replacing, sha

ROOT = install_root()
ACE = ROOT / "ace"
CONFIG = ROOT / "ace.json"
PYTHON = "3.14.11"
GPU = "gfx1201"
GITHUB = "https://github.com/ACE-Music/ACE-Music-V1-Flash"
COMMIT = "bfce8631e4bb70566bf9a6b9f28dfa998af9cfde"
CODE_SHA = "c3b15db1044cb660bf944741650a54562855a8da96c6909e58fdb53faca631e3"
CLI = GITHUB + f"/releases/download/v{ACE_VERSION}/acemusic-windows-amd64.zip"
CLI_SIZE = 8708765
CLI_SHA = "fbe5b9e5c09e906ddbc8ee8b6d4da29b1766ed8e12ae1ba3868c26d37539beba"
CLI_SHA_043 = "84694f01b150bd47f8085820adf1911c538bbc068fd66e2251ffd7f46de9b948"
AMD = "https://stable.repo.amd.com/rocm/whl-next/"
WEIGHTS = read_json(HERE / "ace-weights.json")
HUB = f"https://huggingface.co/{WEIGHTS['repository']}"
LICENSE_SHA = "a1a67b8bb86ac2b13a203a5029acf119c79b72f6e7c8715d848d5fe1316a4f16"
CHECK = """import json, pathlib, sys
from importlib.metadata import version
import acemusic, torch
base = pathlib.Path(sys.argv[1])
if version("acemusic") != sys.argv[2]:
    raise SystemExit(sys.argv[3])
assert pathlib.Path(acemusic.__file__).is_relative_to(base), acemusic.__file__
assert pathlib.Path(sys.base_prefix).is_relative_to(base / "python"), sys.base_prefix
if "--gpu" in sys.argv:
    if not torch.cuda.is_available():
        raise SystemExit(sys.argv[4])
    device = torch.cuda.get_device_properties(0)
    grid = torch.arange(65536, device="cuda:0", dtype=torch.float32).reshape(256, 256) / 65536
    assert torch.allclose((grid @ grid).cpu(), grid.cpu() @ grid.cpu(), rtol=1e-3), sys.argv[5]
    info = dict(device=device.name, arch=device.gcnArchName, total=device.total_memory,
                torch=torch.__version__, hip=torch.version.hip)
    (base / "gpu.json").write_text(json.dumps(info), "utf-8")
    print("GPU", info["device"], info["arch"])
"""


def accept(agreed):
    """The weights have their own licence. Nothing else is downloaded before the user agrees to it."""
    text = fetch(f"{HUB}/resolve/{WEIGHTS['revision']}/LICENSE", ACE / "MODEL-LICENSE.txt", LICENSE_SHA)
    if CONFIG.is_file():
        return
    print(tr("\nACE Music v1 Flash の重みには、Cuelody とは別の規約が適用されます。\n  全文　{0}\n  配布元　{1}\n主な条件（要約です。全文を確認してください）\n  ・生成に使う画面や製品に「ACE Music」の名前とリンクを表示する\n  ・年間売上が50万米ドルを超える場合や、生成機能を他者に提供する場合は個別の許諾が必要\n  ・出力を他の AI モデルの学習に使わない\n", text, HUB), flush=True)
    if agreed:
        return
    try:
        answer = input(tr("同意する場合は yes と入力してください: "))
    except EOFError:
        answer = ""
    if answer.strip().lower() != "yes":
        raise SystemExit(tr("同意が確認できないため中止しました。全文を読んだ本人が --accept-license を付けて再実行できます"))


def command_line():
    exe = ACE / "acemusic.exe"
    if exe.is_file():
        current = sha(exe)
        if current == ACE_CLI_SHA:
            return
        if current != CLI_SHA_043:
            raise ValueError(tr("ACE の実行ファイルが配布版と一致しません。上書きしません　{0}", exe))
    archive = fetch(CLI, ROOT / f"downloads/acemusic-{ACE_VERSION}-windows-amd64.zip", CLI_SHA, CLI_SIZE)
    # Preserve the verified previous CLI on a bad archive or interrupted extraction.
    with replacing(exe) as staged:
        with zipfile.ZipFile(archive) as z:
            name, = (n for n in z.namelist() if n.rsplit("/", 1)[-1] == "acemusic.exe")
            staged.write_bytes(z.read(name))
        if sha(staged) != ACE_CLI_SHA:
            raise ValueError(tr("展開した ACE の実行ファイルが配布版と一致しません"))
    archive.unlink()


def requirements(target):
    """The recorded set for the tested GPU. Other targets keep the versions but have no recorded hashes."""
    lock = (HERE / "ace.lock").read_text("utf8").splitlines()
    if target == GPU:
        return ["--require-hashes", *lock]
    pins = [line.split(" --hash")[0] for line in lock if "device-gfx" not in line]
    versions = dict(pin.split("==") for pin in pins if "==" in pin)
    return pins + [f"{name}[device-{target}]=={versions[name]}" for name in ("torch", "torchvision")]


def python_environment(target):
    python = ACE / "rocm/Scripts/python.exe"
    done = ACE / "environment.json"
    wanted = dict(target=target, lock=sha(HERE / "ace.lock"), code=COMMIT)
    if done.is_file() and read_json(done) == wanted:
        return python
    if not python.is_file():
        subprocess.run([uv(), "python", "install", "--no-bin", "--no-registry", "--install-dir", str(ACE / "python"),
                        PYTHON], check=True)
        base, = (ACE / "python").glob(f"cpython-{PYTHON}-windows-x86_64-none/python.exe")
        subprocess.run([str(base), "-I", "-m", "venv", str(ACE / "rocm")], check=True)
    wants = ACE / "requirements.txt"
    atomic(wants, "\n".join(requirements(target)) + "\n")
    # uv does not accept an entry point name inside AMD's packages, so pip installs this environment.
    pip = [str(python), "-I", "-m", "pip", "--disable-pip-version-check", "--isolated"]
    # The rocm package is published as source only and is built with the pinned setuptools.
    tool = ACE / "setuptools.txt"
    atomic(tool, next(line for line in wants.read_text("utf8").splitlines() if line.startswith("setuptools==")) + "\n")
    subprocess.run([*pip, "install", "--only-binary", ":all:", "-r", str(tool)], check=True)
    subprocess.run([*pip, "install", "--only-binary", ":all:", "--no-binary", "rocm", "--no-build-isolation",
                    "--extra-index-url", AMD, "-r", str(wants)], check=True)
    tool.unlink()
    code = fetch(f"{GITHUB}/archive/{COMMIT}.zip", ROOT / f"downloads/acemusic-{COMMIT}.zip", CODE_SHA)
    subprocess.run([*pip, "install", "--no-deps", "--no-build-isolation", "--no-index", str(code)], check=True)
    subprocess.run([*pip, "check"], check=True)
    code.unlink()
    atomic(done, wanted)
    return python


def weights(source):
    """Reuse verified files from a folder with the same layout, and download the rest."""
    for entry in WEIGHTS["files"]:
        target = ACE / "models" / entry["path"]
        have = source / entry["path"] if source else None
        if not target.is_file() and have and have.is_file():
            if sha(have) != entry["sha256"]:
                raise ValueError(tr("指定された重みが配布版と一致しません　{0}", have))
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                target.hardlink_to(have)
            except OSError:
                shutil.copyfile(have, target)
        fetch(f"{HUB}/resolve/{WEIGHTS['revision']}/{entry['path']}", target, entry["sha256"], entry["size"])
    print(tr("重み"), len(WEIGHTS["files"]), tr("件を照合しました"), flush=True)


def main():
    parser = Parser(description=tr(__doc__), formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", type=Path, metavar="FOLDER", help=tr("取得済みの重みのフォルダー。照合して再利用します"))
    parser.add_argument("--gpu-target", default=GPU, help=tr("GPU の種類。確認済みは {0}（RX 9070 系）のみ。例 gfx1100", GPU))
    parser.add_argument("--accept-license", action="store_true", help=tr("規約の全文を確認して同意済みの場合に指定"))
    parser.add_argument("--skip-gpu-check", action="store_true", help=tr("GPU を使わずに導入と照合だけを行う"))
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit(tr("この手順は Windows 専用です"))
    if not args.gpu_target.startswith("gfx") or not args.gpu_target.isalnum():
        parser.error(tr("--gpu-target は gfx1201 の形式で指定してください"))
    ACE.mkdir(parents=True, exist_ok=True)
    accept(args.accept_license)
    command_line()
    python = python_environment(args.gpu_target)
    weights(args.models)
    for name in ("config", "songs", "triton"):
        (ACE / name).mkdir(exist_ok=True)
    subprocess.run([str(python), "-I", "-c", CHECK, str(ACE), ACE_VERSION,
                    tr("ACE Music {0} が必要です。ace/environment.json を退避して再実行してください", ACE_VERSION),
                    tr("GPU を利用できません。AMD のドライバーと --gpu-target を確認してください"),
                    tr("GPU の計算結果が一致しません"), *([] if args.skip_gpu_check else ["--gpu"])],
                   check=True, cwd=ACE, env={**os.environ, **OFFLINE, **ace_env(ACE)})
    atomic(CONFIG, dict(version=ACE_VERSION, code_rev=COMMIT, weights_rev=WEIGHTS["revision"],
                        models=str(ACE / "models")))
    print(tr("ACE Music の導入が完了しました　") + str(ACE))


if __name__ == "__main__":
    main()
