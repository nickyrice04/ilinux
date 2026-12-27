"""Capture the static part of single-token decoding with unchanged MLX primitives."""
from pathlib import Path
import sys,hashlib,time
import mlx.core as mx
from capture import bind
from verified import LAB,require

def enable():
    file=LAB/'tape/eye_tape.so'
    source=Path(__file__).resolve().parents[1]/'tape/config.cpp'
    for p,ln in zip([file,source],(file.parent/'candidate.sha256').read_text().splitlines(),strict=True):
        require(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==ln.split()[0],'helper checksum')
    sys.path.insert(0,str(file.parent))
    import eye_tape
    require(Path(eye_tape.__file__).resolve()==file,'unknown extension')
    eye_tape.capture()
    import os
    if os.environ.get("EYE_FUSION")=="1":mx.enable_compile()
    return hashlib.sha256(file.read_bytes()).hexdigest()

def validate(net,mode,emit):
    import numpy as np
    from replay import cool,prompts
    prompt=prompts(128,1,248320)[0]
    control=[]
    for i,route in enumerate((False,True,True,False)):
        cool(mode,5)
        net.reset()
        net.captured=route
        mx.eval(net.forward([prompt[:-12]]))
        for j,k in enumerate(prompt[-12:]):
            t=time.perf_counter()
            y=net.forward([[k]])
            scores=np.asarray(y.astype(mx.float32)).copy()
            ms=1000*(time.perf_counter()-t)
            require(scores.shape==(1,248320) and np.isfinite(scores).all(),'invalid logits')
            if i==0:control.append(scores)
            same=np.array_equal(control[j],scores)
            emit(protocol='decode-trace',order=i,route=route,step=j,ms=round(ms,3),
                 traces=len(net.traces),same=same,top=bool(np.argmax(control[j])==np.argmax(scores)))
            require(same,'change in logits')
    require(len(net.traces)==40,'did not replay one graph per layer')
