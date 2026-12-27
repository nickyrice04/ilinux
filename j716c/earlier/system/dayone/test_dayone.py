"""Rehearse adoption and undo with the project's own installer code in disposable homes. Starts no program."""
from pathlib import Path
from unittest import mock
import contextlib,hashlib,io,json,os,re,shutil,subprocess,sys,tempfile,types,unittest
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import identity as I,camera_undo
P=I.PROJECT
REAL=I.Tree(P)
def blocked(*a,**k):raise AssertionError('a test tried to start a program')
FAKE=types.SimpleNamespace(run=lambda *a,**k:None,PIPE=-1,DEVNULL=-3,CalledProcessError=subprocess.CalledProcessError,
                           SubprocessError=subprocess.SubprocessError)
def module(name,data,path):
    m=types.ModuleType(name);m.__file__=str(path)
    exec(compile(data,str(path),'exec'),vars(m))
    return m
def put(p,data,mode=0o600):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(data if isinstance(data,bytes) else data.encode());p.chmod(mode)
    return p

class Case(unittest.TestCase):
    def setUp(self):
        old=os.umask(0o077);self.addCleanup(os.umask,old)
        t=tempfile.TemporaryDirectory(dir=HERE,prefix='.work-');self.addCleanup(t.cleanup)
        self.top=Path(t.name);self.home=self.top/'home';self.home.mkdir()
        for n in ('run','Popen','check_output','check_call','call'):
            self.enterContext(mock.patch.object(subprocess,n,blocked))
        self.enterContext(mock.patch.object(os,'system',blocked))
        self.enterContext(mock.patch.dict(os.environ,{'HOME':str(self.home)}))
    def copy(self,*names):
        for n in names:put(self.top/n,REAL.read(n))
    def patched(self,change,name):
        return I.apply(REAL.read(name),I.targets(REAL,I.CHANGES[change])[name])

class Camera(Case):
    def setUp(self):
        super().setUp()
        self.copy(*I.CHANGES['camera strip']['inputs'],I.C+'desktop/revision/bundle.py')
        c=self.home/'.config'
        self.main=put(c/'hypr/hyprland.lua','-- mine\n')
        self.shell=put(c/'omarchy/shell.json',json.dumps({'bar':{'position':'top','layout':{'left':[{'id':'menu'}],'right':[]}}}))
        (c/'omarchy/plugins').mkdir();(self.home/'.local/state').mkdir(parents=True)
        self.before=self.main.read_bytes(),self.shell.read_bytes()
        self.manage=self.load('summit/cutout/manage.py')
        self.setup(False).apply('install',True)
    def load(self,name):return module('m',(self.top/name).read_bytes(),self.top/name)
    def setup(self,live):return self.manage.Setup(self.home,live=live)
    def revision(self):
        sys.modules.pop('bundle',None)
        old=list(sys.path)
        try:return self.load(I.C+'desktop/revision/revision.py')
        finally:sys.path[:]=old;sys.modules.pop('bundle',None)
    def candidate(self):
        r=self.revision();r.change(r.m.Setup(self.home,live=False),'candidate',True)
        return r
    def clean(self):
        self.assertEqual((self.main.read_bytes(),self.shell.read_bytes()),self.before)
        self.assertFalse((self.home/'.config/omarchy/plugins/local.cutout').exists())
    def test_order_of_undo(self):
        r=self.candidate()
        with self.assertRaisesRegex(RuntimeError,'cutout.lua changed'):self.setup(False).apply('undo',True)
        r.change(r.m.Setup(self.home,live=False),'previous',True)
        self.setup(False).apply('undo',True);self.clean()
    def test_replacing_sources_stops_recovery(self):
        # What the workspacereview and floating instructions, or installed.patch, do to summit/cutout.
        for how in ('replace','patch'):
            with self.subTest(how):
                lua=self.top/'summit/cutout/cutout.lua';old=lua.read_bytes()
                lua.write_bytes(REAL.read('summit/system/floating/candidate/cutout.lua') if how=='replace' else
                    I.apply(old,I.split(REAL.read('summit/system/floating/installed.patch'))['summit/cutout/cutout.lua']))
                with self.assertRaisesRegex(ValueError,'source changed'):self.revision()
                with self.assertRaisesRegex(RuntimeError,'cutout.lua changed'):self.setup(False).apply('undo',True)
                lua.write_bytes((HERE/'camera-original/cutout.lua').read_bytes());self.revision()
        camera_undo.undo(self.home,True);self.clean()
    def test_live_undo_needs_the_desktop(self):
        def no_panel(*a):raise RuntimeError('no compositor')
        self.manage.run=no_panel
        with self.assertRaisesRegex(RuntimeError,'no compositor'):self.setup(True).apply('undo',True)
        self.assertEqual(camera_undo.undo(self.home),'Dry run passed')
        self.setup(False).verify()
        camera_undo.undo(self.home,True);self.clean()
    def test_offline_undo_versions_and_edits(self):
        self.candidate()
        qml=self.home/'.config/omarchy/plugins/local.cutout/Cutout.qml';new=qml.read_bytes()
        qml.write_bytes(new+b'//')
        with self.assertRaisesRegex(RuntimeError,'Edited file'):camera_undo.undo(self.home,True)
        qml.write_bytes(REAL.read('summit/cutout/local.cutout/Cutout.qml'))   # a mix of both releases
        camera_undo.undo(self.home,True);self.clean()
    def test_moved_bar_blocks_every_tool(self):
        d=json.loads(self.shell.read_bytes());d['bar']['position']='bottom';self.shell.write_text(json.dumps(d))
        for f in (lambda:self.setup(False).apply('undo',True),lambda:camera_undo.undo(self.home,True)):
            with self.assertRaisesRegex(RuntimeError,'top bar'):f()
    def test_console_only(self):
        with mock.patch.dict(os.environ,{'WAYLAND_DISPLAY':'x'}),self.assertRaisesRegex(ValueError,'Log out'):
            camera_undo.main(['--apply'])

class Launcher(Case):
    def setUp(self):
        super().setUp()
        self.d=module('d',REAL.read('summit/eyelinux/bin/deploy.py'),'deploy.py')
        self.d.subprocess=FAKE;self.d.SRC=self.src=self.top/'src'
        (self.home/'.local').mkdir()
        for n in ('pkgbuild/eyelinux.svg','pkgbuild/eyelinux.desktop','LICENSE'):put(self.src/n,REAL.read('summit/eyelinux/'+n))
        self.build('window 1');put(self.src/'src/health.py',REAL.read(I_HEALTH))
        self.l=self.d.Launcher(self.home);self.l.install()
    def build(self,text):put(self.src/'build/eyelinux',b'\x7fELF'+text.encode())
    def health(self):put(self.src/'src/health.py',self.patched('health check',I_HEALTH))
    def now(self):
        b=self.home/'.local/bin'
        return (b/'eyelinux').read_bytes()[4:].decode(),(b/'eyelinux-health').read_bytes()==REAL.read(I_HEALTH)
    def test_restore_takes_back_the_latest_release(self):
        self.health();self.l.update();self.build('window 2');self.l.update()
        self.assertEqual(self.now(),('window 2',False))
        self.l.restore()                       # the written way to undo the health check
        self.assertEqual(self.now(),('window 1',False))
        self.l.restore();self.assertEqual(self.now(),('window 1',True))
    def test_one_release_and_one_restore(self):
        self.health();self.build('window 2');self.l.update();self.l.audit()
        self.l.restore();self.assertEqual(self.now(),('window 1',True))
    def test_health_update_also_publishes_a_rebuilt_window(self):
        self.health();self.build('unreviewed');self.l.update()
        self.assertEqual(self.now()[0],'unreviewed')
    def test_menu_entry_needs_a_reinstall(self):
        self.health();self.l.update()
        p=self.src/'pkgbuild/eyelinux.desktop';p.write_bytes(p.read_bytes()+b'Keywords=new;\n')
        with self.assertRaisesRegex(ValueError,'only supports'):self.l.update()
        self.l.audit();self.l.undo();self.l.install()
        with self.assertRaisesRegex(ValueError,'No launcher version'):self.l.restore()
    def test_restore_needs_no_project_sources(self):
        self.health();self.l.update();shutil.rmtree(self.src)
        self.l.restore();self.assertEqual(self.now(),('window 1',True))

class Startup(Case):
    """The patched installer with small stand-ins for Blender. Only pinned digests are replaced."""
    def setUp(self):
        super().setUp()
        self.p=self.top/'parity';deb=self.p/'bin/forky/ready/debian'
        files={'usr/bin/blender':b'program','usr/share/icons/hicolor/scalable/apps/blender.svg':b'<svg/>',
               'usr/lib/aarch64-linux-gnu/libpython3.14.so.1.0':b'library'}
        for i in range(128):
            files[f'usr/share/blender/scripts/{"presets/keyconfig" if i<2 else "startup/bl_ui"}/s{i:03}.py']=\
                f'"""Panel {i}"""\nNAMES=("a","b",{i})\ndef draw(self,context):\n    return [context,"label {i}",NAMES]\n'.encode()
        for n,b in files.items():put(deb/n,b)
        put(deb.parent/'deb-list.json','{}');(self.p/'reports').mkdir()
        for n in ('creative.py','blender_launch.py'):put(self.p/'src'/n,REAL.read('parity/src/'+n))
        text=self.patched('startup cache','parity/src/install-creative.py').decode()
        h=hashlib.sha256();s='usr/share/blender/scripts/'
        for n in sorted(k for k in files if k.endswith('.py')):h.update(n[len(s):].encode()+b'\0'+hashlib.sha256(files[n]).digest())
        for old,new in (('91780c7f81ee4f813640b2f9bb4d8a92bf8de1d1d860cbcb1227e0484f546961',I.sha(b'{}')),
                        ('486cb57f2eb6ad2afa6a7e16ef8eb19c6886c2572921e47608a9e301a5f20704',I.sha(b'program')),
                        ('fd18ae29afd0743a6eee912fdfab71476f6da0f6699a16c1ecd7db7ea8a5de59',I.sha(b'<svg/>')),
                        ('76c2eeb6b524f887e1a964e92713d987a70cf4aee8e58e8a367fd473898fce02',I.sha(b'library')),
                        ('8cb232c96c8aa060ed07e67b20e288d0e0b915c78f33b1151ae5ff1f2790f0aa',h.hexdigest())):
            self.assertEqual(text.count(old),2 if new==h.hexdigest() else 1);text=text.replace(old,new)
        f=module('local_files',REAL.read('parity/src/local_files.py'),self.p/'src/local_files.py')
        f.user=lambda:None
        (self.home/'.local/share/eyelinux').mkdir(parents=True)
        with mock.patch.dict(sys.modules,{'local_files':f}):self.c=module('creative',text,self.p/'src/install-creative.py')
        def run(cmd,**k):
            if cmd[0].endswith('/cp'):shutil.copytree(cmd[-2],cmd[-1],symlinks=True)
        self.c.sp=types.SimpleNamespace(run=run)
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.usr=self.home/'.local/share/eyelinux/parity-blender-5.2.3/usr'
    def want(self):return json.loads(self.c.tree_ref().read_bytes())
    def cache(self):return next(self.usr.rglob('s050.cpython-314.pyc'))
    def test_stock_must_be_removed_first(self):
        self.c.install('blender');stock=self.want()
        launcher=self.c.f.ref('blender').read_bytes()
        with self.assertRaisesRegex(RuntimeError,'already present'):self.c.install('blender',startup=True)
        self.c.remove('blender');self.c.install('blender',startup=True)
        self.assertEqual(self.want()['files'],stock['files']+129)
        # Same launcher, module and menu entry, so features that pin those keep working after the swap.
        self.assertEqual(self.c.f.ref('blender').read_bytes(),launcher)
        self.c.remove('blender');self.assertFalse(self.usr.exists())
        self.c.install('blender');self.assertEqual(self.want(),stock)   # stock comes back from project files
    def test_damaged_cache_and_repair(self):
        self.c.install('blender',startup=True);good=self.cache().read_bytes()
        for damage in ('short','missing'):
            with self.subTest(damage):
                self.cache().write_bytes(good[:40]) if damage=='short' else self.cache().unlink()
                with self.assertRaisesRegex(RuntimeError,'tree changed'):self.c.remove('blender')
                with self.assertRaisesRegex(RuntimeError,'already present'):self.c.install('blender')
                self.assertEqual(self.c.repair_startup(self.usr,self.want()),1)
                self.assertEqual(self.cache().read_bytes(),good)
        self.c.remove('blender');self.c.install('blender')
    def test_repair_refuses_other_changes(self):
        self.c.install('blender',startup=True)
        self.cache().write_bytes(b'bad');(self.usr/'bin/blender').write_bytes(b'edited')
        inode=self.cache().stat().st_ino
        with self.assertRaisesRegex(RuntimeError,'repair would not restore'):
            self.c.repair_command('blender')
        self.assertEqual(self.cache().read_bytes(),b'bad')
        self.assertEqual(self.cache().stat().st_ino,inode)
    def test_copy_recovery(self):
        self.c.install('blender',startup=True)
        archive=self.usr/self.c.CACHE_COPY
        data=archive.read_bytes()
        archive.unlink()
        with self.assertRaisesRegex(RuntimeError,'tree changed'):self.c.remove('blender')
        self.c.repair_command('blender',archive=True)
        self.assertEqual(archive.read_bytes(),data)
        self.c.audit('blender')
        self.c.remove('blender')
    def test_multiple_failures(self):
        self.c.install('blender',startup=True)
        archive=self.usr/self.c.CACHE_COPY
        archive.unlink()
        self.cache().write_bytes(b'damage')
        for option in (True,False):
            with self.assertRaises(RuntimeError):self.c.repair_command('blender',archive=option)
        self.assertEqual(self.cache().read_bytes(),b'damage')
        self.assertFalse(archive.exists())

class Files(Case):
    def tool(self,new):
        """The handler installer, current or patched, as it would run from the project folder."""
        d=self.top/('new' if new else 'old')
        for n in ('deploy.py','file_handlers.py','project_open.py'):
            f='summit/desktop/'+n
            put(d/n,self.patched('local files',f) if new and n!='deploy.py' else REAL.read(f))
        saved={k:sys.modules.pop(k,None) for k in ('deploy','project_open')};path=list(sys.path)
        try:t=module('handlers',(d/'file_handlers.py').read_bytes(),d/'file_handlers.py')
        finally:
            sys.path[:]=path
            for k,v in saved.items():
                sys.modules.pop(k,None)
                if v:sys.modules[k]=v
        t.subprocess=FAKE
        return t
    def setUp(self):
        super().setUp()
        self.apps=self.home/'.local/share/applications'
        for k in ('blender','godot'):
            put(self.home/'.local/bin'/('eyelinux-'+k),'#!/bin/false\n',0o700)
            put(self.apps/f'eyelinux-{k}.desktop','[Desktop Entry]\nIcon=x\n')
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
    def test_undo_works_from_either_source_version(self):
        for first,second in ((False,True),(True,False)):
            self.tool(first).install();other=self.tool(second)
            other.verify();other.undo();self.assertFalse(other.PACKAGE.exists())
    def test_patching_alone_changes_nothing_installed(self):
        old=self.tool(False);old.install();before=old.SCRIPT.read_bytes()
        new=self.tool(True)
        with self.assertRaisesRegex(new.Stop,'different version'):new.install()
        self.assertEqual(old.SCRIPT.read_bytes(),before)
        new.undo();new.install();self.assertNotEqual(old.SCRIPT.read_bytes(),before)
    def test_handlers_need_blender_in_place(self):
        t=self.tool(True);t.install();t.undo()
        (self.home/'.local/bin/eyelinux-blender').unlink()     # as during a Blender swap
        with self.assertRaises(FileNotFoundError):t.install()
        self.assertFalse(t.PACKAGE.exists())
    def bridge(self,fixed):
        n='summit/system/filebridge/candidate/setup.py';data=REAL.read(n)
        if fixed:data=I.apply(data,I.split((HERE/'filebridge-undo.patch').read_bytes())[n])
        s=module('bridge',data,self.top/'setup.py');s.SOURCE=put(self.top/'filebridge','helper')
        return s
    def test_bridge_undo_with_an_added_type(self):
        listing=self.home/'.config/hyprland-mimeapps.list'
        start='# mine\n[Default Applications]\ntext/x-tex=old.desktop\n#image/png=eyelinux-filebridge.desktop\n'
        for fixed in (False,True):
            with self.subTest(fixed=fixed):
                put(listing,start);t=self.bridge(fixed);stock=t.TYPES
                t.TYPES=stock+('image/x-exr',);t.install(self.home)      # as in the package rehearsal
                t.TYPES=stock;t.undo(self.home)                         # as the saved command would
                self.assertFalse((self.apps/t.ENTRY).exists())
                self.assertEqual(listing.read_text(),start if fixed else
                                 start.replace('text/x-tex','image/x-exr=eyelinux-filebridge.desktop\ntext/x-tex'))

class Identity(Case):
    BOOK=json.loads((HERE/'ledger.json').read_bytes())
    def view(self,edit={}):
        t=I.Tree(P);t.seen=dict(REAL.seen)
        for k,v in edit.items():t.seen[k]=v
        return I.inspect(t,self.BOOK)
    def test_current_sources(self):
        r=self.view();self.assertTrue(r['ok'],r);self.assertEqual(r['overlap'],{})
        self.assertEqual(I.ledger(I.Tree(P)),self.BOOK)
    def test_each_patch_applies_and_reverses(self):
        for name,c in I.CHANGES.items():
            if not c['patch']:continue
            new={f:I.apply(REAL.read(f),h) for f,h in I.targets(REAL,c).items()}
            r=self.view(new);self.assertTrue(r['ok'],r);self.assertEqual(r['changes'][name]['state'],'applied')
            if len(new)>1:
                f=next(iter(new));self.assertEqual(self.view({f:new[f]})['changes'][name]['state'],'partly applied')
    def test_earlier_drafts_refuse_on_top(self):
        t=I.Tree(P);got={d:v for n in I.CHANGES for d,v in I.drafts(t,n).items()}
        self.assertEqual([d for d,v in got.items() if v!='refused'],['summit/system/floating/installed.patch'])
    def test_drift_is_reported(self):
        lua='summit/cutout/cutout.lua'
        r=self.view({lua:REAL.read('summit/system/floating/candidate/cutout.lua')})
        self.assertFalse(r['ok']);self.assertTrue(any('revision.py cannot load' in p for p in r['changes']['camera strip']['problems']))
        d='summit/eyelinux/bin/deploy.py'
        r=self.view({d:REAL.read(d)+b'\n'});self.assertTrue(any('--extend' in p for p in r['changes']['health check']['problems']))
        h=I_HEALTH;self.assertEqual(self.view({h:REAL.read(h)+b'\n'})['changes']['health check']['state'],'drifted')
        self.assertEqual(self.view({h:None})['changes']['health check']['state'],'drifted')
    def test_reader_refuses_links_and_size(self):
        t=I.Tree(self.top);put(self.top/'a','x');(self.top/'b').symlink_to('a')
        with self.assertRaises(ValueError):t.read('b')
        with self.assertRaises(ValueError):t.read('../a')
        put(self.top/'big',b'x'*(I.LIMIT+1))
        with self.assertRaises(ValueError):t.read('big')
    def test_saved_camera_files(self):
        for f in ('manage.py','cutout.lua','local.cutout/Cutout.qml','local.cutout/manifest.json'):
            self.assertEqual((HERE/'camera-original'/f).read_bytes(),REAL.read('summit/cutout/'+f))
I_HEALTH='summit/eyelinux/src/health.py'
if __name__=='__main__':unittest.main()
