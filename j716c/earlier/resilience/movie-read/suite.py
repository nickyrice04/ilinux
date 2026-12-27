"""Run the existing Shots offline suite on the combined proposal plus movie-read.patch, in a private copy."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixtures as f
import compatibility

compatibility.HERE = HERE  # The audit hook then allows writes in this folder only.


def main():
    sources = f.proposal(f.texts(True))
    for rel in compatibility.EXTRAS:
        sources.setdefault(rel, f.candidate.read(f.MEDIA/rel))
    sys.addaudithook(compatibility.block_live)
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.work-') as name:
        stage = Path(name)
        os.environ.update(HOME=name, TMPDIR=name, PATH='')
        tempfile.tempdir = name
        for rel, text in sources.items():
            path = stage/rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        case = stage/'shots/test_offline.py'
        sys.argv[:] = [str(case)]
        sys.path.insert(0, str(case.parent))
        spec = importlib.util.spec_from_file_location('existing_suite', case)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(module))
        for loaded in ('ledger', 'timeline', 'runtime'):
            if not Path(sys.modules[loaded].__file__).is_relative_to(stage):
                raise SystemExit('unexpected module path')
        if not result.wasSuccessful() or result.skipped or not result.testsRun:
            raise SystemExit(1)
        print('existing Shots suite with movie-read.patch:', result.testsRun, 'passed')


if __name__ == '__main__':
    main()
