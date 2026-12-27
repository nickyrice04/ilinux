#!/usr/bin/python3 -IB
"""Reproduce the one local patch from the pinned, reviewed three-way merge."""
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from sources import ALLOWED,BASE,DATA,HERE,SERIES,blob,check,diff,save
from tree import PATCH,sha

LEDGER='3b4d27e3d11a4d6d91fbe8e63c0c566303a0776d5dbedbbb0edb37450168f2a0'
TEST='drivers/pci/controller/pcie-apple-test.c'
INSERTIONS=(b'apple_pcie_t8103_s2r_noirq_match_test',b'apple_pcie_adopted_link_up_test',
            b'apple_pcie_is_t6050_n1_control_test')
MARKERS=[b'<<<<<<< release79\n',b'||||||| parent\n',b'=======\n',b'>>>>>>> upstream\n']


def union(data):
    # Two add/add conflicts in KUnit only. The parent contributes no text
    # at either location. Keep existing test and case first in each group.
    blocks=data.split(MARKERS[0])
    check(len(blocks)==3,'two insertions expected')
    out=blocks[0]
    for i,part in enumerate(blocks[1:]):
        code,tail=part.split(MARKERS[3],1)
        a,b=code.split(MARKERS[1]+MARKERS[2])
        header=b'static void ' if i==0 else b'\tKUNIT_CASE('
        check(a.startswith(header+INSERTIONS[0]) and b.startswith(header+INSERTIONS[1]) and
              header+INSERTIONS[2] in b and a.count(header)==1 and b.count(header)==2,
              'different test insertion')
        out+=a+b+tail
    check(all(out.count(h)==2 for h in INSERTIONS) and not any(x in out for x in MARKERS),
          'test or registration lost')
    return out


def payload(patch):
    # Context and line numbers differ on 79. Every actual removal and
    # addition, in order, must be exactly the one reviewed upstream.
    return [line for line in patch.splitlines(True)[2:] if line.startswith((b'-',b'+'))]


def data(key):
    b=(DATA/'blobs'/key).read_bytes()
    check(blob(b)==key,'changed input')
    return b


def build():
    src=DATA/'origins.json'
    check(sha(src)==LEDGER,'unknown merge inputs')
    rows=json.loads(src.read_bytes())
    check({r['path'] for r in rows}==ALLOWED and len(rows)==10,'file set')
    intro=[
        'Subject: [LOCAL 79] Apple T6050: gate idle PCIe links on J716c',
        '',
        'Experimental combination for offline build and validation only.',
        'Original changes, authorship and licensing remain with the upstream contributors.',
        'Review each commit and the branch comparison in the accompanying series record.',
        '',
        'Base: https://github.com/aurora-silicon/linux/commit/'+BASE,
    ]
    for pr,head in SERIES:
        intro.append('Source: https://github.com/aurora-silicon/linux/commit/'+head+' (PR '+str(pr)+')')
    intro.extend(['','Resolved two concurrent KUnit insertions by retaining all three tests.',
                  'No additional production edits. No change to the default boot path.','','---',''])
    pieces=['\n'.join(intro).encode()]
    for row in rows:
        path=row['path']
        base,old,new=[data(row[k]) for k in ('base','old','new')]
        if path==TEST:
            check('result' not in row,'different merge')
            result=union((DATA/'overlap'/path).read_bytes())
            row['result']=blob(result)
            save(DATA/'blobs'/row['result'],result)
        else:result=data(row['result'])
        up=diff(path,old,new)
        local=diff(path,base,result)
        check(payload(local)==payload(up) and payload(up),'changed code in '+path)
        branch=diff(path,old,base)
        inverse=diff(path,new,result)
        check(payload(branch)==payload(inverse),'lost changes from 79 '+path)
        check(result.endswith(b'\n') and b'\x00' not in result,'unexpected file format')
        pieces.append(('diff --git a/'+path+' b/'+path+'\n').encode()+local)
    return b''.join(pieces),(json.dumps(rows,indent=2)+'\n').encode()


def main():
    os.umask(0o077)
    patch,manifest=build()
    save(DATA/'port.json',manifest)
    save(PATCH,patch)
    for name,value in (('PATCH_SHA',patch),('INPUTS_SHA',manifest)):
        print(name,hashlib.sha256(value).hexdigest())


if __name__=='__main__':main()
