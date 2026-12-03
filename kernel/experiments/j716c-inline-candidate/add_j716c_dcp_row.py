#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Add this board's 27.2.1 (26B131) display image to Aura 1.0.0b19's T6050 handoff table.

  add_j716c_dcp_row.py <1.0.0b19 tree>/src/kboot_display_handoff.c \\
                       <9da61857 tree>/src/kboot_display_handoff.c

Aura's table `t6050_images` pairs each T6050 board's display-coprocessor (DCP) image id with the
OS firmware it was measured on. The J716c's image on 26B131 is not in it, so 1.0.0b19 leaves this
Mac's panel on the boot framebuffer. The exact-board fork that started every earlier iLinux
desktop (cameroncooper/aura 9da61857) qualified that image on this board with the same iBoot,
mBoot-20457.41.3, which 1.0.0b19 maps to 27.2. This adds one row in the form of the other 27.2
rows, external engines included, and changes nothing else.

The image id is read at build time from the fork's pinned source (its J716C_DCP_UUID), so no id
is copied into this repository. The new row goes after the last 27.2 row, before the rows built
into the ESP Stage 2 only. Both files must be the pinned ones, and a second run is refused.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

SOURCE_SHA256 = "43d0d826a9ec28367b1797a62fb1146126b038446231e7c6061a11d9ee5b171f"  # 1.0.0b19
FORK_SHA256 = "7bb8fe9972507f6a6c9340df7e3952b8d7f4b4a736019f68416dcfab069bc777"  # 9da61857
IMAGE_ID = r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}"
FORK_DEFINE = re.compile(rf'^#define J716C_DCP_UUID +"({IMAGE_ID})"$', re.M)
LAST_27_2_ROW = re.compile(rf'^    \{{V27_2, "{IMAGE_ID}", true\}},\n(?=#ifdef ESP_STAGE2\n)', re.M)
ROW = ('    /* J716c (16" M5 Max) on 27.2.1 (26B131, mBoot-20457.41.3): the image the exact-board\n'
       '     * fork 9da61857 qualified on this board. Added for the iLinux USB1 kit v8. */\n'
       '    {{V27_2, "{image}", true}},\n')


def patch(source, fork):
    """(patched text of the pinned 1.0.0b19 source, image id) using the pinned fork source."""
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("not the pinned Aura 1.0.0b19 kboot_display_handoff.c")
    if hashlib.sha256(fork).hexdigest() != FORK_SHA256:
        raise ValueError("not the pinned 9da61857 kboot_display_handoff.c")
    images = FORK_DEFINE.findall(fork.decode("utf-8"))
    rows = list(LAST_27_2_ROW.finditer(text := source.decode("utf-8")))
    if len(images) != 1 or len(rows) != 1 or images[0] in text:
        raise ValueError("unexpected T6050 image table")
    at = rows[0].end()
    return text[:at] + ROW.format(image=images[0]) + text[at:], images[0]


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    path = Path(argv[1])
    patched, image = patch(path.read_bytes(), Path(argv[2]).read_bytes())
    data = patched.encode("utf-8")
    path.write_bytes(data)
    print(json.dumps({"schema": "ilinux-usb1-v8-dcp-row-v2", "source_sha256": SOURCE_SHA256,
                      "fork_sha256": FORK_SHA256, "patched_sha256": hashlib.sha256(data).hexdigest(),
                      "image": image, "os_firmware": "27.2", "external_engines": True, "rows_added": 1}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
