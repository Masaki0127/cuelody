"""Generate the new editor's test data without opening any user archive."""
from pathlib import Path
import sys,tempfile
import numpy as np
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/"engine"))
import mmake,mm_render

def create(dest):
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        m=mmake.base("V2 Studio",43.2,200,mode="arrangement")
        m.update(tracks=[dict(id="t",name="Piano",kind="audio"),dict(id="drums",name="ドラム",kind="drums")],
                 plan=dict(prompt="Solo piano"))
        (folder/"tokens").mkdir()
        (folder/"tokens/test.json").write_bytes(mmake.encode(dict(rate=25,codes=list(range(1080)))))
        x=np.arange(round(43.2*48000))/48000
        y=np.sin(2*np.pi*322*x)*.12
        mm_render.write(folder/"audio/stem.wav",np.stack([y,y],axis=1))
        mm_render.write(folder/"drums/kick.wav",np.stack([y[:2400],y[:2400]],axis=1))
        m["assets"]=[dict(id="test",wav="audio/stem.wav",tokens="tokens/test.json",duration=43.2,
                          score="M:4/4\nL:1/16\nQ:1/4=200\nK:C\nV: Ins\n"+"E16|"*36),
                     dict(id="kick",wav="drums/kick.wav",duration=.05)]
        cues=["","Introduce a quiet high motif.","Build to a bright peak.","Let the bass fade away.",""]
        for i,(a,b) in enumerate(zip([0,7.2,14.4,21.6,31.2],[7.2,14.4,21.6,31.2,43.2])):
            m["sections"].append(dict(id=str(i),name="Part "+str(i+1),start=a,end=b,cue=cues[i]))
            for take in ("ABC" if i==4 else "A"):
                common=dict(track="t",start=a,end=b,active=take=="A")
                if i==4:common.update(takeGroup="group",take=take)
                m["clips"].append(dict(common,id=f"clip{i}{take}",asset="test",**{"in":a,"out":b}))
                m["prompts"].append(dict(common,id=f"prompt{i}{take}",ar="Keys "+take,dit="Tone "+take,lockAr=take=="B",lockDit=False))
                if i==2:m["prompts"][-1]["cue"]="Double the motif in octaves."
        mm_render.render(m,folder)
        mmake.save(m,folder,dest)
if __name__=="__main__":create(sys.argv[1])
