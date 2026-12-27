#!/usr/bin/python3 -IBS
"""Check whether the five easy changes still match the release sources they were built for.

Reads an explicit list of project files. Never writes, runs a program, or looks at an installed file.
  identity.py            one line per change, then anything that blocks adoption or undo
  identity.py --json     the full report
  identity.py --ledger   the identities to freeze in ledger.json (review before saving)
Exit 0 all sources known, 1 something drifted or an undo input is missing, 2 the check could not run.
A match says nothing about what is installed or running.
"""
from pathlib import Path
import hashlib,json,re,sys
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
LIMIT=1<<20
C='summit/system/checks/'
CUT='summit/cutout/'
# patch: the one recommended diff. inputs: other files its adoption or undo reads.
# pins: a file holding a literal hash of another file, and what stops working when they disagree.
# old: earlier drafts for the same files. They must not be applied as well.
CHANGES={
 'camera strip':dict(patch=None,
    inputs=[CUT+'manage.py',CUT+'cutout.lua',CUT+'local.cutout/Cutout.qml',CUT+'local.cutout/manifest.json',
            C+'desktop/panels/Local.qml','summit/system/floating/carry/candidate/cutout.lua',C+'desktop/revision/revision.py'],
    pins=[(C+'desktop/revision/bundle.py',f,'revision.py cannot load, so it cannot switch in either direction') for f in
          (CUT+'manage.py',CUT+'cutout.lua',CUT+'local.cutout/Cutout.qml',CUT+'local.cutout/manifest.json',
           C+'desktop/panels/Local.qml','summit/system/floating/carry/candidate/cutout.lua')],
    old=['summit/system/floating/installed.patch']),
 'launcher window':dict(patch=C+'desktop.patch',inputs=['summit/eyelinux/bin/deploy.py'],pins=[],
    old=['summit/resilience/headroom/ui/eyelinux-ui.patch']),
 'health check':dict(patch=C+'health/final.patch',inputs=['summit/eyelinux/bin/deploy.py','summit/ai/release.py'],
    pins=[('summit/eyelinux/src/health.py','summit/eyelinux/bin/deploy.py','eyelinux-health --extend refuses')],
    old=['summit/system/releaseaudit/combined.patch','summit/system/storage/patches/0001-health-read-dsh-runtime-once.patch',
         'summit/resilience/headroom/embedded-health.patch','summit/system/healthcards/healthcards.patch',
         'summit/system/healthcards/state/links.patch','summit/system/audiochange/candidate/health.diff']),
 'startup cache':dict(patch=C+'startup/recovery/combined.patch',inputs=['parity/src/local_files.py','parity/src/creative.py',
         'parity/src/blender_launch.py'],pins=[],old=[C+'startup/installer.patch']),
 'local files':dict(patch=C+'open/review/handlers.patch',inputs=['summit/desktop/deploy.py',C+'open/native/open-local.c',
         C+'open/edge/blender-backup.xml','summit/system/filebridge/candidate/setup.py',
         'summit/system/filebridge/candidate/open.bash',C+'open/final/two-types.patch'],pins=[],
    old=[C+'open/package/handlers.patch','summit/system/openpath/candidate/handlers.patch','summit/system/filebridge/candidate/direct-exec.patch']),
 'window sharing':dict(patch=C+'consent/prompt-window.patch',root='summit/system/portals/reference/xdph-1.4.1/',inputs=[],
    pins=[],old=['summit/system/portals/candidate/window-restore-1.4.1.patch']),
}

def sha(data):return hashlib.sha256(data).hexdigest()
class Tree:
    """Bounded reads below one root. Each file is read once, so every answer uses the same bytes."""
    def __init__(self,root):self.root=Path(root).resolve();self.seen={}
    def read(self,name):
        if name not in self.seen:
            p=self.root/name
            if '..' in Path(name).parts or p.resolve()!=p:raise ValueError('linked path '+name)
            if not p.exists():self.seen[name]=None
            else:
                if not p.is_file() or p.stat().st_size>LIMIT:raise ValueError('unexpected file '+name)
                with p.open('rb') as f:data=f.read(LIMIT+1)
                if len(data)>LIMIT:raise ValueError('size '+name)
                self.seen[name]=data
        return self.seen[name]
    def id(self,name):
        data=self.read(name)
        return None if data is None else sha(data)

def split(raw):
    """{target: [(old, new)]} for a plain unified diff."""
    out={};hunks=None;a=b=0
    for line in raw.decode().splitlines(True):
        if a or b:
            if line[0] not in ' +-':raise ValueError('patch line')
            if line[0]!='+':hunks[-1][0].append(line[1:]);a-=1
            if line[0]!='-':hunks[-1][1].append(line[1:]);b-=1
        elif line.startswith('+++ '):hunks=out.setdefault(line[4:].split('\t')[0].strip().removeprefix('b/'),[])
        elif m:=re.match(r'@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@',line):
            a,b=(int(x) if x else 1 for x in m.groups());hunks.append(([],[]))
        elif not line.startswith(('--- ','diff ','index ')):raise ValueError('patch header')
    if a or b or not out:raise ValueError('short patch')
    return {k:[(''.join(o),''.join(n)) for o,n in v] for k,v in out.items()}
def apply(data,hunks,reverse=False):
    """Exact and unique matches only. None means the file is absent. Raises if any hunk does not fit."""
    text=None if data is None else data.decode()
    for old,new in hunks:
        if reverse:old,new=new,old
        if not old:
            if text is not None:raise ValueError('file exists')
            text=new;continue
        if text is None or ('\n'+text).count('\n'+old)!=1:raise ValueError('hunk')
        text=('\n'+text).replace('\n'+old,'\n'+new)[1:]
        if not new and not text:text=None
    return None if text is None else text.encode()
def targets(tree,change):
    if not change['patch']:return {}
    raw=tree.read(change['patch'])
    if raw is None:raise ValueError('missing '+change['patch'])
    return {change.get('root','')+k:v for k,v in split(raw).items()}

def ledger(tree):
    """Identities before and after each recommended patch. Only valid from the unpatched sources."""
    out={}
    for name,c in CHANGES.items():
        edits={f:[tree.id(f),sha(apply(tree.read(f),h))] for f,h in targets(tree,c).items()}
        out[name]=dict(patch=tree.id(c['patch']) if c['patch'] else None,edits=edits,
                       inputs={f:tree.id(f) for f in c['inputs']})
    return out

def drafts(tree,name):
    """Would an earlier draft still apply over the recommended patch? 'applies' is the unsafe answer."""
    c=CHANGES[name];mine=targets(tree,c);out={}
    for draft in c['old']:
        raw=tree.read(draft)
        if raw is None:out[draft]='missing';continue
        results=[]
        for f,h in split(raw).items():
            f=next((k for k in (*mine,*c['inputs']) if k==f or k.endswith('/'+f)),f)
            try:
                new=apply(tree.read(f),mine[f]) if f in mine else tree.read(f)
                apply(new,h);results.append(True)
            except ValueError:results.append(False)
        out[draft]='applies' if all(results) else 'refused' if not any(results) else 'applies in part'
    return out

def inspect(tree,book):
    if set(book)!=set(CHANGES):raise ValueError('ledger entries')
    report={};problems=[]
    for name,c in CHANGES.items():
        saved=book[name];states={};bad=[]
        if c['patch'] and tree.id(c['patch'])!=saved['patch']:bad.append('patch changed: '+c['patch'])
        for f,(before,after) in saved['edits'].items():
            now=tree.id(f)
            states[f]='base' if now==before else 'patched' if now==after else 'missing' if now is None else 'unknown'
        kinds=set(states.values())
        state='no patch' if not states else 'ready' if kinds=={'base'} else 'applied' if kinds=={'patched'} else \
              'partly applied' if kinds=={'base','patched'} else 'drifted'
        if state in ('partly applied','drifted'):bad+=[v+': '+k for k,v in states.items() if v!='base']
        if state=='applied' and not bad:
            for f,h in targets(tree,c).items():
                before=apply(tree.read(f),h,True)
                if (None if before is None else sha(before))!=saved['edits'][f][0]:bad.append('does not reverse: '+f)
        for f,want in saved['inputs'].items():
            if tree.id(f)!=want:bad.append('input changed: '+f)
        for holder,f,effect in c['pins']:
            if (tree.read(holder) or b'').count((tree.id(f) or '-').encode())<1:bad.append(f'{holder} pins another {f}: {effect}')
        report[name]=dict(state=state,files=states,problems=bad)
        problems+=bad
    shared={}
    for name in CHANGES:
        for f in book[name]['edits']:shared.setdefault(f,[]).append(name)
    return dict(changes=report,overlap={f:n for f,n in shared.items() if len(n)>1},ok=not problems)

def main(argv,root=PROJECT,book=HERE/'ledger.json'):
    if argv not in ([],['--json'],['--ledger']):raise ValueError('use --json or --ledger')
    tree=Tree(root)
    if argv==['--ledger']:
        print(json.dumps(ledger(tree),indent=1,sort_keys=True));return 0
    r=inspect(tree,json.loads(book.read_bytes()))
    if argv:print(json.dumps(r,indent=1,sort_keys=True))
    else:
        for name,x in r['changes'].items():
            print(f"{name:16} {x['state']}")
            for p in x['problems']:print('   ',p)
        print('Release sources match.' if r['ok'] else 'Stop. Resolve the lines above before adopting or undoing.')
    return int(not r['ok'])
if __name__=='__main__':
    try:sys.exit(main(sys.argv[1:]))
    except (OSError,ValueError,KeyError,TypeError) as e:
        print('Check unavailable:',e,file=sys.stderr);sys.exit(2)
