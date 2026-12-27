# SPDX-License-Identifier: MIT
"""Smallest possible client for the Neural Engine accel node, ABI 3 (H16/H17).

Written from include/uapi/drm/ane_accel.h of the running kernel (aurora-silicon/linux 84734bd09c79,
driver ane_t6021, DRM ane 3.2). Struct sizes and ioctl numbers are checked against that header,
compiled with gcc, in test/test_live.py. Nothing here runs at import.
"""
import ctypes
import fcntl
import os
import struct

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

ioctl = fcntl.ioctl
sys_open = os.open
sys_close = os.close


def _address(raw):
    buf = ctypes.create_string_buffer(raw, len(raw))
    return buf, ctypes.addressof(buf)


class Program:
    """One open file on the node. The kernel keeps at most one program per file."""

    def __init__(self, node=NODE):
        self.fd = sys_open(node, os.O_RDWR | os.O_CLOEXEC)
        self.sizes = self.directions = ()

    def caps(self):
        arg = bytearray(CAPS.size)
        ioctl(self.fd, GET_CAPS, arg)
        _, size, abi, chip, _, _, _, _ = CAPS.unpack(arg)
        return {"size": size, "abi": abi, "chip": chip}

    def load(self, hwx, sections):
        """The first LOAD after a start of the laptop also starts the engine's firmware."""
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
        self.sizes, self.directions = fields[7:7 + count], fields[11:11 + count]
        if self.directions.count(2) != 1:
            raise ValueError(f"expected one output, got directions {self.directions}")
        self._surfaces = [ctypes.create_string_buffer(n) for n in self.sizes]
        self._table, at = _address(b"".join(BUFFER.pack(ctypes.addressof(b), n)
                                            for b, n in zip(self._surfaces, self.sizes)))
        self._exec = EXEC.pack(at, count, 0)

    def put(self, inputs):
        slots = [i for i, d in enumerate(self.directions) if d == 1]
        if [len(x) for x in inputs] != [self.sizes[i] for i in slots]:
            raise ValueError("input sizes do not match the program")
        for i, raw in zip(slots, inputs):
            ctypes.memmove(self._surfaces[i], raw, len(raw))
        # The driver does not clear the output first, so a stale answer would look valid.
        out = self.directions.index(2)
        ctypes.memset(self._surfaces[out], 0xFF, self.sizes[out])

    def go(self):
        ioctl(self.fd, H16_EXEC, self._exec)

    def get(self):
        return self._surfaces[self.directions.index(2)].raw

    def close(self):
        if self.fd is not None:
            sys_close(self.fd)
            self.fd = None
