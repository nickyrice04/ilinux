#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Q1 probe for the J716c Neural Engine: open, DRM_IOCTL_VERSION, GET_CAPS, close.

OWNER-RUN ONLY, through ane_qualify.py --stage q1. Never run by the tooling author.

Build-58 source (aurora-silicon/linux 84734bd09c79, ane_h16_accel.c) shows that
these steps start no firmware. ane_h16_open() only allocates per-file state.
GET_CAPS returns constants (flags and pad must be zero). postclose() of a file
that loaded no program sends no firmware traffic. ane_qualify.py checks
afterwards that firmware_stage, ane_stats and the kernel log did not change.
"""
import ctypes
import fcntl
import json
import os
import struct
import sys

NODE = "/dev/accel/accel0"
# gcc on this machine: sizeof(struct drm_version) == 64, DRM_IOCTL_VERSION 0xc0406400.
DRM_IOCTL_VERSION = 0xC0406400
DRM_VERSION = struct.Struct("<iii4xQQQQQQ")
# Build-58 uapi (evidence/abi/uapi-58.json): struct drm_ane_get_caps, 32 bytes.
DRM_IOCTL_ANE_GET_CAPS = 0xC0206440
GET_CAPS = struct.Struct("<8I")
EXPECT = {"name": "ane", "version": [3, 2, 0], "caps_size": 32, "abi_version": 3,
          "chip_family": 17, "section_size": 16, "exec_io_size": 16}


def main():
    if len(sys.argv) != 2 or sys.argv[1] != "--owner-opt-in":
        sys.exit("refusing: run through ane_qualify.py --stage q1 --owner-opt-in")
    got = {}
    fd = os.open(NODE, os.O_RDWR | os.O_CLOEXEC)
    try:
        bufs = [ctypes.create_string_buffer(64) for _ in range(3)]
        ver = bytearray(DRM_VERSION.pack(0, 0, 0, 64, ctypes.addressof(bufs[0]),
                                         64, ctypes.addressof(bufs[1]),
                                         64, ctypes.addressof(bufs[2])))
        fcntl.ioctl(fd, DRM_IOCTL_VERSION, ver)
        major, minor, patch, nlen, _, dlen, _, slen, _ = DRM_VERSION.unpack(ver)
        got["name"] = bufs[0].raw[:min(nlen, 64)].decode("ascii", "replace")
        got["desc"] = bufs[2].raw[:min(slen, 64)].decode("ascii", "replace")
        got["version"] = [major, minor, patch]
        caps = bytearray(GET_CAPS.size)  # flags and pad stay zero
        fcntl.ioctl(fd, DRM_IOCTL_ANE_GET_CAPS, caps)
        _, size, abi, chip, section, _, exec_io, _ = GET_CAPS.unpack(caps)
        got.update(caps_size=size, abi_version=abi, chip_family=chip,
                   section_size=section, exec_io_size=exec_io)
    finally:
        os.close(fd)
    mismatches = {k: {"got": got.get(k), "want": v} for k, v in EXPECT.items() if got.get(k) != v}
    print(json.dumps({"got": got, "mismatches": mismatches}, sort_keys=True))
    return 0 if not mismatches else 1


if __name__ == "__main__":
    sys.exit(main())
