#!/usr/bin/python3 -IB
"""Build the combined patch in memory from pinned sources. Prints or compares it, never applies it.

  compose.py          check that combined.patch matches, applies in both orders and reverses exactly
  compose.py --diff   print the patch
"""
import difflib,hashlib,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
HEALTH='summit/eyelinux/src/health.py'
TESTS='summit/eyelinux/tests/test_deploy.py'
ONCE='summit/ai/release_once.py'
WARNING='summit/resilience/headroom/embedded-health.patch'
STORAGE='summit/system/storage/patches/0001-health-read-dsh-runtime-once.patch'
PINS={
    HEALTH:'c5979a3ce70b57927872c1b9d46acce28b902bcd95f344cbe2519b3836519a7e',
    TESTS:'3e2df3f663fcb9950e67fbdc82221441f749e9f7a4948ac2993dfd19d784139c',
    WARNING:'964bc0357b9b572c587ad3c112f1b323df0e0ae47b30f2b27f1fc52d80c557bf',
    STORAGE:'48298c8dde91dc1f4aadeadcfe7946a69307f57473b9883cd54a16a726784a40',
    'summit/ai/release.py':'f40a9028f3e393031568763ea977427ea4affb77624b9018c22309c186c211f7',
}

def digest(text):return hashlib.sha256(text.encode()).hexdigest()
def source(name):
    path=PROJECT/name
    if path.is_symlink() or path.stat().st_size>1<<16:raise ValueError('unexpected input '+name)
    text=path.read_bytes().decode()
    if name in PINS and digest(text)!=PINS[name]:raise ValueError(name+' changed, review first')
    return text

def split(patch):
    """{target: [(first old line, old lines, new lines)]} for a plain unified diff."""
    out={};hunks=None;left=right=0
    for line in patch.splitlines(True):
        if left or right:
            kind,body=line[0],line[1:]
            if kind not in ' +-':raise ValueError('patch line')
            if kind!='+':hunks[-1][1].append(body);left-=1
            if kind!='-':hunks[-1][2].append(body);right-=1
        elif line.startswith('+++ b/'):hunks=out.setdefault(line[6:].strip(),[])
        elif m:=re.match(r'@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@',line):
            left,right=(int(x) if x else 1 for x in m.group(2,3))
            hunks.append((int(m[1]),[],[]))
        elif not line.startswith('--- '):raise ValueError('patch header')
    if left or right:raise ValueError('short patch')
    return out

def apply(text,hunks,reverse=False):
    """No fuzz. Each hunk's old text must occur exactly once. Line offsets are allowed."""
    for _,old,new in hunks:
        old,new=(''.join(x) for x in ((new,old) if reverse else (old,new)))
        if not old:
            if text:raise ValueError('new file exists')
            text=new;continue
        if ('\n'+text).count('\n'+old)!=1:raise ValueError('hunk does not match once')
        if not new and text==old:text='';continue
        text=('\n'+text).replace('\n'+old,'\n'+new)[1:]
    return text

def swap(text,old,new):
    if text.count(old)!=1:raise ValueError('unexpected source near '+old[:40])
    return text.replace(old,new)

STATE='''
def desktop_state():
    # The DSH launcher and the manifest it pins. Every update replaces them, and
    # an edit, rename or link changes ctime.
    try:
        return [(s.st_dev,s.st_ino,s.st_ctime_ns,s.st_size) for s in map(os.lstat,
                (BIN/'eyelinux-dsh',SHARE/'eyelinux/parity-dsh/files.json'))]
    except OSError:return None
'''
POOL='''def verify_all(entries):
    # Only a full check runs this pool. Overlap the two slow checks with
    # the short ones. Return results in catalog order, including failures.
    # The Qwen4 release and DSH share one runtime, and the original checks read
    # all of it. release_once.py checks everything else and that these are still
    # the same files. That is enough only if it passes, DSH passes, and the DSH
    # launcher and manifest stay in place throughout. Otherwise the complete
    # release check decides, so only that check can report a failure.
    def one(i,path):
        name,listed,args=entries[i]
        try:check(name,path,args)
        except (ValueError,OSError,sp.SubprocessError,KeyError,TypeError,IndexError):
            return name+' — '+str(listed)+' '+' '.join(args)
        return None
    before=desktop_state() if any(path==RELEASE for _,path,_ in entries) else None
    with ThreadPoolExecutor(max_workers=3,thread_name_prefix='verify') as workers:
        stock=workers.submit(original,True)
        order=sorted(range(len(entries)),key=lambda i:entries[i][1]!=RELEASE)
        pending={i:workers.submit(one,i,'ai/release_once.py' if entries[i][1]==RELEASE else entries[i][1])
                 for i in order}
        info=stock.result()
        for i,(name,path,_) in enumerate(entries):
            error=pending[i].result()
            if path==RELEASE and (error is not None or DSH_CHECK not in info['verified'] or
                                  desktop_state()!=before):
                error=workers.submit(one,i,RELEASE).result()
            if error is not None:info['failures'].append(error)
            else:info['verified'].append(name)
    return info

'''

def health(base):
    """The two proposals, then this audit's change to the pool."""
    warning=split(source(WARNING))[HEALTH];storage=split(source(STORAGE))[HEALTH]
    both=apply(apply(base,warning),storage)
    if both!=apply(apply(base,storage),warning):raise ValueError('order matters')
    start,end=both.index('def verify_all(entries):'),both.index('def report():')
    text=both[:start]+POOL+both[end:]
    text=swap(text,"RELEASE='ai/release.py'\n","RELEASE='ai/release.py'\n"+STATE)
    return both,text

def once():
    text=apply('',split(source(STORAGE))[ONCE])
    text=swap(text,'import hashlib,subprocess as sp,sys\n','import subprocess as sp,sys,types\n')
    text=swap(text,'''sys.path.insert(0,str(HERE))
import release as r
''','''# Compile the source, as running release.py does. An import could use old bytecode.
r=types.ModuleType('release')
r.__file__=str(HERE/'release.py')
exec(compile(Path(r.__file__).read_bytes(),r.__file__,'exec'),r.__dict__)
''')
    return swap(text,''' * The desktop check is left to the caller. Unless that one passes, the caller
   must run release.py verify instead.
''',''' * The desktop check is left to the caller. Unless both pass, and the DSH
   launcher and manifest stayed in place, the caller must run release.py verify.
''')

PROJECT_TEST="""    def test_one_runtime_read(self):
        once,full='ai/release_once.py','ai/release.py'
        for name,dsh,states,quick,expected in [
                ('unchanged',True,'aa',True,[once]),('DSH did not pass',False,'aa',True,[once,full]),
                ('launcher replaced',True,'ab',True,[once,full]),('wrapper failed',True,'aa',False,[once,full])]:
            for complete in (True,False):
                seen=[]
                def verify(n,p,args):
                    seen.append(p)
                    if not (quick if p==once else complete):raise ValueError()
                stock=dict(verified=[health.DSH_CHECK if dsh else 'other'],failures=[])
                with self.subTest(name,complete=complete), \\
                     mock.patch.object(health,'original',return_value=stock), \\
                     mock.patch.object(health,'desktop_state',side_effect=list(states)), \\
                     mock.patch.object(health,'check',side_effect=verify):
                    info=health.verify_all([('Q',full,('verify',))])
                    self.assertEqual(seen,expected)
                    self.assertEqual(info['failures'],[] if complete or expected==[once] else ['Q — ai/release.py verify'])

"""
def tests(base):
    text=swap(base,"            if n in ('A','Q'):together.wait()\n",
              "            seen.append(p)\n            if p in ('a','ai/release_once.py'):together.wait()\n")
    text=swap(text,"        together=threading.Barrier(3,timeout=3)\n        active=set()\n",
              "        together=threading.Barrier(3,timeout=3)\n        active=set()\n        seen=[]\n")
    text=swap(text,"             mock.patch.object(health,'check',side_effect=verify):\n            info=health.verify_all(paths)\n",
              "             mock.patch.object(health,'desktop_state',return_value=None), \\\n"
              "             mock.patch.object(health,'check',side_effect=verify):\n            info=health.verify_all(paths)\n")
    # With the warning, this test would otherwise sample the machine it runs on.
    text=swap(text,"                     mock.patch.object(health,'original',return_value={'failures':[]}), \\\n",
              "                     mock.patch.object(health,'original',return_value={'failures':[]}), \\\n"
              "                     mock.patch.object(health,'headroom',return_value=dict(attention={},unknown={})), \\\n")
    text=swap(text,'    def test_changed_inventory(self):\n',PROJECT_TEST+'    def test_changed_inventory(self):\n')
    return swap(text,"        self.assertEqual(info['failures'],['E — e verify','Q — ai/release.py verify'])\n",
              "        self.assertEqual(info['failures'],['E — e verify','Q — ai/release.py verify'])\n"
              "        self.assertEqual([p for p in seen if 'release' in p],['ai/release_once.py','ai/release.py'])\n")

def build():
    base={HEALTH:source(HEALTH),TESTS:source(TESTS),ONCE:''}
    both,final=health(base[HEALTH])
    new={HEALTH:final,ONCE:once(),TESTS:tests(base[TESTS])}
    for name,text in new.items():compile(text,name,'exec')
    patch=''.join(''.join(difflib.unified_diff(base[n].splitlines(True),new[n].splitlines(True),
        'a/'+n if base[n] else '/dev/null','b/'+n)) for n in (ONCE,HEALTH,TESTS))
    return base,both,new,patch

def main(args):
    source('summit/ai/release.py')
    base,_,new,patch=build()
    if args==['--diff']:print(patch,end='');return
    if args:raise SystemExit(__doc__)
    if (HERE/'combined.patch').read_bytes()!=patch.encode():raise SystemExit('combined.patch differs')
    hunks=split(patch)
    for name in new:
        assert apply(base[name],hunks[name])==new[name] and apply(new[name],hunks[name],True)==base[name],name
        print(digest(new[name]),name)
    print('Applies and reverses exactly')
if __name__=='__main__':main(sys.argv[1:])
