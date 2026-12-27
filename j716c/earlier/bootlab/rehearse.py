#!/usr/bin/python3 -IB
"""Generate matching plans and real-artifact dry runs in an unprivileged mount namespace."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import receipts as r
from receipts import HERE,KERNEL,need
from ktrial import cli

ENV={'PATH':'/usr/bin','HOME':str(Path.home()),'LC_ALL':'C'}
OUTPUT=HERE/'validated'


def run(folder,*args):
    # No live subcommands, device nodes, writable boot directories, host home
    # writes or writeable bundle. Both result directories start empty.
    need(args[0] in ('plan','dry-run') and '--live' not in args,'sandbox rehearsal only')
    cmd=['/usr/bin/nice','-n','19','/usr/bin/bwrap','--unshare-all','--die-with-parent',
         '--new-session','--cap-drop','ALL','--ro-bind','/','/','--dev','/dev','--proc','/proc',
         '--tmpfs','/tmp','--tmpfs',str(KERNEL/'rehearsal/tmp')]
    for name in ['plans','evidence']:
        cmd+=['--bind',str(folder/name),str(KERNEL/name)]
    cmd+=['--chdir',str(KERNEL),'--','/usr/bin/python3','-IB','ktrial.py',*args]
    sp.run(cmd,env=ENV,check=True,timeout=180,stdin=sp.DEVNULL)


def rehearse(folder,tool,slot,policy):
    need((slot,policy) in r.SLOTS,'unrecognized rehearsal')
    opts={'eye58d':['--allow-local'],'eye84':['--experimental']}.get(slot,[])
    need(tool==cli.tool_digest(),'ktrial changed')
    before=set((folder/'plans').glob('*.json'))
    run(folder,'plan','bundles/'+slot,'--policy',policy,*opts)
    created=set((folder/'plans').glob('*.json'))-before
    need(len(created)==1,'one new plan')
    path=created.pop()
    plan=r.read(path)
    need(path.name==plan['tag']+'-'+policy+'.json' and plan['slot']=='aurora/'+slot and
         plan['policy']==policy and plan['tool_sha256']==tool,'plan identity')
    run(folder,'dry-run','plans/'+path.name,'--world','real')
    r.find(slot,policy,tool,folder)
    need(cli.tool_digest()==tool,'ktrial changed during test')
    return dict(slot=slot,policy=policy,id=plan['id'])


def verify_current():
    tool=cli.tool_digest()
    folder=OUTPUT/tool
    data=r.read(folder/'report.json')
    need(data['tool']==tool and data['type']=='offline-only','unknown rehearsal')
    rows=data['plans']
    need(tuple((x['slot'],x['policy']) for x in rows) in (r.SLOTS,r.SLOTS[:-1]),'incomplete suite')
    for item in rows:
        p,plan,_,_=r.find(item['slot'],item['policy'],tool,folder)
        need(plan['id']==item['id'],'inconsistent report')
        print(item['slot'],item['policy'],p.relative_to(HERE),plan['id'][:12])
    need(tool==cli.tool_digest(),'ktrial changed during verification')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--verify',action='store_true')
    g.add_argument('--rehearse',action='store_true')
    p.add_argument('--include-84-experiment',action='store_true',help='offline-only guarded-legacy test')
    args=p.parse_args()
    os.umask(0o077)
    need(HERE==Path.home()/'Projects/eyelinux/summit/bootlab' and os.getuid()==os.geteuid()==1000,
         'owner account only')
    if args.verify:
        need(not args.include_84_experiment,'--verify reads the published suite as is')
        return verify_current()
    tool=cli.tool_digest()
    OUTPUT.mkdir(mode=0o700,exist_ok=True)
    need(OUTPUT.resolve()==OUTPUT and OUTPUT.stat().st_uid==os.getuid() and not OUTPUT.stat().st_mode&0o077,
         'private output required')
    dest=OUTPUT/tool
    lock=os.open(OUTPUT,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(not os.path.lexists(dest),'preserve previous rehearsal for this tool')
        slots=r.SLOTS if args.include_84_experiment else r.SLOTS[:-1]
        with tempfile.TemporaryDirectory(dir=OUTPUT,prefix='.staging-') as tmp:
            folder=Path(tmp)
            for sub in ('plans','evidence'):(folder/sub).mkdir(mode=0o700)
            rows=[rehearse(folder,tool,*s) for s in slots]
            for s in slots:r.find(*s,tool,folder)
            doc=dict(type='offline-only',tool=tool,plans=rows)
            (folder/'report.json').write_text(json.dumps(doc,indent=2)+'\n')
            need(cli.tool_digest()==tool and not os.path.lexists(dest),'refuse to replace records')
            folder.rename(dest)
    finally:
        os.close(lock)
    verify_current()


if __name__=='__main__':main()
