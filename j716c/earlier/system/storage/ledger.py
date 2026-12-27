#!/usr/bin/python3 -IBS
"""Estimate what one full installation check hashes, from installed manifests only.

Reads three manifests and evidence/hash.json. Opens none of the listed files. The number of
passes comes from reading the checks and is confirmed by tests/test_once.py on a
synthetic home. Smaller checks (about 0.5 GB or less) are not itemized.
"""
import json,sys
from pathlib import Path
SHARE=Path.home()/'.local/share';HERE=Path(__file__).resolve().parent
def load(name):return json.loads((SHARE/name).read_bytes())
def main():
    dsh=[row[3] for row in load('eyelinux/parity-dsh/files.json').values()]
    kit=[row[1] for row in load('eyelinux/godot-dotnet-4.6.3-sdk-10.0.405/contents.json')['files'].values()]
    templates=[row[1] for row in load('eyelinux-godot-tools/templates.json')['files'].values()]
    cost=json.loads((HERE/'evidence/hash.json').read_bytes())['8 MiB file, ns per byte']['current']
    sets={'DSH and Qwen4 runtime':(dsh,dict(now=3,A=2,B=1)),
          'Godot C# kit':(kit,dict(now=1,A=1,B=1)),
          'Godot export templates':(templates,dict(now=1,A=1,B=1))}
    out=dict(sets={k:dict(files=len(v),bytes=sum(v),passes=p) for k,(v,p) in sets.items()})
    out['hashed_bytes']={v:sum(sum(s)*p[v] for s,p in sets.values()) for v in ('now','A','B')}
    out['first_check_after_reboot_if_volume_renumbered']=dict(B=out['hashed_bytes']['A'])
    out['estimated_cpu_s_saved_from_byte_cost']={v:[round((out['hashed_bytes']['now']-out['hashed_bytes'][v])*cost[k]*1e-9,2)
        for k in ('low','median','high')] for v in ('A','B')}
    print(json.dumps(out,indent=1))
if __name__=='__main__':sys.exit(main())
