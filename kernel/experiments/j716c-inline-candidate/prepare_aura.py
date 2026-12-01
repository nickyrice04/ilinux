#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Apply the diagnostic-only changes to exact public Aura sources in VM scratch."""
import hashlib
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
AURA = "9da61857f9d9262bd64c023fbc1b18315b12d0af"
PINS = {
    "main.c": "dd487e578c6fe7c89c3c5200b0a7940fc462b0b4f27fb94328f79e85b6e434d1",
    "kboot.c": "395f275b8b322e79608e15ebf4d7658b86cb1cd8469571e86509af7202576ec6",
    "fb.c": "7f3dd11a26b3f7d856506f595b38ee9c9b7f933d0ba8cf25c31c15d9ca1e41c1",
}

MARKER = r'''
#define ILINUX_DIAG_TAG "J716C-26B131-RAM1"

#ifdef USE_FB
ssize_t ilinux_fb_marker(const char *message);
#endif

static void ilinux_marker(const char *message)
{
#ifdef USE_FB
    if (ilinux_fb_marker(message))
        return;
#endif
    printf("%s", message);
}

static void __attribute__((noreturn)) ilinux_stop(const char *message)
{
    ilinux_marker(message);
    for (;;)
        sysop("wfe");
}

static void ilinux_report_loader(const char *version)
{
    if (!version || (strncmp(version, "mBoot-", 6) && strncmp(version, "iBoot-", 6)))
        return;
    int i, dots = 0, digits = 0;
    for (i = 6; i < 32 && version[i]; ++i) {
        char ch = version[i];
        if (ch >= '0' && ch <= '9') {
            if (++digits > 6)
                return;
        } else if (ch == '.' && digits && dots < 4) {
            ++dots;
            digits = 0;
        } else {
            return;
        }
    }
    if (i < 32 && dots >= 2 && digits) {
        ilinux_marker("\n" ILINUX_DIAG_TAG "  OBSERVED OS LOADER ");
        ilinux_marker(version);
        ilinux_marker("\n");
    }
}

'''

MAIN = r'''
    ilinux_marker("\n" ILINUX_DIAG_TAG "  AURA ENTRY\n");
    mdelay(2000);
    if (!os_firmware.iboot ||
        (strcmp(os_firmware.iboot, "mBoot-20457.41.3") &&
         strcmp(os_firmware.iboot, "iBoot-20457.41.3"))) {
        ilinux_report_loader(os_firmware.iboot);
        ilinux_stop("\n" ILINUX_DIAG_TAG "  OS LOADER MISMATCH\n");
    }
    if (stage1_config_target() || aura_proxy_enabled() || aura_trial_enabled())
        ilinux_stop("\n" ILINUX_DIAG_TAG "  UNEXPECTED BOOT OPTIONS\n");
    if (payload_run() || !next_stage.entry)
        ilinux_stop("\n" ILINUX_DIAG_TAG "  LINUX HANDOFF STOPPED\n");
'''

BOARD = r'''void aura_main(void)
{
    if (chip_id != T6050 || board_id != 0xe ||
        !adt_is_compatible(adt, 0, "J716cAP"))
        ilinux_stop("\n" ILINUX_DIAG_TAG "  WRONG BOARD\n");
'''

GATE = r'''    if (ilinux_finalize_diagnostic_dt(dt, dt_bufsize)) {
        ilinux_fb_marker("\n" ILINUX_DIAG_TAG "  FINAL DT REJECTED\n");
        next_stage.entry = NULL;
        return -1;
    }
'''

PANEL = r'''ssize_t ilinux_fb_marker(const char *message)
{
    if (!console.initialized)
        return 0;
    /* Keep the ordinary console buffer off the diagnostic display. */
    bool active = console.active;
    console.active = true;
    ssize_t count = fb_console_write(message, strlen(message));
    console.active = active;
    return count;
}

'''


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError("Pinned diagnostic edit did not identify one source location")
    return source.replace(before, after, 1)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare(tree):
    source = tree / "src"
    original = {}
    for name, expected in PINS.items():
        data = (source / name).read_bytes()
        if digest(data) != expected:
            raise ValueError("Upstream source hash mismatch for " + name)
        original[name] = data.decode("utf-8")

    main = replace_once(original["main.c"], "\nvoid aura_main(void)\n{\n", MARKER + BOARD)
    main = replace_once(main, "\n    run_actions();\n", MAIN)
    main = replace_once(main, """#ifdef FB_SILENT_MODE
    fb_set_active(!cur_boot_args.video.display);
#else
    fb_set_active(true);
#endif
""", "    fb_set_active(false);\n")
    main = replace_once(main, r'''        printf("NVMe handoff failed; returning to proxy\n");
        uartproxy_run(NULL);
        panic("NVMe handoff failed\n");
''', r'''        ilinux_stop("\n" ILINUX_DIAG_TAG "  ANS SHUTDOWN STOPPED\n");
''')
    main = replace_once(main, r'''            printf("Display handoff failed; returning to proxy\n");
            uartproxy_run(NULL);
            panic("Display handoff failed\n");
''', r'''            ilinux_stop("\n" ILINUX_DIAG_TAG "  DISPLAY HANDOFF STOPPED\n");
''')
    kboot = replace_once(original["kboot.c"], '#include "libfdt/libfdt.h"\n',
                         '#include "libfdt/libfdt.h"\n#include "ilinux_diag.h"\n'
                         'ssize_t ilinux_fb_marker(const char *message);\n')
    gate = '    printf("Setting SMP mode to WFE...\\n");\n    smp_set_wfe_mode(true);\n    if (chip_id == T8140'
    kboot = replace_once(kboot, gate, GATE + gate)
    panel = replace_once(original["fb.c"], "static bool fb_console_iodev_can_write",
                         PANEL + "static bool fb_console_iodev_can_write")

    header = (HERE / "aura_diag.h").read_bytes()
    (source / "ilinux_diag.h").write_bytes(header)
    (source / "main.c").write_text(main)
    (source / "kboot.c").write_text(kboot)
    (source / "fb.c").write_text(panel)
    print(json.dumps({"aura_commit": AURA, "scope": "DIAGNOSTIC_ONLY",
                      "main_sha256": digest(main.encode()), "kboot_sha256": digest(kboot.encode()),
                      "fb_sha256": digest(panel.encode()),
                      "header_sha256": digest(header)}))


if __name__ == "__main__":
    if sys.platform != "linux" or len(sys.argv) != 2:
        raise SystemExit("Run in the isolated Linux build VM.")
    prepare(Path(sys.argv[1]))
