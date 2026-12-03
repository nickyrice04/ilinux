#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Boot-kit layout and the RAM-root variant of the pinned USB1 sender. No USB access here.

A RAM-root boot sends two private files. The small boot kit holds everything that changes
between builds: Aura Stage 2, the device tree, the kernel, an add-on archive and the kernel
command line. The large base root is sent between the kit's two halves and never changes:

    RAM image = kit head | base root | kit tail

    kit head  = Stage 2 | device tree | gzip(kernel Image) | "aura_initramfs" + u32 length
    kit tail  = zero padding | add-on cpio | "chosen.bootargs=...\\n" | 64 zero bytes

Stage 2 reads the record length and hands the kernel one initramfs made of the base root,
the padding and the add-on archive. The functions below the marker are also copied, as
source, into the rendered sender, so the tests here exercise the exact code it runs.
"""
import hashlib
import inspect
import struct
import zlib

UPSTREAM_SENDER_SHA256 = "cf7c6cf64aad2006a1f0fdd19b5c48f1d30bb8ecf62a47fa033cc4d0b786d268"
RECORD_TAG = b"aura_initramfs"
BOOTARGS_TAG = b"chosen.bootargs="
END_BYTES = 64


# ---- copied into the rendered sender ----

def ramroot_layout(kit, base_bytes):
    """Return (head bytes, initramfs bytes) after checking every boundary in a boot kit."""
    if not 0x4000 <= len(kit) <= 256 << 20 or not 0 < base_bytes < 1 << 32:
        raise ValueError("Unqualified RAM root sizes")
    magic, version, flags, footprint, run_base = struct.unpack_from("<8sIIQQ", kit, 0x808)
    # RUN_BASE (1) must be set; Aura 1.0.0b19 also sets LIVE_DCP (2) and LIVE_RTKIT (4).
    if ((magic, version, run_base) != (b"AURALOAD", 1, 0) or not flags & 1 or flags & ~7
            or footprint % 0x4000 or not 0x4000 <= footprint <= len(kit) - 48):
        raise ValueError("Boot kit does not start with an unpatched raw Stage 2")
    tree_magic, tree_bytes = struct.unpack_from(">II", kit, footprint)
    kernel = footprint + tree_bytes
    if tree_magic != 0xd00dfeed or not 40 <= tree_bytes <= 4 << 20 or kernel + 18 > len(kit):
        raise ValueError("Boot kit device tree bounds")
    inflater = zlib.decompressobj(31)
    try:
        image = inflater.decompress(kit[kernel:], (64 << 20) + 1)
    except zlib.error:
        raise ValueError("Boot kit kernel is not a gzip member") from None
    if (not inflater.eof or inflater.unconsumed_tail or not 64 <= len(image) <= 64 << 20
            or image[56:60] != b"ARM\x64"):
        raise ValueError("Boot kit kernel is not one bounded gzip arm64 Image")
    record = len(kit) - len(inflater.unused_data)
    head_bytes = record + 18
    if head_bytes > len(kit) or kit[record:record + 14] != b"aura_initramfs":
        raise ValueError("Boot kit has no initramfs record after the kernel")
    initramfs_bytes = struct.unpack_from("<I", kit, record + 14)[0]
    # The kernel wants the add-on archive on a four-byte boundary of the whole initramfs.
    pad = -base_bytes % 4
    span = initramfs_bytes - base_bytes
    tail = kit[head_bytes:]
    if not pad + 124 <= span <= len(tail) - 16 - 1 - 64 or initramfs_bytes % 4:
        raise ValueError("Initramfs record does not span the base root and the add-on archive")
    if (tail[:pad] != bytes(pad) or tail[pad:pad + 6] != b"070701"
            or tail[span:span + 16] != b"chosen.bootargs="):
        raise ValueError("Boot kit tail is not an add-on archive followed by the command line")
    line_end = tail.find(b"\n", span)
    if line_end < 0 or line_end - span > 1040 or tail[line_end + 1:] != bytes(64):
        raise ValueError("Boot kit command line or end marker")
    return head_bytes, initramfs_bytes


def ramroot_span(heap_base, heap_top, ram_end, packed_bytes):
    """Place the staged image above the proxy client's heap, in RAM the BootArgs leave free."""
    start = (heap_top + 0x1ffffff) & ~0x1ffffff
    end = start + packed_bytes
    if (not 0 < heap_base <= heap_top <= start or packed_bytes % 0x4000
            or not 0 < packed_bytes <= 16 << 30 or end + (8 << 30) > ram_end):
        raise MemoryError("No RAM span for the staged RAM root")
    return start, end


def ramroot_compare(read, start, submitted):
    """Read back one in-memory part in 64 KiB steps and require every byte."""
    checksum = hashlib.sha256()
    for offset in range(0, len(submitted), 64 * 1024):
        expected = bytes(submitted[offset:offset + 64 * 1024])
        if read(start + offset, len(expected)) != expected:
            raise ValueError("Submitted image readback differs")
        checksum.update(expected)
    return checksum.hexdigest()


def ramroot_send(write, read, start, source, total, report):
    """Send the base root from a file in 1 MiB steps, comparing each step as read back."""
    checksum = hashlib.sha256()
    sent = 0
    tenth = 1
    while sent < total:
        block = source.read(min(1 << 20, total - sent))
        if not block:
            raise ValueError("Base root is shorter than its recorded size")
        write(start + sent, block)
        if read(start + sent, len(block)) != block:
            raise ValueError("Submitted image readback differs")
        checksum.update(block)
        sent += len(block)
        while tenth <= 10 and sent * 10 >= tenth * total:
            report(f"USB1 RAM root base: {tenth * 10}%", flush=True)
            tenth += 1
    if source.read(1):
        raise ValueError("Base root is longer than its recorded size")
    return checksum.hexdigest()


# ---- end of copied functions ----

COPIED = (ramroot_layout, ramroot_span, ramroot_compare, ramroot_send)

EDITS = (
    # Stage 2 headers from Aura 1.0.0b19 on also carry LIVE_DCP (2) and LIVE_RTKIT (4), which say the
    # stage can take over a live display session that a newer Stage 1 leaves in the ADT. The
    # installed Stage 1 checks only RUN_BASE (1), so accept any header with RUN_BASE and no other
    # bits; the 9da61857 Stage 2 (flags 1) still passes.
    ("    if ((magic, version, flags, run_base) != (b'AURALOAD', 1, 1, 0) or\n",
     "    if ((magic, version, run_base) != (b'AURALOAD', 1, 0) or not flags & 1 or flags & ~7 or\n"),
    # The helpers go before the first use, which is at argument parsing time.
    ("parser = argparse.ArgumentParser(description='Mach-O loader for aura')\n",
     "import hashlib\nimport zlib\n\n\n{helpers}\n\n"
     "parser = argparse.ArgumentParser(description='Mach-O loader for aura')\n"),
    ("parser.add_argument('payload', type=pathlib.Path)\n",
     "parser.add_argument('payload', type=pathlib.Path)\n"
     "parser.add_argument('--ramroot-base', type=pathlib.Path, required=True,\n"
     "                    help='Base root staged between the two halves of the boot kit')\n"),
    ("    image = bytearray(args.payload.read_bytes())\n",
     "    ramroot_kit = args.payload.read_bytes()\n"
     "    ramroot_base_bytes = args.ramroot_base.stat().st_size\n"
     "    ramroot_head_bytes, ramroot_initramfs_bytes = ramroot_layout(ramroot_kit, ramroot_base_bytes)\n"
     "    image = bytearray(ramroot_kit[:ramroot_head_bytes])\n"
     "    ramroot_tail = bytearray(ramroot_kit[ramroot_head_bytes:])\n"),
    ("    image.extend(b\"\\0\" * 4)\n    image_size = align(len(image))\n",
     "    ramroot_tail.extend(b\"\\0\" * 4)\n"
     "    ramroot_total = len(image) + ramroot_base_bytes + len(ramroot_tail)\n"
     "    image_size = align(ramroot_total)\n"),
    ("    if align(live_heap) + packed_size + PAGE_SIZE > limit:\n"
     "        raise MemoryError(\"Stage 1 heap has insufficient room for the staged raw payload\")\n"
     "\n"
     "    staged = p.memalign(PAGE_SIZE, packed_size)\n"
     "    staged_end = staged + packed_size\n"
     "    if staged % PAGE_SIZE or not live_heap <= staged < staged_end <= limit:\n"
     "        raise ValueError(\"Allocated T6050 staging span is outside the checked heap bounds\")\n",
     "    staged, staged_end = ramroot_span(u.heap_base, u.heap_top, ram_end, packed_size)\n"
     "    if not limit <= u.heap_top <= staged < staged_end <= ram_end:\n"
     "        raise ValueError(\"RAM root staging span is outside the checked RAM bounds\")\n"),
    ("    print(f\"T6050 staging: raw [0x{staged:x}, 0x{staged + len(image):x}), \"\n",
     "    print(f\"T6050 staging: raw [0x{staged:x}, 0x{staged + ramroot_total:x}), \"\n"),
    ("    u.compressed_writemem(staged, image, True)\n",
     "    u.compressed_writemem(staged, image, True)\n"
     "    ramroot_sha256 = ramroot_compare(iface.readmem, staged, image)\n"
     "    print(f\"USB1 RAM root head verified: {len(image)} bytes {ramroot_sha256}\", flush=True)\n"
     "    with args.ramroot_base.open(\"rb\") as ramroot_file:\n"
     "        ramroot_sha256 = ramroot_send(iface.writemem, iface._readmem_one, staged + len(image),\n"
     "                                      ramroot_file, ramroot_base_bytes, print)\n"
     "    print(f\"USB1 RAM root base verified: {ramroot_base_bytes} bytes {ramroot_sha256}\", flush=True)\n"
     "    ramroot_tail_addr = staged + len(image) + ramroot_base_bytes\n"
     "    iface.writemem(ramroot_tail_addr, bytes(ramroot_tail))\n"
     "    ramroot_sha256 = ramroot_compare(iface.readmem, ramroot_tail_addr, ramroot_tail)\n"
     "    print(f\"USB1 RAM root tail verified: {len(ramroot_tail)} bytes {ramroot_sha256}\", flush=True)\n"),
    # Cleaning the cache over gigabytes can outlast the default three-second reply wait.
    ("    p.dc_cvac(staged, packed_size)\n",
     "    ramroot_timeout = iface.dev.timeout\n"
     "    iface.dev.timeout = 120\n"
     "    try:\n"
     "        p.dc_cvac(staged, packed_size)\n"
     "    finally:\n"
     "        iface.dev.timeout = ramroot_timeout\n"),
)


# The first SSD boot over USB1 (native/storage/j716c-ssd-install-plan.md, step 5b) sends one plain
# image: the EFI partition's own Stage 2 file, which carries its boot= and chosen.bootargs= lines.
# The upstream sender already stages a plain raw image at the T6050 run base and appends the zero
# word that ends Stage 2's payload list. These edits add only the header rule above and a full
# readback of the staged image before the vector.
SSD_BOOT_EDITS = EDITS[:2] + (
    ("    u.compressed_writemem(staged, image, True)\n",
     "    u.compressed_writemem(staged, image, True)\n"
     "    ssd_boot_sha256 = ramroot_compare(iface.readmem, staged, image)\n"
     "    print(f\"USB1 SSD boot image verified: {len(image)} bytes {ssd_boot_sha256}\", flush=True)\n"),
)


def apply_edits(source, edits, name):
    if hashlib.sha256(source).hexdigest() != UPSTREAM_SENDER_SHA256:
        raise ValueError("Unqualified sender revision")
    text = source.decode("utf-8")
    helpers = "\n\n".join(inspect.getsource(function) for function in COPIED)
    for old, new in edits:
        if text.count(old) != 1:
            raise ValueError("Unqualified sender edit site")
        text = text.replace(old, new.replace("{helpers}", helpers) if "{helpers}" in new else new)
    compile(text, name, "exec")
    return text.encode("utf-8")


def render(source):
    """Apply the fixed edits to the one pinned upstream sender revision."""
    return apply_edits(source, EDITS, "chainload_usb1_ramroot.py")


def render_ssd_boot(source):
    """The same pinned sender for one plain image, read back before the vector (step 5b)."""
    return apply_edits(source, SSD_BOOT_EDITS, "chainload_usb1_ssd_boot.py")


def compose_kit(stage2, tree, image, base_bytes, addon, bootargs):
    """Build a boot kit for a base root of base_bytes. Returns the kit bytes."""
    if len(addon) % 4 or addon[:6] != b"070701":
        raise ValueError("Add-on archive must be a padded newc cpio")
    line = BOOTARGS_TAG + bootargs.encode("ascii") + b"\n"
    if b"\n" in line[:-1] or b"\0" in line or len(line) > 1024:
        raise ValueError("Command line must be one bounded ASCII line")
    pad = bytes(-base_bytes % 4)
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = (bytes.fromhex("1f8b08000000000002ff") + compressor.compress(image) + compressor.flush()
              + struct.pack("<II", zlib.crc32(image), len(image)))
    span = len(pad) + len(addon)
    kit = (stage2 + tree + packed + RECORD_TAG + struct.pack("<I", base_bytes + span)
           + pad + addon + line + bytes(END_BYTES))
    head_bytes, initramfs_bytes = ramroot_layout(kit, base_bytes)
    if initramfs_bytes != base_bytes + span or head_bytes != len(kit) - span - len(line) - END_BYTES:
        raise ValueError("Composed kit does not parse back to its inputs")
    return kit
