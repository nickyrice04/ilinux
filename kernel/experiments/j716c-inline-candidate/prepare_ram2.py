#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Instrument the matched RAM1 source and parse its exact inline config in owned RAM."""
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PINS = {
    "main.c": "1e97262734522344025597fd797e0e11c154518cd74bd429f26e7a73fd939f4d",
    "payload.c": "1c947f919656d59af5cb63f2ee15e7347d596aefb577d7076ceca32328ea7fac",
    "kboot.c": "ac92c907d3c895a4c0564c3e538f8943cc2ff5315088d99feb6fb15d19bd0d49",
    "ilinux_diag.h": "495f8ec8ed0cd35bb5025839dc143b5c0ffae37c9a0ad764ac8804dd53879c0d",
}
# Verified against the complete packed payload again by assemble.py.
CONFIG_OFFSET = 17235577


def once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Expected exactly one RAM2 source anchor: {before!r}")
    return source.replace(before, after, 1)


def mark(source, anchor, label, indent=4):
    pad = " " * indent
    return once(source, pad + anchor, pad + f'ilinux_fb_marker("R2 {label}\\n");\n' + pad + anchor)


def prepare(src, work):
    files = {}
    for name, pin in PINS.items():
        data = (src / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError("Source mismatch before RAM2: " + name)
        files[name] = data.decode()
    # Exercise the exact upstream parser in Linux userspace as well as compiling it into Aura.
    payload = files["payload.c"]
    begin = payload.index("#define MAX_VAR_NAME")
    end = payload.index("static void *load_one_payload(void *start, size_t size)\n{", begin)
    (work / "upstream_config.inc").write_text(payload[begin:end])
    header = (HERE / "ram2_config.h").read_bytes()
    (src / "ram2_config.h").write_bytes(header)

    main = once(files["main.c"], "J716C-26B131-RAM1", "J716C-26B131-RAM2")
    main = mark(main, "if (!os_firmware.iboot ||", "01 CHECK LOADER")
    main = mark(main, "if (stage1_config_target() ||", "02 LOADER OK")
    main = mark(main, "if (payload_run() || !next_stage.entry)", "03 PAYLOAD SCAN")
    # Last camera checkpoint before framebuffer teardown. Previous rows remain visible.
    main = once(main, "    usb_cdc_cleanup();\n    exception_shutdown();",
                '    ilinux_fb_marker("R2 16 HANDOFF PREPARED\\n");\n    mdelay(200);\n'
                "    usb_cdc_cleanup();\n    exception_shutdown();")
    files["main.c"] = main
    files["ilinux_diag.h"] = once(files["ilinux_diag.h"], "J716C-26B131-RAM1", "J716C-26B131-RAM2")
    payload = once(payload, '#include "payload_profile.h"', '#include "payload_profile.h"\n'
                   '#include "ram2_config.h"\nssize_t ilinux_fb_marker(const char *message);\n'
                   'static void *payload_start(void);\nstatic struct ram2_config ram2_args;\n')
    payload = mark(payload, "fdt = p;", "04 DT FOUND", 8)
    payload = mark(payload, "kernel = p;", "05 KERNEL UNPACKED")
    payload = mark(payload, "kboot_set_initrd(p, size);", "06 INITRD FOUND")
    payload = once(payload, "    } else if (check_var(&p)) {\n        return p;",
                   f"    }} else if (!size && p == (u8 *)payload_start() + {CONFIG_OFFSET} &&\n"
                   "               ram2_parse_config(&ram2_args, p, RAM2_TAIL_BYTES, check_var)) {\n"
                   '        ilinux_fb_marker("R2 07 CONFIG COPIED\\n");\n        return p + RAM2_LINE_BYTES;')
    payload = once(payload, "        payload_scanned = true;", """
        if (!ram2_args.accepted || config_lost) {
            ilinux_fb_marker("R2 STOP CONFIG\\n");
            return -1;
        }
        payload_scanned = true;""")
    payload = mark(payload, "if (!boot_spec && !nvme_shutdown())", "08 PREPARE CPU", 8)
    payload = mark(payload, "cpufreq_init();", "09 CPUFREQ", 8)
    payload = once(payload, "        if (smp_start_secondaries() && chip_id == T8140) {", """
        ilinux_fb_marker("R2 10 START CORES\\n");
        int smp_result = smp_start_secondaries();
        ilinux_fb_marker(smp_result ? "R2 11 SMP INCOMPLETE\\n" : "R2 11 SMP RETURNED OK\\n");
        if (smp_result && chip_id == T8140) {""")
    payload = mark(payload, "if (kboot_prepare_dt(fdt)) {", "12 PREPARE DT", 8)
    payload = mark(payload, "if (kboot_boot(kernel))", "13 PREPARE KERNEL", 8)
    files["payload.c"] = payload
    kboot = mark(files["kboot.c"], "if (ilinux_finalize_diagnostic_dt(dt, dt_bufsize))",
                 "14 FINAL DT CHECK")
    gate = '    if (chip_id == T8140 && dt_t8140_recheck_display())\n        return -1;\n'
    files["kboot.c"] = once(kboot, gate, gate + '    ilinux_fb_marker("R2 15 PLACE KERNEL\\n");\n')
    checkpoints = []
    for name, source in files.items():
        checkpoints.extend(re.findall(r'"(R2 [A-Z0-9 ]+)\\n"', source))
        (src / name).write_text(source)
    print(json.dumps({"config_offset": CONFIG_OFFSET, "checkpoints": sorted(checkpoints),
                      "source_sha256": {k: hashlib.sha256(v.encode()).hexdigest()
                                        for k, v in files.items()},
                      "config_header_sha256": hashlib.sha256(header).hexdigest()}))


if __name__ == "__main__":
    if sys.platform != "linux" or len(sys.argv) != 3:
        raise SystemExit("Run inside the dedicated Linux build VM.")
    prepare(*map(Path, sys.argv[1:]))
