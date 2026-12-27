#!/usr/bin/python3 -IB
"""Stage reversible build 79 launcher candidates for Eyelinux Studio, Shots and Playback.

  build   write candidates/out/ and the unified diffs from the pinned originals
  test    copy the originals into a private tmpfs sandbox, overlay the candidates, run the
          original offline suites plus the admission equivalence tests, then delete the sandbox
  verify  check that out/ still matches MANIFEST.json and that the originals are unchanged

Nothing is installed. The originals under summit/media are only read. Removing candidates/out
undoes everything here; the live launchers keep their 58 pin until the coordinator integrates.
"""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parent
SUMMIT = BRIDGE.parents[1]
MEDIA = SUMMIT / 'media'
OUT = HERE / 'out'
GATE = BRIDGE / 'bridge/admission.py'
BASES = {
    'media/runtime.py': 'dbff4f8100dd3dd49e3f787bf6a7209d1724006c49d8a3d4acb541cd76592497',
    'media/playback/player.py': '90b0f1f030a420c6b18854937114f82ec223b97768d596f5c22bd81f6421a9f1',
}
EDITS = {
    'media/runtime.py': [
        ("import subprocess as sp\n",
         "import subprocess as sp\n\nimport bridge_gate\n"),
        ("""        if (os.uname().release != '7.3.0-1-58-ARCH' or
                b'apple,j716c' not in Path('/proc/device-tree/compatible').read_bytes().split(b'\\0')):
            return {}, 'Apple engines have not been qualified on this board and kernel.'
""",
         """        # Build 58 keeps its qualification. Build 79 needs a supervised record per engine.
        gates = {ENC: bridge_gate.admit('prores-encode', APR_HASH, require_engine=False),
                 DEC: bridge_gate.admit('prores-decode', APR_HASH, require_engine=False)}
        if not any(gates.values()):
            return {}, 'Apple engines have not been qualified on this board and kernel.'
"""),
        ("""        for key, path in devices().items():
            check = sp.run(""",
         """        for key, path in devices().items():
            if not gates.get(key):
                continue
            check = sp.run("""),
    ],
    'media/playback/player.py': [
        ("from runtime import DEC, ENV, HARDWARE_SIZES, Error, Source, devices, need, regular\n",
         "from runtime import DEC, ENV, HARDWARE_SIZES, Error, Source, devices, need, regular\nimport bridge_gate\n"),
        ("""    need(os.uname().release=='7.3.0-1-58-ARCH' and
         b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\\0'),
         'Unqualified board or kernel.')
""",
         """    need(bridge_gate.admit('prores-play', HASH, require_engine=False), 'Unqualified board or kernel.')
"""),
    ],
}
# Where each candidate file lands in the sandbox and later in a package.
GATE_DEST = 'media/bridge_gate.py'


MUTANTS = {
    'speakers-ignored': ('bridge_gate.py', "return value.strip() == b'0'", 'return True'),
    'tool-digest-ignored': ('bridge_gate.py', "want['tool_sha256'] = tool_sha256", 'pass'),
    'record-not-required': ('bridge_gate.py', 'return check_record(feature, release, tool_sha256, root, records)',
                            "return Decision(True, 'mutant')"),
    'failed-checks-accepted': ('bridge_gate.py', "if not passing(feature, rec.get('checks')):",
                               'if False:'),
    'per-engine-gate-dropped': ('runtime.py', "            if not gates.get(key):\n                continue\n", ''),
    'player-gate-dropped': ('playback/player.py', "need(bridge_gate.admit('prores-play', HASH, require_engine=False),",
                            "need(True,"),
}


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def need(ok, msg):
    if not ok:
        raise SystemExit(msg)


def render():
    files = {}
    for rel, digest in BASES.items():
        src = SUMMIT / rel
        need(sha(src) == digest, f'{rel} changed since the candidate was written; review the edits')
        text = src.read_text()
        for old, new in EDITS[rel]:
            need(text.count(old) == 1, f'{rel}: edit anchor not unique: {old[:50]!r}')
            text = text.replace(old, new)
        need('58-ARCH' not in text, f'{rel}: a kernel pin survived')
        files[rel] = text
    files[GATE_DEST] = GATE.read_text()
    return files


def build():
    files = render()
    if OUT.exists():
        shutil.rmtree(OUT)
    manifest = {}
    for rel, text in files.items():
        dest = OUT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
        manifest[rel] = hashlib.sha256(text.encode()).hexdigest()
        if rel in BASES:
            diff = difflib.unified_diff((SUMMIT / rel).read_text().splitlines(True), text.splitlines(True),
                                        f'a/summit/{rel}', f'b/summit/{rel}')
            (HERE / (Path(rel).stem + '.diff')).write_text(''.join(diff))
    (OUT / 'MANIFEST.json').write_text(json.dumps({'bases': BASES, 'candidates': manifest}, indent=1) + '\n')
    return manifest


def verify():
    files = render()
    data = json.loads((OUT / 'MANIFEST.json').read_text())
    for rel, text in files.items():
        need(data['candidates'].get(rel) == hashlib.sha256(text.encode()).hexdigest()
             and sha(OUT / rel) == data['candidates'][rel], f'{rel}: staged candidate differs')
    return data


def sandbox_tests(keep=False):
    files = render()
    tmp = Path(tempfile.mkdtemp(prefix='b79media-', dir='/tmp'))
    os.chmod(tmp, 0o700)
    results = {}
    try:
        # Copy only the Python sources the suites import; no media, receipts or private libraries.
        for src in list(MEDIA.glob('*.py')) + list((MEDIA / 'playback').glob('*.py')) + \
                list((MEDIA / 'playback').glob('*.lua')):
            dest = tmp / 'media' / src.relative_to(MEDIA)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        for d in ('media/.lab', 'media/playback/.build'):
            (tmp / d).mkdir(mode=0o700, parents=True, exist_ok=True)
        originals = {rel: sha(tmp / rel) for rel in BASES}
        env = {'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8', 'HOME': str(tmp), 'TMPDIR': str(tmp),
               'PYTHONDONTWRITEBYTECODE': '1'}

        def suite(name, script):
            r = sp.run(['/usr/bin/nice', '-n', '19', '/usr/bin/python3', '-IB', str(script)], cwd=script.parent,
                       env=env, stdin=sp.DEVNULL, capture_output=True, text=True, timeout=300)
            tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or ['']
            results[name] = {'exit': r.returncode, 'tail': tail[0][:200]}
            return r.returncode == 0

        ok = suite('original-media-offline', tmp / 'media/test_offline.py')
        ok &= suite('original-playback-offline', tmp / 'media/playback/test_offline.py')
        for rel, text in files.items():
            (tmp / rel).write_text(text)
        ok &= suite('candidate-media-offline', tmp / 'media/test_offline.py')
        ok &= suite('candidate-playback-offline', tmp / 'media/playback/test_offline.py')
        shutil.copy2(BRIDGE / 'tests/test_candidates.py', tmp / 'media/test_candidates.py')
        ok &= suite('candidate-admission', tmp / 'media/test_candidates.py')
        # Each mutant weakens one safety or admission rule; the admission tests must catch it.
        caught = {}
        for name, (rel, old, new) in MUTANTS.items():
            target = tmp / 'media' / rel
            text = target.read_text()
            need(text.count(old) == 1, f'mutant {name} no longer applies')
            target.write_text(text.replace(old, new))
            caught[name] = not suite(f'mutant:{name}', tmp / 'media/test_candidates.py')
            target.write_text(text)
        results['mutants_caught'] = caught
        ok &= all(caught.values())
        results['originals_were'] = {k: v == BASES[k] for k, v in originals.items()}
        return ok, results
    finally:
        if keep:
            print('sandbox kept at', tmp, file=sys.stderr)
        else:
            shutil.rmtree(tmp)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('command', choices=('build', 'test', 'verify'))
    p.add_argument('--keep', action='store_true', help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.command == 'build':
        print(json.dumps(build(), indent=1))
        return 0
    if a.command == 'verify':
        print(json.dumps(verify(), indent=1))
        return 0
    ok, results = sandbox_tests(a.keep)
    print(json.dumps({'ok': ok, 'suites': results}, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
