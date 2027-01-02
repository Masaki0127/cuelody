"""Verify the actual Editor output, including the intermediate masters retained by each take."""
from pathlib import Path
import hashlib
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "engine"))
import mmake
import mm_render as render
import mm_takes as takes


def verify(source, saved, reference, start, end, methods, seed, offset):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        original = mmake.open_project(source, root / "source")
        model = mmake.open_project(saved, root / "saved")
        events = model["history"][len(original["history"]):]
        assert len(events) == len(methods)
        assets = {a["id"]: a for a in model["assets"]}
        passage = takes.style_source(reference, root / "style")[0]
        first = max(0, min(round((offset - passage["start"]) * 25), len(passage["codes"]) - 1))
        sample = passage["codes"][first:first+500]
        expected = hashlib.sha256(np.asarray(sample, "<i4").tobytes()).hexdigest()
        before = render.read(root / "source" / original["master"])
        a, b = render.frame(start), render.frame(end)
        for i, (row, method) in enumerate(zip(events, methods)):
            assert row["action"] == "regenerate" and row.get("strategy", row["method"]) == method
            assert (row["start"], row["end"], row["seed"]) == (start, end, seed)
            if method in takes.COVERS:
                assert row["arGenerated"] == round(start * 25) + round((end-start) * 25)
                assert row["keepScore"] and "arContextTokens" not in row
            if method in takes.STYLED:
                assert row["styleTokens"] == len(sample) and row["styleHash"] == expected
                assert abs(row["styleStart"] - passage["start"] - first/25) < .00001
            else:
                assert "styleHash" not in row
            if method == "dit":
                assert row["tokenHash"] == events[i-1]["tokenHash"]
            following = events[i+1] if i+1 < len(events) else None
            wav = assets[following["sourceMaster"]]["wav"] if following else model["master"]
            after = render.read(root / "saved" / wav)
            assert before.shape == after.shape
            assert np.array_equal(before[:a], after[:a]) and np.array_equal(before[b:], after[b:])
            assert not np.array_equal(before[a:b], after[a:b])
            before = after
            print("VERIFIED", row["take"], method, start, end, "outside unchanged")


if __name__ == "__main__":
    source, saved, reference, start, end, *methods = sys.argv[1:]
    verify(Path(source), Path(saved), Path(reference), float(start), float(end), methods, 3301, 2)
