"""Records checksums of everything live-decode uses, and the software decoder's picture checksums. Rerun after any reviewed change."""
import hashlib,json,subprocess as sp
from pathlib import Path
H=Path(__file__).resolve().parent; import re
src=(H/'live_decode.py').read_text(); C=H/'clips'; F=H/'upstream/fate'; G=H.parent.parent/'system/followup/avdframes/fixtures'
sets=re.findall(r"\('([\w-]+)',([CFG])/'([^']+)','(\w+)'(?:,(True|False))?\)",src); base=dict(C=C,F=F,G=G); refs={}; n={}
for name,b,f,codec,deep in sets:
    fmt='yuv420p10le' if deep=='True' else 'yuv420p'
    o=sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(base[b]/f),'-an','-fps_mode','passthrough','-frames:v','60','-vf','format='+fmt,'-f','framemd5','-'],check=True,capture_output=True,text=True).stdout
    refs[name]=[l.split()[-1] for l in o.splitlines() if l[0]!='#']; n[name]=len(refs[name]); print(name,n[name])
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files=['live_bind.py','browser_probe.py','bufshim.so','va/v4l2_request_drv_video.so','fw/avd-fw-v5-t2.bin',*sorted('clips/'+p.name for p in C.iterdir())]
(H/'pins.json').write_text(json.dumps({'files':{f:h(H/f) for f in files},'live_bind.py':h(H/'live_bind.py'),'fw/avd-fw-v5-t2.bin':h(H/'fw/avd-fw-v5-t2.bin'),'refs':refs,'ref_frames':n},indent=0)+'\n')
