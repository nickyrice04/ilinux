#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify the traced instructions in the actual ARM64 file sent to M1."""
import json
from pathlib import Path
import struct
import subprocess
import sys

def verify(elf, raw):
    entries = {}
    for line in subprocess.check_output(["llvm-readelf", "-sW", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 8 and fields[0].endswith(":") and fields[0][:-1].isdigit():
            entries[fields[7]] = (int(fields[1], 16), int(fields[2]))
    data = Path(raw).read_bytes()
    def address(name):
        return entries[name][0]
    def word(offset):
        return struct.unpack_from("<I", data, offset)[0]
    def branch_target(offset, opcode):
        value = word(offset)
        if value >> 26 != opcode:
            return None
        immediate = value & 0x03ffffff
        if immediate & 0x02000000:
            immediate -= 0x04000000
        return offset + 4 * immediate
    def calls(caller, end):
        return [branch_target(pos, 0x25) for pos in range(address(caller), end, 4)]
    assert address("_base") == 0
    reset = address("cpu_reset")
    assert branch_target(address("_vectors_start") + 4, 0x05) == reset
    assert branch_target(reset, 0x25) == address("ilinux_trace_reset")
    start_calls = calls("cpu_reset", address("cpu_reset_el3"))
    assert start_calls.index(address("ilinux_trace_stack")) < start_calls.index(address("_cpu_reset_c"))
    for caller, names in (("_cpu_reset_c", ["ilinux_trace_c", "ilinux_trace_initialized"]),
                          ("smp_secondary_entry", ["ilinux_trace_before_flag"])):
        start, size = entries[caller]
        sequence = calls(caller, start + size)
        offsets = [sequence.index(address(name)) for name in names]
        assert offsets == sorted(offsets)
    row, size = entries["ilinux_trace_slots"]
    assert size == 19 * 128 and not row % 128
    assert address("_smp_shared_start") <= row and row + size <= address("_smp_shared_end")
    assert data[row:row + size] == bytes(size)
    assert word(address("debug_putc")) == 0xd65f03c0  # ret: early ASM debug has no UART wait.
    phases = ["reset", "stack", "c", "initialized", "before_flag", "control"]
    targets = set()
    for phase, name in enumerate(phases):
        entry = address("ilinux_trace_" + name)
        assert word(entry) == 0xd53800a9  # mrs x9, MPIDR_EL1
        assert word(entry + 4) == (0xd280000a | (phase << 5))
        targets.add(branch_target(entry + 8, 0x05))
    assert None not in targets and len(targets) == 1
    assert b"T3 reset=" in data and b"T3 %s valid=" in data
    return {"entry_first_hook_verified": True, "stack_c_init_preflag_hooks_verified": True,
            "production_affinity_reader_verified": True, "common_writer_verified": True,
            "early_uart_returns_immediately": True, "shared_slots": 19,
            "row_bytes": 128, "native_progress_observed": False}

if __name__ == "__main__":
    print(json.dumps(verify(*sys.argv[1:])))
