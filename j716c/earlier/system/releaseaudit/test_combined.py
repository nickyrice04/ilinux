#!/usr/bin/python3 -IB
"""Compare today's full check, the one-pass proposal and the combined patch on synthetic installations.

Everything runs in this interpreter on tiny files. A process, or an open under /proc,
/sys, /run, /dev/shm or ~/.local, fails the run.
"""
import contextlib,io,json,os,py_compile,sys,tempfile,types,unittest
from pathlib import Path
from unittest import mock
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import compose,world as w
BASE,BOTH,NEW,_=compose.build()
PROPOSED=compose.apply('',compose.split(compose.source(compose.STORAGE))[compose.ONCE])
KEEP_CLIENT=w.text('summit/system/storage/tests/release_once_a.py')
VARIANTS={
    'today':(BASE[compose.HEALTH],None),
    'proposed':(BOTH,PROPOSED),                      # both proposals, exactly as written
    'client-reads':(NEW[compose.HEALTH],KEEP_CLIENT),   # conservative: the client still hashes everything
    'combined':(NEW[compose.HEALTH],NEW[compose.ONCE])}
def file(x,i=2):return x.runtime/f'{i}.bin'
def wrong_digest(rows):rows[sorted(rows)[2]][4]='0'*64
def other_volume(rows):
    for row in rows.values():row[0]+=1
def edit(p):
    s=p.stat();mode=s.st_mode&0o777;p.chmod(0o600)
    with p.open('r+b') as f:f.write(b'!')
    p.chmod(mode);os.utime(p,ns=(s.st_atime_ns,s.st_mtime_ns))
def move(p,back):
    q=p.with_name('moved');p.rename(q);back(p,q)
def fifo(p):p.unlink();os.mkfifo(p,0o600)
def marker(x):
    device=x.project.stat().st_dev
    (x.cache/f'dsh-{x.pin}-{device}-{os.statvfs(x.project).f_fsid:x}.verified').touch(mode=0o600)
def old_launcher(x):
    new=x.release('q4-fixture1')
    x.activate(new,only={p for p in new if p not in (x.dsh,x.links.files.ref('dsh'))})
def original_launcher(x):x.activate(x.release('q4-fixture0',desktop=False))
def relocate(x):
    q=x.runtime.with_name('elsewhere');x.runtime.rename(q);x.runtime.symlink_to(q)

# Damage or state present for the whole check: (DSH passes, Qwen4 passes) and options for World.
STEADY={
    'clean':(True,True,None,{}),
    'original DSH launcher, not the optimized one':(True,True,original_launcher,{}),
    'wrong content, identity matches':(False,False,None,dict(edit=wrong_digest)),
    'edited, times restored':(False,False,lambda x:edit(file(x)),{}),
    'cut short':(False,False,lambda x:os.truncate(file(x),10),{}),
    'missing':(False,False,lambda x:file(x).unlink(),{}),
    'replaced by an identical copy':(False,False,lambda x:x.put(file(x),file(x).read_bytes(),0o600),{}),
    'file moved, symlink left':(False,False,lambda x:move(file(x),lambda p,q:p.symlink_to(q)),{}),
    'folder moved, symlink left':(False,False,relocate,{}),
    'hard link added':(False,False,lambda x:os.link(file(x),x.home/'second'),{}),
    'writable by the group':(False,False,lambda x:file(x).chmod(0o620),{}),
    'pipe instead of a file':(False,False,lambda x:fifo(file(x)),{}),
    'volume renumbered':(True,True,None,dict(edit=other_volume)),
    'volume renumbered, already trusted':(True,True,marker,dict(edit=other_volume)),
    'volume renumbered, trusted, wrong content':(False,False,marker,
        dict(edit=lambda rows:(other_volume(rows),wrong_digest(rows)))),
    'launcher edited':(False,False,lambda x:edit(x.dsh),{}),
    'launcher hard linked':(False,False,lambda x:os.link(x.dsh,x.home/'second'),{}),
    'manifest edited':(False,False,lambda x:edit(x.book),{}),
    'client edited':(True,False,lambda x:edit(x.chat),{}),
    'client hard linked':(True,False,lambda x:os.link(x.chat,x.home/'second'),{}),
    'client symlink':(True,False,lambda x:move(x.chat,lambda p,q:p.symlink_to(q)),{}),
    'release worker edited':(False,False,lambda x:edit(x.ai/'dist/q4-fixture0/worker.py'),{}),
    'stale optimized launcher, newer release active':(True,False,old_launcher,{}),
    'launcher fails its own check':(False,False,lambda x:x.activate(x.release('q4-fixture1',broken=True)),{}),
    'DSH receipt missing':(False,False,lambda x:x.links.files.ref('dsh').unlink(),{}),
}
def upgrade(x,damaged):
    """DSH and the release are both reinstalled with a new manifest."""
    x.put(file(x),b'new version',0o600)
    x.install(wrong_digest if damaged else None);x.activate(x.release('q4-fixture1'))
# A change between the two jobs: the change, then Qwen4 verdicts for today, proposed, client-reads and combined.
# First tuple: DSH was checked before the change. Second: Qwen4 was.
T,F=True,False
BETWEEN={
    'runtime file edited':(lambda x:edit(file(x)),(F,F,F,F),(T,F,F,F)),
    'runtime file replaced by a copy':(lambda x:x.put(file(x),file(x).read_bytes(),0o600),(F,F,F,F),(T,F,F,F)),
    'launcher edited':(lambda x:edit(x.dsh),(F,F,F,F),(T,F,F,F)),
    'client edited':(lambda x:edit(x.chat),(F,F,F,F),(T,T,T,T)),
    'normal release switch':(lambda x:x.activate(x.release('q4-fixture1')),(T,T,T,T),(T,T,T,T)),
    'release switch, new launcher fails its own check':
        (lambda x:x.activate(x.release('q4-fixture1',broken=True)),(F,T,F,F),(T,F,F,F)),
    'normal runtime update':(lambda x:upgrade(x,False),(T,T,T,T),(T,T,T,T)),
    'runtime update with a damaged file':(lambda x:upgrade(x,True),(F,T,F,F),(T,F,F,F)),
}
class Cases(unittest.TestCase):
    maxDiff=None
    def tearDown(self):
        tripped=w.TRIPPED[:];w.TRIPPED.clear();self.assertEqual(tripped,[])
    @contextlib.contextmanager
    def world(self,setup=None,options={}):
        root=Path(tempfile.mkdtemp(prefix='.synthetic-',dir=HERE))
        try:
            x=w.World(root,**options)
            if setup:setup(x)
            yield x
        finally:w.clean(root)
    def result(self,variant,first,setup=None,options={},between=None):
        with self.world(setup,options) as x:return x.check(VARIANTS.get(variant,variant),first,between)
    def test_steady(self):
        for name,(dsh,qwen,setup,options) in STEADY.items():
            for first in (True,False):
                today=self.result('today',first,setup,options)
                self.assertEqual((today.dsh,today.qwen),(dsh,qwen),name)
                self.assertEqual(w.FAILED in today.failures,not qwen,name)
                for v in ('proposed','client-reads','combined'):
                    with self.subTest(name,variant=v,desktop_first=first):
                        r=self.result(v,first,setup,options)
                        self.assertEqual((r.dsh,r.qwen,r.failures),(today.dsh,today.qwen,today.failures))
    def test_hard_link_from_before_the_manifest_is_accepted(self):
        for v in VARIANTS:
            with self.world() as x:
                os.link(file(x),x.home/'second');x.install();x.activate(x.release('q4-fixture1'))
                self.assertTrue(x.check(VARIANTS[v],True).qwen)
    def test_change_between_checks(self):
        for name,(change,*expected) in BETWEEN.items():
            for first,row in zip((True,False),expected):
                seen={v:self.result(v,first,between=change) for v in VARIANTS}
                with self.subTest(name,desktop_first=first):
                    self.assertEqual(tuple(r.qwen for r in seen.values()),row)
                    self.assertEqual(len({r.dsh for r in seen.values()}),1)
                    for r in seen.values():self.assertEqual(w.FAILED in r.failures,not r.qwen)
                    self.assertTrue(seen['today'].qwen or not seen['combined'].qwen,'accepted more than today')
    def test_new_client_interface(self):
        """A valid new client, or a missing wrapper, is not a damaged release."""
        def twice(b):return b.replace(b"    integrity(sys.argv[1:]==['--check'])",b"    for _ in 'ab':integrity(sys.argv[1:]==['--check'])")
        def renamed(b):return b.replace(b'def integrity(',b'def verify_files(').replace(b'    integrity(',b'    verify_files(')
        for name,change in (('checks twice',twice),('renamed',renamed)):
            setup=lambda x:x.activate(x.release('q4-fixture1',client=change))
            with self.subTest(name):
                r={v:self.result(v,True,setup) for v in ('today','proposed','combined')}
                self.assertEqual({v:x.qwen for v,x in r.items()},dict(today=True,proposed=False,combined=True))
                self.assertEqual(r['proposed'].failures,[w.FAILED])
        for health,qwen in ((BOTH,False),(NEW[compose.HEALTH],True)):self.assertEqual(self.result((health,None),True).qwen,qwen)
    def test_old_bytecode(self):
        """An older release.py left as bytecode, whose verify() looked at less."""
        def setup(x):
            edit(x.chat)
            old=x.ai/'old.py';old.write_text((x.ai/'release.py').read_text()+'\ndef verify():desktop.check()\n')
            py_compile.compile(str(old),str(x.ai/'__pycache__'/f'release.{sys.implementation.cache_tag}.pyc'),
                               invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        self.assertEqual({v:self.result(v,True,setup).qwen for v in ('today','proposed','combined')},
                         dict(today=False,proposed=True,combined=False))
    def test_content_passes(self):
        passes={}
        for name,options in (('clean',{}),('renumbered',dict(edit=other_volume))):
            for first in (True,False):passes[name,first]=tuple(self.result(v,first,options=options).passes for v in VARIANTS)
        self.assertEqual(passes,{('clean',True):(3,1,2,1),('clean',False):(3,1,2,1),
                                 ('renumbered',True):(3,1,2,1),('renumbered',False):(3,2,2,2)})
    def test_real_client_calls_its_check_once(self):
        """The wrapper relies on this line of the project's client source."""
        self.assertEqual(w.text('summit/ai/ask.py').count('integrity('),1)
        self.assertIn('    integrity(a.check)\n',w.functions('summit/ai/ask.py','main'))
    def test_each_guard_is_needed(self):
        health,once=VARIANTS['combined'];setup,_,_=BETWEEN['release switch, new launcher fails its own check']
        def without(old,new):return compose.swap(health,old,new),once
        self.assertFalse(self.result(without('error is not None or DSH_CHECK','DSH_CHECK'),True,
            lambda x:x.activate(x.release('q4-fixture1',client=lambda b:b.replace(b'def integrity(',b'def verify_files(').replace(b'    integrity(',b'    verify_files(')))).qwen)
        self.assertTrue(self.result(without("DSH_CHECK not in info['verified'] or",''),True,options=dict(edit=wrong_digest)).qwen)
        self.assertTrue(self.result(without('desktop_state()!=before','False'),True,between=setup).qwen)
        missing=lambda x:x.dsh.unlink()
        self.assertFalse(self.result('combined',True,missing).qwen)

class Together(unittest.TestCase):
    def tearDown(self):
        tripped=w.TRIPPED[:];w.TRIPPED.clear();self.assertEqual(tripped,[])
    def health(self):
        module=w.load(NEW[compose.HEALTH],HERE/'no-home');module.ROOT=compose.PROJECT/'summit';return module
    def suite(self,suite,expected):
        out=io.StringIO();r=unittest.TextTestRunner(stream=out,verbosity=2).run(suite)
        self.assertTrue(r.wasSuccessful() and r.testsRun==expected,out.getvalue());print(out.getvalue(),end='',file=sys.stderr)
    def test_patch(self):
        """Either order of the proposals gives the same text. The stored patch applies and reverses exactly."""
        with contextlib.redirect_stdout(io.StringIO()):compose.main([])
        body=lambda s:s[s.index('def headroom():'):s.index('def menu_catalog(')]
        self.assertEqual(body(NEW[compose.HEALTH]),body(BOTH))
        self.assertEqual(self.health().DSH_CHECK,w.DSH)
    def test_warning_checks_on_the_combined_file(self):
        sys.path.insert(0,str(compose.PROJECT/'summit/resilience/headroom'))
        import test_embed
        with mock.patch.object(test_embed,'candidate',self.health):
            self.suite(unittest.defaultTestLoader.loadTestsFromTestCase(test_embed.Embedded),6)
    def test_warning_never_reaches_a_full_check(self):
        health=self.health();doc=dict(kernel='k',full=True,verified=['a'],failures=[],notes=[],devices={})
        refuse=mock.Mock(side_effect=AssertionError('sampled'))
        for args,calls in (([],0),(['--verify'],0),(['--snapshot'],1)):
            refuse.reset_mock()
            with mock.patch.multiple(health,headroom=refuse,report=lambda:dict(doc),snapshot=lambda:dict(doc)), \
                 mock.patch.object(health.os,'umask'),mock.patch.object(sys,'argv',['health','--json',*args]), \
                 contextlib.redirect_stdout(io.StringIO()):
                if calls:self.assertRaises(AssertionError,health.main)
                else:self.assertEqual(health.main(),0)
            self.assertEqual(refuse.call_count,calls)
    def test_project_health_tests(self):
        """The project's own tests on the patched files, except one that starts Python and GIO."""
        module=types.ModuleType('test_deploy');module.__file__=str(compose.PROJECT/compose.TESTS)
        with mock.patch.dict(sys.modules,health=self.health()):
            exec(compile(NEW[compose.TESTS],module.__file__,'exec'),module.__dict__)
            names=[n for n in unittest.defaultTestLoader.getTestCaseNames(module.Health) if n!='test_gio_real_visibility']
            self.suite(unittest.TestSuite(map(module.Health,names)),18)
if __name__=='__main__':unittest.main(verbosity=2)
