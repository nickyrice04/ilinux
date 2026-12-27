"""Where every path of the light, build and shim sessions leads. Offline: nothing is started or opened for writing
outside a temporary folder here.

    nice -n19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- python3 -IB test_paths.py

The staged tools are patched in memory. Their own functions build the inner sandbox commands, and the session's
command says which paths are read-only, writable or private there. Mounting itself is not tested.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import ModuleType
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import test_contain as T        # the staged patch, applied in memory

HOME = '.local/share/eyelinux/cmake-4.5.1+ninja-1.13.2'


def contain_versions():
    """contain.py before and after session-home.patch, whether or not it has landed."""
    before = after = (HERE.parent/'contain.py').read_text()
    for hunk in re.split(r'^@@.*\n', (HERE/'session-home.patch').read_text(), flags=re.M)[1:]:
        lines = hunk.splitlines(keepends=True)
        old, new = (''.join(x[1:] for x in lines if x[0] in ' '+side) for side in '-+')
        if after.count(new) == 1:
            before = before.replace(new, old)
        else:
            assert after.count(old) == 1, 'contain.py differs from the reviewed source'
            after = after.replace(old, new)
    return before, after


def module(name, text, path):
    m = ModuleType(name)
    m.__file__ = str(path)
    exec(compile(text, name, 'exec'), m.__dict__)
    return m


BEFORE, AFTER = (module('contain', text, HERE.parent/'contain.py') for text in contain_versions())


class View:
    """Paths as one session sees them. The last matching mount wins, as in bwrap."""
    def __init__(self, K, kind, C):
        cmd = K.command(kind, 'u.scope', 60, C.WORK, (C.EVIDENCE, C.OUT))
        self.mounts, self.env = [], {}
        for i, a in enumerate(cmd):
            if a in ('--ro-bind', '--bind'):
                assert cmd[i+1] == cmd[i+2]
                self.mounts.append((cmd[i+2], 'read-only' if a == '--ro-bind' else 'writable'))
            elif a in ('--tmpfs', '--proc', '--dev'):
                self.mounts.append((cmd[i+1], 'private'))
            elif a == '--setenv':
                self.env[cmd[i+1]] = cmd[i+2]

    def kind(self, path):
        path = str(path)
        return [k for m, k in self.mounts if path == m or path.startswith(m.rstrip('/')+'/')][-1]


def tools(home):
    """The staged tools, loaded with this HOME. No child process can start."""
    out = {}
    with mock.patch.dict(os.environ, HOME=home), mock.patch.dict(sys.modules):
        for name in ('common', 'src', 'build', 'inventory', 'route', 'launch', 'piglit', 'runner'):
            text = (HERE.parents[1]/f'tools/{name}.py').read_text()
            if name in ('common', 'src', 'build', 'launch', 'piglit'):
                text = T.versions(f'tools/{name}.py')[1]
            sys.modules[name] = out[name] = module(name, text, HERE.parents[1]/f'tools/{name}.py')
    return out


def binds(cmd):
    """(option, host path, sandbox path) of an inner bwrap command."""
    cmd = cmd[:cmd.index('--')] if '--' in cmd else cmd
    out = [(a, cmd[i+1], cmd[i+2]) for i, a in enumerate(cmd) if a in ('--ro-bind', '--bind', '--dev-bind')]
    return out + [('--overlay-src', cmd[i+1], '/usr') for i, a in enumerate(cmd) if a == '--overlay-src']


class Paths(unittest.TestCase):
    def setUp(self):
        never = mock.Mock(side_effect=AssertionError('process'))
        for name in ('Popen', 'run'):
            p = mock.patch.object(subprocess, name, never)
            p.start()
            self.addCleanup(p.stop)
        self.t = tools(View(AFTER, 'build', T.NEW).env['HOME'])
        self.C = self.t['common']

    def inner(self, t):
        """Every inner sandbox command, by session."""
        C, B, P, L = (t[n] for n in ('common', 'build', 'piglit', 'launch'))
        w = C.WORK
        with mock.patch.dict(sys.modules, t):
            out = [('light', B.sandbox(w/'src-stock', w/'b-tools', None, w/'sub-tools', None, ['true']))]
            out += [('build', B.sandbox(w/f'src-{v}', w/f'b-{v}', w/'b-tools', w/f'sub-{v}', w/f'inst-{v}', ['true'])) for v in C.VARIANTS]
            out.append(('build', P.sandbox(['true'], [('ro', w/'piglit-src', '/build/piglit-src'), ('rw', w/'b-piglit', '/build/b-piglit')])))
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            for v, mode in (('stock', 'probe'), ('system', 'probe'), ('cand', 'shim')):
                cmd = L.command(v, mode, d, ['true'], binds=[(C.GLMATRIX, '/opt/bin/glmatrix'), (t['runner'].PIGLIT_ROOT, '/opt/piglit')])
                out.append(('shim', [a.replace(d, str(C.EVIDENCE/'runs/x')) for a in cmd]))
        return out

    def problems(self, K):
        C, bad = self.C, []
        t = tools(View(K, 'build', self.C).env['HOME'])
        for kind, cmd in self.inner(t):
            view = View(K, kind, C)
            for option, host, _ in binds(cmd):
                where = view.kind(host)
                if where == 'private' and not Path(host).is_relative_to(C.WORK):
                    bad.append(f'{kind}: {host} is hidden')         # an empty tmpfs, /proc or /dev covers it
                elif option == '--bind' and where == 'read-only':
                    bad.append(f'{kind}: {host} cannot be written')
                elif where == 'read-only' and not host.startswith('/sys/') and not os.path.exists(host):
                    bad.append(f'{kind}: {host} is missing')
                elif kind == 'shim' and where == 'private':
                    bad.append(f'{kind}: {host} was lost with the build session')
        return sorted(set(bad))

    def test_every_input_and_output_is_reachable(self):
        self.assertEqual(self.problems(AFTER), [])

    def test_control_the_staged_home_hides_cmake(self):
        self.assertEqual(self.problems(BEFORE), [f'build: /tmp/{HOME} is hidden'])

    def test_tools_on_the_piglit_path_exist(self):
        """PATH, PYTHONPATH and LD_LIBRARY_PATH inside the piglit sandbox lead to real folders."""
        cmd = next(c for _, c in self.inner(self.t) if '/opt/cmake' in c)
        env = {cmd[i+1]: cmd[i+2] for i, a in enumerate(cmd) if a == '--setenv'}
        hosts = {inside: host for _, host, inside in binds(cmd)}
        for entry in ':'.join(env[k] for k in ('PATH', 'PYTHONPATH', 'LD_LIBRARY_PATH')).split(':'):
            mount = max((m for m in hosts if entry == m or entry.startswith(m+'/')), key=len)
            self.assertTrue(Path(hosts[mount]+entry[len(mount):]).is_dir(), entry)

    def test_scratch_repository_needs_no_write(self):
        """scratch/ is read-only in a session. ensure_repo() must find everything in place."""
        C, S = self.C, self.t['src']
        no = mock.Mock(side_effect=AssertionError('write'))
        with mock.patch.object(C, 'mesa_git', return_value=''), mock.patch.object(Path, 'write_text', no), \
                mock.patch.object(Path, 'mkdir', no), mock.patch.object(S.shutil, 'copyfile', no):
            repo = S.ensure_repo()
        for kind in ('light', 'build'):
            self.assertEqual(View(AFTER, kind, C).kind(repo), 'read-only')

    def test_sessions_share_only_out_and_evidence(self):
        C, I = self.C, self.t['inventory']
        for kind, p in AFTER.PROFILES.items():
            view = View(AFTER, kind, C)
            for path in (C.OUT/'cand', self.t['runner'].PIGLIT_ROOT, self.t['piglit'].OUTP, I.path('cand'), I.path('piglit'), C.EVIDENCE/'src-export.json'):
                self.assertEqual(view.kind(path), 'writable')
            self.assertEqual((view.kind(C.WORK/'src-stock'), view.kind(C.WINDOWS), view.kind('/tmp/x')), ('private', 'read-only', 'private'))
            # Scratch starts empty each time, so a session that reads it must export the sources first.
            uses = any(step[0] in ('build.py', 'piglit.py') for step in p['steps'])
            self.assertEqual(uses, p['steps'][0] == ('src.py', 'export'), kind)
            self.assertNotIn(('piglit.py', 'fetch'), [step[:2] for step in p['steps']])      # No session has network.

    def test_pins_do_not_name_scratch(self):
        for p in json.loads((self.C.EVIDENCE/'piglit-sources.json').read_text())['packages']:
            self.assertFalse(Path(p['tree']).is_absolute())
            self.assertTrue((self.C.GLFIX/p['tree']).is_dir())
        # Nothing the sandbox can see names the work folder, so moving it cannot change what is built.
        for _, cmd in self.inner(self.t):
            inside = [x for _, _, x in binds(cmd)] + cmd[cmd.index('--clearenv'):]
            self.assertFalse([x for x in inside if str(self.C.WORK) in x or '/run/user' in x])


class Stack(unittest.TestCase):
    def test_only_home_changes(self):
        for kind in AFTER.PROFILES:
            old, new = (K.command(kind, 'u.scope', 60, Path('/w'), ['/e']) for K in (BEFORE, AFTER))
            changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
            self.assertEqual([a for a, _ in changed], ['/tmp'])
            self.assertEqual(old[old.index('/tmp', old.index('--clearenv'))-1], 'HOME')
            self.assertTrue((Path(changed[0][1])/HOME).is_dir())

    def test_existing_scope_and_session_cases(self):
        """The fake-only cases of test_contain.py against the changed contain.py."""
        load = unittest.defaultTestLoader.loadTestsFromTestCase
        with mock.patch.object(T, 'K', AFTER), mock.patch.dict(sys.modules, contain=AFTER), \
                mock.patch.object(subprocess, 'Popen', side_effect=AssertionError('process')), contextlib.redirect_stdout(io.StringIO()):
            r = unittest.TestSuite([load(T.Scope), load(T.Session), load(T.Gates)]).run(unittest.TestResult())
        self.assertEqual((r.testsRun, r.errors, r.failures), (7, [], []))


if __name__ == '__main__':
    unittest.main()
