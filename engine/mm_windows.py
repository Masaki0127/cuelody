"""Plan ACE audio windows in absolute 25 Hz coordinates (including any prefix)."""
from i18n import tr
from math import ceil

CONTEXT = 256
CAPACITY = 768
REDO = 16


def windows(total, schedule, resume=0):
    if type(resume) is not int or not 0 <= resume < total:
        raise ValueError(tr("音声化を再開する位置が不正です"))
    if not schedule or schedule[0]["index"] != 0:
        raise ValueError(tr("音声化の開始位置が不正です"))
    for i, row in enumerate(schedule):
        start = row["index"]
        end = schedule[i+1]["index"] if i+1 < len(schedule) else total
        if not (type(start) is int and type(end) is int and 0 <= start < end <= total
                and isinstance(row.get("dit"), str) and row["dit"].strip()):
            raise ValueError(tr("音声化の区間または指示が不正です"))
        if end <= resume:
            continue
        start = max(start, resume)
        # The first window can have more space than all later ones.
        remaining = end - start
        capacity = CAPACITY - min(start, CONTEXT)
        count = 1 + ceil(max(0, remaining - capacity) / (CAPACITY - CONTEXT))
        while start < end:
            overlap = min(start, CONTEXT)
            length = max(ceil((end - start) / count), end - start - (count-1)*(CAPACITY-CONTEXT))
            stop = start + length
            yield dict(start=start-overlap, end=stop, overlap=overlap, redo=0 if start==resume else min(overlap, REDO),
                       final=stop==total, dit=row["dit"])
            start = stop
            count -= 1
