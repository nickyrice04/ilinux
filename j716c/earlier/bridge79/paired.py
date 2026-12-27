#!/usr/bin/python3 -IB
"""One foreground hardware check after a successful observation. No boot operations."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check as passive
import screening as s

GFX = HERE/'graphics/qual.py'
SHAPE = HERE/'inference/shape/trial.py'
EVIDENCE = HERE/'graphics/evidence/runs'
RUN_TIME = 130
AGE = 120
STEPS = ('S0', 'S2-sys', 'S2-d14', 'S7')
SAFE_END = s.HARD_STOP - s.RESERVE
need = s.require


def clock():
    return time.time(), passive.uptime()


class Window:
    def __init__(self, build, until):
        s.release(build)
        wall, boot = self.initial = clock()
        need(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d',until),'use local HH:MM:SS')
        now = dt.datetime.fromtimestamp(wall)
        end = dt.datetime.combine(now.date(),dt.time.fromisoformat(until))
        need(RUN_TIME <= end.timestamp()-wall <= 900, 'reserve 130 to 900 s today')
        self.deadline = boot + RUN_TIME
        if build=='79':
            need(s.SETTLE <= boot and self.deadline<=SAFE_END,'too late or too early for active checks')

    def remaining(self, minimum):
        wall, boot = clock()
        w0, b0 = self.initial
        need(boot>=b0 and abs(wall-w0-boot+b0)<1.2, 'clock changed')
        need(self.deadline-boot>=minimum, 'window ended')
        return self.deadline-boot

    def until(self, seconds):
        self.remaining(seconds)
        wall,boot = self.initial
        return dt.datetime.fromtimestamp(wall+passive.uptime()-boot+seconds).strftime('%H:%M:%S')


def invoke(label, script, args, seconds, window, *, progress=False):
    # Use the caller's environment. Both live supervisors reject driver overrides.
    window.remaining(seconds+1)
    print('Checking '+label, file=sys.stderr, flush=True)
    job = subprocess.Popen(['/usr/bin/python3','-IB',str(script),*map(str,args)],
               stdin=subprocess.DEVNULL,stdout=None if progress else subprocess.PIPE,
               cwd=HERE.parent.parent,start_new_session=True)
    try:
        raw = passive.capture(job,seconds,label)
    except BaseException as err:
        # Signal only the supervisor's process group. Its private wrappers also
        # have per-dispatch alarms and sandbox termination on parent death.
        for sig in (signal.SIGTERM,signal.SIGKILL):
            try:
                os.killpg(job.pid,sig)
                job.wait(timeout=2)
                break
            except (ProcessLookupError,subprocess.TimeoutExpired):
                pass
        if isinstance(err,subprocess.TimeoutExpired):
            raise s.Stop(label+' timeout',5) from None
        raise
    window.remaining(0)
    if job.returncode:
        info = ''
        if raw and len(raw)<=passive.MAX:
            try:
                why=s.decode(raw).get('reason')
                if isinstance(why,str) and re.fullmatch(r'[a-z_0-9.-]{1,90}',why):
                    info=' ('+why+')'
            except (s.Stop,ValueError,RecursionError):
                pass
        raise s.Stop(label+' exited '+str(job.returncode)+info,
                     job.returncode if job.returncode in (1,2,5,6) else 5)
    if not progress:
        need(0<len(raw)<=passive.MAX,label+' empty or oversized response')
        return s.decode(raw)


def pointer(build):
    return EVIDENCE/('LATEST-s2d14-'+build+'.json')


def latest(build):
    status=s.decode(passive.safe_file(pointer(build)))
    need(status['schema']=='bridge79.pointer/1' and status['status']=='pass' and
         re.fullmatch(build+r'-s2-d14-\d{8}-\d{6}',status['run']), 'S2 receipt missing or failed')
    return status['run']


def record(run):
    return SHAPE.parent/'evidence'/(run+'.json')


def shape_result(doc,build):
    need(doc['schema']=='bridge79.inference.shape-trial/1' and doc['verdict']=='pass' and doc['exit']==0
         and doc['build']==int(build) and doc['scope']=='synthetic_only'
         and doc['models']==0 and doc['authorized'] is False,'packed test response changed')


def result(doc):
    need(doc['hardware_tested'] is True and doc['result']['ok']==148 and doc['result']['bad']==0
         and doc['result']['hash']=='c3ac503c9cd67c2a' and doc['result']['engine']=='d14'
         and re.fullmatch(r'[0-9a-f]{64}',doc['receipt_sha256']),'packed test result changed',1)


def pair_record(snap, run, digest, reference, *, live=False):
    """Check a verified packed receipt against the passive observation it follows."""
    build=snap['build']
    need(re.fullmatch(r'[a-f0-9]{64}',digest) and
         re.fullmatch(build+r'-s2-d14-\d{8}-\d{6}',run),'invalid run or receipt')
    need((build=='58' and reference is None and snap['reference'] is None) or
         (build=='79' and isinstance(reference,str) and re.fullmatch(r'[0-9a-f]{64}',reference)
          and snap['reference'] is not None),'bad reference pair')
    raw=passive.safe_file(record(run))
    need(s.digest(raw)==digest,'wrong packed receipt path')
    doc=s.decode(raw)
    need(doc['schema']=='bridge79.inference.packed/1' and doc['build']==int(build)
         and doc['s2']['run']==run and doc['reference_58']==reference
         and doc['stack']==snap['lanes']['inference']['stack']
         and doc['authorized'] is False and doc['scope']=='synthetic_only',
         'wrong build, stack, reference or S2 run')
    start,end=doc['started_uptime_s'],doc['finished_uptime_s']
    need(s.finite(start) and s.finite(end) and snap['end']<=start<end<=snap['end']+AGE+RUN_TIME
         and (build=='58' or end<=SAFE_END) and (not live or end<=passive.uptime()),
         'packed receipt outside observation window')
    return dict(schema='bridge79.paired/1',build=build,observation=passive.token(snap),
                suite=snap['suite'],s2=run,receipt_sha256=digest,reference_58=reference,
                inference_authorized=False)


def binding(row, *, save=False):
    # The observation key includes the boot fingerprint. Uptime alone cannot
    # distinguish two boots. A binding is written only in the live success path.
    digest=row['receipt_sha256']
    need(re.fullmatch(r'[0-9a-f]{64}',digest),'invalid pair digest')
    name='pair-'+digest+'.json'
    raw=s.encoded(row)
    if save:
        passive.persist(name,raw)
    passive.private_records()
    p=passive.RECORDS/name
    need(os.path.lexists(p),'no same-boot pair for this reference')
    need(stat.S_IMODE(p.lstat().st_mode)==0o400 and passive.safe_file(p)==raw,
         'packed result belongs to a different observation or pair changed')


def reported(build,digest,window):
    d=invoke(build+' recorded calculation',SHAPE,('report',build),4,window)
    shape_result(d,build)
    result(d)
    need(d['historical'] is True and d['attempted'] is False and d['receipt_sha256']==digest,
         'packed reference no longer matches')


def baseline_pair(snap,digest,window):
    need(snap['build']=='58' and snap['reference'] is None,'expected independent build 58')
    run=latest('58')
    reported('58',digest,window)
    row=pair_record(snap,run,digest,None)
    binding(row)
    need(latest('58')==run,'58 pointer changed')
    return row


class FileBudget:
    def __init__(self,seconds=8):
        self.end=passive.uptime()+seconds

    def remaining(self, minimum):
        left=self.end-passive.uptime()
        need(left>=minimum,'file verification expired')
        return left


def verify_reference(key,digest):
    # Read-only preflight on 58, before any second boot. No new dispatch.
    window=FileBudget()
    snap=passive.load(key)
    need(passive.machine()==('58',snap['boot']), 'reference boot has ended')
    row=baseline_pair(snap,digest,window)
    need(passive.tools()==snap['suite'] and passive.machine()==('58',snap['boot']),
         'boot or probe suite changed')
    window.remaining(0)
    return dict(status='verified',pair=row,claims='saved_files_only',
                hardware_tested=False,inference_authorized=False)


def verify_series(key):
    """Follow a returned 58 record back through this trial to its independent 58 control."""
    window=FileBudget(25)
    ret=passive.load(key)
    need(ret['build']=='58' and ret['after_trial'] is not None,'expected a return observation')
    trial=passive.load(ret['after_trial'])
    need(trial['build']=='79','wrong trial')
    base=passive.load('58-'+trial['reference'])
    rows=[base,trial,ret]
    delta=passive.compare(rows)
    # Bind both latest S2 results to the corresponding passive record before
    # reading any reported successes. A later attempt supersedes a success.
    saved={}
    proofs=[]
    reference=None
    for snap in (base,trial):
        build=snap['build']
        saved[build]=passive.safe_file(pointer(build))
        run=latest(build)
        digest=s.digest(passive.safe_file(record(run)))
        proof=pair_record(snap,run,digest,reference)
        binding(proof)
        proofs.append(proof)
        reference=digest
    for proof in proofs:
        reported(proof['build'],proof['receipt_sha256'],window)
    for snap,proof in zip(rows,proofs):
        build=snap['build']
        need(saved[build]==passive.safe_file(pointer(build)) and latest(build)==proof['s2'],
             'latest graphics result changed')
        binding(proof)
        need(s.digest(passive.safe_file(record(proof['s2'])))==proof['receipt_sha256'],
             'recorded calculation changed')
    need(all(passive.load(passive.token(r))==r for r in rows),
         'observation or suite changed')
    window.remaining(0)
    return dict(status='verified',observations=[passive.token(r) for r in rows],
                pairs=proofs,delta=delta,checks_per_pair=148,
                claims='saved_passive_and_synthetic_results_only',hardware_tested=False,
                inference_authorized=False,promotion_authorized=False,
                efi_state_checked=False)


def observation(key, reference):
    build, boot = passive.machine()
    snap=passive.load(key)
    need((snap['build'],snap['boot'])==(build,boot), 'wrong boot')
    need(0<=passive.uptime()-snap['end']<=AGE, 'need a recent observation')
    if build=='79':
        need(isinstance(reference,str) and re.fullmatch(r'[0-9a-f]{64}',reference),
             'use the recorded 58 packed receipt digest on 79')
        baseline=passive.load('58-'+snap['reference'])
        passive.compare([baseline,snap])
    else:
        need(snap['reference'] is None and reference is None, 'need an independent 58 baseline')
    passive.guard(build)
    return snap


def exercise(key, reference, until):
    snap=observation(key,reference)
    build=snap['build']
    window=Window(build,until)

    def verify():
        window.remaining(1)
        need(passive.machine()==(build,snap['boot']) and passive.tools()==snap['suite'],
             'boot or probe suite changed')
        passive.guard(build)

    def shape(label, *args, seconds=4):
        d=invoke(label, SHAPE, args, seconds, window)
        shape_result(d, str(args[1]) if args[0]=='report' else build)
        return d

    args=[]
    if build=='79':
        prior=baseline_pair(passive.load('58-'+snap['reference']),reference,window)
        args=['--reference',str(record(prior['s2']))]

    plan=invoke('graphics plan',GFX,('plan','s2-d14'),2,window)
    need(plan['subset']=='s2-d14' and 0<plan['bound_s']<=53 and
         [row['id'] for row in plan['steps']]==list(STEPS),'unexpected graphics plan')
    guard=invoke('driver files',GFX,('d14-guard',),4,window)
    need(guard['ok'] is True, 'driver guard')
    verify()
    prev=passive.safe_file(pointer(build)) if os.path.lexists(pointer(build)) else None
    window.remaining(117)
    invoke('paired Vulkan',GFX,('gpu','s2-d14','--until',window.until(56)),60,window,progress=True)
    run=latest(build)
    need(prev!=passive.safe_file(pointer(build)),'no new graphics receipt')
    verify()

    opts=['--s2',str(pointer(build)),*args,'--until',window.until(53)]
    check=shape('packed eligibility','check',*opts)
    need(check['s2']==run and check['hardware_tested'] is False and check['attempted'] is False,
         'inconsistent eligibility')
    verify()
    live=shape('one packed dispatch','run',*opts,seconds=47)
    result(live)
    need(live['attempted'] is True and live['s2']==run and
         live['receipt']==str(record(run).relative_to(HERE.parent.parent)), 'unexpected dispatch result')
    digest=live['receipt_sha256']
    reported(build,digest,window)
    row=pair_record(snap,run,digest,reference,live=True)
    need(latest(build)==run and passive.load(key)==snap,'evidence changed')
    if build=='79':
        binding(prior)
        need(latest('58')==prior['s2'],'reference changed')
    verify()
    binding(row,save=True)
    window.remaining(0)
    return dict(status='pass',build=build,observation=key,graphics=run,
                checks=148,receipt=live['receipt'],receipt_sha256=digest,reference=reference,
                claims='paired_vulkan_and_synthetic_only', inference_authorized=False)


def main(args=None):
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest='mode',required=True)
    modes.add_parser('plan')
    q=modes.add_parser('verify-reference',help='before leaving 58, check the saved pair only')
    q.add_argument('--observation',required=True)
    q.add_argument('--reference',required=True)
    v=modes.add_parser('verify-series',help='after returning, check both saved pairs and all three observations')
    v.add_argument('--return-key',required=True)
    p=modes.add_parser('exercise')
    p.add_argument('--observation',required=True)
    p.add_argument('--reference',help='SHA-256 of the 58 packed result, required on 79')
    p.add_argument('--until',required=True)
    opt=parser.parse_args(args)
    if opt.mode=='plan':
        print(json.dumps(dict(builds=['58','79'],max_wall_s=RUN_TIME,earliest_s=s.SETTLE,
            last_trial_start_s=SAFE_END-RUN_TIME,observation_age_max_s=AGE,
            graphics=STEPS,packed='one synthetic dispatch',can_run_models=False,
            boot_writes=False,hardware_tested=False)))
        return 0
    code=0
    try:
        os.umask(0o077)
        passive.check_environment()
        if opt.mode=='verify-reference':
            report=verify_reference(opt.observation,opt.reference)
        elif opt.mode=='verify-series':
            report=verify_series(opt.return_key)
        else:
            report=exercise(opt.observation,opt.reference,opt.until)
    except (s.Stop, KeyError, TypeError, AttributeError, IndexError, ValueError, OSError, OverflowError,
            RecursionError, KeyboardInterrupt, subprocess.SubprocessError) as err:
        code=getattr(err,'code',2)
        report=dict(status='halt',reason=str(err) if isinstance(err,s.Stop) else type(err).__name__)
    if os.uname().release==s.release('79'):
        report['action']='End the trial. Restart normally to return to build 58.'
    print(json.dumps(report))
    return code


if __name__=='__main__':
    raise SystemExit(main())
