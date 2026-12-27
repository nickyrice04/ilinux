#!/usr/bin/python3 -IB
"""Explain Apple media engine admission for the running kernel. Read-only; opens no device.

Exit 0 when every feature that build 58 admits is also admitted here, 1 when speaker safety
refuses, 2 otherwise (for example build 79 without qualification records).
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import admission  # noqa: E402

# Tool digests the records must name. These are the pins the installed launchers already enforce.
TOOLS = {
    'prores-encode': '43d712947b819226b6c09607fb053b6cafa240b5758e578a4a326c666e1fe91f',  # eyelinux-ffmpeg-apr
    'prores-decode': '43d712947b819226b6c09607fb053b6cafa240b5758e578a4a326c666e1fe91f',  # Studio --trusted-decode
    'prores-play': '0b8f280d19c4e3af57fd61fdb13026c1411da31bb00166bbe143b1c5ab040d1a',    # player libavcodec
    'ave-h264': 'fc5db7b88a2a96e9a9036fbc9533d8b3ec16abbc31526b285e996ae1d81b9fcd',      # /usr/bin/ffmpeg
    'avd-decode': None, 'jpeg-encode': None, 'jpeg-decode': None,
}


def explain(features=None, root='/', release=None, records=None):
    build, rel = admission.platform(root, release)
    rows = {}
    for feature in features or admission.FEATURES:
        d = admission.admit(feature, TOOLS.get(feature), root=root, release=release, records=records)
        rows[feature] = {'admit': d[0], 'reason': d.reason}
    safe = admission.speakers_locked(root)
    requested = features or admission.QUALIFIED_58
    code = 1 if not safe else 0 if all(rows[f]['admit'] for f in requested) else 2
    return {'schema': 'bridge79-media-gate/1', 'release': rel, 'build': build, 'speakers_locked': safe,
            'records': str(records or admission.RECORDS).replace(str(Path.home()), '~'),
            'features': rows, 'exit': code}, code


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('command', choices=('explain',))
    p.add_argument('--feature', action='append', choices=sorted(admission.FEATURES))
    p.add_argument('--records', type=Path, help='qualification record directory')
    p.add_argument('--root', default='/', help=argparse.SUPPRESS)
    p.add_argument('--release', help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    out, code = explain(a.feature, a.root, a.release, a.records)
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write('\n')
    return code


if __name__ == '__main__':
    sys.exit(main())
