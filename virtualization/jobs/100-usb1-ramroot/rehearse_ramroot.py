# SPDX-License-Identifier: MIT
"""Guest-only rehearsal of the rendered RAM-root sender. Every device call ends in Python buffers.

The whole rendered script runs, from its argument parser to the vector request, against a
simulated proxy peer with a sparse memory model. The client library's memory transfer functions
are the pinned upstream ones, taken from their source by name. Nothing here is hardware.
"""
import argparse
import ast
import contextlib
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import types
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
UTIL = "c524c37a3c65c94c8d57213ae4f8810cd3b1fd3fbf2e496130a1701d7cd06108"
WIRE = "770d01c90c2dc1f428019f6075d7749ed560c21c5578f99ec9762e9ab48c231c"
GIB = 1 << 30
PHYS = 0x10000000000
BASE = PHYS + 0x5000000
WINDOW_END = ((BASE + 0x1000000 + 0x1fffff) & ~0x1fffff) + 0x8000000
ARMED_END = WINDOW_END + 0x10000
TOP = ARMED_END + 0x100000
LIVE_HEAP = TOP + 0x200000
HEAP_BASE = LIVE_HEAP + (128 << 20)
HEAP_TOP = HEAP_BASE + GIB
SEPFW = (TOP - 0x400000, 0x200000)
CASES = {"good": 0, "corrupt-head": 1, "corrupt-base": 1, "corrupt-tail": 1, "wrong-board": 1,
         "live-secondary": 1, "small-ram": 1, "base-changed": 1, "lost-ack": 1, "heap-above-ram": 1}


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def definitions(path, pin, names, env):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("Upstream source bytes changed")
    funcs = [node for node in ast.walk(ast.parse(data)) if isinstance(node, ast.FunctionDef) and node.name in names]
    if sorted(x.name for x in funcs) != sorted(names):
        raise ValueError("Unexpected source function set")
    exec(compile(ast.Module(funcs, type_ignores=[]), str(path), "exec"), env)
    return {name: env[name] for name in names}


class Memory:
    """Sparse target RAM in 64 KiB pages."""
    def __init__(self):
        self.pages = {}

    def write(self, address, data):
        position = 0
        while position < len(data):
            page, inside = divmod(address + position, 0x10000)
            count = min(0x10000 - inside, len(data) - position)
            self.pages.setdefault(page, bytearray(0x10000))[inside:inside + count] = data[position:position + count]
            position += count

    def read(self, address, size):
        out = bytearray()
        while len(out) < size:
            page, inside = divmod(address + len(out), 0x10000)
            count = min(0x10000 - inside, size - len(out))
            out += self.pages.get(page, bytes(0x10000))[inside:inside + count]
        return bytes(out)


def simulate(source, kit_path, base_path, case):
    ramroot = load("usb1_ramroot")
    supervisor = load("usb1_ramroot_supervisor")
    rendered = ramroot.render((source / "proxyclient/tools/chainload.py").read_bytes())
    kit = kit_path.read_bytes()
    base = base_path.read_bytes()
    head_bytes, _ = ramroot.ramroot_layout(kit, len(base))
    memory = Memory()
    memory.write(SEPFW[0], b"S" * SEPFW[1])
    calls = {"vector": [], "writes": 0, "reads": 0}
    region = {}  # filled once the sender has printed where it staged

    # The pinned client functions, bound to a simulated CDC peer.
    env = dict(struct=struct, gzip=gzip, sys=sys, Feature=SimpleNamespace(DISABLE_DATA_CSUMS=1),
               UartChecksumError=ValueError, chexdump=lambda *a: None)
    util = definitions(source / "proxyclient/aura/proxyutils.py", UTIL, ["compressed_writemem"], env)
    wire = definitions(source / "proxyclient/aura/proxy.py", WIRE,
                       ["writemem", "readmem", "_readmem_one", "data_checksum"], env)
    device = type("SimulatedCDC", (), wire)()
    device.is_kis = False
    device.debug = False
    device.enabled_features = 1
    device.DATA_END_SENTINEL = 0xB0CACC10
    device.CHECKSUM_SENTINEL = 0xD0DECADE
    device.REQ_MEMWRITE, device.REQ_MEMREAD = 1, 2
    serial = SimpleNamespace(timeout=3, incoming=bytearray(), outgoing=b"")
    serial.write = lambda chunk: serial.incoming.extend(chunk) or len(chunk)
    device.dev = serial

    def cmd(op, request):
        if op == device.REQ_MEMWRITE:
            device.pending = struct.unpack("<QQI", request)[:2]
            serial.incoming.clear()
        elif op == device.REQ_MEMREAD:
            address, size = struct.unpack("<QQ", request)
            calls["reads"] += 1
            serial.outgoing = memory.read(address, size) + struct.pack("<I", device.DATA_END_SENTINEL)
        else:
            raise AssertionError("Unexpected wire command")

    def reply(op):
        if op == device.REQ_MEMWRITE:
            address, size = device.pending
            if len(serial.incoming) != size + 4 or serial.incoming[-4:] != struct.pack("<I", device.DATA_END_SENTINEL):
                raise ValueError("Invalid serial framing")
            data = bytearray(serial.incoming[:-4])
            calls["writes"] += 1
            if region:
                start = region["staged"]
                targets = {"corrupt-base": start + head_bytes + (1 << 20) + 17,
                           "corrupt-tail": start + head_bytes + len(base) + 5}
                hit = targets.get(case)
                if hit is not None and address <= hit < address + len(data):
                    data[hit - address] ^= 1
            memory.write(address, data)
            return b""
        return struct.pack("<I", device.CHECKSUM_SENTINEL)

    def readfull(size):
        data, serial.outgoing = serial.outgoing[:size], serial.outgoing[size:]
        if len(data) != size:
            raise ValueError("Short simulated read")
        return data
    device.cmd, device.reply, device.readfull = cmd, reply, readfull

    def gzdec(src, count, dst, size):
        if serial.timeout is not None:
            raise AssertionError("Expected the upstream decompressor timeout behavior")
        body = bytearray(gzip.decompress(memory.read(src, count)))
        if case == "corrupt-head":
            body[-20] ^= 1
        memory.write(dst, body)
        return len(body)

    def request(opcode, *arguments):
        calls["vector"].append(arguments)
        if case == "lost-ack":
            raise ConnectionAbortedError("Acknowledgement unknown")

    class Tree(dict):
        model = "unmatched" if case == "wrong-board" else "Mac17,6"
        target_type = "J716c"

        def build(self):
            return b"synthetic device tree"

    class Chosen(SimpleNamespace):
        def __getitem__(self, key):
            return getattr(self, key.replace("-", "_"))
    memory_map = SimpleNamespace(_properties={"SEPFW": SEPFW}, _types={})
    chosen = Chosen(chip_id=0x6050, board_id=0xe, memory_map=memory_map)
    cpus = [SimpleNamespace(cpu_id=i, state="running" if i == 0 else "waiting") for i in range(18)]
    ram = 8 * GIB if case == "small-ram" else 128 * GIB  # 8 GiB cannot keep 8 GiB free above the image

    class BootArgs(SimpleNamespace):
        def copy(self):
            return BootArgs(**vars(self))
    ba = BootArgs(revision=3, phys_base=PHYS, mem_size=ram, top_of_kernel_data=TOP, virt_base=0,
                  devtree=0x800000, devtree_size=0x100000, cmdline="")  # ADT at PHYS + 8 MiB
    state = SimpleNamespace(iface=device, proxy=SimpleNamespace(gzdec=gzdec),
                            heap=SimpleNamespace(guarded_malloc=lambda n: contextlib.nullcontext(HEAP_BASE)))
    u = SimpleNamespace(
        adt=Tree({"/chosen": chosen, "cpus": cpus}), ba=ba, base=BASE, heap_base=HEAP_BASE,
        heap_top=PHYS + ram + GIB if case == "heap-above-ram" else HEAP_TOP,
        mrs=lambda name: {"CurrentEL": 8, "CTXR_D_LWR_EL1": BASE - 0xd8000, "CTXR_D_UPR_EL1": ARMED_END - 0x1000}[name],
        compressed_writemem=lambda dest, data, progress=None: util["compressed_writemem"](state, dest, data, False))
    p = SimpleNamespace(
        P_VECTOR=0x00b, get_chipid=lambda: 0x6050, heapblock_alloc=lambda size: LIVE_HEAP,
        smp_is_alive=lambda cpu: case == "live-secondary" and cpu == 3,
        memcpy8=lambda dst, src, size: memory.write(dst, memory.read(src, size)),
        dc_cvac=lambda address, size: calls.setdefault("cleaned", []).append((address, size, serial.timeout)),
        ic_ivau=lambda address, size: None, iodev_set_usage=lambda *a: None, request=request)

    def align(value, boundary=16384):
        return (value + boundary - 1) & ~(boundary - 1)
    fake = {
        "aura": types.ModuleType("aura"),
        "aura.setup": types.ModuleType("aura.setup"),
        "aura.tgtypes": types.ModuleType("aura.tgtypes"),
        "aura.macho": types.ModuleType("aura.macho"),
        "aura.asm": types.ModuleType("aura.asm"),
        "aura.bootmem": types.ModuleType("aura.bootmem"),
        "construct": types.ModuleType("construct"),
    }
    vars(fake["aura.setup"]).update(u=u, p=p, iface=device, align=align, IODEV=SimpleNamespace(FB=1),
                                    ProxyCommandError=RuntimeError,
                                    __all__=["u", "p", "iface", "align", "IODEV", "ProxyCommandError"])
    build = lambda args: json.dumps({"top": args.top_of_kernel_data, "revision": args.revision}).encode()
    for name in ("BootArgs_r1", "BootArgs_r2", "BootArgs_r3"):
        setattr(fake["aura.tgtypes"], name, SimpleNamespace(build=build))
    fake["aura.macho"].MachO = object
    fake["aura"].asm = fake["aura.asm"]
    bootmem_env = {"struct": struct, "align": align}
    real = definitions(source / "proxyclient/aura/bootmem.py",
                       hashlib.sha256((source / "proxyclient/aura/bootmem.py").read_bytes()).hexdigest(),
                       ["find_boot_blobs", "copy_boot_blobs"], bootmem_env)
    vars(fake["aura.bootmem"]).update(real, BOOT_BLOBS=("SEPFW", "TrustCache"))
    vars(fake["construct"]).update(Array=lambda *a: ("array",) + a, Int64ul="u64")
    sys.modules.update(fake)

    if case == "base-changed":
        base_path = base_path.with_name("shorter-base")
        base_path.write_bytes(base[:-4])
    output = io.StringIO()

    class Tap(io.TextIOBase):
        """Keep the sender's lines and learn the staging address from the one line that names it."""
        def write(self, text):
            output.write(text)
            if "T6050 staging: raw [" in text:
                region["staged"] = int(text.split("raw [0x")[1].split(",")[0], 16)
            return len(text)
    sender = HERE / "rendered-sender.py"
    sender.write_bytes(rendered)
    sys.argv = [str(sender), "--raw", "--relocate", "--vector-only", "--t6050-run-base",
                "--ramroot-base", str(base_path), str(kit_path)]
    outcome, error = None, None
    try:
        with contextlib.redirect_stdout(Tap()), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(rendered, str(sender), "exec"), {"__name__": "__main__", "__file__": str(sender)})
        outcome = "FELL_THROUGH"
    except SystemExit as stop:
        outcome = "EXIT_%s" % (stop.code if isinstance(stop.code, int) else 1)
    except BaseException as failure:
        outcome, error = "RAISED", type(failure).__name__ + ": " + str(failure)[:80]

    lines = output.getvalue().splitlines()
    profile = supervisor.Profile(supervisor.Payload("kit", len(kit), hashlib.sha256(kit).hexdigest()),
                                 supervisor.Payload("base", len(base), hashlib.sha256(base).hexdigest()), head_bytes)
    events = []
    events_filter = supervisor.EventFilter(events.append, profile)
    for line in lines:
        events_filter.write(line + "\n")
    result = {"case": case, "outcome": outcome, "error": error, "vector_requests": len(calls["vector"]),
              "filter_step": events_filter.step, "events": events}
    if case == "good" and "staged" not in region:
        result["staging_line_seen"] = False
    elif case == "good":
        staged = region["staged"]
        head = bytearray(kit[:head_bytes])
        struct.pack_into("<Q", head, 0x820, BASE)
        expected = bytes(head) + base + kit[head_bytes:] + bytes(4)
        packed = (len(expected) + 0x3fff) & ~0x3fff
        entry, bootargs_addr = calls["vector"][0]
        bootargs = json.loads(memory.read(bootargs_addr, 64).rstrip(b"\0"))
        result.update(
            image_matches=memory.read(staged, len(expected)) == expected,
            staged_above_client_heap=staged >= HEAP_TOP and staged % 0x2000000 == 0,
            entry_is_raw_entry=entry == staged + 0x800,
            sepfw_follows_image=memory.read(staged + packed, 16) == b"S" * 16,
            bootargs_top_is_end=bootargs["top"] == staged + packed + 0x200000 + 0x4000,
            cache_cleaned_whole_span=calls["cleaned"][0][:2] == (staged, packed + 0x200000 + 0x4000)
            and calls["cleaned"][0][2] == 120 and serial.timeout == 3,
            base_read_in_megabyte_steps=calls["reads"] < len(base) // (1 << 20) + 40 + head_bytes // 16384 * 2,
            image_bytes=len(expected))
    return result


# Every other case must stop for its own reason, not for an accident of the fixture.
REFUSALS = {
    "corrupt-head": "ValueError: Submitted image readback differs",
    "corrupt-base": "ValueError: Submitted image readback differs",
    "corrupt-tail": "ValueError: Submitted image readback differs",
    "wrong-board": "ValueError: T6050 run_base staging requires Mac17,6 / J716c",
    "live-secondary": "ValueError: T6050 run_base staging requires all secondaries to be parked in reset",
    "small-ram": "MemoryError: No RAM span for the staged RAM root",
    "base-changed": "ValueError: Boot kit tail is not an add-on archive followed by the command line",
    "lost-ack": "ConnectionAbortedError: Acknowledgement unknown",
    "heap-above-ram": "MemoryError: No RAM span for the staged RAM root",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("kit", type=Path)
    parser.add_argument("base", type=Path)
    parser.add_argument("--case")
    args = parser.parse_args()
    if args.case:
        print(json.dumps(simulate(args.source, args.kit, args.base, args.case)))
        return 0
    results, failures = {}, []
    for case, expected_exit in CASES.items():
        child = subprocess.run([sys.executable, "-IB", __file__, str(args.source), str(args.kit), str(args.base),
                                "--case", case], capture_output=True, text=True, timeout=120)
        if child.returncode:
            failures.append(case + ": harness error " + child.stderr[-300:])
            continue
        result = json.loads(child.stdout)
        results[case] = result
        good = case == "good"
        checks = [result["outcome"] == ("EXIT_0" if good else result["outcome"]) and (result["outcome"] == "EXIT_0") == good,
                  result["vector_requests"] == (1 if case in ("good", "lost-ack") else 0),
                  (result["filter_step"] == 4) == (case in ("good", "lost-ack"))]
        if good:
            checks += [result.get(key, False) for key in (
                "image_matches", "staged_above_client_heap", "entry_is_raw_entry", "sepfw_follows_image",
                "bootargs_top_is_end", "cache_cleaned_whole_span", "base_read_in_megabyte_steps")]
            checks.append(result["events"][-1:] == ["VECTOR_CALL_ENTERED"] and "BASE_READBACK_VERIFIED" in result["events"])
        else:
            checks.append((result["error"] or "").startswith(REFUSALS[case]))
        if not all(checks):
            failures.append(case + ": " + json.dumps(result))
    print(json.dumps({"cases": {k: (v["outcome"], v["error"]) for k, v in results.items()},
                      "failures": failures, "backend": "BYTE_BUFFERS_ONLY", "hardware_contact": False}, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
