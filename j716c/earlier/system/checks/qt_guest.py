"""Compile only the Qt test target in a device-free, synthetic desktop."""
import base64
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import time
sys.path.insert(0,'/')
from guest import spec,ready,emit,check

args=spec()
t0=ready()
os.nice(19)
os.sched_setaffinity(0,[12,13,14])
base=Path('/output')
root=base/'summit/eyelinux'
checks=[]
images={}
snaps={}
steps=[]
def run(cmd,limit=10):
    path=base/('step-%d.log'%len(steps))
    t=time.monotonic()
    with path.open('xb') as f:
        try:
            r=sp.run(cmd,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT,
                     timeout=max(.2,min(limit,16.5-(t-t0))))
        except sp.TimeoutExpired:
            steps.append({'program':cmd[0],'seconds':time.monotonic()-t,'code':'timeout',
                          'log':path.read_text(errors='replace')[-5000:]})
            raise
    check(path.stat().st_size<=128<<10)
    log=path.read_text(errors='replace')
    steps.append({'program':cmd[0],'seconds':time.monotonic()-t,'code':r.returncode,
                  'log':log[-6000:]})
    if r.returncode:raise RuntimeError(log[-700:])
    return log

def main():
    check(args['case'] in ('base','paired','focused','regular','short','shortsuite','fixedshort','fixedbase','games'))
    terminal=Path('/usr/bin/xdg-terminal-exec')
    original_uid=Path('/usr/bin/qmake6').stat().st_uid
    check(terminal.samefile('/opt/terminal-stub') and terminal.stat().st_uid==os.getuid())
    steps.append(dict(program='namespace',log='qmake uid '+str(original_uid)+' terminal uid '+str(terminal.stat().st_uid)))
    for k,pin in args['pins'].items():
        p=Path('/opt')/k
        check(p.is_file() and p.stat().st_size<=512<<10 and
              hashlib.sha256(p.read_bytes()).hexdigest()==pin)
        if not k.endswith('.patch') and k!='terminal-stub':
            dest=root/k
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,dest)
    os.chdir(base)
    if args['case'] not in ('base','fixedbase'):
        for name in (('desktop',) if 'desktop.patch' in args['pins'] else ('notice','corners')):
            run(['patch','-sp1','--batch','--fuzz=0','--no-backup-if-mismatch','-i','/opt/'+name+'.patch'])
    if args['case']=='games':
        run(['patch','-s','-p1','-d','/output/summit','--batch','--fuzz=0','--no-backup-if-mismatch','-i','/opt/games.patch'])
    src=root/'src'
    if args['case'] in ('fixedbase','fixedshort'):
        file=src/'backend.cpp'
        original=file.read_text()
        check(original.count('QDateTime::currentDateTime()')==1)
        file.write_text(original.replace('QDateTime::currentDateTime()','QDateTime::fromSecsSinceEpoch(1797926400)'))
        # Hide neither UI changes nor truncation. Keep the fixture path
        # consistent as the game confirmation exposes it on purpose.
        tests=root/'tests/eyelinux_tests.cpp'
        raw=tests.read_text()
        source='void interaction() {\n        QTemporaryDir tmp;\n        QVERIFY(tmp.isValid());\n        const auto root=tmp.path();'
        check(raw.count(source)==1)
        # Compare stable frames: let transient UI clear, hold keyboard feedback
        # for the same duration and allow the page to finish animating.
        qml=src/'Main.qml'
        check(qml.read_text().count('id: fade; interval: 3400;')==1)
        qml.write_text(qml.read_text().replace('id: fade; interval: 3400;', 'id: fade; interval: 30000;'))
        old='QTest::qWait(110);\n            QImage img=window->grabWindow();'
        check(raw.count(old)==1)
        raw=raw.replace(old,'QTest::qWait(suffix=="help" || suffix=="memory" || suffix=="small3" ? 360 : 110);\n            QImage img=window->grabWindow();')
        tests.write_text(raw.replace(source,'void interaction() {\n        const auto root=QStringLiteral("/tmp/eyelinux_tests.abcdef");\n        QVERIFY(QDir().mkdir(root));'))
    digests={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(root.rglob('*')) if f.is_file()}
    build=base/'build'
    build.mkdir()
    os.chdir(build)
    os.environ.update(LC_ALL='C.UTF-8',LANG='C.UTF-8',MAKEFLAGS='',QT_QPA_PLATFORM='offscreen',
        QSG_RHI_BACKEND='software',QT_QUICK_BACKEND='software',QSG_RENDER_LOOP='basic',MALLOC_ARENA_MAX='2',
        QT_FORCE_STDERR_LOGGING='1',QT_NO_GLIB='1',QML_DISABLE_DISK_CACHE='1',XDG_RUNTIME_DIR='/tmp/runtime',
        FONTCONFIG_FILE='/tmp/fonts.conf',XDG_CACHE_HOME='/tmp/cache',XDG_CONFIG_HOME='/tmp/config',
        DBUS_SESSION_BUS_ADDRESS='unix:path=/tmp/absent',DBUS_SYSTEM_BUS_ADDRESS='unix:path=/tmp/absent')
    Path('/tmp/runtime').mkdir(mode=0o700)
    Path('/tmp/arabic').mkdir()
    shutil.copyfile('/usr/share/fonts/noto/NotoSansArabic-Regular.ttf','/tmp/arabic/NotoSansArabic-Regular.ttf')
    Path('/tmp/fonts.conf').write_text('<fontconfig><dir>/tmp/arabic</dir><dir>/usr/share/fonts/liberation</dir><dir>/usr/share/fonts/Adwaita</dir><dir>/usr/share/fonts/TTF</dir><cachedir>/tmp/fc</cachedir></fontconfig>')
    check(not any(os.environ.get(k) for k in ('WAYLAND_DISPLAY','DISPLAY','HYPRLAND_INSTANCE_SIGNATURE')))
    run(['qmake6',str(root/'tests/eyelinux_tests.pro'),'QMAKE_CXXFLAGS_RELEASE=-O0','CONFIG+=silent'])
    run(['make','-j3','-s'],limit=13)
    check(Path('eyelinux_tests').stat().st_size<8<<20)
    ordinary=['memorySummary','memoryActions','gameHeader','trustedGame','privacy','missing',
              'documentBudget','documentSelection','routing','safeLaunch','managedManager','report','interaction']
    added=['corners','headroomFields','headroomNotice']
    selected={'regular':ordinary,'focused':added,'short':added,
              'shortsuite':ordinary,'fixedbase':['interaction'],'fixedshort':['interaction'],'games':ordinary}.get(args['case'],[])
    raw=run(['./eyelinux_tests','-nocrashhandler','-maxwarnings','20',*selected],limit=13)
    check(not (base/'terminal-executed').exists())
    checks.extend(re.findall(r'^PASS\s+:\s+Tests::(\w+)\(',raw,re.M))
    check('Totals:' in raw and '0 failed, 0 skipped' in raw)
    expected=selected or (ordinary if args['case']=='base' else ordinary+added)
    check(sorted(checks)==sorted(expected+['initTestCase','cleanupTestCase']))
    choice=('ui-memory.png','ui-small-memory.png','ui-small-released.png','ui-help.png') if args['case'].startswith('fixed') else ('ui-headroom-low.png','ui-headroom-small-danish.png','ui-overview.png','ui-headroom-small-rtl.png','ui-headroom-small-english.png')
    for f in sorted(build.glob('ui-*.png')):
        check(256<=f.stat().st_size<=1024*1024)
        snaps[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        if f.name in choice and sum(map(len,images.values()))+f.stat().st_size*1.4<407000:
            images[f.name]=base64.b64encode(f.read_bytes()).decode('ascii')
    if 'interaction' in expected:check('ui-overview.png' in snaps)
    if 'headroomNotice' in expected:check({'ui-headroom-low.png','ui-headroom-small-danish.png'}<=set(snaps))
    return digests

try:
    hashes=main()
except Exception as exc:
    emit('result',ok=False,seconds=time.monotonic()-t0,steps=steps,checks=checks+[repr(exc)[:710]])
else:
    emit('result',ok=True,seconds=time.monotonic()-t0,steps=steps,checks=checks,
         tree=hashes,snapshots=snaps,images=images)
