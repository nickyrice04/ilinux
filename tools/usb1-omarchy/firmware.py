#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the firmware files the J716c kernel requests, from this Mac's own macOS files.

    apple/centauri/j716c-ftab.bin   N1 Wi-Fi and Bluetooth: Apple's FTAB with the board's
                                    global Image4 manifest stored as its ticket
    apple/tpmtfw-j716c.bin          trackpad: the multi-touch image as an "HIDF" file
    apple/isp_2224_01XX.dat         camera: the IMX958 sensor tuning ("setfile") the kernel's
                                    camera driver loads, copied out of macOS's camera daemon

The first two come from plain files of the macOS 27.2.1 (26B131) restore bundle that macOS
keeps on the Preboot volume; the third from /usr/sbin/appleh16camerad of the running macOS.
Nothing is downloaded and nothing on the Mac is changed. The outputs are Apple firmware and
data: they are written only under the ignored build directory and must never be committed or
published. Only sizes, counts and tag names are printed.

The FTAB ticket method was published by rolotrealanis98 (m5pro-linux) and is also carried by
betizzel/omarchy-m5. The HIDF container and its serialization are the ones asahi-installer's
asahi_firmware/multitouch.py writes (MIT). Both are reimplemented here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PREBOOT = Path("/System/Volumes/Preboot")
BUILD = "26B131"
DEVICE_CLASS = "j716cap"
FTAB_MEMBER = "Firmware/t2026macG1/Release/ftab.bin"
MANIFEST_MEMBER = "centauri/centauri.j716cap.im4m"
MULTITOUCH_MEMBER = "Firmware/J716c_Multitouch.im4p"
OUTPUTS = {"n1": "apple/centauri/j716c-ftab.bin", "trackpad": "apple/tpmtfw-j716c.bin",
           "camera": "apple/isp_2224_01XX.dat"}
CAMERA_DAEMON = Path("/usr/sbin/appleh16camerad")
# The kernel's camera driver (isp_setfiles in drivers/media/platform/apple/isp/isp-cam.c of Linux
# 9177b2d474f8) loads this file for the IMX958 and checks its first word and its length.
CAMERA_MAGIC, CAMERA_BYTES = 0x22240106, 0x6ff4


class Refused(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refused(message)


# ---- DER, enough for IM4P and IM4M ----

def der(data, pos, end):
    """One element: (identifier byte, tag number, value start, value end)."""
    require(pos + 2 <= end, "truncated DER element")
    first = data[pos]
    pos += 1
    number = first & 0x1f
    if number == 0x1f:
        number = 0
        while True:
            require(pos < end, "truncated DER tag")
            byte = data[pos]
            pos += 1
            number = number << 7 | byte & 0x7f
            if not byte & 0x80:
                break
    require(pos < end, "truncated DER length")
    length = data[pos]
    pos += 1
    if length & 0x80:
        width = length & 0x7f
        require(0 < width <= 4 and pos + width <= end, "unsupported DER length")
        length = int.from_bytes(data[pos:pos + width], "big")
        pos += width
    require(pos + length <= end, "DER element overruns its parent")
    return first, number, pos, pos + length


def der_items(data, start, end):
    items = []
    while start < end:
        item = der(data, start, end)
        items.append(item)
        start = item[3]
    return items


# ---- N1: FTAB with the board manifest as its ticket ----

def ftab_entries(data):
    require(len(data) >= 0x30 and data[0x20:0x28] == b"rkosftab", "not an rkosftab file")
    count = struct.unpack_from("<I", data, 0x28)[0]
    table_end = 0x30 + 16 * count
    require(0 < count < 1024 and table_end <= len(data), "FTAB entry count")
    entries, spans = {}, []
    for index in range(count):
        tag, offset, size, _ = struct.unpack_from("<4sIII", data, 0x30 + 16 * index)
        require(table_end <= offset and offset + size <= len(data) and tag not in entries,
                "FTAB entry outside the file or repeated")
        entries[tag] = (offset, size)
        spans.append((offset, offset + size))
    spans.sort()
    require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "overlapping FTAB entries")
    return entries, spans[-1][1]


def tagged(data, item):
    """A private [4CC] wrapper around SEQUENCE { IA5String 4CC, value }: (4CC, value item)."""
    first, number, start, end = item
    require(first & 0xe0 == 0xe0 and number < 1 << 32, "manifest: not a private 4CC tag")
    inner = der_items(data, start, end)
    require(len(inner) == 1 and inner[0][0] == 0x30, "manifest: malformed tagged sequence")
    parts = der_items(data, inner[0][2], inner[0][3])
    require(len(parts) == 2 and parts[0][0] == 0x16
            and data[parts[0][2]:parts[0][3]] == number.to_bytes(4, "big"), "manifest: tag and name disagree")
    return number.to_bytes(4, "big"), parts[1]


def manifest_properties(data, item):
    require(item[0] == 0x31, "manifest: expected a property set")
    found = {}
    for child in der_items(data, item[2], item[3]):
        name, value = tagged(data, child)
        require(name not in found, "manifest: repeated property")
        found[name] = (value[0], data[value[2]:value[3]])
    return found


def manifest_images(data):
    """(manifest properties, {image 4CC: its properties}) of an IM4M."""
    top = der(data, 0, len(data))
    require(top[0] == 0x30 and top[3] == len(data), "manifest: not one DER sequence")
    parts = der_items(data, top[2], top[3])
    require(len(parts) >= 4 and parts[0][0] == 0x16 and data[parts[0][2]:parts[0][3]] == b"IM4M"
            and parts[2][0] == 0x31, "manifest: not an IM4M")
    body = [tagged(data, child) for child in der_items(data, parts[2][2], parts[2][3])]
    require(len(body) == 1 and body[0][0] == b"MANB" and body[0][1][0] == 0x31, "manifest: no single MANB")
    board, images = None, {}
    for child in der_items(data, body[0][1][2], body[0][1][3]):
        name, value = tagged(data, child)
        if name == b"MANP":
            require(board is None, "manifest: repeated MANP")
            board = manifest_properties(data, value)
        else:
            require(name not in images, "manifest: repeated image")
            images[name] = manifest_properties(data, value)
    require(board is not None and images, "manifest: no MANP or no images")
    return board, images


def wireless_identity(manifest):
    """Chip, board, member path and component digests BuildManifest gives this board's N1."""
    found = None
    for identity in manifest.get("BuildIdentities", ()):
        if identity.get("Info", {}).get("DeviceClass", "").lower() != DEVICE_CLASS:
            continue
        parts = {name: entry for name, entry in identity.get("Manifest", {}).items()
                 if name.startswith("Wireless1,")}
        paths = {entry.get("Info", {}).get("Path") for entry in parts.values()}
        digests = frozenset(entry.get("Digest") for entry in parts.values())
        require(parts and paths == {FTAB_MEMBER} and all(isinstance(d, bytes) for d in digests),
                "BuildManifest: unexpected Wireless1 components")
        current = (identity.get("Wireless1,ChipID"), identity.get("Wireless1,BoardID"), digests)
        require(found in (None, current), "BuildManifest: identities disagree about Wireless1")
        found = current
    require(found is not None and isinstance(found[0], int) and isinstance(found[1], int),
            "BuildManifest: no Wireless1 identity for this board")
    return found


def build_n1(ftab, im4m, manifest):
    chip, board_id, digests = wireless_identity(manifest)
    entries, data_end = ftab_entries(ftab)
    require(struct.unpack_from("<8I", ftab, 0)[2:] == (0,) * 6 and not struct.unpack_from("<I", ftab, 0x2c)[0],
            "FTAB already carries a ticket or unknown header fields")
    require(data_end == len(ftab) and len(ftab) % 4 == 0, "FTAB has trailing bytes or is unaligned")
    board, images = manifest_images(im4m)
    for key in (b"ECID", b"BNCH", b"snon", b"Nonc"):
        require(key not in board, "manifest is a per-unit ticket: refused")

    def integer(key):
        require(key in board and board[key][0] == 0x02, "manifest: missing integer property")
        return int.from_bytes(board[key][1], "big")
    require((integer(b"CHIP"), integer(b"BORD")) == (chip, board_id), "manifest is for another chip or board")
    for key in (b"CPRO", b"CSEC"):
        require(board.get(key, (0, b""))[0] == 0x01 and board[key][1] not in (b"", b"\0"),
                "manifest is not the production variant")
    signed = set()
    for tag, properties in images.items():
        require(tag in entries and properties.get(b"DGST", (0, b""))[0] == 0x04
                and len(properties[b"DGST"][1]) == 48, "manifest image without an FTAB entry or SHA-384")
        offset, size = entries[tag]
        require(hashlib.sha384(ftab[offset:offset + size]).digest() == properties[b"DGST"][1],
                "FTAB entry does not match the manifest")
        signed.add(properties[b"DGST"][1])
    require(signed == digests, "manifest images are not the components BuildManifest lists")
    output = bytearray(ftab)
    struct.pack_into("<II", output, 0x10, len(ftab), len(im4m))
    output += im4m
    require(0x30 <= len(output) <= 64 << 20, "result outside the driver's size bounds")
    return bytes(output), {"entries": len(entries), "signed_images": len(images),
                           "ftab_bytes": len(ftab), "ticket_bytes": len(im4m)}


# ---- trackpad: IM4P plist -> HIDF ----

def im4p_payload(blob, kind):
    top = der(blob, 0, len(blob))
    require(top[0] == 0x30 and top[3] == len(blob), "IM4P: not one DER sequence")
    parts = der_items(blob, top[2], top[3])
    require(len(parts) == 4 and parts[0][0] == 0x16 and blob[parts[0][2]:parts[0][3]] == b"IM4P"
            and parts[1][0] == 0x16 and blob[parts[1][2]:parts[1][3]] == kind and parts[3][0] == 0x04,
            "IM4P: not a plain image of the expected type")
    return blob[parts[3][2]:parts[3][3]]


def load_object_graph(xml):
    """Resolve ID/IDREF sharing, then let plistlib read the result."""
    text = xml.rstrip(b"\0").decode("ascii")
    require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unexpected DTD in the image")
    seen = {}

    def copy(element, depth=0):
        require(depth < 64, "object graph too deep")
        if "IDREF" in element.attrib:
            require(element.attrib["IDREF"] in seen, "unknown IDREF")
            return seen[element.attrib["IDREF"]]
        clone = ET.Element(element.tag)
        clone.text = element.text
        for child in element:
            clone.append(copy(child, depth + 1))
        if "ID" in element.attrib:
            seen[element.attrib["ID"]] = clone
        return clone
    plist = ET.Element("plist")
    plist.append(copy(ET.fromstring(text)))
    return plistlib.loads(ET.tostring(plist))


PLACEHOLDER = object()


def hidf(entries):
    """Serialize one trackpad's entry list. The interface number becomes a patch point."""
    marked = 0
    for entry in entries:
        if entry.get("Type") == "Config":
            for interface in entry["Config"]["Interface Config"]:
                if "HIDRecorder Descriptor" not in interface:
                    interface["bInterfaceNumber"] = PLACEHOLDER
                    marked += 1
    require(marked == 1, "expected exactly one interface number to patch")
    out = bytearray()
    patch = []

    def number(value):
        require(0 <= value < 1 << 32, "integer outside 32 bits")
        if value < 0x18:
            out.append(value)
        elif value <= 0xff:
            out.extend((0x18, value))
        elif value <= 0xffff:
            out.extend(b"\x19" + struct.pack(">H", value))
        else:
            out.extend(b"\x1a" + struct.pack(">I", value))

    def emit(value, depth=0):
        require(depth < 64, "object graph too deep")
        if value is PLACEHOLDER:
            patch.append(len(out))
            out.append(0)
        elif value is True:
            out.append(0xf5)
        elif isinstance(value, dict):
            require(len(value) < 0x10, "dictionary too large for the format")
            out.append(0xa0 + len(value))
            for key, item in value.items():
                emit(key, depth + 1)
                emit(item, depth + 1)
        elif isinstance(value, list):
            require(len(value) < 0x18, "array too large for the format")
            out.append(0x80 + len(value))
            for item in value:
                emit(item, depth + 1)
        elif isinstance(value, str):
            text = value.encode("utf-8") + b"\0"
            require(len(text) <= 0xff, "string too long for the format")
            out.extend(bytes([0x60 + len(text)]) if len(text) < 0x18 else bytes([0x78, len(text)]))
            out.extend(text)
        elif isinstance(value, int):  # False is written as zero, as the reference does
            number(int(value))
        elif isinstance(value, bytes):
            require(len(value) <= 0xffff, "data too long for the format")
            out.extend(b"\xd3" * (-(len(out) + 3) % 4))  # the bytes start four-aligned
            out.extend(b"\x59" + struct.pack(">H", len(value)) + value)
        else:
            raise Refused("unsupported value in the image")
    emit(entries)
    require(len(patch) == 1 and 0 < patch[0] < len(out), "interface patch point")
    return struct.pack("<4sIIII12x", b"HIDF", 1, 32, len(out), patch[0]) + bytes(out)


def build_trackpad(im4p):
    graph = load_object_graph(im4p_payload(im4p, b"mtfw"))
    require(isinstance(graph, dict), "multi-touch image is not a dictionary")
    keys = [key for key in graph if key.startswith("C1FD")]
    require(len(keys) == 1 and isinstance(graph[keys[0]], list), "expected one trackpad entry list")
    data = hidf(graph[keys[0]])
    return data, {"entries": len(graph[keys[0]]), "data_bytes": len(data) - 32,
                  "patch_offset": struct.unpack_from("<I", data, 16)[0]}


# ---- camera: a sensor tuning block inside macOS's camera daemon ----

def camera_setfile(data, magic=CAMERA_MAGIC, size=CAMERA_BYTES):
    """The tuning block that starts with @magic. The daemon carries one copy per architecture
    slice; every copy must start on a 4 KiB boundary, agree byte for byte, and be followed only
    by zero padding up to the next 4 KiB boundary, where the next sensor's block starts."""
    pattern, offsets, start = struct.pack(">I", magic), [], 0
    while (found := data.find(pattern, start)) >= 0:
        offsets.append(found)
        start = found + 1
    require(offsets, "camera daemon: no tuning block for this sensor")
    require(all(offset % 0x1000 == 0 for offset in offsets), "camera daemon: unaligned tuning block")
    blocks = {data[offset:offset + size] for offset in offsets}
    require(len(blocks) == 1 and len(next(iter(blocks))) == size, "camera daemon: copies disagree or are cut short")
    for offset in offsets:
        end = offset + size
        require(not any(data[end:(end + 0xfff) & ~0xfff]), "camera daemon: tuning block longer than expected")
    return next(iter(blocks)), {"copies": len(offsets), "magic": f"0x{magic:08x}"}


# ---- this Mac's restore bundle ----

def restore_bundle(preboot=PREBOOT):
    """The one restore bundle on the Preboot volume whose build is 26B131."""
    found = []
    for candidate in sorted(preboot.glob("*/restore")):
        version = candidate / "SystemVersion.plist"
        if version.is_file() and not version.is_symlink():
            with version.open("rb") as stream:
                if plistlib.load(stream).get("ProductBuildVersion") == BUILD:
                    found.append(candidate)
    require(len(found) == 1, f"expected exactly one {BUILD} restore bundle, found {len(found)}")
    return found[0]


def read_member(bundle, member, limit):
    path = bundle / member
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit,
            f"restore bundle member missing or too large: {member}")
    return path.read_bytes()


def collect(output, preboot=PREBOOT, camera_daemon=CAMERA_DAEMON):
    output = output.resolve()
    require(output.parent == ROOT / "build" and not output.exists(), "choose a new directory directly under build/")
    bundle = restore_bundle(preboot)
    with (bundle / "BuildManifest.plist").open("rb") as stream:
        manifest = plistlib.load(stream)
    require(manifest.get("ProductBuildVersion") == BUILD, "BuildManifest is for another build")
    n1, n1_info = build_n1(read_member(bundle, FTAB_MEMBER, 64 << 20),
                           read_member(bundle, MANIFEST_MEMBER, 1 << 20), manifest)
    trackpad, trackpad_info = build_trackpad(read_member(bundle, MULTITOUCH_MEMBER, 16 << 20))
    require(camera_daemon.is_file() and 0 < camera_daemon.stat().st_size <= 64 << 20, "camera daemon missing")
    camera, camera_info = camera_setfile(camera_daemon.read_bytes())
    with (Path("/System/Library/CoreServices/SystemVersion.plist")).open("rb") as stream:
        camera_info["macos_build"] = plistlib.load(stream).get("ProductBuildVersion")
    receipt = {"schema": "ilinux-j716c-firmware-v2", "build": BUILD, "private": True, "files": {}}
    output.mkdir(mode=0o700)
    for key, data, info in (("n1", n1, n1_info), ("trackpad", trackpad, trackpad_info),
                            ("camera", camera, camera_info)):
        path = output / OUTPUTS[key]
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
        path.chmod(0o600)
        receipt["files"][OUTPUTS[key]] = dict(info, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("output", type=Path, help="new directory under build/")
    try:
        result = collect(cli.parse_args().output)
    except (Refused, OSError, plistlib.InvalidFileException, ET.ParseError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        raise SystemExit(1)
    for name, info in result["files"].items():
        print(name, {k: v for k, v in info.items() if k != "sha256"})
