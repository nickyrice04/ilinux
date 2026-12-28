"""Unit tests for ktrial: loader grammar, Aura model, gates, state machine, refusals, candidate checks.
Sandbox only; never touches the EFI partition or the running system's files (reads the pinned readback
copy of the default Stage 2 under kernel/loaders-58-71 and the analyzed service scripts).
Run: python3 -I -B -m unittest discover -s tests -p 'test_*.py' -v   (from summit/kernel)
"""
from __future__ import annotations

import gzip
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from ktrial import aura, bootchain as bc, bundle as B, candidate as C, engine as E  # noqa: E402
from ktrial import fat, fixture as F, system as S, volume as V  # noqa: E402
from ktrial import payload as P, services  # noqa: E402
from ktrial.common import Refused, sha256  # noqa: E402

sys.path.insert(0, str(HERE / "tests"))
import fatwriter as FW  # noqa: E402

TMP = Path(os.environ.get("KTRIAL_TEST_TMP") or HERE / "rehearsal/tmp")   # e.g. a private folder under /dev/shm
DEFAULT = (P.PROJECT / "kernel/loaders-58-71/aurora/stage2.bin").read_bytes()
REVIEWED_PLAIN_71 = "6aef23490892a2571c7018b7ea5f1d7cf40def2c64c7289b539eef55cae56c55"


class World:
    """A synthetic sandbox with a small bundle and a guarded plan."""

    def __init__(self, test: unittest.TestCase, policy: str = "guarded", **bundle_kw):
        TMP.mkdir(parents=True, exist_ok=True)
        self._td = tempfile.TemporaryDirectory(dir=TMP)
        test.addCleanup(self._td.cleanup)
        self.dir = Path(self._td.name)
        facts = F.make_world(self.dir / "sb", "synthetic")
        self.record, self.default = facts["record"], facts["default"]
        self.bundle = F.synthetic_bundle(self.dir / "bundle", self.default, **bundle_kw)
        self.plan = E.make_plan(self.bundle, policy, self.record, "unit-test",
                                allow_local=bundle_kw.get("provenance", {}).get("kind") == "local-build",
                                experimental=policy in bc.RESTRICTED_POLICIES)
        self.sys = S.sandbox(self.dir / "sb")
        self.eng = E.Engine(self.sys, self.plan, self.bundle)
        self.known = F.known_kernels(self.record, self.bundle)

    def boot(self) -> aura.Start:
        return F.power_on(self.sys, self.known)

    def efi(self) -> dict:
        return V.snapshot(self.dir / "sb/efi")

    def root(self) -> dict:
        return {k: v for k, v in V.snapshot(self.dir / "sb/root").items() if not k.startswith("var/")}

    def blocked(self, phase: str) -> list[str]:
        return [c.name for c in self.eng.gates(phase) if not c.ok and c.block]


# ------------------------------------------------------------------------------------------- bootchain
class BootchainTests(unittest.TestCase):
    def test_default_round_trip_and_reviewed_plain_loader(self):
        stage = bc.parse_stage2(DEFAULT)
        self.assertEqual(stage.encode(), DEFAULT)
        self.assertEqual(stage.kind, "b20-log")
        self.assertEqual(sha256(bc.derive_trial(DEFAULT, "aurora/eye71", "plain")), REVIEWED_PLAIN_71)

    def test_guarded_policy_words_and_undo(self):
        guarded = bc.derive_trial(DEFAULT, "aurora/eye71", "guarded")
        words = bc.parse_stage2(guarded).bootargs
        for w in ("panic=10", "watchdog.open_timeout=900", "systemd.crash_action=reboot",
                  "module_blacklist=apple_sep", "systemd.mask=eyelinux-cpu.service"):
            self.assertIn(w, words)
        self.assertNotIn("panic=0", words)
        self.assertLessEqual(len(" ".join(words)), bc.BOOTARGS_MAX)
        self.assertEqual(bc.undo(guarded, "guarded"), DEFAULT)      # back to v10's paths and words
        root = [w for w in words if w.startswith(("root=", "rootflags="))]
        self.assertEqual(root, [w for w in bc.parse_stage2(DEFAULT).bootargs if w.startswith(("root=", "rootflags="))])

    def test_stage2_strictness(self):
        body, tail = DEFAULT[:bc.BODY_BYTES], DEFAULT[bc.BODY_BYTES:]
        for bad in (tail.replace(b"\n", b"\r\n"), tail[:-1], tail + b"x=y\n", tail.replace(b" rw ", b"  rw "),
                    tail[:-1] + b"\0\n", tail.replace(b"chosen.bootargs=", b"chosen.bootargs=" + b"a" * 1100 + b" ")):
            with self.subTest(bad=bad[-40:]):
                with self.assertRaises(Refused):
                    bc.parse_stage2(body + bad)

    def test_policy_refuses_duplicates_and_long_lines(self):
        stage = bc.parse_stage2(DEFAULT)
        with self.assertRaises(Refused):
            bc.apply_policy(stage.bootargs + ("watchdog.open_timeout=5",), "guarded")
        with self.assertRaises(Refused):
            bc.apply_policy(stage.bootargs + ("x" * 900,), "guarded")

    def test_stage1_marker_grammar(self):
        cases = {
            b"armed\naurora/stage2-eye71.bin\n": ("armed", "aurora/stage2-eye71.bin"),
            b"armed\nx\ntrailing": ("armed", "x"),
            b"armed\n": ("ignored-size", None),
            b"armed\r\nx\n": ("not-armed", None),
            b"armed\nx": ("ignored-size", None),         # 7 bytes: under Stage 1's 8-byte minimum
            b"armed\nxy": ("not-armed", None),           # no final newline
            b"ARMED\nx\n": ("not-armed", None),
            b"spent\nx\n": ("not-armed", None),
            b"armed\nk;d;i\n": ("invalid-path", "k;d;i"),
            b"armed\n/x\n": ("invalid-path", "/x"),
            b"armed\na//b\n": ("invalid-path", "a//b"),
            b"armed\na/../b\n": ("invalid-path", "a/../b"),
            b"armed\nx\r\n": ("invalid-path", "x\r"),
            b"armed\n\xff\n": ("not-armed", None),
            b"armed\nx\n" + b"#" * 4096: ("ignored-size", None),
            None: ("absent", None),
        }
        for data, want in cases.items():
            with self.subTest(data=data[:20] if data else data):
                self.assertEqual(bc.stage1_marker(data), want)
        with self.assertRaises(Refused):
            bc.marker_bytes("armed", "aurora/" + "a" * 130 + ".bin")


# ------------------------------------------------------------------------------------------ Aura model
class AuraModelTests(unittest.TestCase):
    def test_missing_trial_file_boots_default_same_start_and_spends(self):
        w = World(self)
        w.sys.efi.write_atomic(bc.MARKER, b"armed\naurora/stage2-nothere.bin\n")
        size = len(w.sys.efi.read(bc.MARKER))
        start = w.boot()
        self.assertEqual(start.kind, "default")
        self.assertIn("same start", start.reason)
        self.assertEqual(w.sys.efi.read(bc.MARKER), b"spent\naurora/stage2-nothere.bin\n")
        self.assertEqual(len(w.sys.efi.read(bc.MARKER)), size)

    def test_names_resolve_ignoring_case(self):
        w = World(self)
        w.eng.install()
        os.rename(w.sys.efi.path("aurora/stage2-eye71.bin"), w.sys.efi.path("aurora/STAGE2-EYE71.BIN"))
        os.rename(w.sys.efi.path(bc.MARKER), w.dir / "sb/efi/AURA-TRY")      # FAT: the same file
        (w.dir / "sb/efi/AURA-TRY").write_bytes(b"armed\naurora/stage2-eye71.bin\n")
        start = aura.resolve(w.sys.efi)
        self.assertEqual((start.kind, start.marker_name), ("trial", "AURA-TRY"))

    def test_two_marker_spellings_are_indeterminate(self):
        w = World(self)
        (w.dir / "sb/efi/AURA-TRY").write_bytes(b"spent\nx\n")
        self.assertEqual(aura.resolve(w.sys.efi).kind, "indeterminate")

    def test_boot_line_marker_is_foreign_and_large_marker_ignored(self):
        w = World(self)
        w.sys.efi.write_atomic(bc.MARKER, b"armed\naurora/a;aurora/b;aurora/c\n")
        self.assertEqual(aura.resolve(w.sys.efi).kind, "foreign")
        big = b"armed\naurora/stage2-eye71.bin\n" + b"x" * 5000
        w.sys.efi.write_atomic(bc.MARKER, big)
        start = w.boot()
        self.assertEqual(start.kind, "default")
        self.assertEqual(w.sys.efi.read(bc.MARKER, limit=1 << 20), big)


# -------------------------------------------------------------------------------------- engine, gates
class EngineTests(unittest.TestCase):
    def test_full_cycle_restores_everything(self):
        w = World(self)
        efi0, root0 = w.efi(), w.root()
        self.assertEqual(w.eng.assess().state, "clean")
        self.assertEqual(w.eng.install(), "staged")
        self.assertEqual(w.boot().kind, "default")
        self.assertEqual(w.eng.arm(), "armed")
        self.assertEqual(w.boot().kind, "trial")
        self.assertEqual(w.eng.assess().state, "trial-running")
        rows, verdict = w.eng.verify_boot()
        self.assertTrue(verdict.startswith("PLANNED"), [r.row() for r in rows if not r.ok])
        with self.assertRaises(Refused):
            w.eng.rollback()              # never while the trial runs
        self.assertEqual(w.boot().kind, "default")
        self.assertEqual(w.eng.assess().state, "consumed")
        self.assertEqual(w.eng.rollback(), "clean")
        self.assertEqual(w.efi(), efi0)
        self.assertEqual(w.root(), root0)

    def test_disarm_restores_the_previous_marker(self):
        w = World(self)
        before = w.sys.efi.read(bc.MARKER)
        w.eng.install()
        w.eng.arm()
        self.assertEqual(w.eng.disarm(), "staged")
        self.assertEqual(w.sys.efi.read(bc.MARKER), before)
        self.assertEqual(w.boot().kind, "default")

    def test_install_and_arm_are_idempotent(self):
        w = World(self)
        w.eng.install()
        self.assertEqual(w.eng.install(), "already staged")
        w.eng.arm()
        self.assertEqual(w.eng.arm(), "armed")

    def test_gate_refusals(self):
        cases = {
            "module cleanup masked": lambda w: (os.unlink(w.sys.root.path(S.CLEANUP_UNIT)),
                                                os.symlink("/usr/lib/systemd/system/x", w.sys.root.path(S.CLEANUP_UNIT))),
            "modules/.old holds nothing": lambda w: (w.dir / "sb/root/usr/lib/modules/.old/7.0").mkdir(parents=True),
            "no package transaction running": lambda w: (w.dir / "sb/root/var/lib/pacman").mkdir(parents=True) or
            (w.dir / "sb/root/var/lib/pacman/db.lck").write_bytes(b""),
            "no other Stage 2 trial manager": lambda w: (w.dir / "sb/root/usr/bin").mkdir(parents=True, exist_ok=True)
            or (w.dir / "sb/root/usr/bin/update-aura").write_bytes(b"#!/bin/sh\n"),
            "default Stage 2 unchanged": lambda w: w.sys.efi.write_atomic(bc.DEFAULT_STAGE2, DEFAULT + b"x=1\n"),
            "no trial queued": lambda w: w.sys.efi.write_atomic(bc.MARKER, b"armed\naurora/stage2-other.bin\n"),
        }
        for gate, damage in cases.items():
            with self.subTest(gate=gate):
                w = World(self)
                damage(w)
                self.assertIn(gate, w.blocked("install"))
                with self.assertRaises(Refused):
                    w.eng.install()

    def test_arm_needs_no_proxy_and_one_marker_spelling(self):
        for name in ("aura-proxy", "Aura-Try"):
            with self.subTest(name=name):
                w = World(self)
                w.eng.install()
                (w.dir / "sb/efi" / name).write_bytes(b"spent\nx\n")
                self.assertTrue(w.blocked("arm"))
                with self.assertRaises(Refused):
                    w.eng.arm()

    def test_foreign_content_is_never_removed(self):
        w = World(self)
        w.eng.install()
        w.sys.efi.write_atomic("aurora/eye71/Image.gz", b"someone else's kernel")
        self.assertEqual(w.eng.assess().state, "foreign")
        with self.assertRaises(Refused):
            w.eng.rollback()
        self.assertEqual(w.sys.efi.read("aurora/eye71/Image.gz"), b"someone else's kernel")

    def test_still_armed_after_a_restart_is_reported(self):
        w = World(self)
        w.eng.install()
        w.eng.arm()
        state = w.sys.probe.state()
        state["values"][F.BOOT_ID] = "a-macos-start-happened"
        w.sys.probe.save(state)
        a = w.eng.assess()
        self.assertEqual(a.state, "armed")
        self.assertTrue(any("still armed after a restart" in n for n in a.notes))

    def test_torn_journal_line_is_tolerated(self):
        w = World(self)
        w.eng.install()
        with open(w.sys.root.path(w.plan["journal"] + "/journal.jsonl"), "ab") as f:
            f.write(b'{"event": "half')
        self.assertEqual(w.eng.assess().state, "staged")
        self.assertEqual(w.eng.rollback(), "clean")

    def test_plan_and_bundle_tamper_detection(self):
        w = World(self)
        bad = dict(w.plan, slot="aurora/eye72")
        with self.assertRaises(Refused):
            E.check_plan(bad)
        target = w.bundle.base / "efi/aurora/eye71/Image.gz"
        os.chmod(target, 0o600)
        target.write_bytes(b"changed")
        with self.assertRaises(Refused):
            w.bundle.verify()

    def test_verify_boot_reports_back_on_the_default(self):
        w = World(self)
        w.eng.install()
        rows, verdict = w.eng.verify_boot()
        self.assertTrue(verdict.startswith("BACK"))


# ------------------------------------------------------------------------------------------ provenance
class ProvenanceTests(unittest.TestCase):
    LOCAL = {"kind": "local-build", "variant": "full", "base_release": "7.3.0-1-79-ARCH",
             "base_package_sha256": "5" * 64, "source": "aurora-silicon/linux", "source_commit": "e" * 40,
             "patches": [{"file": "0001-avd-dart-pm.patch", "sha256": "1" * 64}], "config_sha256": "c" * 64,
             "builder": "summit/dart build.sh", "signed_by_upstream": False}

    def test_identity_rules(self):
        up = F.SYNTHETIC_PROVENANCE
        self.assertEqual(B.check_identity("aurora/eye71", "7.3.0-1-71-ARCH", up), "upstream-signed")
        refused = [("aurora/eye71d", "7.3.0-1-71-ARCH", up),           # upstream with a lettered slot
                   ("aurora/eye79d", "7.3.0-1-79-ARCH", self.LOCAL),   # full local build without a tag
                   ("aurora/eye79", "7.3.0-1-79-dart1-ARCH", self.LOCAL),  # local without a letter
                   ("aurora/eye79d", "7.3.0-1-79-dart1-ARCH", dict(self.LOCAL, signed_by_upstream=True)),
                   ("aurora/eye79d", "7.3.0-1-79-dart1-ARCH", {"kind": "local-build"}),
                   ("aurora/eye80d", "7.3.0-1-79-dart1-ARCH", self.LOCAL)]
        for args in refused:
            with self.subTest(args=args[:2]):
                with self.assertRaises(Refused):
                    B.check_identity(*args)
        self.assertEqual(B.check_identity("aurora/eye79d", "7.3.0-1-79-dart1-ARCH", self.LOCAL), "local-build")
        overlay = dict(self.LOCAL, variant="module-overlay", replaced_modules=[{"path": "x.ko", "sha256": "0"}],
                       kernel_image_sha256="9" * 64)
        self.assertEqual(B.check_identity("aurora/eye79d", "7.3.0-1-79-ARCH", overlay), "local-build")
        with self.assertRaises(Refused):
            B.check_identity("aurora/eye79d", "7.3.0-1-79-dart1-ARCH", overlay)

    def test_local_plan_needs_allow_local_and_is_labelled(self):
        w = World(self, slot="aurora/eye79d", release="7.3.0-1-79-dart1-ARCH", provenance=self.LOCAL)
        self.assertIn("LOCAL BUILD", w.plan["bundle"]["describe"])
        with self.assertRaises(Refused):
            E.make_plan(w.bundle, "guarded", w.record, "unit-test")
        gate = [c for c in w.eng.gates("install") if c.name == "kernel provenance"][0]
        self.assertFalse(gate.ok)
        self.assertFalse(gate.block)
        w.eng.install()
        w.eng.arm()
        self.assertEqual(w.boot().kind, "trial")
        self.assertEqual(w.sys.probe.uname(), "7.3.0-1-79-dart1-ARCH")


# ------------------------------------------------------------------------------------------- candidate
def fdt_blob(compatible: bytes, extra: int = 0) -> bytes:
    strings = b"compatible\0"
    struct_ = (struct.pack(">I", 1) + b"\0\0\0\0" + struct.pack(">III", 3, len(compatible), 0) + compatible +
               b"\0" * (-len(compatible) % 4) + struct.pack(">II", 2, 9))
    off_rsv, off_struct = 40, 56
    off_strings = off_struct + len(struct_)
    total = off_strings + len(strings)
    head = struct.pack(">10I", 0xD00DFEED, total + extra, off_struct, off_strings, off_rsv, 17, 16, 0,
                       len(strings), len(struct_))
    return head + b"\0" * 16 + struct_ + strings + b"\0" * extra


def newc(members: list[tuple[str, int, bytes]]) -> bytes:
    out = b""
    for name, mode, data in members + [("TRAILER!!!", 0, b"")]:
        n = name.encode() + b"\0"
        head = b"070701" + b"".join(b"%08X" % v for v in (0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(n), 0))
        out += head + n + b"\0" * (-(110 + len(n)) % 4) + data + b"\0" * (-len(data) % 4)
    return out


class CandidateTests(unittest.TestCase):
    def image(self, image_size=0x2000000, flags=0xC) -> bytes:
        head = struct.pack("<IIQQQQQQII", 0, 0, 0, image_size, flags, 0, 0, 0, 0x644D5241, 0)
        return head + b"Linux version 7.3.0-1-79-ARCH (x) #1\0" + b"\0" * 4096

    def test_gzip_strictness(self):
        img = self.image()
        one = gzip.compress(img, mtime=0)
        self.assertEqual(C.gunzip_strict(one), img)
        for bad in (one + gzip.compress(b"x"), one + b"\0\0\0\0", one[:-4] + struct.pack("<I", 1)):
            with self.assertRaises(ValueError):
                C.gunzip_strict(bad)

    def test_kernel_header_and_window(self):
        rows, facts = C.kernel_checks(gzip.compress(self.image(), mtime=0), "7.3.0-1-79-ARCH")
        by = {r.name: r for r in rows}
        self.assertTrue(by["fits the 128 MiB CTXR execute window"].ok)
        self.assertTrue(by["16K pages in the header"].ok)
        self.assertFalse(by["embedded config (IKCONFIG)"].ok)
        rows, _ = C.kernel_checks(gzip.compress(self.image(image_size=0x9000000), mtime=0), "7.3.0-1-79-ARCH")
        self.assertFalse({r.name: r for r in rows}["fits the 128 MiB CTXR execute window"].ok)

    def test_fdt(self):
        good = fdt_blob(b"apple,j716c\0apple,t6050\0apple,arm-platform\0")
        rows, facts = C.dtb_checks(good)
        self.assertTrue(all(r.ok for r in rows), [r.row() for r in rows])
        rows, _ = C.dtb_checks(fdt_blob(b"apple,j716s\0"))
        self.assertFalse(rows[-1].ok)
        with self.assertRaises(ValueError):
            C.fdt(good + b"\0" * 4)       # totalsize no longer the file size

    def test_initramfs(self):
        init = b"#!/bin/bash\ninsmod /usr/lib/modules/7.3.0-1-79-ARCH/kernel/fs/btrfs.ko\nroot=PARTUUID= switch_root\n"
        blob = gzip.compress(newc([("init", 0o100755, init),
                                   ("usr/lib/modules/7.3.0-1-79-ARCH/kernel/fs/btrfs.ko", 0o100644, b"ko")]))
        rows, facts = C.initramfs_checks(blob, "7.3.0-1-79-ARCH", None)
        self.assertTrue(all(r.ok for r in rows), [r.row() for r in rows])
        rows, _ = C.initramfs_checks(blob, "7.3.0-1-84-ARCH", None)
        self.assertFalse(all(r.ok for r in rows))

    def test_chosen_names(self):
        rows, _ = C.chosen_name_checks([b"aurora,efi-system-partition\0aurora,t6030-dcp\0"])
        self.assertFalse(rows[0].ok)
        rows, _ = C.chosen_name_checks([b"aurora,efi-system-partition\0asahi,efi-system-partition\0"])
        self.assertTrue(rows[0].ok)
        rows, _ = C.chosen_name_checks([b"aurora,aura-stage2-version\0asahi,m1n1-stage2-version\0"])
        self.assertTrue(rows[0].ok)

    @unittest.skipUnless((HERE / "bundles/eye71/bundle.json").is_file(), "eye71 bundle not built")
    def test_real_module_modinfo(self):
        ko = next((HERE / "bundles/eye71/root/usr/lib/modules/7.3.0-1-71-ARCH").rglob("apple-sep.ko"))
        info = C.modinfo(ko.read_bytes())
        self.assertEqual(info["name"], ["apple_sep"])
        self.assertTrue(info["vermagic"][0].startswith("7.3.0-1-71-ARCH "))
        self.assertTrue(ko.read_bytes().endswith(C.SIG_MARKER))


# ---------------------------------------------------------------------------------------- raw FAT ESP
def esp_image(w: World, *, sector: int = 4096, placement: dict | None = None, name: str = "esp.img") -> Path:
    """The sandbox ESP copied into a FAT32 image. 4096-byte sectors and clusters, like the 4 KiB-LBA NVMe."""
    img = w.dir / name
    if img.exists():
        img.unlink()
    FW.mkfs(img, 300 if sector == 4096 else 48, "-F", "32", "-S", str(sector), "-s", "1")
    FW.image_tree(w.dir / "sb/efi", img, placement=placement)
    return img


def walk(f: fat.Fat, cluster, prefix: str = "") -> list[str]:
    out = []
    for e in f.entries(cluster):
        out.append(f"{prefix}/{e.long or e.short}")
        if e.is_dir:
            out += walk(f, e.cluster or f.root_cluster, out[-1])
    return out


@unittest.skipUnless(os.path.exists("/usr/bin/mkfs.fat") and os.path.exists("/usr/bin/fsck.fat"), "dosfstools")
class FatTests(unittest.TestCase):
    def setUp(self):
        TMP.mkdir(parents=True, exist_ok=True)
        td = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)

    def test_reader_agrees_with_fsck_fat(self):
        for kind, mib, args, fillers in (("FAT32/4K", 300, ("-F", "32", "-S", "4096", "-s", "1"), 150),
                                         ("FAT32/512", 48, ("-F", "32", "-S", "512", "-s", "1"), 40),
                                         ("FAT16", 32, ("-F", "16", "-S", "512", "-s", "4"), 100)):
            with self.subTest(kind=kind):
                img = FW.mkfs(self.dir / "t.img", mib, *args)
                wr = FW.Writer(img)
                wr.write_file("aura-try", b"spent\naurora/eye71/stage2.bin\n", nt_lower=True)
                wr.write_file("aurora/stage2.bin", bytes(range(256)) * 300)
                wr.write_file("aurora/eye71/Image.gz", b"x" * 9000)
                wr.write_file("A Long Name With Spaces.txt", b"hello")
                wr.write_file("old.txt", b"bye" * 2000)
                wr.delete("old.txt")
                wr.write_file("empty", b"")
                for i in range(fillers):              # grows the FAT32 root past one cluster
                    wr.write_file(f"filler-number-{i:03d}.data", b"%d" % i)
                wr.close()
                rc, out, listed = FW.fsck(img)
                self.assertEqual(rc, 0, out[-800:])
                f = fat.open_device(str(img))
                theirs = {x.casefold() for x in listed} - {"/", "/efi"}       # fsck lists the label too
                self.assertEqual({x.casefold() for x in walk(f, f.root_cluster)}, theirs)
                self.assertEqual(f.read_file(f.lookup("AURORA/Stage2.BIN")), bytes(range(256)) * 300)
                self.assertEqual(f.read_file(f.lookup("Aura-Try")), b"spent\naurora/eye71/stage2.bin\n")
                self.assertEqual(f.read_file(f.lookup("a long name with spaces.TXT")), b"hello")
                self.assertEqual(f.read_file(f.lookup("empty")), b"")
                self.assertEqual(f.read_file(f.lookup(f"filler-number-{fillers - 1:03d}.data")),
                                 b"%d" % (fillers - 1))
                with self.assertRaises(Refused):
                    f.lookup("old.txt")              # deleted entries are not files

    def test_damaged_images_are_refused_not_misread(self):
        img = FW.mkfs(self.dir / "d.img", 300, "-F", "32", "-S", "4096", "-s", "1")
        wr = FW.Writer(img)
        wr.write_file("aura-try", b"armed\naurora/eye71/stage2.bin\n")
        wr.write_file("Aura-Try", b"armed\nelsewhere\n", short=b"AURA-T~1   ", long=True)
        c = wr.write_file("loop.bin", b"z" * 10000)
        chain = wr.chain(c)
        wr.set(chain[-1], chain[0])                     # a cycle
        c = wr.write_file("wild.bin", b"w" * 5000)
        wr.set(wr.chain(c)[-1], 0x0FFFFFF0)              # points outside the data area
        wr._add(wr.root, FW._lfn("Mismatch Name.txt", b"OTHER   TXT") +
                [FW._entry(b"MISMAT~1TXT", 0x20, 0, 0)])  # long-name checksum for another entry
        parts = FW._lfn("A Rather Long Mixed Name.txt", b"ARATHE~1TXT")
        parts[1] = parts[1][:13] + bytes([parts[1][13] ^ 1]) + parts[1][14:]   # one slot of the run differs
        wr._add(wr.root, parts + [FW._entry(b"ARATHE~1TXT", 0x20, 0, 0)])
        wr.close()
        f = fat.open_device(str(img))
        with self.assertRaisesRegex(Refused, "ambiguous"):
            f.lookup("aura-try")
        with self.assertRaisesRegex(Refused, "loops"):
            f.read_file(f.lookup("loop.bin"))
        with self.assertRaisesRegex(Refused, "bad FAT entry"):
            f.read_file(f.lookup("wild.bin"))
        with self.assertRaises(Refused):
            f.lookup("Mismatch Name.txt")
        self.assertIsNone(f.lookup("mismat~1.txt").long)
        with self.assertRaises(Refused):
            f.lookup("A Rather Long Mixed Name.txt")
        self.assertIsNone(f.lookup("ARATHE~1.TXT").long)
        os.truncate(img, 64 << 20)                       # a partition smaller than its BPB claims
        with self.assertRaisesRegex(Refused, "geometry"):
            fat.open_device(str(img))

    def test_engine_reads_the_armed_esp_like_aura(self):
        w = World(self)
        w.eng.install()
        w.eng.arm()
        img = esp_image(w)
        self.assertEqual(FW.fsck(img)[0], 0)
        rows = w.eng.verify_on_disk(fat.open_device(str(img)), expect="armed")
        self.assertTrue(all(r.ok for r in rows), [r.row() for r in rows if not r.ok])
        self.assertGreaterEqual(len(rows), 4 + len(w.plan["efi"]["payload"]))
        payload = sorted(w.plan["efi"]["payload"])[0]
        for path, at, name in ((bc.MARKER, 0, "marker armed"), (payload, 7, payload)):
            with self.subTest(poke=path):
                img = esp_image(w)
                wr = FW.Writer(img)
                wr.poke(path, at, b"?")                    # the medium differs from what vfat showed
                wr.close()
                bad = [r.name for r in w.eng.verify_on_disk(fat.open_device(str(img)), expect="armed") if not r.ok]
                self.assertEqual(len(bad), 1, bad)
                self.assertIn(name, bad[0])

    def test_marker_must_start_on_a_4k_block(self):
        w = World(self)
        w.eng.install()
        w.eng.arm()
        for aligned in (True, False):
            with self.subTest(aligned=aligned):
                img = esp_image(w, sector=512, placement={bc.MARKER: lambda off, a=aligned: (off % 4096 == 0) == a})
                bad = [r.name for r in w.eng.verify_on_disk(fat.open_device(str(img)), expect="armed") if not r.ok]
                self.assertEqual(bad, [] if aligned else ["raw ESP: marker data on a 4 KiB block"])

    def test_arm_restores_the_marker_when_the_medium_disagrees(self):
        w = World(self)
        before = w.sys.efi.read(bc.MARKER)
        w.eng.install()
        stale = esp_image(w, name="stale.img")           # taken before arming: no armed marker on the medium
        w.eng.raw_esp = lambda: (fat.open_device(str(stale)), 0)
        with self.assertRaisesRegex(Refused, "marker armed for this trial"):
            w.eng.arm()
        self.assertEqual(w.sys.efi.read(bc.MARKER), before)
        self.assertEqual(w.eng.assess().state, "staged")
        self.assertEqual(w.boot().kind, "default")
        w.eng.raw_esp = lambda: (fat.open_device(str(esp_image(w))), 0)
        self.assertEqual(w.eng.arm(), "armed")
        # Fail closed: an ESP whose raw view cannot be read is never changed, and the marker stays armed
        # (it is never taken as disarmed because it cannot be verified).
        w.eng.raw_esp = lambda: (_ for _ in ()).throw(OSError("unreadable"))
        with self.assertRaisesRegex(Refused, "disarm refused before changing anything: the raw ESP cannot be read"):
            w.eng.disarm()
        self.assertEqual(w.sys.efi.read(bc.MARKER), w.plan["marker"]["armed"].encode())
        w.eng.raw_esp = lambda: (fat.open_device(str(esp_image(w))), 0)
        self.assertEqual(w.eng.disarm(), "staged")
        self.assertEqual(w.sys.efi.read(bc.MARKER), before)
        w.eng.raw_esp = lambda: (_ for _ in ()).throw(OSError("unreadable"))
        with self.assertRaisesRegex(Refused, "arm refused before changing anything"):
            w.eng.arm()
        self.assertEqual(w.sys.efi.read(bc.MARKER), before)


# ------------------------------------------------------------------- build 84, guarded-legacy, CLKREQ#
R84 = "7.3.0-1-84-ARCH"


def tiny_ko(**info: str | list[str]) -> bytes:
    """A minimal ELF64 little-endian object with only a .modinfo section, as candidate.modinfo reads one."""
    items = [f"{k}={x}".encode() for k, v in info.items() for x in (v if isinstance(v, list) else [v])]
    modinfo, names = b"\0".join(items) + b"\0", b"\0.modinfo\0.shstrtab\0"
    shoff = (64 + len(modinfo) + len(names) + 7) & ~7
    header = (b"\x7fELF" + bytes([2, 1, 1]) + b"\0" * 9 +
              struct.pack("<HHIQQQIHHHHHH", 1, 183, 1, 0, 0, shoff, 0, 64, 0, 0, 64, 3, 2))

    def section(name: int, kind: int, off: int, size: int) -> bytes:
        return struct.pack("<IIQQQQIIQQ", name, kind, 0, 0, off, size, 0, 0, 1, 0)
    body = (modinfo + names).ljust(shoff - 64, b"\0")
    return header + body + section(0, 0, 0, 0) + section(1, 1, 64, len(modinfo)) + \
        section(10, 3, 64 + len(modinfo), len(names))


PROV84 = dict(F.SYNTHETIC_PROVENANCE, package_sha256=bc.LEGACY_GPU_RELEASES[R84])
GPU_KOS = {bc.LEGACY_GPU_MODULES["aurora"]: tiny_ko(name="aurora", parm=["g15_plus_support:Bind G15+ (int)"]),
           bc.LEGACY_GPU_MODULES["drm_aurora"]: tiny_ko(name="drm_aurora", parm=["g15_plus_support:G15+ (int)"])}
LEGACY84 = dict(slot="aurora/eye84", release=R84, provenance=PROV84, policies=("guarded-legacy",), modules=GPU_KOS)
UPSTREAM = P.PROJECT / "summit/kernel/upstream"
TREE100 = HERE.parent / "dl/pkg/x/usr/lib/modules/7.3.0-1-100-ARCH" / P.BOARD
R100 = "7.3.0-1-100-ARCH"
BUILD100 = dict(slot="aurora/eye100", release=R100, policies=("guarded", "guarded-sep"),
                modules={k: v for k, v in GPU_KOS.items() if "drm_aurora" in k})


def package_tree(build: str) -> Path:
    return UPSTREAM / f"pkg-{build}/root/usr/lib/modules/7.3.0-1-{build}-ARCH" / P.BOARD


class LegacyGpuTests(unittest.TestCase):
    def test_policy_words_length_and_undo(self):
        legacy = bc.derive_trial(DEFAULT, "aurora/eye84", "guarded-legacy")
        guarded = bc.derive_trial(DEFAULT, "aurora/eye84", "guarded")
        words, gwords = bc.parse_stage2(legacy).bootargs, bc.parse_stage2(guarded).bootargs
        self.assertEqual([w for w in words if w.startswith("module_blacklist=")],
                         ["module_blacklist=apple_sep,drm_aurora"])      # one word: a second would replace it
        self.assertEqual(words[-3:], ("aurora.g15_plus_support=1", "drm_aurora.g15_plus_support=0",
                                      "modprobe.blacklist=drm_aurora"))
        self.assertEqual([w for w in words if not w.startswith(("module_blacklist=", "aurora.", "drm_aurora.",
                                                                "modprobe."))],
                         [w for w in gwords if not w.startswith("module_blacklist=")])   # every guarded word
        self.assertLessEqual(len(" ".join(words)), bc.BOOTARGS_MAX)
        self.assertEqual(bc.undo(legacy, "guarded-legacy"), DEFAULT)
        self.assertEqual(bc.classify_policy(DEFAULT, legacy, "aurora/eye84"), "guarded-legacy")
        self.assertEqual(bc.classify_policy(DEFAULT, guarded, "aurora/eye84"), "guarded")
        stage = bc.parse_stage2(DEFAULT)
        for preset in ("aurora.g15_plus_support=0", "drm_aurora.g15_plus_support=1", "module_blacklist=x",
                       "modprobe.blacklist=drm_aurora"):
            with self.subTest(preset=preset):
                with self.assertRaises(Refused):
                    bc.apply_policy(stage.bootargs + (preset,), "guarded-legacy")

    def test_binding_model(self):
        legacy = bc.parse_stage2(bc.derive_trial(DEFAULT, "aurora/eye84", "guarded-legacy")).bootargs
        cases = [((R84, ()), ("drm_aurora", {"drm_aurora"})),            # upstream's default: needs Mesa 27
                 ((R84, legacy), ("aurora", set())),
                 ((R84, ("aurora.g15_plus_support=1",)), ("drm_aurora", {"drm_aurora"})),   # both willing
                 ((R84, ("aurora.g15_plus_support=1", "drm_aurora.g15_plus_support=0")), ("aurora", {"drm_aurora"})),
                 ((R84, ("module_blacklist=apple_sep,drm_aurora",)), (None, set())),      # nothing binds
                 ((R84, ("modprobe.blacklist=drm_aurora", "aurora.g15_plus_support=1")), ("aurora", set())),
                 (("7.3.0-1-79-ARCH", ()), ("aurora", set())),
                 ((services.BASE_RELEASE, legacy), ("aurora", set()))]
        for args, want in cases:
            with self.subTest(args=args):
                self.assertEqual(F.gpu_binding(*args), want)

    def test_package_options(self):
        pinned = bc.LEGACY_GPU_RELEASES[R84]
        self.assertEqual(P.package_options(R84, pinned), (True, ("guarded-legacy",)))
        for release, digest in ((R84, "1" * 64), ("7.3.0-1-71-ARCH", "2" * 64)):
            with self.subTest(release=release):
                self.assertEqual(P.package_options(release, digest), (False, ("plain", "guarded")))
        self.assertEqual(P.package_options("7.3.0-1-79-ARCH", pinned), (False, ("plain", "guarded", "guarded-sep")))

    def test_build_100_is_only_the_reviewed_package(self):
        r100, digest = "7.3.0-1-100-ARCH", P.CANDIDATES[100]["package_sha256"]
        self.assertEqual(P.package_options(r100, digest), (True, ("guarded", "guarded-sep")))   # never plain
        for wrong in ("1" * 64, bc.LEGACY_GPU_RELEASES[R84], None):
            with self.assertRaises(Refused):
                P.package_options(r100, wrong)
        self.assertEqual(F.gpu_binding(r100, ()), ("drm_aurora", {"drm_aurora"}))   # upstream's default, Mesa 27 is installed

    def test_guarded_sep_differs_only_by_touch_id(self):
        words = {p: set(bc.parse_stage2(bc.derive_trial(DEFAULT, "aurora/eye100", p)).bootargs) for p in ("guarded", "guarded-sep")}
        self.assertEqual(words["guarded"] - words["guarded-sep"],
                         {"module_blacklist=apple_sep", "systemd.mask=aurora-sep-host-state-repair.service",
                          "systemd.mask=ilinux-touchid-load.service", "systemd.mask=aurora-touchid-boot.service"})
        self.assertEqual(words["guarded-sep"] - words["guarded"], set())
        self.assertLessEqual({"panic=10", "watchdog.open_timeout=900", "systemd.crash_action=reboot"}, words["guarded-sep"])

    def test_restricted_to_the_signed_84_package(self):
        w = World(self, policy="guarded-legacy", **LEGACY84)
        self.assertEqual(w.plan["expect"]["gpu"], {"device": bc.GPU_DEVICE, "module": "aurora",
                                                   "param": "g15_plus_support", "value": "1",
                                                   "withheld": "drm_aurora"})
        self.assertEqual(w.plan["expect"]["absent_modules"], ["apple_sep", "drm_aurora"])
        self.assertEqual(w.bundle.meta["policies"], ["guarded-legacy"])
        self.assertIn(bc.POLICY_HOLDS["guarded-legacy"], w.plan["expect"]["notes"])
        for phase in ("install", "arm"):
            hold = {c.name: c for c in w.eng.gates(phase)}["no upstream hold on this policy"]
            self.assertEqual((hold.ok, hold.block), (False, False))      # shown at every step, decided by people
        plain = World(self)
        self.assertTrue({c.name: c for c in plain.eng.gates("install")}["no upstream hold on this policy"].ok)
        with self.assertRaises(Refused):
            E.make_plan(w.bundle, "guarded", w.record, "unit-test")        # an 84 bundle has no other loader
        local = dict(ProvenanceTests.LOCAL, base_release="7.3.0-1-79-ARCH")
        for name, kw in {"other build": dict(LEGACY84, slot="aurora/eye79", release="7.3.0-1-79-ARCH"),
                         "other package": dict(LEGACY84, provenance=dict(PROV84, package_sha256="1" * 64)),
                         "local build": dict(LEGACY84, slot="aurora/eye84d", release="7.3.0-1-84-dart1-ARCH",
                                             provenance=local)}.items():
            with self.subTest(bundle=name):
                with self.assertRaisesRegex(Refused, "only for the signed packages"):
                    F.synthetic_bundle(w.dir / name.replace(" ", "-"), w.default, **kw)
        aurora, drm = bc.LEGACY_GPU_MODULES["aurora"], bc.LEGACY_GPU_MODULES["drm_aurora"]
        for name, mods in {"no drm_aurora": {aurora: GPU_KOS[aurora]},
                           "no parameter": dict(GPU_KOS, **{drm: tiny_ko(name="drm_aurora", parm=["x:y (int)"])}),
                           "other name": dict(GPU_KOS, **{aurora: tiny_ko(name="asahi",
                                                                          parm=["g15_plus_support:x (int)"])}),
                           "not ELF": dict(GPU_KOS, **{aurora: b"not a module"})}.items():
            with self.subTest(modules=name):
                b = F.synthetic_bundle(w.dir / name.replace(" ", "-"), w.default, **dict(LEGACY84, modules=mods))
                with self.assertRaisesRegex(Refused, "lacks"):
                    E.make_plan(b, "guarded-legacy", w.record, "unit-test")

    def test_trial_cycle_and_gpu_rows(self):
        w = World(self, policy="guarded-legacy", **LEGACY84)
        efi0, root0 = w.efi(), w.root()
        w.eng.install()
        w.eng.arm()
        self.assertEqual(w.boot().kind, "trial")
        rows, verdict = w.eng.verify_boot()
        self.assertTrue(verdict.startswith("PLANNED"), [r.row() for r in rows if not r.ok])
        names = {r.name for r in rows}
        for name in ("GPU bound by drm/asahi", "render node on drm/asahi", "internal panel connected",
                     "aurora.g15_plus_support in effect", "module drm_aurora withheld", "module apple_sep withheld"):
            self.assertIn(name, names)
        good = w.sys.probe.state()
        damage = {"GPU bound by drm/asahi":
                  lambda s: s["links"].update({f"{bc.GPU_DEVICE}/driver/module": "drm_aurora"}),
                  "render node on drm/asahi":
                  lambda s: s["links"].pop("/sys/class/drm/renderD128/device/driver/module"),
                  "module drm_aurora withheld": lambda s: s["modules"].append("drm_aurora")}
        for row, change in damage.items():
            with self.subTest(row=row):
                state = json.loads(json.dumps(good))
                change(state)
                w.sys.probe.save(state)
                rows, verdict = w.eng.verify_boot()
                self.assertEqual([r.name for r in rows if not r.ok and r.block], [row])
                self.assertTrue(verdict.startswith("BACK"))
        state = json.loads(json.dumps(good))
        state["values"]["/sys/module/aurora/parameters/g15_plus_support"] = "-1"
        w.sys.probe.save(state)
        self.assertTrue(w.eng.verify_boot()[1].startswith("CHECK"))
        w.sys.probe.save(good)
        self.assertEqual(w.boot().kind, "default")
        self.assertEqual(w.eng.rollback(), "clean")
        self.assertEqual(w.efi(), efi0)
        self.assertEqual(w.root(), root0)

    def test_build_100_cycle_with_the_new_gpu_driver(self):
        for policy in ("guarded", "guarded-sep"):
            with self.subTest(policy=policy):
                w = World(self, policy=policy, **BUILD100)
                efi0, root0 = w.efi(), w.root()
                self.assertEqual(w.plan["expect"]["gpu"], {"device": bc.GPU_DEVICE, "module": "drm_aurora"})
                self.assertEqual(w.plan["expect"]["absent_modules"], ["apple_sep"] if policy == "guarded" else [])
                w.eng.install()
                w.eng.arm()
                self.assertEqual(w.boot().kind, "trial")
                rows, verdict = w.eng.verify_boot()
                self.assertTrue(verdict.startswith("PLANNED"), [r.row() for r in rows if not r.ok])
                self.assertLessEqual({"GPU bound by drm/aurora", "render node on drm/aurora"}, {r.name for r in rows})
                good = w.sys.probe.state()
                state = json.loads(json.dumps(good))
                state["links"][f"{bc.GPU_DEVICE}/driver/module"] = "aurora"
                w.sys.probe.save(state)
                rows, verdict = w.eng.verify_boot()
                self.assertEqual([r.name for r in rows if not r.ok and r.block], ["GPU bound by drm/aurora"])
                self.assertTrue(verdict.startswith("BACK"))
                w.sys.probe.save(good)
                self.assertEqual(w.boot().kind, "default")
                self.assertEqual(w.eng.rollback(), "clean")
                self.assertEqual((w.efi(), w.root()), (efi0, root0))
        with self.assertRaisesRegex(Refused, "lacks kernel/drivers/gpu/drm/aurora"):
            World(self, policy="guarded", **dict(BUILD100, modules={}))

    def test_experimental_opt_in_is_required(self):
        w = World(self, policy="guarded-legacy", **LEGACY84)
        self.assertIs(w.plan.get("experimental"), True)
        with self.assertRaisesRegex(Refused, "experimental policy on HOLD"):
            E.make_plan(w.bundle, "guarded-legacy", w.record, "unit-test")
        row = {c.name: c for c in w.eng.gates("arm")}["normal (not experimental) policy"]
        self.assertFalse(row.ok)
        self.assertFalse(row.block)
        self.assertNotIn("experimental", World(self).plan)


@unittest.skipUnless(all(package_tree(b).is_file() for b in ("79", "84")) and (P.BASE / P.BOARD).is_file(),
                     "the downloaded 79 and 84 package trees or build 58's tree are not here")
class ClkreqTests(unittest.TestCase):
    """payload.board_tree accepts build 84's CLKREQ# wiring only when asked, and only exactly that delta."""

    @classmethod
    def setUpClass(cls):
        cls.m, cls.f, _ = P.tools()
        cls.reference = cls.m.made(cls.f, (P.BASE / P.BOARD).read_bytes(), "j716s")[0]
        cls.t79, cls.t84 = package_tree("79").read_bytes(), package_tree("84").read_bytes()

    def board(self, blob: bytes, clkreq: bool):
        return P.board_tree(self.m, self.f, blob, self.reference, clkreq)

    def test_build_84_wiring_only_when_asked(self):
        self.assertIn("ASPM", self.board(self.t84, True)[1]["clkreq"])
        self.assertIn("no CLKREQ#", self.board(self.t79, False)[1]["clkreq"])
        for blob, clkreq, why in ((self.t84, False, "SD controller"), (self.t79, True, "CLKREQ: pinctrl-names")):
            with self.subTest(clkreq=clkreq):
                with self.assertRaisesRegex(Refused, why):
                    self.board(blob, clkreq)

    @unittest.skipUnless(TREE100.is_file(), "build 100's package is not here")
    def test_build_100_wiring(self):
        blob = TREE100.read_bytes()
        self.assertIn("ASPM", self.board(blob, True)[1]["clkreq"])
        with self.assertRaisesRegex(Refused, "SD controller"):
            self.board(blob, False)

    def test_anything_beyond_the_delta_is_refused(self):
        m, pcie = self.m, self.m.PCIE0

        def cells(*v: int) -> bytes:
            return b"".join(x.to_bytes(4, "big") for x in v)

        def group(t, i: int):
            return t.nodes[P._handles(t)[m.cells(t.nodes[pcie].props["pinctrl-0"])[i]]].props
        cases = {
            "other pin": lambda t: group(t, 0).__setitem__("pinmux", cells(0x1004E)),
            "pin group with more properties": lambda t: group(t, 1).__setitem__("bias-pull-up", b""),
            "one pin group": lambda t: t.nodes[pcie].props.__setitem__("pinctrl-0",
                                                                         t.nodes[pcie].props["pinctrl-0"][:4]),
            "other state name": lambda t: t.nodes[pcie].props.__setitem__("pinctrl-names", b"sleep\0"),
            "Wi-Fi port without CLKREQ#": lambda t: t.nodes[pcie + "/pci@0,0"].props.pop("supports-clkreq"),
            "SD port without CLKREQ#": lambda t: t.nodes[pcie + "/pci@1,0"].props.pop("supports-clkreq"),
            "another pin unreserved": lambda t: t.nodes[m.PINCTRL_AP].props.__setitem__(
                "gpio-reserved-ranges", cells(0, 76, 78, 2, 82, 24, 108, 26, 135, 1, 140, 80)),
            "SD reset pin moved": lambda t: t.nodes[pcie + "/pci@1,0"].props.__setitem__("reset-gpios",
                                                                                          cells(141, 82, 1)),
        }
        for name, change in cases.items():
            with self.subTest(change=name):
                t = m.Tree(self.f, self.t84)
                change(t)
                with self.assertRaises(Refused):
                    self.board(t.encode(), True)


class CliTests(unittest.TestCase):
    def test_live_actions_refuse_without_root(self):
        from ktrial import cli
        if os.geteuid() == 0:
            self.skipTest("runs as a normal user only")
        w = World(self)
        plan = w.dir / "plan.json"
        plan.write_text(json.dumps(w.plan))
        for argv in (["install", str(plan), "--live", "--confirm", w.plan["id"][:12]],
                     ["arm", str(plan), "--live"], ["keep", str(plan)]):
            with self.subTest(argv=argv[:1]):
                self.assertEqual(cli.main(argv), 2)


if __name__ == "__main__":
    unittest.main()
