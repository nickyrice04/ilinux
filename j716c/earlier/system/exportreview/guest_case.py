"""Guest program: both patched launchers with real Linux calls, mock codecs and a private disk folder.

checks/fixture_guest.py calls run() inside the lab. The harness is summit/system/media/test_lifetime.py.
Labels: export-paths needs no special care. export-rights also flushes the whole disk once."""
from pathlib import Path
import sys

TREE = '/opt/patched'


def finished(life, require, kind, **options):
    """One undisturbed job. Returns its exit status and messages."""
    job = life.Run(TREE, kind, 'fast', wait=False, **options)
    try:
        status, out = job.finish(), job.work/'out.mp4'
        if status == 0:
            info = out.stat()
            require(out.read_bytes() == life.payload(), 'movie bytes')
            require((info.st_mode & 0o777, info.st_nlink) == (0o600, 1), 'movie mode or links')
        else:
            require(not out.exists(), 'movie after a failure')
        require(job.leftovers()['names'] == 0, 'hidden folder left')
        return status, job.text()
    finally:
        job.close()


def paths(life, require):
    done = {}
    for name, options in (('link', {}), ('no hard links', dict(no_link=True))):
        status, text = finished(life, require, 'export', **options)
        require(status == 0 and 'Saved 24 frames' in text, name + ': ' + text[-300:])
        done[name] = 'saved'
        job = life.Run(TREE, 'export', 'paced', **options)
        try:
            (job.work/'out.mp4').write_bytes(b'mine')
            require(job.finish() == 1 and 'File exists' in job.text(), 'collision: ' + job.text()[-300:])
            require((job.work/'out.mp4').read_bytes() == b'mine' and not job.leftovers()['names'], 'replaced a file')
        finally:
            job.close()
        done[name + ', name taken'] = 'kept'
    for kind, how in (('export', 'killed'), ('filter', 'killed'), ('export', 'terminal'), ('export', 'terminated')):
        for mode in ('slow', 'stubborn'):
            got = life.outcome(TREE, kind, how, mode=mode)
            require(not (got['survivors'] or got['published'] or got['still_growing']), f'{kind} {how} {mode}: {got}')
            require(how == 'killed' or not got['left_names'], f'{kind} {how} {mode}: {got}')
        done[kind + ' ' + how] = 'no codec left'
    disk, life.LAB = life.LAB, Path('/tmp')
    try:
        status, text = finished(life, require, 'export')
    finally:
        life.LAB = disk
    require(status == 1 and 'uses RAM' in text, 'memory folder accepted: ' + text[-300:])
    return {**done, 'memory folder': 'refused'}


def rights(life, require):
    """Take a right away from the folder while the movie is being written."""
    done = {}
    for mode, status, words in ((0o300, 0, 'Saved 24 frames'), (0o500, 1, 'Could not remove the temporary folder')):
        job = life.Run(TREE, 'export', 'paced')
        try:
            job.work.chmod(mode)
            ended, text = job.finish(), job.text()
            job.work.chmod(0o700)
            require(ended == status and words in text, f'{mode:o}: {ended} {text[-300:]}')
            require((job.work/'out.mp4').exists() == (status == 0), f'{mode:o}: movie')
        finally:
            job.work.chmod(0o700)
            job.close()
        done[f'folder mode {mode:o}'] = words
    return done


def run(label, info, require, call, limited):
    sys.path.insert(0, '/opt/summit/system/media')
    import test_lifetime as life
    life.LAB = Path('/work')
    return {'export-paths': paths, 'export-rights': rights}[label](life, require)
