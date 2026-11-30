#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Qualify retained J716c artifacts without making a native boot object."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys


ROOT = Path(__file__).resolve().parents[2]
STACK_MANIFEST = 'native/stack/j716c-community/manifest.json'
STACK_PIN = (21608, '56070e3237023f9a8abadc77be8ff4bb02c3fdd7ef7374299f43dbba327fd1e3')
COLLECTOR_MANIFEST = 'native/boot/attempt31ai/diagnostic-manifest.json'
COLLECTOR_PIN = (5322, 'c16b42246fc82fa1a6db1d6530bce4a034d303cb9413d7aa9cad9c1feb7bcd30')
COLLECTOR_DIR = 'build/direct31ah-kernel/job/out/'
STAGE1_RAW = (1703936, '562202b025651c9216d50e04e7964bd33a86c1ede4ab77522db4bb7784747e19')
STAGE1_RAW_OFFSET = 0x10000
STAGE1_TAG = b'1.0.0b10-g9da61857f9d9-ilinux097-stage1\0'
STAGE2_TAG = b'1.0.0b10-g9da61857f9d9-ilinux097-graphics-stage2\0'
PID1_CONFIG = {
    'ARM64_16K_PAGES', 'BINFMT_ELF', 'BLK_DEV_INITRD',
    'DEVTMPFS', 'PROC_FS', 'RD_GZIP', 'SMP', 'SYSFS', 'TMPFS',
}
OBSERVED_CONFIG = ('NVME_APPLE', 'APPLE_SART', 'APPLE_WATCHDOG',
                   'WATCHDOG_HANDLE_BOOT_ENABLED', 'WATCHDOG_OPEN_TIMEOUT', 'USB_CONFIGFS')
CONFIG_LINE = re.compile(rb'(?:CONFIG_([A-Z0-9_]+)=([^\n]+)|# CONFIG_([A-Z0-9_]+) is not set)')


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


stack = load('j716c_diagnostic_stack', 'native/stack/j716c-community/validate.py')
inline = load('j716c_diagnostic_inline', 'kernel/experiments/direct31ai/transport/inline.py')
padding = load('j716c_diagnostic_padding', 'kernel/experiments/direct31ah/aura/pad_boot.py')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_pinned(root, relative, size, sha256, label):
    fd = stack.open_artifact(root, relative)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_size == size, f'{label}: SIZE_OR_TYPE')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(size + 1)
        after = os.fstat(fd)
        require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns), f'{label}: CHANGED')
        require(len(data) == size and inline.digest(data) == sha256, f'{label}: HASH_MISMATCH')
        return data
    finally:
        os.close(fd)


def read_role(root, component, role):
    item = next(item for item in component['local_artifacts'] if item['role'] == role)
    return read_pinned(root, item['path'], item['bytes'], item['sha256'], role)


def inspect_config(data):
    wanted = PID1_CONFIG | set(OBSERVED_CONFIG)
    values = {}
    for line in data.splitlines():
        fields = CONFIG_LINE.fullmatch(line)
        if not fields:
            continue
        enabled, value, disabled = fields.groups()
        name = (enabled or disabled).decode('ascii')
        if name in wanted:
            require(name not in values, 'CONFIG_DUPLICATE')
            values[name] = value.decode('ascii') if enabled else 'n'
    require(all(values.get(name) == 'y' for name in PID1_CONFIG), 'CONFIG_PID1_BUILTINS')
    require(set(values) == wanted, 'CONFIG_OBSERVATION_INCOMPLETE')
    return {name: values[name] for name in OBSERVED_CONFIG}


def inspect_reference_dt(data):
    root, _, _ = inline.fdt.parse(data)
    compatible = inline.fdt.text(root.props['compatible'])
    require(compatible[:2] == ['apple,j716c', 'apple,t6050'], 'REFERENCE_DT_BOARD')
    counts = {'drom_properties': 0, 'enabled_nvme_nodes': 0, 'enabled_watchdog_nodes': 0}
    for _, node in inline.fdt.walk(root):
        counts['drom_properties'] += 'apple,thunderbolt-drom' in node.props
        compatibles = inline.fdt.text(node.props['compatible']) if 'compatible' in node.props else []
        if node.props.get('status', b'okay\0') not in (b'okay\0', b'ok\0'):
            continue
        counts['enabled_nvme_nodes'] += 'apple,t6050-nvme-ans2' in compatibles
        counts['enabled_watchdog_nodes'] += 'apple,t6050-wdt' in compatibles
    require(counts == dict(drom_properties=2, enabled_nvme_nodes=1, enabled_watchdog_nodes=1),
            'REFERENCE_DT_OBSERVATION_CHANGED')
    return counts


def inspect_runtime(data, expected, tag):
    require(data[0x808:0x810] == b'AURALOAD', 'AURA_LOAD_HEADER')
    extent, = struct.unpack_from('<Q', data, 0x818)
    require(extent == expected and len(data) == extent and extent % inline.PAGE == 0 and
            extent <= inline.SLOT, 'AURA_RUNTIME_SIZE')
    require(tag in data, 'AURA_BUILD_TAG')
    return extent


def inspect_stages(stage1, stage2, plan):
    require(plan['scope'] == 'OFFLINE_LAYOUT_ONLY' and plan['output_bytes'] == len(stage1) and
            plan['output_sha256'] == inline.digest(stage1), 'STAGE1_PADDING_BINDING')
    require((plan['aura_slot_bytes'], plan['window_bytes'], plan['alignment_bytes']) ==
            (inline.SLOT, inline.POOL, inline.ALIGN), 'STAGE1_WINDOW')
    require(plan['raw_slot_sha256'] == STAGE1_RAW[1], 'STAGE1_RAW_SLOT_BINDING')
    require(all(plan[flag] is False for flag in ('native_tested', 'enrolled', 'restart_ready')),
            'STAGE1_INVALID_NATIVE_CLAIM')
    padding.inspect(stage1)
    raw_end = STAGE1_RAW_OFFSET + STAGE1_RAW[0]
    raw = stage1[STAGE1_RAW_OFFSET:raw_end]
    require(inline.digest(raw) == STAGE1_RAW[1], 'STAGE1_RAW_SLOT_BYTES')
    return {'generic_stage1_runtime_bytes': inspect_runtime(raw, STAGE1_RAW[0], STAGE1_TAG),
            'graphics_stage2_runtime_bytes': inspect_runtime(stage2, 0x3e0000, STAGE2_TAG),
            'same_bytes_or_role': False, 'stage1_is_autonomous_linux': False,
            'stage2_proxy_transfer_tested': False}


def manifests():
    manifest = json.loads(read_pinned(ROOT, STACK_MANIFEST, *STACK_PIN, 'stack manifest'))
    stack.validate(manifest)
    historical = json.loads(read_pinned(ROOT, COLLECTOR_MANIFEST, *COLLECTOR_PIN, 'collector manifest'))
    return manifest, historical['package']['files']


def read_initrd(artifacts_root, package):
    pin = package['ilinux-direct31ai/diagnostic/initramfs.cpio.gz']
    return read_pinned(artifacts_root, COLLECTOR_DIR + 'initramfs-direct31ah.cpio.gz',
                       pin['bytes'], pin['sha256'], 'diagnostic initramfs')


def verify(artifacts_root):
    manifest, package = manifests()
    components = manifest['components']
    kernel = components['kernel']
    image = read_role(artifacts_root, kernel, 'Image')
    info = inline.image_info(image)
    image_gz = read_role(artifacts_root, kernel, 'Image.gz')
    inflated, used = inline.gunzip_member(image_gz, inline.MAX_IMAGE)
    require(inflated == image and used == len(image_gz), 'GZIP_PEER_MISMATCH')
    del image, image_gz, inflated
    config = inspect_config(read_role(artifacts_root, kernel, 'kernel.config'))
    reference_dt = inspect_reference_dt(read_role(artifacts_root, kernel, 't6050-j716c.PRIVATE.dtb'))

    initrd_report = inline.initrd_info(read_initrd(artifacts_root, package))
    require(initrd_report['init'] == package['ilinux-direct31ai/diagnostic/diag-init'], 'PID1_BINARY_PIN')

    stage1 = components['generic_stage1_candidate']
    stage2 = components['aura_graphics_stage2']
    plan = json.loads(read_role(artifacts_root, stage1, 'stage1.padding.json'))
    stages = inspect_stages(read_role(artifacts_root, stage1, 'stage1.aura-boot-128m.macho'),
                            read_role(artifacts_root, stage2, 'graphics-stage2.aura.bin'), plan)
    blockers = ['LOCAL_ALLOWLISTED_DT_NOT_SUPPLIED', 'FOREIGN_REFERENCE_DROM',
                'PAIRED_FIRMWARE_AND_BOOT_OBJECT_NOT_QUALIFIED',
                'NATIVE_AURA_TRANSPORT_AND_PHYSICAL_GUARDIAN_NOT_QUALIFIED']
    if config['NVME_APPLE'] == 'y' and reference_dt['enabled_nvme_nodes']:
        blockers.append('BUILTIN_NVME_WITH_ENABLED_REFERENCE_NODE')
    if config['USB_CONFIGFS'] == 'm' and initrd_report['modules'] is False:
        blockers.append('COLLECTOR_USB_GADGET_MODULE_NOT_IN_INITRAMFS')
    return {'schema': 'ilinux-j716c-ram-diagnostic-offline-v1', 'status': 'PASS_OFFLINE_INPUTS',
            'target': manifest['target'], 'firmware_reference': manifest['firmware']['required'],
            'kernel_commit': kernel['source_commit'], 'aura_commit': stage2['source_commit'],
            'kernel_release': kernel['release'], 'page_size_bytes': kernel['page_size_bytes'],
            'Image': info, 'gzip_exact_match': True, 'config': config, 'initramfs': initrd_report,
            'aura': stages, 'reference_dtb_shape': reference_dt, 'reference_dtb_deployable': False,
            'native_blockers': blockers, 'matched_vm_run_in_this_check': False, 'native_ready': False,
            'restart_ready': False, 'native_enrollment_or_transport_attempted': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts-root', type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        report = verify(args.artifacts_root)
    except (ValueError, OSError, KeyError, StopIteration, struct.error) as error:
        print(json.dumps({'status': 'REFUSED', 'reason': str(error), 'native_ready': False,
                          'restart_ready': False}), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
