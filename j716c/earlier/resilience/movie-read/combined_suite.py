"""Run one established offline suite against the exact seven-file candidate."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import assemble as assembly
import compatibility

compatibility.HERE = HERE


def published(target, sources):
    for rel in compatibility.EXTRAS:
        sources.setdefault(rel, assembly.c.read(assembly.f.MEDIA/rel))
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.work-') as folder:
        os.environ.update(HOME=folder, TMPDIR=folder, PATH='')
        tempfile.tempdir = folder
        stage = Path(folder)
        for rel, text in sources.items():
            path = stage/rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('x') as stream:
                stream.write(text)
        case = stage/('shots/test_offline.py' if target == 'shots' else 'test_offline.py')
        sys.argv[:] = [str(case)]
        sys.path.insert(0, str(case.parent))
        spec = importlib.util.spec_from_file_location('original_test_cases', case)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tests = unittest.defaultTestLoader.loadTestsFromModule(module)
        result = unittest.TextTestRunner(verbosity=1).run(tests)
        for name in ('studio', 'runtime', 'movie', 'timeline', 'ledger', 'frames', 'inputs'):
            if name in sys.modules and not Path(sys.modules[name].__file__).is_relative_to(stage):
                raise SystemExit('unexpected source')
        return result


def main(target):
    if target not in ('studio', 'shots', 'interop') or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise SystemExit('python3 -IB combined_suite.py studio|shots|interop')
    sys.addaudithook(compatibility.block_live)
    digest = assembly.review()
    sources = assembly.sources()[1]
    if target == 'interop':
        import test_movie_read as original
        original.NEW = assembly.f.modules(sources)
        tests = unittest.defaultTestLoader.loadTestsFromTestCase(original.Sidecars)
        tests.addTest(original.Memory('test_valid_projects_fit_the_size_limits'))
        result = unittest.TextTestRunner(verbosity=1).run(tests)
    else:
        result = published(target, sources)
    if not result.wasSuccessful() or result.skipped or result.testsRun != {'studio':13,'shots':19,'interop':7}[target]:
        raise SystemExit(1)
    print(target, result.testsRun, 'passed', digest)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) == 2 else '')
