"""Inspect the three new-song input forms locally without creating a job."""
from i18n import tr
import json
from pathlib import Path
import re

import api
import composition
import mm_plan
import song_form


def examples():
    """Explicitly requested legacy examples include confirmed AR and DiT."""
    path = Path(__file__).with_name("COMPOSITION-V1.md")
    blocks = re.findall(r"^```json\n(.*?)\n```", path.read_text("utf8"), re.M | re.S)
    values = [json.loads(block)["options"] for block in blocks]
    by_mode = {o["composition_mode"]: o for o in values}
    if len(values) != len(by_mode) or set(by_mode) != set(composition.MODES) - {"auto"}:
        raise ValueError(tr("作曲スキルの3方式の入力例を確認してください"))
    return by_mode


def _document(data):
    if not isinstance(data, dict):
        raise ValueError(tr("options または submit_job の引数を JSON オブジェクトで指定してください"))
    if "options" not in data:
        return "music", data
    if set(data) - {"mode", "options", "workspace_dir", "request_id"}:
        raise ValueError(tr("作曲条件は options の中にまとめてください"))
    if data.get("mode", "music") != "music" or not isinstance(data["options"], dict):
        raise ValueError(tr("新曲用の mode と options を確認してください"))
    return "music", data["options"]


def _check_shape(raw, mode):
    """Catch silently ignored or misplaced fields in the skill input."""
    if raw.get("author", "ace") != "ace":
        raise ValueError(tr("author は省略するか ace を指定してください"))
    if mode == "standard":
        if {"structure", "instruments", "drum_mode"} & raw.keys():
            raise ValueError(tr("standard では区間・楽器別の項目を省いてください"))
        plan = raw.get("plan", {})
        if set(plan) - ((composition.META_FIELDS | {"harmony"}) - {"drum_ar", "drum_dit"}):
            raise ValueError(tr("plan の項目を確認してください"))
        for key, value in plan.items():
            if key == "checks":
                composition._checks(value)
            elif key != "loop":
                song_form.one_line(value, 2048, key)
    for i, row in enumerate(raw.get("structure", [])):
        if mode == "continuous" and "parts" in row:
            raise ValueError(tr("structure[{0}].parts は arrangement で指定してください", i))
        for name, part in row.get("parts", {}).items():
            if part.get("rest") and set(part) != {"rest"}:
                raise ValueError(tr("structure[{0}].parts[{1}] は休止なので rest のみ指定してください", i, name))
    for i, track in enumerate(raw.get("instruments", [])):
        if isinstance(track, dict) and set(track) - {"name", "cue", "score"}:
            raise ValueError(tr("instruments[{0}] には name、cue、score を指定できます", i))
    for i, item in enumerate(raw.get("instructions", [])):
        if type(item["section"]) is not int:
            raise ValueError(tr("instructions[{0}].section は0始まりの整数です", i))


def _form(rows):
    result = []
    for i, row in enumerate(rows):
        item = {k: row[k] for k in ("name", "bars", "cue", "variation_of", "harmony", "drums") if row.get(k)}
        item.update(section=i, start_bar=row["start_bar"], start_seconds=row["start"],
                    alpha=row["alpha"], lead_bars=row["lead_bars"])
        if "parts" in row:
            item["parts"] = {name: {k: part[k] for k in ("cue", "rest", "alpha", "lead_bars") if k in part}
                             for name, part in row["parts"].items()}
        result.append(item)
    return result


def preview(workspace_dir, data, *, require_ready=False):
    """Return the global brief, ordered sections and the exact cells the planner would fill."""
    job_mode, raw = _document(data)
    if "design" in raw:
        if "options" in data and "request_id" in data:
            import composition_contract
            composition_contract.validate(data, preview=False)
            if api.workspace(data["workspace_dir"]) != Path(workspace_dir).resolve():
                raise ValueError(tr("workspace_dir をコマンドの実行フォルダーに揃えてください"))
        return api.preview_design(workspace_dir, job_mode, raw)
    if raw.get("score_only") or "score_file" in raw or "score" in raw:
        raise ValueError(tr("この確認は通常の新曲用です。楽譜の入力は SONG-FORM.md を参照してください"))
    o = api.prepare_submission(workspace_dir, job_mode, raw)["options"]
    mode = o["composition_mode"]
    plan = o.get("plan", {})
    if "score" in o or plan.get("quotation"):
        raise ValueError(tr("楽譜・素材引用は専用の手順を使ってください。SONG-FORM.md を参照してください"))
    cells = mm_plan.cells(o)
    _check_shape(raw, mode)
    missing = []
    if raw.get("composition_mode", "auto") == "auto":
        missing.append("composition_mode")
    if mode != "standard" and "structure" not in raw:
        missing.append("structure")
    if mode == "arrangement" and "instruments" not in raw:
        missing.append("instruments")
    targets = []
    for cell in cells:
        i, name = cell["section"], cell["instrument"]
        base = "" if mode == "standard" else f"structure[{i}]."
        if i < 0:
            base = "plan.drum_"
        elif mode == "arrangement":
            base += f"parts[{json.dumps(name, ensure_ascii=False)}]."
        target = dict(section=i, instrument=name)
        for role in ("ar", "dit"):
            if not cell.get(role):
                missing.append(base + role)
            else:
                target[role] = cell[role]
            if cell["lock" + role.title()]:
                target["lock" + role.title()] = True
        targets.append(target)
    if require_ready and missing:
        raise ValueError(tr("スキルの未指定項目　") + "、".join(missing))
    tracks = [dict(name=t["name"], cue=t["cue"]) for t in plan.get("tracks", [])]
    return dict(composition_mode=mode, prompt=o["prompt"], bpm=o.get("bpm"),
                meter=o.get("meter", "4/4"), keyscale=o.get("keyscale"),
                duration=o.get("duration", 30), ending_mode=o["ending_mode"],
                plan={k: plan[k] for k in ("theme", "harmony", "ending", "loop") if k in plan},
                instruments=tracks if mode == "arrangement" else [],
                structure=_form(o.get("structure", [])), targets=targets,
                missing=missing, ready=not missing)
