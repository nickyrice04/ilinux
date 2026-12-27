"""One niced, two-CPU compiler job. No access to the desktop or any accelerator."""
from pathlib import Path
import ctypes,os,re,resource,signal,subprocess,sys,time
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'lab'))
from enter import cap,clean,snapshot,report
from guard import USERCG,limits,expect,need,procgroup,small

def main():
    cap(resource.RLIMIT_CORE,0)
    cap(resource.RLIMIT_AS,16<<30)  # Lean's serialized modules can reserve sparse addresses
    cap(resource.RLIMIT_FSIZE,256<<20)
    cap(resource.RLIMIT_CPU,50)
    cap(resource.RLIMIT_NOFILE,512)
    name,group,*args=sys.argv[1:]
    need(re.fullmatch(r'eye[0-9a-f]{16}a\.scope',name) and group==name[:-7]+'.slice','identity')
    cg=USERCG/group/name
    par=os.getppid()
    need(par>1 and ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)==0 and os.getppid()==par,'parent')
    need(args[:6]==['/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL']
         and args[-3:]==['/usr/bin/python3','-ISB','/case.py'] and args.count('--bind')==1,'sandbox')
    contract=limits(4096,30,64)
    need(cg==procgroup('self') and cg.resolve()==cg,'wrong scope')
    expect(cg,contract)
    need(small(cg/'cgroup.procs')==str(os.getpid()),'not alone')
    report('inside',pid=os.getpid(),inode=cg.stat().st_ino,scope=name,limits=contract,at=time.monotonic())
    signal.alarm(5)
    need(os.read(0,1)==b'G' and os.getppid()==par,'start')
    signal.alarm(0)
    code=subprocess.run(args,timeout=72,env={'PATH':'/usr/bin','LC_ALL':'C'}).returncode
    need(code==0,'compiler guest')
    result=snapshot(cg)
    need(clean(result) and small(cg/'cgroup.procs')==str(os.getpid()),'limit or survivor')
    report('finished',usage=result,at=time.monotonic())

if __name__=='__main__':main()
