# SPDX-License-Identifier: MIT
"""Smallest possible client for the Neural Engine accel node, ABI 3 (H16/H17). Nothing here runs at import.

Written from include/uapi/drm/ane_accel.h of kernel 7.3.0-1-58 (driver ane_t6021, DRM ane 3.2). The test compares the
struct sizes and request numbers with that header, compiled with gcc.
"""
import ctypes
import fcntl
import os
import struct

import numpy as np

NODE = "/dev/accel/accel0"
CAPS = struct.Struct("<8I")             # struct drm_ane_get_caps
SECTION = struct.Struct("<IIQ")         # struct drm_ane_h16_section
LOAD = struct.Struct("<QQQIIII4Q4I")    # struct drm_ane_h16_load
BUFFER = struct.Struct("<QQ")           # struct drm_ane_h16_buffer
EXEC = struct.Struct("<QII")            # struct drm_ane_h16_exec
SECTIONS = ("generic.bin", "operation.bin", "procedure.bin", "text-properties.bin")  # kinds 1 to 4


def _ioc(direction, number, size):
    return (direction << 30) | (size << 16) | (ord("d") << 8) | (0x40 + number)


GET_CAPS = _ioc(3, 0x00, CAPS.size)
H16_LOAD = _ioc(3, 0x07, LOAD.size)
H16_EXEC = _ioc(1, 0x08, EXEC.size)

ioctl, sys_open, sys_close = fcntl.ioctl, os.open, os.close     # replaced by the made-up engine in the tests


def _address(raw):
    buf = ctypes.create_string_buffer(raw, len(raw))
    return buf, ctypes.addressof(buf)


class Program:
    """One open file on the node with one program. The driver copies inputs in and the output back out."""

    def __init__(self):
        self.fd = sys_open(NODE, os.O_RDWR | os.O_CLOEXEC)
        self.surfaces = []

    def caps(self):
        arg = bytearray(CAPS.size)
        ioctl(self.fd, GET_CAPS, arg)
        _, _, abi, chip, *_ = CAPS.unpack(arg)
        return abi, chip

    def load(self, hwx, sections):
        """Also starts the engine's firmware when it is off. Returns [(size, direction)], 1 in and 2 out."""
        hwx_buf, hwx_at = _address(hwx)
        keep, table = [], b""
        for kind, raw in enumerate(sections, 1):
            buf, at = _address(raw)
            keep.append(buf)
            table += SECTION.pack(kind, len(raw), at)
        table_buf, table_at = _address(table)
        arg = bytearray(LOAD.pack(hwx_at, len(hwx), table_at, len(sections), 0, 0, 0, *[0] * 8))
        ioctl(self.fd, H16_LOAD, arg)
        fields = LOAD.unpack(arg)
        count = fields[5]
        found = list(zip(fields[7:7 + count], fields[11:11 + count]))
        self.surfaces = [np.zeros(size, np.uint8) for size, _ in found]
        self.output = next(s for s, (_, d) in zip(self.surfaces, found) if d == 2)
        self._table, at = _address(b"".join(BUFFER.pack(s.ctypes.data, s.nbytes) for s in self.surfaces))
        self._exec = EXEC.pack(at, count, 0)
        return found

    def run(self):
        # The driver does not clear the output first, so without this a stale answer would look valid.
        self.output.fill(0xFF)
        ioctl(self.fd, H16_EXEC, self._exec)

    def close(self):
        if self.fd is not None:
            sys_close(self.fd)
            self.fd = None
