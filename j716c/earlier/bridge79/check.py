#!/usr/bin/python3 -IB
"""Foreground read-only screening. Never changes boot policy or runs a workload."""
import argparse
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(HERE))
import screening as s

TOOL = 'd6e7c4ad830dbdc7939eaec54feee7e560b4eba6b817e6b1028159def535dc9f'
PLAN = ROOT/'bootlab/validated'/TOOL/'plans/c82817b6f0e1-guarded.json'
KERNEL = ROOT/'kernel'
DEVICES = ROOT/'ane/devices/readiness.py'
RECORDS = HERE/'observations'
VER = 'eyelinux.bridge79.passive/3'
MAX = 1_048_576
need = s.require


def uptime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def check_environment():
    need(os.getuid() == os.geteuid() == 1000 and Path.home() == Path('/home/omarchy'),
         'use the desktop account')
    need(os.uname().machine=='aarch64' and os.sysconf('SC_PAGE_SIZE') == 16384,
         'wrong architecture or page size')


def machine():
    release = os.uname().release
    builds = [b for b in s.BUILDS if s.release(b)==release]
    need(len(builds)==1, 'unknown running release')
    # Per-boot correlation only. Never persist the boot UUID or command line.
    boot = Path('/proc/sys/kernel/random/boot_id').read_bytes().strip()
    need(re.fullmatch(rb'[0-9a-f-]{36}',boot), 'missing boot identity')
    return builds[0], s.digest(b'eye79-passive\0'+boot)


def safe_file(p, max_size=MAX):
    st = p.lstat()
    need(p.resolve()==p and stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
         and st.st_nlink==1 and 0<st.st_size<=max_size and not st.st_mode & 0o022,
         'unrecognized source or evidence')
    fd = os.open(p, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        need(os.path.samestat(st,os.fstat(fd)), 'file changed')
        data=f.read(max_size+1)
        need(len(data)==st.st_size and os.fstat(fd).st_ctime_ns==st.st_ctime_ns,'file changed')
    return data


def tools():
    def sha(p):
        return s.digest(safe_file(p))
    core = ''.join(f'{p.name} {sha(p)}\n' for p in sorted((KERNEL/'ktrial').glob('*.py')))
    need(s.digest(core.encode())==TOOL
         and sha(KERNEL/'ktrial.py')=='c1a45a172b1d476d5fc832c1f6704efb709da8c778c8aafbe9f7291035b8ef07'
         and sha(PLAN)=='302c604504617f14ade0b4cc27f1d749af6bf892bd4ec3472710b4aca99d7eca',
         'boot tool or signed trial plan changed')
    paths=[HERE/'check.py', HERE/'screening.py', HERE/'paired.py', DEVICES,
           HERE/'graphics/pins.json', HERE/'graphics/qual.py', HERE/'graphics/tools/b79limits.py',
           HERE/'graphics/tools/b79evidence.py', HERE.parent/'graphics/src/lab/gfx.py',
           HERE.parent/'graphics/src/lab/png.py',
           HERE/'cpu/tools/buildid.py', s.IO_CONTRACT,
           HERE/'inference/bindings.py', HERE/'inference/reviewed_mlx.py', HERE/'inference/candidate.py',
           HERE/'power/qualify.py', HERE/'media/parity.py']
    paths.extend(HERE/lane/'probe.py' for lane in s.LANES)
    paths.extend(sorted((HERE/'media/bridge').glob('*.py')))
    paths.extend(HERE/'inference/shape'/p for p in (
        '__init__.py','trial.py','watch.py','proof.py','s2.py','scope_receipt.py','check.py','limits.py',
        'runner.c','reference.h','qwen_packed.comp'))
    files={str(p.relative_to(ROOT)):sha(p) for p in paths}
    return s.digest(s.encoded(dict(core=TOOL,files=files)))


def guard(build):
    def read(name):
        return Path('/sys/'+name).read_text().strip()
    need(read('class/power_supply/macsmc-ac/online')=='1','connect AC')
    need(read('module/watchdog/parameters/handle_boot_enabled')=='Y'
         and read('module/watchdog/parameters/open_timeout')==('900' if build=='79' else '0')
         and Path('/proc/sys/kernel/panic').read_text().strip()==('10' if build=='79' else '0'),
         'watchdog or panic policy mismatch',1)
    need(any(p.read_text().strip()=='enabled' for p in Path('/sys/class/drm').glob('card*-eDP-*/enabled')),
         'internal panel not enabled',1)
    die = [int((p/'temp1_input').read_text()) for p in Path('/sys/class/hwmon').glob('hwmon*')
           if (p/'name').read_text().strip()=='macsmc_soc_die']
    need(len(die)==1 and 0 < die[0] < 80000, 'die temperature hold')


def capture(child, secs, label, maximum=MAX):
    """Stop reading at the limit, including when a child never closes stdout."""
    if child.stdout is None:
        child.wait(timeout=secs)
        return None
    deadline = uptime()+secs
    data = bytearray()
    with child.stdout, selectors.DefaultSelector() as poll:
        poll.register(child.stdout, selectors.EVENT_READ)
        while True:
            remaining = deadline-uptime()
            if remaining <= 0 or not poll.select(remaining):
                raise subprocess.TimeoutExpired(label,secs)
            piece = os.read(child.stdout.fileno(),min(65536,maximum+1-len(data)))
            if not piece:
                break
            data.extend(piece)
            need(len(data)<=maximum, label+' oversized response')
    child.wait(timeout=max(0,deadline-uptime()))
    return bytes(data)


def run(script, *args, end, label, timeout=6.0):
    secs = min(timeout, end - uptime())
    need(secs > 0.1, 'time budget exhausted')
    env={'LC_ALL':'C.UTF-8','PATH':'/usr/bin', 'HOME':str(Path.home()),
         'XDG_RUNTIME_DIR':'/run/user/1000', 'SYSTEMD_PAGER':'cat',
         'DBUS_SESSION_BUS_ADDRESS':'unix:path=/run/user/1000/bus'}
    child = subprocess.Popen(['/usr/bin/python3','-IB',str(script),*map(str,args)],
                             cwd=script.parent, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        raw=capture(child,secs,label)
    except BaseException as exc:
        try:
            os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait(timeout=1)
        if isinstance(exc,subprocess.TimeoutExpired):
            raise s.Stop(label + ' timeout') from None
        raise
    need(0<len(raw)<=MAX and uptime()<=end, label+' empty, overlong or late')
    return child.returncode,raw


def inspect(build,boot,reference=None,after_trial=None):
    start=uptime()
    s.window(build,start)
    deadline=start+s.TOTAL
    fingerprint=tools()
    if build=='79':
        need(reference and reference['build']=='58','supply the pre-trial 58 reference')
    if reference:
        need(reference['build']=='58' and reference['reference'] is None
             and reference['suite']==fingerprint and reference['boot']!=boot,
             'same boot or different probe suite')
    if after_trial is not None:
        need(reference and build=='58' and after_trial['build']=='79' and
             boot!=after_trial['boot'],'expected a return to 58')
        lineage([reference,after_trial])
    guard(build)
    trial_rows=0
    if build=='79':
        code,raw=run(KERNEL/'ktrial.py','verify-boot',PLAN, end=deadline, label='boot identity', timeout=14)
        need(code==0,'trial boot identity failed',1)
        trial_rows=s.boot_check(raw.decode('utf8'))
    checks={}
    for name in s.LANES:
        code, raw=run(HERE/name/'probe.py', end=deadline,label=name)
        data=s.decode(raw)
        s.header(name,data,code)
        s.lane_check(name,data,build,start,uptime())
        checks[name]=s.io_public(data) if name=='io' else data
    code,raw=run(DEVICES,'check',end=deadline,label='devices')
    need(code==0,'device check failed',1 if code==1 else 2)
    devices=s.fixed_devices(s.decode(raw))
    guard(build)
    need(machine()==(build,boot) and fingerprint==tools(),'boot or probe changed')
    snapshot=dict(schema=VER,build=build,boot=boot,suite=fingerprint,start=start,end=uptime(),
                  devices=devices,trial_rows=trial_rows,lanes=checks,
                  after_trial=token(after_trial) if after_trial is not None else None,
                  reference=s.digest(s.encoded(reference)) if reference else None)
    verify(snapshot,fingerprint)
    return snapshot


def verify(snapshot,fingerprint):
    need(set(snapshot)=={'schema','build','boot','suite','start','end','devices','lanes',
                         'trial_rows','reference','after_trial'} and snapshot['schema']==VER and
         snapshot['suite']==fingerprint, 'snapshot or suite mismatch')
    build=snapshot['build']
    s.window(build,snapshot['start'],snapshot['end'])
    need(re.fullmatch('[0-9a-f]{64}',snapshot['boot']), 'bad boot fingerprint')
    ref=snapshot['reference']
    need((build=='58' and ref is None) or
         (isinstance(ref,str) and re.fullmatch('[0-9a-f]{64}',ref)), 'missing reference')
    prior=snapshot['after_trial']
    need(prior is None or (build=='58' and ref is not None and isinstance(prior,str)
         and re.fullmatch('79-[0-9a-f]{64}',prior)),'invalid trial key on return')
    need(s.encoded(snapshot['devices'])==s.encoded(dict(camera=True,typec_ports=4,wifi=1,bluetooth=1,sound_cards=2)),
         'missing onboard device',1)
    need(type(snapshot['trial_rows']) is int and snapshot['trial_rows']==(24 if build=='79' else 0),
         'missing boot checks')
    need(set(snapshot['lanes'])==set(s.LANES),'incomplete results')
    for name,data in snapshot['lanes'].items():
        s.lane_check(name,data,build,snapshot['start'],snapshot['end'])
        if name=='io':
            need(s.io_public(data)==data,'unexpected I/O fields')


def token(snapshot):
    return snapshot['build']+'-'+s.digest(s.encoded(snapshot))


def private_records():
    st=RECORDS.lstat()
    need(RECORDS.resolve()==RECORDS and stat.S_ISDIR(st.st_mode)
         and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,'private evidence directory required')
    return st


def persist(name, raw):
    """Do not replace a failed write or any earlier observation, even on retry."""
    need(re.fullmatch(r'(?:58|79|pair)-[0-9a-f]{64}\.json',name) and 0<len(raw)<=MAX,
         'invalid evidence name or size')
    st=private_records()
    folder=os.open(RECORDS,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        need(os.path.samestat(st,os.fstat(folder)),'evidence directory changed')
        fd=os.open(name,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o400,dir_fd=folder)
        with os.fdopen(fd,'wb') as w:
            need(w.write(raw)==len(raw),'short evidence write')
            w.flush()
            os.fsync(w.fileno())
        os.fsync(folder)
        need(os.path.samestat(st,private_records()) and safe_file(RECORDS/name)==raw,'record readback')
    finally:
        os.close(folder)


def save(snapshot):
    RECORDS.mkdir(mode=0o700,exist_ok=True)
    persist(token(snapshot)+'.json',s.encoded(snapshot))
    return token(snapshot)


def load(key):
    need(type(key) is str and re.fullmatch(r'(58|79)-[a-f0-9]{64}',key),'expected a complete observation key')
    private_records()
    path=RECORDS/(key+'.json')
    need(stat.S_IMODE(path.lstat().st_mode)==0o400,'expected a read-only observation')
    raw=safe_file(path)
    need(s.digest(raw)==key[3:],'observation checksum')
    snap=s.decode(raw)
    verify(snap,tools())
    need(token(snap)==key,'noncanonical observation')
    return snap


def lineage(rows):
    need(len(rows) in (2,3) and rows[0]['build']=='58' and rows[0]['reference'] is None,
         'expected an independent build 58 baseline')
    need(len(set(r['boot'] for r in rows))==len(rows),'duplicate boot')
    need(len(set(r['suite'] for r in rows))==1,'probe suite changed')
    need(all(r['reference']==s.digest(s.encoded(rows[0])) for r in rows[1:]),
         'observations from different references')
    if len(rows)==3:
        need([r['build'] for r in rows]==['58','79','58'], 'expected 58, 79, 58')
        need(rows[2]['after_trial']==token(rows[1]),'return belongs to another trial')
    for field,lane in [('stack','inference'),('userspace_fingerprint','graphics')]:
        need(len(set(r['lanes'][lane][field] for r in rows))==1,lane+' stack changed',1)
    need(len(set(s.digest(s.encoded(r['lanes']['media']['snapshot']['packages'])) for r in rows))==1,
         'media packages changed',1)


def compare(rows):
    lineage(rows)
    stop=uptime()+6
    result={}
    with tempfile.TemporaryDirectory(prefix='bridge79-',dir='/tmp') as folder:
        def export(name):
            files=[]
            for i,r in enumerate(rows):
                p=Path(folder)/(name+str(i)+'.json')
                p.write_bytes(s.encoded(r['lanes'][name]))
                files.append(p)
            return files
        media=export('media')
        for i in range(1,len(rows)):
            code,raw=run(HERE/'media/parity.py','compare',media[0],media[i], end=stop, label='media delta')
            d=s.decode(raw)
            need(d['schema']=='bridge79-media-parity/1' and len(d['results'])==1
                 and d['exit']==code==d['results'][0]['exit'] and d['results'][0]['check']=='compare',
                 'media comparison missing')
            need(code==0,'media delta failed',1 if code==1 else 2)
            result['media'+str(i)]={k:len(d['results'][0][k]) for k in ('known','attention')}
        if rows[1]['build']=='79':
            code,raw=run(HERE/'power/qualify.py',*export('power'), end=stop, label='power delta')
            d=s.decode(raw)
            need(d['schema']=='bridge79.power.qualify/1' and d['exit']==code,'power comparison missing')
            need(code==0 and d['verdict']=='qualified','power delta failed',1 if code==1 else 2)
            result['power']=d['counts']
    return result


def summary(snap):
    lanes=snap['lanes']
    return dict(build=snap['build'],uptime_s=int(snap['start']),elapsed_s=round(snap['end']-snap['start'],3),
                trial_rows=snap['trial_rows'],lanes=list(s.LANES),devices=snap['devices'],
                requester='masked' if snap['build']=='79' else 'active',
                io_pass=lanes['io']['counts']['pass'], io_modules=len(lanes['io']['kernel']['io_modules_loaded']),
                xhci=lanes['io']['usb']['xhci']['xhci_hcd'],
                claims='passive_only', inference_authorized=False,
                inference_holds=lanes['inference']['holds'], graphics_warnings=len(lanes['graphics']['warnings']),
                media_attention=len(lanes['media']['attention']),power_findings=lanes['power']['summary'])


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save',action='store_true',help='keep this observation in the private observations folder')
    parser.add_argument('--baseline',metavar='KEY',help='compare with the independent 58 observation made before the trial')
    parser.add_argument('--return-from',metavar='TRIAL',help='on 58, follow this 79 observation back to its baseline')
    parser.add_argument('--check',metavar='KEY',help='validate a saved observation without taking another one')
    parser.add_argument('--compare',nargs='+',metavar='KEY',help='compare 58 and 79 observations, optionally with a 58 return')
    opts=parser.parse_args(argv)
    if sum(x is not None for x in (opts.baseline,opts.return_from,opts.check,opts.compare))>1 or (
            opts.save and (opts.check is not None or opts.compare is not None)):
        parser.error('choose live screening or one offline operation')
    os.umask(0o077)
    check_environment()
    if opts.compare:
        need(len(opts.compare) in (2,3),'expected two or three observations')
        docs=[load(key) for key in opts.compare]
        print(json.dumps(dict(status='compared',delta=compare(docs),claims='passive_only')))
        return 0
    if opts.check is not None:
        print(json.dumps(dict(status='verified',observation=summary(load(opts.check)))))
        return 0
    build,boot=machine()
    trial=None
    if opts.return_from is not None:
        need(build=='58','return observation requires build 58')
        trial=load(opts.return_from)
        need(trial['build']=='79','expected 79 trial')
        baseline=load('58-'+trial['reference'])
    else:
        baseline=load(opts.baseline) if opts.baseline is not None else None
    if baseline:
        need(baseline['build']=='58' and baseline['reference'] is None,'use a pre-trial reference')
    snap=inspect(build,boot,baseline,trial)
    report=dict(status='observed',observation=summary(snap))
    if opts.save:
        report['key']=save(snap)
    if baseline:
        # Retain the evidence key even when a comparison finds a regression.
        try:
            report['delta']=compare([baseline,trial,snap] if trial is not None else [baseline,snap])
        except s.Stop as e:
            report.update(status='halt',reason=str(e))
            if build=='79':
                report['action']='End the trial and restart normally to return to build 58.'
            print(json.dumps(report))
            return e.code
    if build=='79':
        need(uptime() < s.HARD_STOP-s.RESERVE,'time to return')
        report['action']='Finish the supervised check and restart normally to return to build 58.'
    print(json.dumps(report))
    return 0


def cli():
    try:
        return main()
    except (s.Stop,KeyError,ValueError,TypeError,IndexError,OSError,OverflowError,
            RecursionError,subprocess.SubprocessError,KeyboardInterrupt) as exc:
        reason=str(exc) if isinstance(exc,s.Stop) else type(exc).__name__
        action=('End the trial and return to build 58.' if os.uname().release==s.release('79') else
                'Review before any trial.')
        print(json.dumps(dict(status='halt',reason=reason,action=action)))
        return getattr(exc,'code',2)


if __name__=='__main__':
    sys.exit(cli())
