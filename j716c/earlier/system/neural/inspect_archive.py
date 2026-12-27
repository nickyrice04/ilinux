"""Read public archive in the CPU lab. Fail on a bad checksum before listing."""
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'lab'))
from runner import init,need,Monitor,Job,lease,execute
tar=HERE.parents[1]/'ane/dl/lean/lean-4.35.0-linux_aarch64.tar.zst'
if __name__=='__main__':
    need(sys.argv[1:]==['--check'],'Use --check')
    init()
    with lease():
        m=Monitor()
        info=execute(m,[Job(HERE/'inspect_guest.py',{},1024,30,16,((tar,'/opt/lean.tar.zst'),))],work=18,tail=0)
        print(json.dumps(info,indent=2))
