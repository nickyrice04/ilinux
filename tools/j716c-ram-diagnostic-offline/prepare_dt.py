#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Prepare a private J716c diagnostic DT from the pinned kernel build."""
import argparse
import importlib.util
import json
from pathlib import Path
import struct
import sys


spec = importlib.util.spec_from_file_location('j716c_dt_verify', Path(__file__).with_name('verify.py'))
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
fdt = verify.inline.fdt
sanitizer = verify.load('j716c_dt_sanitizer', 'kernel/experiments/direct31ah/linux/make_diag_dt.py')

ANS_PATH = '/soc@200000000/nvme@45dcc0000'
SART_PATH = '/soc@200000000/iommu@41dc50000'
WATCHDOG_PATH = '/soc@200000000/watchdog@28836c000'
ANS_COMPATIBLE = 'apple,t6050-nvme-ans2'
SART_COMPATIBLE = 'apple,t6050-sart'
DISABLED = b'disabled\0'
DT_NAME = 't6050-j716c-diagnostic.PRIVATE.dtb'


def compatible(node):
    return fdt.text(node.props['compatible']) if 'compatible' in node.props else []


def cpu_tree(nodes):
    return [(path, node.props) for path, node in nodes.items()
            if path == '/cpus' or path.startswith('/cpus/')]


def transform(source):
    verify.inspect_reference_dt(source)
    ref, ref_reserved, ref_boot = fdt.parse(source)
    ref_nodes = dict(fdt.walk(ref))
    ans_paths = [path for path, node in ref_nodes.items() if ANS_COMPATIBLE in compatible(node)]
    verify.require(ans_paths == [ANS_PATH], 'ANS_NODE_IDENTITY')
    ans_phandle = ref_nodes[ANS_PATH].props.get('apple,sart', b'')
    sart = ref_nodes.get(SART_PATH)
    verify.require(sart is not None and SART_COMPATIBLE in compatible(sart)
                   and len(ans_phandle) == 4 and ans_phandle != bytes(4)
                   and sart.props.get('phandle') == ans_phandle, 'ANS_SART_BINDING')
    watchdog = ref_nodes.get(WATCHDOG_PATH)
    verify.require(watchdog is not None and 'apple,t6050-wdt' in compatible(watchdog)
                   and watchdog.props.get('status', b'okay\0') in (b'okay\0', b'ok\0'),
                   'WATCHDOG_NODE_IDENTITY')
    verify.inline.dtcheck.inspect(source)

    sanitized, changes = sanitizer.transform(source)
    verify.require(changes['removed_count'] == 2 and changes['publisher_droms_removed'] == 1
                   and changes['placeholder_droms_removed'] == 1, 'REFERENCE_DROM_INVENTORY')
    candidate, reservations, boot = fdt.parse(sanitized)
    candidate_nodes = dict(fdt.walk(candidate))
    candidate_nodes[ANS_PATH].props['status'] = DISABLED
    data = fdt.encode(candidate, reservations, boot)

    result, result_reserved, result_boot = fdt.parse(data)
    result_nodes = dict(fdt.walk(result))
    expected_ans = {**ref_nodes[ANS_PATH].props, 'status': DISABLED}
    verify.require(result_nodes[ANS_PATH].props == expected_ans
                   and result_nodes[SART_PATH].props == sart.props, 'ANS_OUTPUT_CONTRACT')
    verify.require(result_nodes[WATCHDOG_PATH].props == watchdog.props, 'WATCHDOG_CHANGED')
    verify.require(cpu_tree(result_nodes) == cpu_tree(ref_nodes), 'CPU_TREE_CHANGED')
    verify.require(result_reserved == ref_reserved and result_boot == ref_boot, 'FDT_HEADER_CHANGED')
    info = verify.inline.dt_info(data)
    return data, {
        'schema': 'ilinux-j716c-offline-diagnostic-dt-v1',
        'scope': 'OFFLINE_STATIC_DTB_PROJECTION',
        'status': 'PASS',
        'reference_sha256': verify.inline.digest(source),
        'output': info,
        'reference_drom_removed': 2,
        'populated_reference_drom_removed': 1,
        'internal_apple_ans_nodes_enabled': 0,
        'apple_ans_node_and_sart_binding_retained': True,
        'watchdog_description_preserved': True,
        'cpu_tree_preserved': True,
        'native_storage_isolation_verified': False,
        'native_tested': False,
        'native_ready': False,
        'restart_ready': False,
    }


def prepare(output):
    build = verify.ROOT.resolve(strict=True) / 'build'
    parent = output.parent.resolve(strict=True)
    verify.require(build.resolve(strict=True) == build and parent.is_relative_to(build)
                   and output.name not in ('', '.', '..'), 'OUTPUT_IN_BUILD_REQUIRED')
    destination = parent / output.name

    manifest, _ = verify.manifests()
    kernel = manifest['components']['kernel']
    data, report = transform(verify.read_role(verify.ROOT, kernel, 't6050-j716c.PRIVATE.dtb'))
    report['kernel_commit'] = kernel['source_commit']
    report['filename'] = DT_NAME

    destination.mkdir(mode=0o700)
    created = []
    try:
        for name, content in ((DT_NAME, data), ('receipt.json', (json.dumps(report, indent=2) + '\n').encode())):
            path = destination / name
            with path.open('xb') as stream:
                created.append(path)
                stream.write(content)
    except OSError:
        for path in created:
            path.unlink()
        destination.rmdir()
        raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Fresh directory under the ignored build directory')
    try:
        result = prepare(parser.parse_args().output)
    except (ValueError, OSError, KeyError, StopIteration, struct.error) as error:
        print(json.dumps({'status': 'REFUSED', 'reason': str(error), 'restart_ready': False}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
