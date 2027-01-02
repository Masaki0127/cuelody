"""Cuelody のエンジンを配置し、Claude Code と Codex に登録します。setup.py から呼ばれます。"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tomllib

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))  # -I leaves the script's folder out of the search path.
from i18n import LANGUAGES, Parser, tr
from mm_util import atomic, default_settings, dumps, install_root, read_json, sha

ROOT = install_root()
HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME") or HOME / ".codex").resolve()
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude").resolve()
# Claude Code keeps user-wide MCP servers here. This file is only read; the claude command changes it.
CLAUDE_CONFIG = (CLAUDE if os.environ.get("CLAUDE_CONFIG_DIR") else HOME) / ".claude.json"
AGENTS = {"claude": "Claude Code", "codex": "Codex"}
SKILLS = ("cuelody-compose", "cuelody-edit")
START, END = "# BEGIN cuelody", "# END cuelody"


def record():
    path = ROOT / "registration.json"
    return read_json(path) if path.is_file() else {"launcher": {}, "agents": {}}


def server():
    return [str(ROOT / "env/Scripts/python.exe"), "-I", "-X", "utf8", str(ROOT / "app/cuelody.py"), "mcp"]


def say(*parts):
    print(*parts, flush=True)


# ---- engine files

def install_app():
    """Copy the engine. Running it from the installed copy only repairs the registration."""
    from composition_contract import ASSETS, DOCS
    app = ROOT / "app"
    for folder in (app, ROOT / "state", ROOT / "logs"):
        folder.mkdir(parents=True, exist_ok=True)
    files = {p.name: p for p in SRC.iterdir()
             if p.suffix in (".py", ".md", ".cs", ".lock", ".json") and not p.name.startswith("test_")
             and p.name != "manager-packages.json"}
    files.update({f"locales/{lang}.json": SRC / "locales" / f"{lang}.json" for lang in LANGUAGES if lang != "ja"})
    files.update({f"composition-if-v2/{name}": DOCS / name for name in ASSETS})
    files.update({f"skills/{name}/SKILL.md": SRC / "skills" / name / "SKILL.md" for name in SKILLS})
    missing = [str(p) for p in files.values() if not p.is_file()]
    if missing:
        raise SystemExit(tr("配布ファイルが足りません　") + "、".join(missing))
    if SRC != app:
        for name, path in files.items():
            target = app / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file() or sha(target) != sha(path):
                atomic(target, path.read_bytes())
        for old in app.glob("*.py"):
            if old.name not in files:
                old.unlink()
    packages = [dict(name=p.metadata["Name"], version=p.version,
                     license=p.metadata.get("License-Expression") or (p.metadata.get("License") or "").split("\n")[0][:160],
                     url=f"https://pypi.org/project/{p.metadata['Name']}/{p.version}/")
                for p in importlib.metadata.distributions()]
    atomic(app / "manager-packages.json", dumps(sorted(packages, key=lambda p: p["name"].lower()), indent=2))
    settings = ROOT / "settings.json"
    if not settings.exists():
        atomic(settings, dumps(default_settings(ROOT), indent=2))


def command(known):
    """Build the cuelody command. An unrelated file with the same name is never replaced."""
    exe = HOME / ".local/bin/cuelody.exe"
    source = ROOT / "app/launcher.cs"
    if exe.exists() and sha(exe) != known.get("hash"):
        raise SystemExit(tr("同じ名前の別のコマンドがあります。確認してから再実行してください　{0}", exe))
    if exe.exists() and known.get("source") == sha(source):
        return known
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    fresh = exe.with_name("cuelody.new.exe")
    try:
        subprocess.run([str(compiler), "/nologo", "/codepage:65001", "/target:exe", "/optimize+", "/out:" + str(fresh), str(source)],
                       check=True, cwd=ROOT)
        os.replace(fresh, exe)
    finally:
        fresh.unlink(missing_ok=True)
    return dict(path=str(exe), hash=sha(exe), source=sha(source))


# ---- skills

def add_skills(base, known):
    """Return the hashes of our files. A skill that someone else wrote or edited stays as it is."""
    result = {}
    for name in SKILLS:
        path, source = base / name / "SKILL.md", ROOT / "app/skills" / name / "SKILL.md"
        new = sha(source)
        if path.exists() and sha(path) not in (known.get(str(path)), new):
            say(tr("変更済みのスキルをそのまま残しました。更新する場合は移動または削除して再実行してください"), path)
            if str(path) in known:
                result[str(path)] = known[str(path)]
            continue
        if not path.exists() or sha(path) != new:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic(path, source.read_bytes())
        result[str(path)] = new
    return result


def remove_skills(known):
    for name, expected in known.items():
        path = Path(name)
        if not path.is_file():
            continue
        if sha(path) != expected:
            say(tr("変更済みのスキルをそのまま残しました"), path)
            continue
        path.unlink()
        if not any(path.parent.iterdir()):
            path.parent.rmdir()


# ---- MCP registration

def codex_block():
    return "\n".join([START, "[mcp_servers.cuelody]", "command = " + json.dumps(server()[0], ensure_ascii=False),
                      "args = " + json.dumps(server()[1:], ensure_ascii=False),
                      "cwd = " + json.dumps(str(ROOT), ensure_ascii=False),
                      "startup_timeout_sec = 30", "tool_timeout_sec = 60", END, ""])


def codex(known, remove=False):
    """Own one marked block in config.toml and leave every other byte alone."""
    path = CODEX / "config.toml"
    before = path.read_bytes() if path.exists() else b""
    text, old = before.decode("utf8"), known.get("block")
    if old and (known["config"] != str(path) or old not in text):
        raise SystemExit(tr("Codex の登録が手動で変更されています。cuelody の項目を確認してください　{0}", known['config']))
    if not old and ("cuelody" in tomllib.loads(text.lstrip("\ufeff")).get("mcp_servers", {}) or START in text):
        raise SystemExit(tr("Codex に cuelody という別の登録があります　{0}", path))
    block, prefix = codex_block(), known.get("prefix", "")
    if old:
        after = text.replace(old, "" if remove else block, 1)
        original = after.removesuffix(prefix).encode()
        if remove and prefix and hashlib.sha256(original).hexdigest() == known["original"]:
            after = original.decode()
    else:
        prefix = "\n" if text and not text.endswith("\n") else ""
        after = text + prefix + block
    tomllib.loads(after.lstrip("\ufeff"))
    if after != text:
        if before:
            keep = ROOT / "backups" / time.strftime("codex-config-%Y%m%d-%H%M%S.toml")
            keep.parent.mkdir(parents=True, exist_ok=True)
            atomic(keep, before)
        if (path.read_bytes() if path.exists() else b"") != before:
            raise SystemExit(tr("Codex の設定が編集中です。もう一度実行してください"))
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic(path, after)
    return dict(config=str(path), block=block, prefix=prefix,
                original=known.get("original", hashlib.sha256(before).hexdigest()))


def claude(known, remove=False):
    """Use Claude Code's own command for its user-wide MCP list."""
    entry = read_json(CLAUDE_CONFIG).get("mcpServers", {}).get("cuelody") if CLAUDE_CONFIG.is_file() else None
    current = [entry.get("command"), *entry.get("args", [])] if entry else None
    if current and current != known.get("server"):
        raise SystemExit(tr("Claude Code に cuelody という別の登録があります。claude mcp get cuelody で確認してください"))
    wanted = None if remove else server()
    if current != wanted:
        exe = shutil.which("claude")
        if not exe:
            raise SystemExit(tr("claude コマンドが見つかりません。Claude Code の CLI を導入してから再実行してください"))
        steps = [[exe, "mcp", "remove", "--scope", "user", "cuelody"]] if current else []
        if wanted:
            steps.append([exe, "mcp", "add", "--scope", "user", "--transport", "stdio", "cuelody", "--", *wanted])
        for step in steps:
            subprocess.run(step, check=True, cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    return dict(server=wanted)


REGISTER = {"claude": (claude, lambda: CLAUDE / "skills"), "codex": (codex, lambda: HOME / ".agents/skills")}


def detected():
    found = []
    if shutil.which("claude"):
        found.append("claude")
    elif CLAUDE.is_dir():
        say(tr("Claude Code の設定はありますが、claude コマンドが見つからないため登録しません"))
    if shutil.which("codex") or CODEX.is_dir():
        found.append("codex")
    return found


def setup(agents=None):
    known = record()
    chosen = [*dict.fromkeys([*known["agents"], *detected()])] if agents is None else agents
    install_app()
    state = dict(launcher=command(known["launcher"]), agents=dict(known["agents"]))
    path = ROOT / "registration.json"
    atomic(path, dumps(state, indent=2))
    for name in chosen:
        register, skills = REGISTER[name]
        before = known["agents"].get(name, {})
        state["agents"][name] = dict(mcp=register(before.get("mcp", {})),
                                     skills=add_skills(skills(), before.get("skills", {})))
        atomic(path, dumps(state, indent=2))
        say(tr("登録しました"), AGENTS[name])
    if not chosen:
        say(tr("Claude Code と Codex には登録していません。cuelody コマンドと Editor は使えます"))
    exe = Path(state["launcher"]["path"])
    say(tr("コマンド"), exe)
    if str(exe.parent).lower() not in os.environ.get("PATH", "").lower().split(os.pathsep):
        say(tr("このフォルダーは PATH にありません。cuelody だけで呼び出すには追加してください"), exe.parent)


def unregister(agents=None):
    state = record()
    for name in [n for n in state["agents"] if agents is None or n in agents]:
        known = state["agents"][name]
        REGISTER[name][0](known["mcp"], remove=True)
        remove_skills(known["skills"])
        del state["agents"][name]
        atomic(ROOT / "registration.json", dumps(state, indent=2))
        say(tr("登録を外しました"), AGENTS[name])
    if agents is None:
        exe = Path(state["launcher"].get("path", ""))
        if exe.is_file() and sha(exe) == state["launcher"]["hash"]:
            exe.unlink()
        (ROOT / "registration.json").unlink(missing_ok=True)


def arguments():
    """setup.py reads the same options before it downloads anything."""
    parser = Parser(description=tr("Cuelody の基本環境を導入し、Claude Code と Codex に登録します。"))
    parser.add_argument("--agents", nargs="+", choices=("auto", "none", *AGENTS), default=["auto"],
                        help=tr("登録先。auto（既定）はこの PC で見つかったもの、none は登録なし"))
    parser.add_argument("--unregister", action="store_true", help=tr("登録を外す。曲、設定、ACE Music は残ります"))
    args = parser.parse_args()
    if len(args.agents) > 1 and {"auto", "none"} & set(args.agents):
        parser.error(tr("auto と none は単独で指定してください"))
    return args


def main():
    args = arguments()
    agents = {"auto": None, "none": []}.get(args.agents[0], args.agents)
    (unregister if args.unregister else setup)(agents)


if __name__ == "__main__":
    main()
