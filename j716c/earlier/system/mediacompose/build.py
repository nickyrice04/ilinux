#!/usr/bin/python3 -IB
"""Build one Studio and Shots diff from pinned sources. Writes only beside this file.

build.py         write candidate.patch
build.py check   the saved diff matches a fresh build, applies and reverses exactly, and also fits
                 the installed Shots 2.2 tree and the 2.3 candidate tree
build.py pins    print the archive hashes a release would produce. Nothing is installed or run
"""
import difflib
import hashlib
import io
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MEDIA = 'summit/media/'
MEMORY = 'summit/resilience/movie-read/combined.patch'
MEMORY_PIN = '4929960a939bd10187d9e9cf4cc16e78b3204a33d0c95eaeebf42fbe687796ed'
PINS = {
    'frames.py': 'f26b3819a86c9f9ae6d9dbe6268b8bdf5f854cabd848cc45a562618cf66d9737',
    'runtime.py': 'dbff4f8100dd3dd49e3f787bf6a7209d1724006c49d8a3d4acb541cd76592497',
    'studio.py': '94142d5f44d32ba23803c022fce4fc3a7267119b965a6d4d2d28e81e0af41568',
    'shots/encode.py': '5c12e8047ca7aaa85af060a9e1716addff782e901464a501aa832ae6b6b630cf',
    'shots/inputs.py': '45caea526555f1de174faacd5274c329f5d339f924c9b94e8e35b7a341018e1c',
    'shots/ledger.py': 'bb9524d6b44671d75f07795e7846157af2ff3b08e18c5315ea5cd9ab55600fc4',
    'shots/shots.py': '6933b119f5364c6aa7bed51fe599104d91e0f1c3a2275f16d50a1d84ff613099',
    'shots/timeline.py': '599ad96713dc43da19de3973938a2698c8bc737187096f271a0a70f68c076a2e',
    'shots/vse.py': '63583cacd99146ee89ae5fb5491a8b931017e8717c046fe94326261d39ea874a',
}
# Only frames.py differs in these trees. 2.2 is the installed Shots.
RELEASES = {
    '2.2': ('summit/media/shots/experiments/candidates/animation/media/',
            '416a6d7b151936c2'),
    '2.3': ('summit/media/blender/animation/fast/release/media/',
            '4e7ca983f6f0dd39'),
}


def digest(data):
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def pinned(name, pin):
    text = (ROOT/name).read_text()
    if not digest(text).startswith(pin):
        raise SystemExit('Review needed, source changed: ' + name)
    return text


def edit(text, *pairs):
    for old, new in pairs:
        if text.count(old) != 1:
            raise SystemExit('Expected exactly one match for: ' + old[:70])
        text = text.replace(old, new)
    return text


CHILDREN = '''LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
PR_SET_PDEATHSIG = 1
CLEANUP_S = 15


def tied():
    """A preexec_fn. The kernel kills this child if the launcher dies, even from SIGKILL.

    Linux tracks the thread that started the child, so start children from the main thread."""
    parent = os.getpid()

    def tie():
        # The second check covers a launcher that died before the request was in place.
        if LIBC.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
            os._exit(127)
    return tie


def cancellable():
    """The first stop signal cancels the job. Repeats must not interrupt its cleanup.

    Closing a terminal can send SIGHUP twice, and the Files guide follows Ctrl+C with SIGTERM.
    A repeat after CLEANUP_S still works, in case cleanup is stuck. Signals that were already
    ignored stay ignored, for nohup."""
    last = None

    def cancel(*_):
        nonlocal last
        now = time.monotonic()
        if last is None or now - last > CLEANUP_S:
            last = now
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
    """Make a published name survive a power loss. The movie is already saved, so do not fail for less."""
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except PermissionError:
        return  # A folder can accept new files without being readable.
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
        ('def publish(staged, dest):\n', CHILDREN + 'def publish(staged, dest):\n'))


def studio(text):
    return edit(text,
        ('import shutil\nimport signal\nimport subprocess as sp\n', 'import shutil\nimport subprocess as sp\n'),
        ('stdout=sp.PIPE if progress else sp.DEVNULL, pass_fds=fds)',
         'stdout=sp.PIPE if progress else sp.DEVNULL, pass_fds=fds, preexec_fn=rt.tied())'),
        ('''            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
''', '            rt.stop((proc,),5)\n'),
        ('            rt.publish(staged,dest)\n',
         '            rt.publish(staged,dest)\n            rt.sync_folder(dest.parent)\n'),
        ('''    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
''', '    rt.cancellable()\n'))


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
        ('from pathlib import Path\nimport signal\n', 'from pathlib import Path\n'),
        ('def interrupted(*_):\n    raise KeyboardInterrupt\n\n\n', ''),
        ('    signal.signal(signal.SIGTERM,interrupted)\n', '    rt.cancellable()\n'))


def vse(text):
    # Blender is started directly, without a sandbox, so it needs the same link as the codecs.
    return edit(text,
        ('from runtime import need, regular\n', 'from runtime import need, regular, tied\n'),
        ("                      timeout=45+len(spec['shots'])*3)\n",
         "                      timeout=45+len(spec['shots'])*3,preexec_fn=tied())\n"))


SHUTDOWN = {'runtime.py': runtime, 'studio.py': studio, 'shots/encode.py': encode,
            'shots/shots.py': shots, 'shots/vse.py': vse}


def apply(files, patch, *options):
    """Apply a patch to a private copy, with no fuzz, and return the result."""
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.build-') as folder:
        for name, text in files.items():
            path = Path(folder)/MEDIA/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        sp.run(['/usr/bin/git', 'apply', '--whitespace=nowarn', *options, patch], cwd=folder, check=True,
               stdin=sp.DEVNULL, env={'PATH': '/usr/bin', 'GIT_CEILING_DIRECTORIES': str(HERE), 'HOME': folder})
        return {name: (Path(folder)/MEDIA/name).read_text() for name in files}


def current():
    return {name: pinned(MEDIA + name, pin) for name, pin in PINS.items()}


def compose(old):
    """The memory proposal as reviewed, then the shutdown edits. Every edit must match exactly once."""
    pinned(MEMORY, MEMORY_PIN)
    memory = apply(old, ROOT/MEMORY)
    new = {name: SHUTDOWN.get(name, str)(text) for name, text in memory.items()}
    for name, text in new.items():
        compile(text, name, 'exec')
    return memory, new


def diff(old, new):
    return ''.join(line for name in sorted(old) for line in difflib.unified_diff(
        old[name].splitlines(True), new[name].splitlines(True), 'a/'+MEDIA+name, 'b/'+MEDIA+name))


def release(version):
    """A versioned Shots tree. Its other eight files must equal the current sources."""
    base, frames = RELEASES[version]
    return {name: pinned(base + name, frames if name == 'frames.py' else pin) for name, pin in PINS.items()}


def check():
    old = current()
    new = compose(old)[1]
    patch = HERE/'candidate.patch'
    if patch.read_text() != diff(old, new):
        raise SystemExit('candidate.patch is stale')
    if apply(old, patch) != new or apply(new, patch, '-R') != old:
        raise SystemExit('The diff does not round trip')
    for version in RELEASES:
        tree = release(version)
        done = apply(tree, patch)
        if any(done[n] != new[n] for n in new if n != 'frames.py') or apply(done, patch, '-R') != tree:
            raise SystemExit('The diff does not fit Shots ' + version)
    return digest(patch.read_text())


def archive(main, sources, extra=()):
    """The zip layout written by the two installers, so the predicted hash is the real one."""
    data = io.BytesIO()
    data.write(b'#!/usr/bin/python3 -IB\n')
    with zipfile.ZipFile(data, 'w') as out:
        for name, body in sources:
            entry = zipfile.ZipInfo('__main__.py' if name == main else name)
            entry.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(entry, body)
        for name, body in extra:
            out.writestr(zipfile.ZipInfo(name), body)
    return digest(data.getvalue())


def pins():
    """Reproduce the installed hashes first. Without that, the predicted ones would mean nothing."""
    local = Path.home()/'.local/bin'
    studio_files = ('studio.py', 'frames.py', 'movie.py', 'runtime.py')
    shots_files = ('shots/shots.py', 'shots/native.py', 'shots/inputs.py', 'shots/encode.py', 'shots/ledger.py',
                   'shots/timeline.py', 'shots/vse.py', 'shots/vse_job.py', 'runtime.py', 'movie.py', 'frames.py',
                   'studio.py')
    with zipfile.ZipFile(local/'eyelinux-shots') as installed:
        record = installed.read('runtime.json')

    def pack(base, files, names, main, extra=()):
        return archive(main, [(Path(n).name, files.get(n) or (ROOT/base/n).read_text()) for n in names], extra)
    old = current()
    result = {}

    def files_action(cli):
        """The two Files scripts embed the Shots hash, then each other's."""
        base = ROOT/RELEASES['2.2'][0]/'shots/nautilus'
        guide = digest((base/'guide.py').read_text().replace('@CLI@', cli))
        return dict(guide=guide, action=digest((base/'launcher.py').read_text().replace('@PIN@', guide)))
    trees = [('studio', MEDIA, old, studio_files, 'studio.py', ())]
    trees += [('shots ' + v, RELEASES[v][0], release(v), shots_files, 'shots.py', [('runtime.json', record)])
              for v in RELEASES]
    for label, base, files, names, main, extra in trees:
        result[label] = dict(now=pack(base, files, names, main, extra),
                             patched=pack(base, compose(files)[1], names, main, extra))
    for label, name in (('studio', 'eyelinux-studio'), ('shots 2.2', 'eyelinux-shots')):
        if digest((local/name).read_bytes()) != result[label]['now']:
            raise SystemExit('Could not reproduce the installed ' + name)
        result[label]['installed'] = True
    result['Files action for 2.2'] = {key: files_action(result['shots 2.2'][key]) for key in ('now', 'patched')}
    guide = Path.home()/'.local/share/eyelinux-shots-nautilus/guide'
    if digest(guide.read_bytes()) != result['Files action for 2.2']['now']['guide']:
        raise SystemExit('Could not reproduce the installed Files guide')
    return result


if __name__ == '__main__':
    if sys.argv[1:] == ['check']:
        print('candidate.patch matches a fresh build, applies and reverses exactly, and fits Shots 2.2 and 2.3', check())
    elif sys.argv[1:] == ['pins']:
        print(json.dumps(pins(), indent=1))
    elif not sys.argv[1:]:
        before = current()
        text = diff(before, compose(before)[1])
        (HERE/'candidate.patch').write_text(text)
        rows = text.splitlines()
        print('candidate.patch', digest(text), '+%d -%d in %d files' % (
            sum(r.startswith('+') and not r.startswith('+++') for r in rows),
            sum(r.startswith('-') and not r.startswith('---') for r in rows), text.count('\n--- a/') + 1))
    else:
        raise SystemExit(__doc__)
