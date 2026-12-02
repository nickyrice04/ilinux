#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Add software progress markers to the pinned quiet USB1 source inside the build VM."""
import hashlib
from pathlib import Path
import shutil
import sys

PINS = {
    "start.S": "91a892e2804041368003eed97390e14eef5dec61ab480120d09de23121418e51",
    "smp.c": "41ca1119029e6d529f3fd38731aa062feea97e816fb4844e8b7c039f3105e88e",
    "startup.c": "b1be3290581713b050336479554709c6f40a6af272a871b60a9cf9d0f9f0fa63",
}

def edit(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected source at {old!r}")
    return text.replace(old, new)

def prepare(src):
    here = Path(__file__).resolve().parent
    sources = {}
    for name, pin in PINS.items():
        data = (src / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError(f"Different input: {name}")
        sources[name] = data.decode()
    asm = edit(sources["start.S"], "cpu_reset:\n", "cpu_reset:\n    bl ilinux_trace_reset\n")
    anchor = "    ldr x2, [sp, #-8]\n\n    mov w0, 'K'"
    asm = edit(asm, anchor, anchor.replace("    mov w0", "    bl ilinux_trace_stack\n    mov w0"))
    sources["start.S"] = asm + '\n#include "trace_slots.inc"\n'
    c = edit(sources["startup.c"], "void _cpu_reset_c(void *stack)\n{",
             "extern void ilinux_trace_c(void), ilinux_trace_initialized(void);\n"
             "void _cpu_reset_c(void *stack)\n{\n    ilinux_trace_c();")
    sources["startup.c"] = edit(c, "    init_cpu();\n    if (!quiet)",
                                "    init_cpu();\n    ilinux_trace_initialized();\n    if (!quiet)")
    smp = edit(sources["smp.c"], "void smp_secondary_entry(void)\n{",
               "extern void ilinux_trace_before_flag(void), ilinux_trace_control(void);\n"
               "void smp_secondary_entry(void)\n{")
    smp = edit(smp, "    me->mpidr = mpidr;", "    ilinux_trace_before_flag();\n    me->mpidr = mpidr;")
    smp = edit(smp, "int smp_start_secondaries(void)\n{",
               '#include "trace_report.h"\n\nint smp_start_secondaries(void)\n{')
    smp = edit(smp, "    bool failed = false;\n    for (int i = 0; i < MAX_CPUS; i++) {",
               "    bool clean = ilinux_trace_clean();\n    ilinux_trace_control();\n"
               "    bool failed = false;\n    for (int i = 0; i < MAX_CPUS; i++) {")
    sources["smp.c"] = edit(smp, "    return failed ? -1 : 0;\n}\n\nint smp_stop_secondaries",
                            '    ilinux_trace_report("end", clean);\n    udelay(5000000);\n'
                            '    ilinux_trace_report("late", clean);\n    udelay(5000000);\n'
                            "    return failed ? -1 : 0;\n}\n\nint smp_stop_secondaries")
    for name, text in sources.items():
        (src / name).write_text(text)
    shutil.copyfile(here / "trace_slots.S", src / "trace_slots.inc")
    shutil.copyfile(here / "trace_report.h", src / "trace_report.h")

if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
