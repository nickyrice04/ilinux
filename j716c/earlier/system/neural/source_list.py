"""Record the transitive CLI .lean inputs. Confirm identity using the local public tree."""
from pathlib import Path
import hashlib,json,re,subprocess
V=Path(__file__).resolve().parents[2]/'ane/upstream/vane'
REF='f5eba5db076ec58986250dabe2fd2e606942c3b6'
def records():
    order={}
    candidates=set()
    def visit(mod):
        if not re.fullmatch(r'(Main|Vane(\.[a-zA-Z_][a-zA-Z_0-9]*)*)',mod):raise ValueError(mod)
        key=mod.replace('.','/')+'.lean'
        if key in order:return
        if key in candidates:raise ValueError('cycle')
        candidates.add(key)
        data=(V/key).read_bytes()
        pinned=subprocess.run(['git','--no-lazy-fetch','show',REF+':'+key],check=True,
                              cwd=V,capture_output=True,timeout=2).stdout
        if data!=pinned:raise ValueError('unmatched source')
        for m in re.finditer(r'^(?:(?:public|private|meta) )*import (?:all )?([^\s]+)',data.decode(),re.M):
            visit(m[1])
        order[key]=hashlib.sha256(data).hexdigest()
    visit('Main')
    return order
if __name__=='__main__':print(json.dumps(records(),indent=1))
