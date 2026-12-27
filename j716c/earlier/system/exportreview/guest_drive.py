#!/usr/bin/python3 -IBS
"""For the integrator. Run one guest_case.py label in the existing lab, which takes the shared test lock.

guest_drive.py export-paths --run
guest_drive.py export-rights --run     flushes the whole disk that holds this folder, once
"""
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HARNESS = ('summit/system/media/test_lifetime.py', 'summit/system/media/build.py',
           'summit/system/media/mocks/driver.py', 'summit/system/media/mocks/codec.py')
LABELS = ('export-paths', 'export-rights')
sys.path.insert(0, str(HERE))
import compose


def inputs(scratch):
    """Write the patched pair to a private folder and list every file the guest may read."""
    files = {name: ROOT/name for name in HARNESS}
    for name, text in compose.versions()['combined'].items():
        path = scratch/'patched'/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        files['patched/' + name] = path
    return files


def main(label):
    sys.path.insert(0, str(HERE.parent/'checks'))
    import fixture
    import runner
    scratch, original = Path(tempfile.mkdtemp(prefix='.guest-', dir=HERE)), runner.box
    (scratch/'work').mkdir()

    def with_disk(job, spec):
        args = original(job, spec)
        at = args.index('--chdir')
        return args[:at] + ['--bind', str(scratch/'work'), '/work'] + args[at:]
    runner.box = with_disk
    try:
        for name, result in fixture.invocation(label, inputs(scratch), driver=Path(__file__).resolve(),
                                               guest=HERE/'guest_case.py').items():
            print(f'{name}: {result}')
    finally:
        runner.box = original
        shutil.rmtree(scratch)


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in LABELS or sys.argv[2] != '--run':
        raise SystemExit(__doc__)
    main(sys.argv[1])
