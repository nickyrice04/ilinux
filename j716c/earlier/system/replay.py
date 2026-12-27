"""Recalculate overnight results from local receipts only. No live trial mode."""
from pathlib import Path
import hashlib,json,os,sys,subprocess
HERE=Path(__file__).resolve().parent
CHECKS=HERE/'checks'
CHILD=r'''
import os,sys,runpy
def audit(event,args):
    if event=='open':
        p,m,f=args
        if isinstance(p,(bytes,str,os.PathLike)):
            name=os.fsdecode(p)
            if name.startswith(('/proc/','/sys/','/run/','/dev/')) and name!='/dev/null':
                raise PermissionError('live path')
        if (f or 0)&(os.O_WRONLY|os.O_RDWR|os.O_APPEND|os.O_TRUNC|os.O_CREAT):
            raise PermissionError('write')
    if event.startswith(('socket.','subprocess.','os.spawn','os.exec','os.fork')) or event in (
            'os.kill','os.killpg','os.system','os.unlink','os.remove','os.rename','os.mkdir',
            'os.rmdir','os.chmod','os.truncate','os.symlink','os.link','os.utime','pty.spawn'):
        raise PermissionError('mutating or live operation '+event)
sys.addaudithook(audit)
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')
'''
CHECKERS={
 'check':'cachebuild colours docked glcompile headset health history/cpu history/native keymap keymap/edges keymap/seals movies open open/final panel parking release selector selector/native selector/second settled shader startup startup/mixed startup/recovery',
 'recheck':'cachebuild/hints','score':'cachebuild/hints/peaks',
 'verify':'colours/second colours/functions colours/endtoend desktop/bar/carry movies/final',
 'audit':'consent desktop','replay':'pinlab movies/final/bridge',
 'check_stage':'open/package',
}
# Small outputs. All programs and comparison targets are fixed.
def comparisons():
    for program,locations in CHECKERS.items():
        for loc in locations.split():
            folder=CHECKS/loc
            yield folder/(program+'.py'),folder/'results.json',()
    for left,right in [
        ('tools/transition/compare','tools/transition/result'),
        ('checks/build-input/score','checks/build-input/results'),
        ('checks/build-input/tails','checks/build-input/tails'),
        ('checks/health/preview/compare','checks/health/preview/results'),
        ('checks/health/preview/check','checks/health/preview/verified'),
        ('checks/verify_qt','checks/qt_results'),('checks/verify_audio','checks/graph-results'),
        ('checks/desktop/bar/check','checks/desktop/bar/results'),
        ('checks/desktop/revision/check','checks/desktop/revision/results'),
        ('checks/history/staging','checks/history/modules'),
        ('checks/history/traffic','checks/history/traffic'),
        ('webtiming/clock/replay','webtiming/clock/results'),
        ('neural/tiles/audit','neural/tiles/results'),('neural/tiles/repair/check','neural/tiles/repair/results'),
        ('neural/runtime/scan_report','neural/runtime/checks'),
        ('energyreview/trial/audit','energyreview/trial/results'),
        ('energyreview/trial/precision/replay','energyreview/trial/precision/measured')]:
        yield HERE/(left+'.py'),HERE/(right+'.json'),()
    path=HERE/'neural/runtime/results.json'
    archive=HERE/'neural/evidence'
    evidence=json.loads(path.read_bytes())['evidence']
    if any(Path(name).name!=name or not name.endswith('.json') for name in evidence):raise ValueError('input list')
    yield path.with_name('report.py'),path,tuple(str(archive/name) for name in evidence)

def sha(data):return hashlib.sha256(data).hexdigest()
def rel(p):return p.relative_to(HERE).as_posix()
def evaluate(entry,args):
    if entry.resolve()!=entry or not entry.is_file():raise ValueError('script '+rel(entry))
    cmd=['taskset','-c','1','nice','-n','19','prlimit','--as=402653184','--cpu=45','--core=0',
         '--fsize=8388608','--',sys.executable,'-IBS','-c',CHILD,str(entry),*args]
    p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                     timeout=55,cwd=entry.parent,env={'PATH':'/usr/bin','LANG':'C.UTF-8'})
    if p.returncode!=0:
        raise ValueError('exit %s '%p.returncode+p.stderr.decode('utf-8','replace')[-375:])
    return p.stdout
def run():
    table={}
    errors=0
    for tool,want,args in comparisons():
        try:
            if want.resolve()!=want or not want.is_file() or want.stat().st_size>2<<20:raise ValueError('target')
            b=want.read_bytes()
            got=evaluate(tool,args)
            if got!=b:
                reason='different serialization' if json.loads(got)==json.loads(b) else 'changed result'
                raise ValueError(reason+' '+str((len(b),len(got))))
            if rel(want) in table:raise ValueError('duplicate')
            table[rel(want)]=dict(verifier=rel(tool),source=sha(tool.read_bytes()),result=sha(b))
        except (ValueError,OSError,subprocess.SubprocessError) as e:
            print(rel(tool),e,file=sys.stderr)
            errors+=1
    print('Identical results',len(table),'exceptions',errors,file=sys.stderr)
    if errors:raise SystemExit(1)
    return table
if __name__=='__main__':
    if len(sys.argv)!=1:raise SystemExit('no arguments')
    print(json.dumps(run(),indent=2,sort_keys=True))
