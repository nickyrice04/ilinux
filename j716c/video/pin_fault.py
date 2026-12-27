"""Records checksums of everything live-fault uses. Rerun after any reviewed change."""
import hashlib,json
from pathlib import Path
H=Path(__file__).resolve().parent; f=['fault_bind.py','browser_lab.py','browser_probe.py','mpv_lab.py','live_decode.py','install/chromium-video.so','install/chromium-zygote','install/mpv.conf','install/mpv','va/v4l2_request_drv_video.so','va/eyelinux_drv_video.so','fakedec.c','mpv-pictures.json','fw/avd-fw-v5-t2.bin','browser-pictures.json',*sorted(f'{d}/{p.name}' for d in('clips','faults') for p in (H/d).iterdir())]
(H/'pins-fault.json').write_text(json.dumps(dict(files={x:hashlib.sha256((H/x).read_bytes()).hexdigest() for x in f}),indent=0)+'\n'); print(len(f))
