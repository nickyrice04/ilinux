#!/usr/bin/python3 -IB
"""Select only a matched plan and real-artifact sandbox rehearsal for the current ktrial sources."""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
KERNEL=HERE.parent/'kernel'
sys.path.insert(0,str(KERNEL))
from ktrial import cli,engine

SLOTS=(('eye58d','guarded'),('eye71','guarded'),('eye71','plain'),
       ('eye79','guarded'),('eye79','plain'),('eye84','guarded-legacy'))
STATES=['clean','staged','staged','staged','armed','trial-running','consumed','clean']
STEPS=['gates (install)','install','install again (idempotent)','power on: default','arm',
       'power on: trial','power on: back to default','rollback']


def need(ok,what):
    if not ok:raise ValueError(what)


def regular(p):
    need(p.resolve()==p and p.is_file() and p.stat().st_size<=4<<20,'unexpected file: '+p.name)
    return p.read_bytes()


def read(p):
    return json.loads(regular(p))


def validate(plan,receipt,slot,policy,tool,bundle_hash):
    need((slot,policy) in SLOTS,'unsupported policy')
    engine.check_plan(plan)
    need(plan['tool_sha256']==tool and plan['slot']=='aurora/'+slot and plan['policy']==policy,'stale plan')
    need(plan.get('experimental',False) is (slot=='eye84'),'wrong experimental status')
    source=KERNEL/'bundles'/slot
    need(plan['bundle']['dir']==str(source) and plan['bundle']['bundle_json_sha256']==bundle_hash,
         'different bundle')
    need(receipt['world']=='real' and receipt['plan']==plan['id'] and
         receipt['policy']==policy and receipt['ok'] is True,'mismatched rehearsal')
    need(receipt['efi_restored_exactly'] is True and receipt['root_restored_exactly_except_journal'] is True,
         'incomplete rollback')
    need([r['state'] for r in receipt['steps']]==STATES and
         [r['step'] for r in receipt['steps']]==STEPS,'incomplete state transitions')
    checks=receipt['verify_boot']
    need(checks['verdict'].startswith('PLANNED:') and len(checks['rows'])>=5 and
         checks['rows'][0]==['kernel release',True,plan['release']] and
         all(row[1] is True for row in checks['rows']),'incomplete trial verification')


def find(slot,policy,tool=None,root=None):
    tool=tool or cli.tool_digest()
    need((slot,policy) in SLOTS and len(tool)==64 and all(c in '0123456789abcdef' for c in tool),
         'trial identity')
    source=KERNEL/'bundles'/slot
    bundle_hash=hashlib.sha256(regular(source/'bundle.json')).hexdigest()
    # The CLI's tag identifies a bundle, policy and slot. Two different tool
    # generations can therefore share a tag but must not share a rehearsal.
    revision=HERE/'validated'/tool
    roots=[root] if root else [revision if revision.exists() else KERNEL]
    matches=[]
    for base in roots:
        for path in sorted((base/'plans').glob('*.json')):
            data=read(path)
            if (data['slot'],data['policy'],data['tool_sha256'])!=('aurora/'+slot,policy,tool):
                continue
            stem=data['tag']+'-'+policy
            need(path.name==stem+'.json','noncanonical filename')
            prefix='dry-run-'+stem+'-real'
            candidates=[base/'evidence'/(prefix+suffix+'.json') for suffix in ('','-'+data['id'][:12])]
            available=[p for p in candidates if p.exists()]
            need(len(available)==1,'one unambiguous rehearsal required')
            rp=available[0]
            receipt=read(rp)
            validate(data,receipt,slot,policy,tool,bundle_hash)
            matches.append((path,data,rp,receipt))
    need(len(matches)==1,'one rehearsal with the current ktrial digest required for '+slot+' '+policy)
    return matches[0]
