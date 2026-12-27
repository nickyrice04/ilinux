#!/usr/bin/python3 -IBS
"""Report what one command and its finished children read, wrote and used. No root or tracing.

  iocost.py [--out FILE] -- COMMAND [ARG ...]

read_calls_bytes counts bytes returned by read-style calls, including page cache
hits. This is where repeated hashing shows up. device_read_bytes and
dirtied_bytes are Linux's storage counters for the same processes. dirtied_bytes
is counted when a page is dirtied, so it is not flash wear, and work done later
by kernel threads (Btrfs compression, metadata, checksums) is missing.
Memory-mapped reads are missing from read_calls_bytes. A child that outlives its
parent is missing from every row.
The command keeps this terminal. The report goes to stderr or FILE. The exit
status is the command's.
"""
import json,os,resource,subprocess,sys,time
NAMES=dict(rchar='read_calls_bytes',wchar='write_calls_bytes',syscr='read_calls',syscw='write_calls',
           read_bytes='device_read_bytes',write_bytes='dirtied_bytes',
           cancelled_write_bytes='cancelled_dirty_bytes')
def counters():
    # Linux adds a child's totals to its parent when the parent reaps it.
    with open('/proc/self/io','rb',buffering=0) as f:raw=f.read(4096)
    rows=dict(line.split(b': ') for line in raw.splitlines())
    return {name:int(rows[key.encode()]) for key,name in NAMES.items()}
def usage():
    u=resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(cpu_user_s=u.ru_utime,cpu_system_s=u.ru_stime,major_faults=u.ru_majflt,
                sleeps=u.ru_nvcsw,preemptions=u.ru_nivcsw)
def measure(argv,**options):
    io,cpu,start=counters(),usage(),time.monotonic()
    code=subprocess.run(argv,**options).returncode
    wall=time.monotonic()-start
    now,then=usage(),counters()
    row=dict(exit=code,wall_s=round(wall,6))
    row.update({k:round(now[k]-cpu[k],6) for k in now})
    row.update({k:then[k]-io[k] for k in then})
    return row
def main(args):
    out=None
    if args[:1]==['--out'] and len(args)>1:out,args=args[1],args[2:]
    if args[:1]!=['--'] or len(args)<2:
        print(__doc__,file=sys.stderr);return 2
    try:row=measure(args[1:])
    except OSError as e:
        print('iocost: '+str(e.strerror),file=sys.stderr);return 127
    text=json.dumps(row,indent=1)+'\n'
    if out is None:sys.stderr.write(text)
    else:
        with open(out,'x') as f:f.write(text)
    return row['exit'] if row['exit']>=0 else 128-row['exit']
if __name__=='__main__':sys.exit(main(sys.argv[1:]))
