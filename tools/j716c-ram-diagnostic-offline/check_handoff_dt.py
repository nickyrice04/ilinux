#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the J716c diagnostic DT contract against a supplied offline file."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import stat
import struct


spec = importlib.util.spec_from_file_location(
    'j716c_prepare_for_handoff_check', Path(__file__).with_name('prepare_dt.py'))
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
fdt = prepare.fdt

SCOPE = {
    'schema': 'ilinux-j716c-offline-handoff-dt-v1',
    'scope': 'SUPPLIED_DTB_ONLY',
    'capture_provenance_verified': False,
    'hardware_storage_isolation_verified': False,
}
PERIPHERAL_PREFIXES = {
    'usb4': 'apple,t6050-usb4-',
    'sep': 'apple,t6050-sep',
    'isp': 'apple,t6050-isp',
}


class Refused(ValueError):
    """Fixed diagnostic code safe to return without dumping the input tree."""


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def inspect(data, *, observe_profile=False):
    try:
        root, _, _ = fdt.parse(data)
        nodes = dict(fdt.walk(root))
        compatibles = {path: prepare.compatible(node) for path, node in nodes.items()}
    except (ValueError, struct.error, RecursionError) as error:
        raise Refused('MALFORMED_DTB') from error
    require(compatibles['/'][:2] == ['apple,j716c', 'apple,t6050'], 'BOARD_IDENTITY')

    ans_paths = [path for path, values in compatibles.items()
                 if any(value.startswith('apple,') and value.endswith('nvme-ans2')
                        for value in values)]
    require(ans_paths == [prepare.ANS_PATH]
            and prepare.ANS_COMPATIBLE in compatibles[prepare.ANS_PATH], 'ANS_NODE_IDENTITY')
    ans = nodes[prepare.ANS_PATH]
    require(ans.props.get('status') == prepare.DISABLED, 'ANS_STATUS_NOT_DISABLED')

    handle = ans.props.get('apple,sart', b'')
    require(len(handle) == 4 and handle not in (bytes(4), b'\xff' * 4), 'ANS_SART_BINDING')
    sart_paths = [path for path, node in nodes.items()
                  if handle in (node.props.get('phandle'), node.props.get('linux,phandle'))]
    require(sart_paths == [prepare.SART_PATH]
            and prepare.SART_COMPATIBLE in compatibles[prepare.SART_PATH], 'ANS_SART_BINDING')
    sart = nodes[prepare.SART_PATH]
    require(sart.props.get('phandle') == handle
            and sart.props.get('linux,phandle', handle) == handle, 'ANS_SART_BINDING')

    profile = {}
    for category, prefix in PERIPHERAL_PREFIXES.items():
        matching = [nodes[path] for path, values in compatibles.items()
                    if any(value.startswith(prefix) for value in values)]
        disabled = sum(node.props.get('status') == prepare.DISABLED for node in matching)
        profile[category] = {'disabled': disabled, 'not_explicitly_disabled': len(matching) - disabled}
    drom_count = sum('apple,thunderbolt-drom' in node.props for node in nodes.values())
    profile_kept = drom_count == 0 and not any(
        category['not_explicitly_disabled'] for category in profile.values())
    return {
        **SCOPE,
        'status': 'PASS' if profile_kept else 'OBSERVED' if observe_profile else 'REFUSED',
        'failure': None if (profile_kept or observe_profile) else 'PERIPHERAL_PROFILE_CHANGED',
        'ans_status': 'DISABLED',
        'ans_sart_binding_valid': True,
        'peripheral_profile_preserved': profile_kept,
        'peripheral_status_counts': profile,
        'drom_property_count': drom_count,
    }


def read_candidate(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and 40 <= before.st_size <= fdt.MAX_BYTES, 'INPUT_TYPE_OR_SIZE')
        data = stream.read(before.st_size + 1)
        after = os.fstat(stream.fileno())
    require(len(data) == before.st_size and
            (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
            (after.st_size, after.st_mtime_ns, after.st_ctime_ns), 'INPUT_CHANGED')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dtb', type=Path, help='An existing offline DTB file')
    parser.add_argument('--observe-profile', action='store_true',
                        help='Report peripheral/DROM drift without failing the strict profile check')
    args = parser.parse_args()
    try:
        report = inspect(read_candidate(args.dtb), observe_profile=args.observe_profile)
    except (Refused, OSError) as error:
        report = {**SCOPE, 'status': 'REFUSED',
                  'failure': str(error) if isinstance(error, Refused) else 'INPUT_UNREADABLE'}
    print(json.dumps(report, indent=2))
    return 1 if report['status'] == 'REFUSED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
