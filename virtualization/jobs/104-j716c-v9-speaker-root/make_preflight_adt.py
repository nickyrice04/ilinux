#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Write a stand-in Apple device tree for the speaker preflight (run on macOS, on this Mac).

    make_preflight_adt.py build/<new directory>

The community's tuning collector reads four things from the device tree a booted Mac hands to
Linux: the board, the acoustic ID, the speaker calibration record and the serial number, of which
it keeps only a hash. The preflight runs that collector in a VM, before any boot, so it needs a
tree. This writes the smallest one the collector accepts, with this Mac's own board, acoustic ID
and speaker calibration as macOS's I/O registry shows them, and a made-up serial number: the
real one is never read. It also writes the speaker ID as the boot chain would export it.

The outputs are per-unit calibration data. They stay under the ignored build directory.
"""
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
STAND_IN_SERIAL = b"ILINUXPREFLIGHT0"   # not this Mac's; the collector only hashes it


def registry(plane=None):
    command = ["/usr/sbin/ioreg", "-l", "-w0"] + (["-p", plane] if plane else [])
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def data_property(text, name):
    """The one value of a <hex> property, as bytes."""
    found = set(re.findall(rf'"{re.escape(name)}" = <([0-9a-f]*)>', text))
    if len(found) != 1:
        raise SystemExit(f"expected one {name} in the I/O registry, found {len(found)}")
    return bytes.fromhex(found.pop())


def string_property(text, name):
    found = set(re.findall(rf'"{re.escape(name)}" = <"([^"]*)">', text))
    if len(found) != 1:
        raise SystemExit(f"expected one {name} in the I/O registry, found {len(found)}")
    return found.pop()


def node(properties, children=()):
    """One node in the format the collector's reader parses: counts, then properties (a 32-byte
    name, a length, the value padded to four bytes), then children."""
    out = struct.pack("<II", len(properties), len(children))
    for name, value in properties:
        out += name.encode("ascii").ljust(32, b"\0") + struct.pack("<I", len(value)) + value
        out += bytes(-len(value) % 4)
    return out + b"".join(children)


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    output = Path(argv[1]).resolve()
    if output.parent != ROOT / "build" or output.exists():
        raise SystemExit("choose a new directory directly under build/")
    tree = registry("IODeviceTree")
    acoustic = data_property(tree, "acoustic-id")
    calibration = data_property(tree, "speaker-thiele-small")
    target = string_property(tree, "target-type")
    speaker_ids = set(re.findall(r'"speakerID" = (\d+)', registry()))
    if len(speaker_ids) != 1:
        raise SystemExit(f"expected one speakerID in the I/O registry, found {len(speaker_ids)}")
    speaker_id = int(speaker_ids.pop())
    if len(acoustic) != 4 or not 0 < len(calibration) <= 4096:
        raise SystemExit("unexpected acoustic-id or speaker-thiele-small size")
    audio = node([("name", b"audio\0"), ("acoustic-id", acoustic), ("speaker-thiele-small", calibration)])
    blob = node([("name", b"device-tree\0"), ("target-type", target.encode("ascii") + b"\0"),
                 ("serial-number", STAND_IN_SERIAL.ljust(32, b"\0"))], [audio])
    output.mkdir(mode=0o700)
    (output / "adt.bin").write_bytes(blob)
    (output / "speaker-id").write_bytes(struct.pack(">I", speaker_id))
    for name in ("adt.bin", "speaker-id"):
        (output / name).chmod(0o600)
    print(f"{target}: acoustic ID {struct.unpack('<I', acoustic)[0]}, speaker ID {speaker_id}, "
          f"calibration record {len(calibration)} bytes, stand-in serial; tree {len(blob)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
