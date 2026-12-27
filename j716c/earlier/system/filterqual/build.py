#!/usr/bin/python3 -IB
"""Build qualification.patch from pinned inputs. Starts no program and writes only beside this file.

build.py check   the saved files match a fresh build, apply exactly and reverse exactly
build.py write   write qualification.patch, before.sha256 and after.sha256
"""
import difflib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REVIEW = HERE.parent/'exportreview'
sys.path.insert(0, str(REVIEW))
import compose
from compose import FILTER, SHARE, apply, digest, edit, sections

FIXTURE, JOBS, DESKTOP, ROOM = ('parity/src/' + n for n in (
    'frame-fixture.py', 'frame-jobs.py', 'export-install.py', 'disk_room.py'))
COMBINED = '5a3fd551cca00bbbb6c991444ebac8576a84090b92c13cc94d24943255860603'
PINS = {
    FIXTURE: '038ae6ada8b7399bc0de11ab42546f6e62c54ebf8c21f116e9190399d11abcd8',
    JOBS: '777a0d5fb558abecaa0cd5b06dd8d476fc1643d26d13848849fe933324a726f1',
    DESKTOP: '1ca66209a69dbb45cbb3d2ec1badaa3ed0abd521f9017cd8e8dc905a2f76693d',
}

EDITS = {
    FIXTURE: [
        ("All media under the caller's private tmpfs.", "All media in the caller's private folder on the internal disk."),
        ('import share,labkit as l\n', 'import share,labkit as l,disk_room\n'),
        ("""    need(Path.cwd().parent==Path('/dev/shm') and Path.cwd().name.startswith('eyelinux-movie-') and
        Path.cwd().stat().st_uid==os.getuid() and not Path.cwd().stat().st_mode&0o077,'isolated clip directory')
""", "    disk_room.inside(Path.cwd())\n"),
    ],
    JOBS: [
        ('import watch,cyber\n', 'import watch,cyber,disk_room\n'),
        ('Path(cyber.__file__),Path(watch.__file__))}', "Path(cyber.__file__),Path(watch.__file__),Path(disk_room.__file__),HERE/'share.py')}"),
        ("    need(shutil.disk_usage('/dev/shm').free>10<<30,'free memory')\n", ''),
        ('                r=flow.command(cmd,tmp,sp.DEVNULL,f,sp.STDOUT,timeout,sample)\n',
         '                r=flow.command(cmd,tmp,sp.DEVNULL,f,sp.STDOUT,timeout,lambda:(sample(),guard()))\n            guard()\n'),
        ("""        with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='eyelinux-movie-')as thread:
            tmp=Path(thread)
""", """        # The speed comparisons also need room for their unpacked source frames.
        with disk_room.folder(disk_room.FILE+p['total']*flow.SIZE)as(tmp,guard):
"""),
        ("""                    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='eyelinux-movie-')as sub:
                        job=work(Path(sub),log,['check',label,'installed'if case=='final'else'auto'],118)
""", """                    sub=tmp/label;sub.mkdir(0o700)
                    job=work(sub,log,['check',label,'installed'if case=='final'else'auto'],118)
                    shutil.rmtree(sub)
"""),
    ],
    DESKTOP: [
        ('import local_files as files\n', 'import local_files as files,disk_room\n'),
        ("""    with tempfile.TemporaryDirectory(prefix='export-ui-',dir='/dev/shm')as t:
        d=Path(t)
""", "    with disk_room.folder()as(d,guard):\n"),
        ("            need(sha(ref)==before,'output differs')\n", "            need(sha(ref)==before,'output differs');guard()\n"),
    ],
}


def pinned(name):
    text = (ROOT/name).read_text()
    if digest(text) != PINS[name]:
        raise SystemExit('Review needed, input changed: ' + name)
    return text


def exporters():
    """Export and Filter with combined.patch, whether or not it has been applied already."""
    patch = (REVIEW/'combined.patch').read_text()
    if digest(patch) != COMBINED:
        raise SystemExit('Review needed, combined.patch changed')
    after = dict(reversed(line.split()) for line in (REVIEW/'after.sha256').read_text().splitlines())
    done = {}
    for name, hunks in sections(patch).items():
        text = (ROOT/name).read_text()
        done[name] = text if digest(text) == after[name] else apply(compose.pinned(name), hunks)
        if digest(done[name]) != after[name]:
            raise SystemExit('combined.patch no longer gives the reviewed ' + name)
    return done


def versions():
    old = {name: pinned(name) for name in EDITS}
    new = {name: edit(old[name], *pairs) for name, pairs in EDITS.items()}
    return old, {**new, ROOM: (HERE/'disk_room.py').read_text()}


def outputs(old, new):
    head = ['Filter qualification only. Test movies go to a small private folder on the internal disk, not RAM.\n',
            'Use with summit/system/exportreview/combined.patch, in either order. The two share no file.\n\n']
    body = [line for name in new for line in difflib.unified_diff(
        old.get(name, '').splitlines(keepends=True), new[name].splitlines(keepends=True),
        'a/' + name if name in old else '/dev/null', 'b/' + name)]
    return {'qualification.patch': ''.join(head + body),
            'before.sha256': ''.join(f'{digest(old[name])}  {name}\n' for name in old),
            'after.sha256': ''.join(f'{digest(new[name])}  {name}\n' for name in new)}


def verify(old, new, files):
    """Raise unless the saved files are current and the patch applies and reverses byte for byte."""
    for name, text in files.items():
        if (HERE/name).read_text() != text:
            raise ValueError(name + ' is out of date')
    patch = files['qualification.patch']
    hunks = sections(patch.replace('--- /dev/null\n+++ b/' + ROOM, f'--- a/{ROOM}\n+++ b/{ROOM}'))
    if list(hunks) != list(new) or set(hunks) & {SHARE, FILTER}:
        raise ValueError('unexpected files in the patch')
    for name in new:
        if name == ROOM:
            (start, _, rows), = hunks[name]
            if start or ''.join(row[1:] for row in rows) != new[name] or any(row[0] != '+' for row in rows):
                raise ValueError('the new file differs')
        elif apply(old[name], hunks[name]) != new[name] or apply(new[name], hunks[name], reverse=True) != old[name]:
            raise ValueError('the patch does not round-trip for ' + name)
        compile(new[name], name, 'exec')


if __name__ == '__main__':
    exporters()
    old, new = versions()
    files = outputs(old, new)
    if sys.argv[1:] == ['write']:
        for name, text in files.items():
            (HERE/name).write_text(text)
    elif sys.argv[1:] != ['check']:
        raise SystemExit(__doc__)
    verify(old, new, files)
    print('Current, fits combined.patch, applies exactly and reverses exactly.')
    print(files['after.sha256'], end='')
