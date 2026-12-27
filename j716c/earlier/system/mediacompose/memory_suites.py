#!/usr/bin/python3 -IB
"""Run the reviewed memory tests against the final sources, inside a private copy of the project.

memory_suites.py LAB listing|sidecars   LAB holds summit/resilience and stock and final sources"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

lab, suite = Path(sys.argv[1]), sys.argv[2]
sys.path[:0] = [str(lab/'summit/resilience'/name) for name in ('movie-read', 'large-projects')]
import candidate

load = unittest.defaultTestLoader


def final(names):
    return {name: (lab/'final'/name).read_text() for name in names}


def run(tests):
    result = unittest.TextTestRunner(stream=sys.stdout).run(tests)
    raise SystemExit(not result.wasSuccessful() or bool(result.skipped))


if suite == 'listing':
    stock, proposal, _ = candidate.prepare()
    candidate.prepare = lambda: (stock, proposal, final(stock))
    import test_integrated as new
    import test_large_projects as first
    # test_combination compares the bytes of the older diff. build.py check covers the new one.
    names = [n for n in load.getTestCaseNames(new.Integration) if n != 'test_combination']
    with patch.object(first, 'versions', new.versions), patch.object(first, 'NEW', new.modules(new.FINAL)):
        run(unittest.TestSuite([load.loadTestsFromModule(first), *map(new.Integration, names)]))
import assemble
stock, combined, keys = assemble.sources()
assemble.review = lambda: 'the composed candidate'
assemble.sources = lambda: (stock, {**combined, **final([*keys, 'shots/encode.py'])}, keys)
import test_combined
import test_movie_read as earlier
earlier.NEW = test_combined.TEST
run(unittest.TestSuite([load.loadTestsFromModule(test_combined), load.loadTestsFromTestCase(earlier.Sidecars),
                        earlier.Memory('test_valid_projects_fit_the_size_limits')]))
