"""Generate a review copy and unified diff. No home directory or deployment calls."""
from pathlib import Path
import difflib
import hashlib
import sys

HERE=Path(__file__).resolve().parent
SRC=HERE.parents[1]/'cpu/buildjob/eyelinux-build'
PIN='7f0588841cc709e592e06e600d416001cc5d52a81777bafbb96ba6117db42a6c'
SCHED='''
# Linux sched_attr v1, build 58. Policy, flags, nice, static priority,
# runtime and deadline are preserved across a change to uclamp.max.
_ATTR = struct.Struct("=IIQiIQQQII")
_KEEP_POLICY = 0x08
_KEEP_PARAMS = 0x10
_UTIL_MAX = 0x40
_HINT = 754


def fail(message):
    raise ValueError(message)


def get_attr(lib):
    raw = ctypes.create_string_buffer(_ATTR.size)
    if lib.sched_getattr(0, raw, _ATTR.size, 0) != 0:
        raise OSError(ctypes.get_errno(), "Could not read this job's scheduling attributes")
    a = _ATTR.unpack(raw.raw)
    if (a[0] != _ATTR.size or a[1] not in (os.SCHED_OTHER, os.SCHED_BATCH) or a[2] or
            not 0 <= a[-2] <= a[-1] <= 1024):
        fail("Use an ordinary scheduler without reset-on-fork for this option.")
    return a


def library():
    lib = ctypes.CDLL(None, use_errno=True)
    if not hasattr(lib, "sched_getattr") or not hasattr(lib, "sched_setattr"):
        fail("This libc lacks per-task scheduling attributes.")
    return lib


def hint(attrs):
    if attrs[-2] > _HINT:
        fail("The inherited minimum is above this hint. Use the original build policy.")
    return min(_HINT, attrs[-1])


def set_hint(lib, before, priority):
    current = get_attr(lib)
    expected = list(before)
    expected[3] = priority
    if tuple(expected) != current:
        fail("Scheduling attributes changed before launch.")
    target = hint(before)
    if target != before[-1]:
        request = list(current)
        request[2] = _KEEP_POLICY | _KEEP_PARAMS | _UTIL_MAX
        request[-1] = target
        raw = _ATTR.pack(*request)
        if lib.sched_setattr(0, raw, 0) != 0:
            raise OSError(ctypes.get_errno(), "This job could not set uclamp.max")
    expected[-1] = target
    if get_attr(lib) != tuple(expected):
        fail("Could not preserve this job's scheduling attributes.")
    # A containing cgroup may already apply a lower maximum.
    report = Path("/proc/self/sched").read_text()
    high = [int(line.rsplit(":", 1)[1]) for line in report.splitlines()
            if line.startswith("effective uclamp.max")]
    if len(high) != 1 or not 0 <= high[0] <= target:
        fail("The effective utilization hint could not be confirmed.")


def extra_cpus(allowed, count):
    if count not in (0, 3, 4, 6):
        fail("Choose 3, 4 or 6 additional CPUs.")
    return set(allowed).intersection(range(12 + count))

'''
def replace(s,a,b):
    if s.count(a)!=1:raise ValueError(a[:32])
    return s.replace(a,b)


def generate():
    raw=SRC.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:
        raise ValueError("unreviewed source")
    base=raw.decode()
    s=replace(base,'import json','import ctypes\nimport json\nimport struct')
    s=replace(s,'[--dry-run] -- COMMAND','[--dry-run] [--allow-fast-cores 3|4|6] -- COMMAND')
    s=replace(s,'Run a trusted build on CPUs 0-11 at nice 10, keeping any lower priority.',
              '''Run a trusted build at nice 10, keeping any lower priority. Default CPUs 0-11.
An optional number of faster CPUs can also take work. This requests a
per-process utilization maximum of 754, respecting lower limits. It never
adds CPUs outside the inherited mask. Job count stays under your control.''')
    s=replace(s,'  eyelinux-build -- make -j12','  eyelinux-build -- make -j12\n  eyelinux-build --allow-fast-cores 6 -- make -j12')
    s=replace(s,'\ndef restore_locale():',SCHED+'\ndef restore_locale():')
    s=replace(s,'    if len(args) < 2 or', '''    count = 0
    if args[:1] == ["--allow-fast-cores"]:
        if len(args) < 2 or args[1] not in ("3", "4", "6"):
            print(USAGE, file=sys.stderr, end="")
            return 2
        count = int(args[1])
        args = args[2:]
    if len(args) < 2 or''')
    s=replace(s,'def profile(cpu, board, allowed, priority):','def profile(cpu, board, allowed, priority, count=0):')
    s=replace(s,'    return max(10, priority)','''    if count and capacities != [754] * 12 + [1024] * 6:
        fail("This optional hint needs the tested 754/1024 CPU topology.")
    return max(10, priority)''')
    a=s.index('    priority = profile(')
    b=s.index('    if before != priority:',a)
    s=s[:a]+'''    priority = profile(CPU, BOARD, allowed, before, count)
    target = extra_cpus(allowed, count)
    opt = {}
    if count:
        if os.uname().release != "7.3.0-1-58-ARCH":
            fail("The additional CPU option was measured on build 58 only.")
        lib = library()
        attrs = get_attr(lib)
        opt = dict(inherited_max=attrs[-1], requested_max=hint(attrs))
    if preview:
        print(json.dumps(dict(argv=argv, cwd=os.getcwd(), cpus=sorted(target),
                              nice=priority, inherited_cpus=sorted(allowed), inherited_nice=before, **opt)))
        return 0
    if os.sched_getaffinity(0) != allowed:
        fail("CPU placement changed while checking the build.")
    if target != allowed:
        os.sched_setaffinity(0, target)
'''+s[b:]
    s=replace(s,'    if os.sched_getaffinity(0) != TARGET or','    if count:\n        set_hint(lib, attrs, priority)\n    if os.sched_getaffinity(0) != target or')
    name='eyelinux-build'
    patch=''.join(difflib.unified_diff(base.splitlines(True),s.splitlines(True),'a/'+name,'b/'+name))
    return {HERE/name:s,HERE/(name+'.patch'):patch}


if __name__=='__main__':
    if sys.argv[1:] not in (['--create'],['--check']):raise SystemExit(2)
    for dest,body in generate().items():
        if sys.argv[1]=='--create':
            with dest.open('x') as f:f.write(body)
            if not dest.suffix:dest.chmod(0o700)
        if dest.read_text()!=body:raise SystemExit('candidate drift')
        print(dest.name,hashlib.sha256(body.encode()).hexdigest())
