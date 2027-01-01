"""Offline ACE test fixture. This module is never imported by the service."""
import json
from pathlib import Path
import uuid
import numpy as np
import mmake

def fixture(output, request, base=None):
    sid = uuid.uuid4().hex
    attempt = uuid.uuid4().hex
    folder = Path(base or Path(output).parent)/"versions"/sid
    folder.mkdir(parents=True)
    samples = round(mmake.wav_info(output)["duration"]*48000)
    cp = f"compute-{attempt}.npz"
    session = dict(id=sid,status="complete",attempt=attempt,samples=samples,checkpoint=cp)
    (folder/"session.json").write_text(json.dumps(session),"utf8")
    tokens = [request.get("seed",0)%32768]*max(1,round(samples/1920))
    opts = dict(caption=request["prompt"],seed=request["seed"])
    cond = dict(caption=request.get("plan_caption",request["prompt"]),bpm=request.get("bpm",120))
    state = dict(condition=cond,music_tokens=tokens,music_id_range=[40000,72767],ids=[40000+t for t in tokens])
    doc = dict(id=sid,attempt=attempt,committed=samples,state=state,options=opts)
    np.savez(folder/cp,metadata=json.dumps(doc))
    return dict(session_dir=str(folder),session_id=sid)
