#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify the exact complete Apple 26B131 installer without opening or installing it."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys

PACKAGE_BYTES = 17_806_604_888
CATALOG_TOC_SHA1 = '702c76e089fbd2e7a81fe2617480c930569340d2'
CHUNKLIST_BYTES = 61_232
CHUNKLIST_SHA256 = 'b0cf25320d8874ea8258a3e12c29d32299ba6185acc2610c2bad2935ecf8a0fe'
CHUNK_COUNT = 1699
MAX_CHUNK = 10 * 1024 * 1024
HEADER = struct.Struct('<4sIBBBBQQQ')
ENTRY = struct.Struct('<I32s')
XAR_HEADER = struct.Struct('>4sHHQQI')
MAX_COMPRESSED_TOC = 256 * 1024


def read_chunks(path):
    with path.open('rb') as stream:
        data = stream.read(CHUNKLIST_BYTES + 1)
    if len(data) != CHUNKLIST_BYTES or hashlib.sha256(data).hexdigest() != CHUNKLIST_SHA256:
        raise ValueError('Apple integrity sidecar did not match its pinned SHA-256')
    signature_offset = HEADER.size + CHUNK_COUNT * ENTRY.size
    if HEADER.unpack_from(data) != (
            b'CNKL', HEADER.size, 1, 1, 2, 0, CHUNK_COUNT, HEADER.size, signature_offset):
        raise ValueError('Apple integrity sidecar has an unexpected header')
    chunks = list(ENTRY.iter_unpack(data[HEADER.size:signature_offset]))
    if sum(size for size, _ in chunks) != PACKAGE_BYTES:
        raise ValueError('Apple chunk sizes do not add up to the package size')
    if any(size <= 0 or size > MAX_CHUNK for size, _ in chunks):
        raise ValueError('Apple installer chunk exceeds the expected size bounds')
    return chunks


def file_stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def verify_catalog_toc(stream):
    header = stream.read(XAR_HEADER.size)
    if len(header) != XAR_HEADER.size:
        raise ValueError('Missing XAR package header')
    magic, header_size, version, toc_size, _, checksum = XAR_HEADER.unpack(header)
    if (magic != b'xar!' or version != 1 or checksum != 1 or
            not XAR_HEADER.size <= header_size <= 4096 or not 0 < toc_size <= MAX_COMPRESSED_TOC):
        raise ValueError('Unexpected XAR table of contents header')
    stream.seek(header_size)
    compressed_toc = stream.read(toc_size)
    if len(compressed_toc) != toc_size or hashlib.sha1(compressed_toc).hexdigest() != CATALOG_TOC_SHA1:
        raise ValueError('The XAR table of contents digest differs from Apple catalog product 142-52990')
    stream.seek(0)


def verify_content(package, chunks):
    digests = (hashlib.sha1(), hashlib.sha256())
    with package.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != PACKAGE_BYTES:
            raise ValueError('A complete 17,806,604,888-byte regular installer file is required')
        verify_catalog_toc(stream)
        for index, (size, expected) in enumerate(chunks, start=1):
            data = stream.read(size)
            if len(data) != size or hashlib.sha256(data).digest() != expected:
                raise ValueError(f'Apple SHA-256 chunk {index} did not match')
            for digest in digests:
                digest.update(data)
        if stream.read(1) or file_stamp(before) != file_stamp(os.fstat(stream.fileno())):
            raise ValueError('Installer changed during the read')
    return digests[0].hexdigest(), digests[1].hexdigest(), file_stamp(before)


def verify_apple_trust(package):
    signature = subprocess.run(
        ['/usr/sbin/pkgutil', '--check-signature', str(package)],
        capture_output=True, text=True, timeout=600,
    )
    if signature.returncode or 'Status: signed Apple Software' not in signature.stdout:
        raise ValueError('pkgutil did not verify the Apple Software Update package signature')
    assessment = subprocess.run(
        ['/usr/sbin/spctl', '--assess', '--type', 'install', '--verbose=4', str(package)],
        capture_output=True, text=True, timeout=600,
    )
    report = assessment.stdout + '\n' + assessment.stderr
    if assessment.returncode or not any(line.strip().endswith(': accepted') for line in report.splitlines()):
        raise ValueError('Gatekeeper did not accept the installer package')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('apple_chunklist', type=Path)
    args = parser.parse_args()
    package = args.package.resolve()
    try:
        manifest = read_chunks(args.apple_chunklist)
        sha1, sha256, stamp = verify_content(package, manifest)
        verify_apple_trust(package)
        if file_stamp(package.stat()) != stamp:
            raise ValueError('Installer changed after its byte verification')
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f'Installer verification incomplete: {exc}', file=sys.stderr)
        return 1
    print(json.dumps({'build': '26B131', 'version': '27.2.1', 'bytes': PACKAGE_BYTES,
                      'sha1': sha1, 'sha256': sha256, 'apple_sha256_chunks_matched': len(manifest),
                      'apple_catalog_xar_toc_sha1_matched': True, 'apple_package_signature_verified': True,
                      'gatekeeper_accepted': True, 'settings_changed': False, 'installation_run': False}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
