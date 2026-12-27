#!/usr/bin/python3 -IB
"""Build the export lifetime patches from pinned sources. Writes only beside this file.

build.py         write the four patches
build.py check   confirm the saved patches match a fresh build, apply exactly and reverse
"""
import difflib
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
COMBINED = 'summit/resilience/movie-read/combined.patch'
GUARDS = 'summit/resilience/apps/media-guards.patch'
PINS = {
    'summit/media/runtime.py': 'dbff4f8100dd3dd4',
    'summit/media/studio.py': '94142d5f44d32ba2',
    'summit/media/shots/encode.py': '5c12e8047ca7aaa8',
    'summit/media/shots/shots.py': '6933b119f5364c6a',
    'parity/src/share.py': '30bb42859ad2b31f',
    'parity/src/frame-file.py': '8810625115058139',
    COMBINED: '4929960a939bd101',
    GUARDS: '57967162f73c5a0c',
}
STUDIO = [name for name in PINS if name.startswith('summit/media/')]
EXPORT = [name for name in PINS if name.startswith('parity/src/')]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def source(name):
    text = (ROOT/name).read_text()
    if not digest(text).startswith(PINS[name]):
        raise SystemExit('Review needed, source changed: ' + name)
    return text


def edit(text, *pairs):
    for old, new in pairs:
        if text.count(old) != 1:
            raise SystemExit('Expected exactly one match for: ' + old[:70])
        text = text.replace(old, new)
    return text


RUNTIME = '''class Unnamed(Source):
    """An unfinished movie with no name. Linux frees it when the last process using it is gone."""
    def __init__(self, folder):
        self.fd = os.open(folder, os.O_TMPFILE | os.O_RDWR | os.O_CLOEXEC, 0o600)
        self.url = f'/proc/self/fd/{self.fd}'

    def __enter__(self):
        self.before = signature(os.fstat(self.fd))
        need(self.before[2], 'FFmpeg wrote no output.')
        return self

    def verify(self):
        need(signature(os.fstat(self.fd)) == self.before, 'The unfinished movie changed after its check.')

    def __exit__(self, *_):
        pass  # The conversion still owns the descriptor.

    def close(self):
        os.close(self.fd)

    def publish(self, dest):
        os.fsync(self.fd)
        os.link(self.url, dest, follow_symlinks=True)  # Fails if the name exists.


def unnamed(folder):
    """None where the filesystem cannot do this, such as exFAT."""
    try:
        staged = Unnamed(folder)
    except OSError as e:
        if e.errno not in (errno.EOPNOTSUPP, errno.EISDIR, errno.EINVAL, errno.ENOSYS):
            raise
        return None
    os.rmdir(folder)  # The movie does not need the staging folder. Leave nothing to clean up.
    return staged


LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
PR_SET_PDEATHSIG = 1


def tied():
    """A preexec_fn. The kernel kills this child if the launcher dies, even from SIGKILL.

    Linux tracks the thread that started the child, so start codecs from the main thread."""
    parent = os.getpid()

    def tie():
        # The second check covers a launcher that died before the request was in place.
        if LIBC.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
            os._exit(127)
    return tie


def cancellable():
    """The first stop signal cancels the job. Later ones must not interrupt its cleanup.

    Closing a terminal can deliver SIGHUP twice. Anything already ignored stays ignored for nohup."""
    fired = False

    def cancel(*_):
        nonlocal fired
        if not fired:
            fired = True
            raise KeyboardInterrupt
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, cancel)


def wait_any(children, seconds):
    """Sleep until a running child exits or the next check is due. Popen.wait polls every 50 ms."""
    ready, fds = select.poll(), []
    try:
        for child in children:
            if child.poll() is None:
                fds.append(os.pidfd_open(child.pid))
                ready.register(fds[-1], select.POLLIN)
        if fds:
            ready.poll(seconds * 1000)
    finally:
        for fd in fds:
            os.close(fd)


def stop(children, grace=3):
    """End every child. One that is stuck in the kernel cannot shield the others."""
    live = [child for child in children if child and child.poll() is None]
    for child in live:
        child.terminate()
    end = time.monotonic() + grace
    while any(child.poll() is None for child in live) and time.monotonic() < end:
        wait_any(live, max(0, end - time.monotonic()))
    for child in live:
        child.kill()
    try:
        for child in live:
            child.wait(3)
    except sp.TimeoutExpired:
        raise Error('A media process has not exited. Check the disk or media device before another export.') from None


def sync_folder(folder):
    """Make a published name survive a power loss."""
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno != errno.EINVAL:  # Not offered by every filesystem.
            raise
    finally:
        os.close(fd)


'''


def runtime(text):
    return edit(text,
        ('import re\nimport stat\nimport subprocess as sp\n',
         'import re\nimport select\nimport signal\nimport stat\nimport subprocess as sp\nimport time\n'),
        ('def publish(staged, dest):\n', RUNTIME + 'def publish(staged, dest):\n'))


def studio(text):
    return edit(text,
        ("'-xerror','-n','-filter_threads'",
         "'-xerror','-y' if isinstance(stage,rt.Unnamed) else '-n','-filter_threads'"),
        ("'-f','mp4' if p.mode == 'review' else 'mov',stage]",
         "'-f','mp4' if p.mode == 'review' else 'mov',\n            stage.url if isinstance(stage,rt.Unnamed) else stage]"),
        ('stdout=sp.PIPE if progress else sp.DEVNULL, pass_fds=fds)',
         'stdout=sp.PIPE if progress else sp.DEVNULL, pass_fds=fds, preexec_fn=rt.tied())'),
        ('''            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
''', '''            rt.stop((proc,),5)
'''),
        ('    with Source(stage) as out:\n',
         '    with stage if isinstance(stage,rt.Unnamed) else Source(stage) as out:\n'),
        ('''            cmd = command(p,m,video,wave,staged,options.threads,limit)
            fds = tuple(s.fd for s in (video,wave) if s)
''', '''            hidden = rt.unnamed(folder) if options.unnamed else None
            if hidden:
                stack.callback(hidden.close)
            if options.unnamed:
                details['staging'] = 'unnamed' if hidden else 'named'
            cmd = command(p,m,video,wave,hidden or staged,options.threads,limit)
            fds = tuple(s.fd for s in (video,wave,hidden) if s)
'''),
        ("details['bytes'] = verify_result(staged,p,m,copied)", "details['bytes'] = verify_result(hidden or staged,p,m,copied)"),
        ('''            rt.publish(staged,dest)
''', '''            if hidden:
                hidden.publish(dest)
            else:
                rt.publish(staged,dest)
            rt.sync_folder(dest.parent)
'''),
        ("    parser.add_argument('--plan',action='store_true',",
         "    parser.add_argument('--unnamed',action='store_true',\n"
         "                        help='Keep the unfinished movie unnamed, so nothing is left behind if Studio is killed')\n"
         "    parser.add_argument('--plan',action='store_true',"),
        ('''    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
''', '''    rt.cancellable()
'''),
        ('import shutil\nimport signal\nimport subprocess as sp\n', 'import shutil\nimport subprocess as sp\n'))


def encode(text):
    return edit(text,
        ('''def stop(procs):
    for p in procs:
        if p and p.poll() is None:
            p.terminate()
    for p in procs:
        if p:
            try:
                p.wait(3)
            except sp.TimeoutExpired:
                p.kill()
                p.wait(3)


''', ''),
        ('pass_fds=(wave.fd,) if wave else ())', 'pass_fds=(wave.fd,) if wave else (),preexec_fn=rt.tied())'),
        ('stderr=conversion_err,env=native.ENV)', 'stderr=conversion_err,env=native.ENV,\n'
         '                                preexec_fn=rt.tied())'),
        ('''                try:
                    reader.wait(.5)
                except sp.TimeoutExpired:
                    pass
            if writer.poll() is None:
                while True:
                    available(base)
                    progress.check()
                    try:
                        writer.wait(.5)
                        break
                    except sp.TimeoutExpired:
                        pass
''', '''                rt.wait_any((reader,writer),.5)
            while writer.poll() is None:
                available(base)
                progress.check()
                rt.wait_any((writer,),.5)
'''),
        ('            stop((reader,writer))\n', '            rt.stop((reader,writer))\n'))


def shots(text):
    return edit(text,
        ('''def interrupted(*_):
    raise KeyboardInterrupt


''', ''),
        ('    signal.signal(signal.SIGTERM,interrupted)\n', '    rt.cancellable()\n'),
        ('from pathlib import Path\nimport signal\n', 'from pathlib import Path\n'))


def share(text):
    return edit(text,
        ('import os,sys,argparse,subprocess as sp,tempfile,json,stat,hashlib,time\n',
         'import os,sys,argparse,subprocess as sp,tempfile,json,stat,hashlib,time,ctypes,errno,signal\n'),
        ('def run(q,fd,**options):\n    return sp.run([str(x)for x in q],pass_fds=(fd,),stdin=sp.DEVNULL,check=True,**options)\n',
         '''LIBC=ctypes.CDLL(None,use_errno=True)
LIBC.prctl.argtypes=[ctypes.c_int]+[ctypes.c_ulong]*4
def tied():
    """A preexec_fn. The kernel kills this child if the launcher dies, even from SIGKILL."""
    parent=os.getpid()
    def tie():
        if LIBC.prctl(1,signal.SIGKILL,0,0,0) or os.getppid()!=parent:os._exit(127)
    return tie
def cancellable():
    """The first stop signal cancels. Later ones must not interrupt cleanup. Respect nohup."""
    fired=False
    def cancel(*_):
        nonlocal fired
        if not fired:
            fired=True
            raise KeyboardInterrupt
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
        if signal.getsignal(sig)!=signal.SIG_IGN:signal.signal(sig,cancel)
def publish(staged,dest):
    """Write the movie to disk before its name appears. Never replace a file."""
    with staged.open('rb')as f:os.fsync(f.fileno())
    try:os.link(staged,dest,follow_symlinks=False)
    except OSError as e:
        if e.errno not in (errno.EPERM,errno.EOPNOTSUPP,errno.ENOSYS,errno.EMLINK):raise
        # exFAT and FAT have no hard links. Rename without replacing instead of losing the export.
        if LIBC.renameat2(-100,os.fsencode(staged),-100,os.fsencode(dest),1):
            n=ctypes.get_errno()
            raise OSError(n,os.strerror(n),str(dest))
    fd=os.open(dest.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:os.fsync(fd)
    except OSError as e:
        if e.errno!=errno.EINVAL:raise
    finally:os.close(fd)
def run(q,fd,**options):
    return sp.run([str(x)for x in q],pass_fds=(fd,),stdin=sp.DEVNULL,check=True,preexec_fn=tied(),**options)
'''),
        ('def main():\n    os.umask(0o077)\n', 'def main():\n    os.umask(0o077)\n    cancellable()\n'),
        ('            os.link(file,dest,follow_symlinks=False)\n    print(',
         '            publish(file,dest)\n    print('))


def frame_file(text, old, new):
    return edit(text,
        (f"BASE:'{digest(old)}'", f"BASE:'{digest(new)}'"),
        ('def process(steps,fd,total):\n', 'def process(api,steps,fd,total):\n'),
        ('pass_fds=()if filt else (fd,),env=ENV)\n', 'pass_fds=()if filt else (fd,),env=ENV,preexec_fn=api.tied())\n'),
        ("            process(job,fd,int(v['nb_frames']))\n", "            process(api,job,fd,int(v['nb_frames']))\n"),
        ('            os.link(file,dest,follow_symlinks=False)\n', '            api.publish(file,dest)\n'),
        ('''    def cancel(*_):raise KeyboardInterrupt
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,cancel)
''', '''    stopped=[]
    def cancel(*_):
        if not stopped:
            stopped.append(1)
            raise KeyboardInterrupt
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
        if signal.getsignal(sig)!=signal.SIG_IGN:signal.signal(sig,cancel)
'''))


EDITS = dict(zip(STUDIO, (runtime, studio, encode, shots)))


def apply(files, patch, *options):
    """Apply a patch to a private copy, with no fuzz, and return the result."""
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.build-') as folder:
        for name, text in files.items():
            path = Path(folder)/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        sp.run(['/usr/bin/git', 'apply', '--whitespace=nowarn', *options, patch], cwd=folder, check=True,
               stdin=sp.DEVNULL, env={'PATH': '/usr/bin', 'GIT_CEILING_DIRECTORIES': str(HERE), 'HOME': folder})
        return {name: (Path(folder)/name).read_text() for name in files}


def pending(patch, names, *options):
    """Current sources with another proposal applied first."""
    source(patch)
    listed = [line[6:] for line in (ROOT/patch).read_text().splitlines() if line.startswith('--- a/')]
    wanted = {n for n in listed if not options or n in names} | set(names)
    return apply({n: (ROOT/n).read_text() for n in sorted(wanted)}, ROOT/patch, *options)


def diff(old, new):
    return ''.join(line for name in old if new[name] != old[name] for line in difflib.unified_diff(
        old[name].splitlines(True), new[name].splitlines(True), 'a/'+name, 'b/'+name))


def fix_export(old):
    new = {EXPORT[0]: share(old[EXPORT[0]])}
    new[EXPORT[1]] = frame_file(old[EXPORT[1]], old[EXPORT[0]], new[EXPORT[0]])
    return new


def patches():
    """Patch texts, whole trees for the tests, and each patch's exact before and after."""
    now, old = ({name: source(name) for name in names} for names in (STUDIO, EXPORT))
    combined = pending(COMBINED, STUDIO)
    guarded = pending(GUARDS, EXPORT, '--include=parity/*')
    pairs = {
        'lifetime.patch': (now, {n: EDITS[n](text) for n, text in now.items()}),
        'lifetime-on-combined.patch': ({n: combined[n] for n in STUDIO}, {n: EDITS[n](combined[n]) for n in STUDIO}),
        'export-filter.patch': (old, fix_export(old)),
        'export-filter-on-guards.patch': (guarded, fix_export(guarded)),
    }
    fixed, stacked, export, on_guards = (new for _, new in pairs.values())
    trees = dict(before={**now, **old}, after={**fixed, **export},
                 pending={**combined, **guarded}, stacked={**combined, **stacked, **on_guards})
    return {name: diff(*pair) for name, pair in pairs.items()}, trees, pairs


if __name__ == '__main__':
    built, _, pairs = patches()
    if sys.argv[1:] == ['check']:
        for name, text in built.items():
            if (HERE/name).read_text() != text:
                raise SystemExit('Stale patch: ' + name)
            before, after = pairs[name]
            if apply(before, HERE/name) != after or apply(after, HERE/name, '-R') != before:
                raise SystemExit('Patch does not round trip: ' + name)
        print(len(built), 'patches match a fresh build, apply exactly and reverse exactly.')
    elif not sys.argv[1:]:
        for name, text in built.items():
            (HERE/name).write_text(text)
            rows = text.splitlines()
            print(name, digest(text)[:16], '+%d -%d' % (
                sum(r.startswith('+') and not r.startswith('+++') for r in rows),
                sum(r.startswith('-') and not r.startswith('---') for r in rows)))
    else:
        raise SystemExit(__doc__)
