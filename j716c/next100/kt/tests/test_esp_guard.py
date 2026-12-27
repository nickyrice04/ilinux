"""ESP guard tests: fat.hazards / free_hazards on deliberately damaged FAT images (fail closed), the engine's
preflight and guards (refuse before changing anything; never treat an inconsistent marker as disarmed), and
the vfat order of Volume.write_atomic, remove and rmdir that research/vfat-rehearsal.md rehearsed on Linux
(scenarios SJ, SK and SL: no hazardous state in any prefix or reorder cut).
Run with the other tests: python3 -I -B -m unittest discover -s tests -p 'test_*.py'   (from summit/kernel)
"""
from __future__ import annotations

import errno
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from ktrial import bootchain as bc, engine as E, fat, volume as V  # noqa: E402
from ktrial.common import Refused  # noqa: E402

sys.path.insert(0, str(HERE / "tests"))
import fatwriter as FW  # noqa: E402
from test_ktrial import TMP, World  # noqa: E402

ARMED = b"armed\naurora/stage2-eye84.bin\n"
TMP_SUFFIX = E.TMP


def entry(w: FW.Writer, path: str):
    return w._find(w._dir_of(path), path.split("/")[-1])


def cluster_of(w: FW.Writer, path: str) -> int:
    _, e = entry(w, path)
    return (struct.unpack_from("<H", e, 20)[0] << 16) | struct.unpack_from("<H", e, 26)[0]


def patch_entry(w: FW.Writer, path: str, *, cluster: int | None = None, size: int | None = None) -> None:
    off, e = entry(w, path)
    e = bytearray(e)
    if cluster is not None:
        struct.pack_into("<H", e, 20, cluster >> 16)
        struct.pack_into("<H", e, 26, cluster & 0xFFFF)
    if size is not None:
        struct.pack_into("<I", e, 28, size)
    w._w(off, bytes(e))


def alias(w: FW.Writer, path: str, first: int, size: int, attr: int = 0x20) -> None:
    """Another directory entry for clusters something else already owns (a cross-link, a loop, an alias)."""
    w._link(w._dir_of(path), path.split("/")[-1], attr, first, size, False)


class Images:
    def setUp(self):
        TMP.mkdir(parents=True, exist_ok=True)
        td = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.n = 0

    def esp(self, *, fat16: bool = False) -> tuple[Path, FW.Writer]:
        """A small ESP: the armed marker, the default Stage 2 and an eye84 slot."""
        self.n += 1
        args = ("-F", "16", "-S", "512", "-s", "4") if fat16 else ("-F", "32", "-S", "512", "-s", "1")
        img = FW.mkfs(self.dir / f"esp{self.n}.img", 32 if fat16 else 48, *args)
        w = FW.Writer(img)
        w.write_file("aura-try", ARMED, nt_lower=True)
        w.write_file("aurora/stage2.bin", b"S" * 3000)
        w.write_file("aurora/eye84/Image.gz", b"K" * 5000)
        return img, w

    def problems(self, img: Path, paths, must_exist: bool = False) -> list[str]:
        f = fat.open_device(str(img))
        try:
            return fat.hazards(f, list(paths), must_exist=must_exist)
        finally:
            f.close()


PATHS = ["aura-try", "aura-try" + TMP_SUFFIX, "aurora/stage2.bin", "aurora/eye84/Image.gz", "aurora/eye84"]


class HazardTests(Images, unittest.TestCase):
    def assertRefused(self, problems: list[str], *needles: str) -> None:
        self.assertTrue(problems, "expected a refusal")
        text = " | ".join(problems)
        for n in needles:
            self.assertIn(n, text)

    def test_consistent_volume_passes(self):
        for fat16 in (False, True):
            with self.subTest(fat16=fat16):
                img, w = self.esp(fat16=fat16)
                w.close()
                self.assertEqual(self.problems(img, PATHS), [])
                f = fat.open_device(str(img))
                self.addCleanup(f.close)
                self.assertEqual(fat.free_hazards(f, "aura-try"), [])
                self.assertEqual(fat.free_hazards(f, "aurora/eye84"), [])

    def test_present_paths_only_unless_they_must_exist(self):
        img, w = self.esp()
        w.close()
        self.assertEqual(self.problems(img, ["aura-try" + TMP_SUFFIX]), [])
        self.assertRefused(self.problems(img, ["aura-try" + TMP_SUFFIX], must_exist=True), "not found on the raw ESP")

    def test_cross_link_with_another_file(self):
        for fat16 in (False, True):
            with self.subTest(fat16=fat16):
                img, w = self.esp(fat16=fat16)
                alias(w, "aura-try" + TMP_SUFFIX, cluster_of(w, "aura-try"), len(ARMED))
                w.close()
                self.assertRefused(self.problems(img, ["aura-try"]), "of aura-try is also used by aura-try.ktrial-tmp")
                # the temporary is just as unsafe to free; the marker is named, never taken as disarmed
                self.assertRefused(self.problems(img, ["aura-try" + TMP_SUFFIX]), "aura-try")

    def test_chain_shared_with_the_root_directory(self):
        img, w = self.esp()
        patch_entry(w, "aura-try", cluster=w.root)
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "also used by the root directory")

    def test_chain_shared_with_a_directory(self):
        img, w = self.esp()
        patch_entry(w, "aura-try", cluster=cluster_of(w, "aurora/eye84"))
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "also used by aurora/eye84")

    def test_identical_duplicate_entries_are_ambiguous(self):
        img, w = self.esp()
        _, raw = entry(w, "aura-try")
        w._add(w.root, [raw])                     # byte-identical second entry: equal as dataclasses
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "2 entries match", "ambiguous")

    def test_identical_entry_elsewhere_is_a_cross_link(self):
        img, w = self.esp()
        _, raw = entry(w, "aura-try")
        w._add(cluster_of(w, "aurora"), [raw])   # equal as a dataclass, different slot
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "of aura-try is also used by aurora/aura-try")

    def test_second_name_on_the_same_clusters(self):
        img, w = self.esp()
        alias(w, "copy", cluster_of(w, "aura-try"), len(ARMED))
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "also used by copy")

    def test_malformed_directory_graphs(self):
        cases = {
            "loop to the root": lambda w: alias(w, "aurora/up", w.root, 0, attr=0x10),
            "loop to an ancestor": lambda w: alias(w, "aurora/eye84/up", cluster_of(w, "aurora"), 0, attr=0x10),
            "two names for one folder": lambda w: alias(w, "efi2", cluster_of(w, "aurora"), 0, attr=0x10),
            "folder without a cluster": lambda w: alias(w, "empty-dir", 0, 0, attr=0x10),
            "folder outside the data area": lambda w: alias(w, "far-dir", w.clusters + 50, 0, attr=0x10),
        }
        needles = {"loop to the root": "reached twice", "loop to an ancestor": "reached twice",
                   "two names for one folder": "reached twice", "folder without a cluster": "without a cluster",
                   "folder outside the data area": "outside the data area"}
        for name, damage in cases.items():
            with self.subTest(case=name):
                img, w = self.esp()
                damage(w)
                w.close()
                self.assertRefused(self.problems(img, ["aura-try"]), needles[name])

    def test_nesting_deeper_than_the_limit(self):
        img, w = self.esp()
        w.write_file("/".join(["d"] * (fat.MAX_DEPTH + 1)) + "/f", b"x")
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "nest deeper")

    def test_broken_chains_of_the_target(self):
        cases = {"free": 0, "bad": 0x0FFFFFF7, "out of range": None, "loop": "self"}
        for name, value in cases.items():
            with self.subTest(entry=name):
                img, w = self.esp()
                c = cluster_of(w, "aura-try")
                w.set(c, c if value == "self" else w.clusters + 10 if value is None else value)
                w.close()
                self.assertRefused(self.problems(img, ["aura-try"]), "aura-try: its cluster chain is broken")

    def test_first_cluster_outside_the_data_area(self):
        img, w = self.esp()
        patch_entry(w, "aura-try", cluster=w.clusters + 100)
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "outside the data area")

    def test_damage_elsewhere_fails_closed(self):
        img, w = self.esp()
        w.set(cluster_of(w, "aurora/stage2.bin"), 0)      # an unrelated file's chain reaches a free cluster
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "aurora/stage2.bin: its cluster chain is broken")
        img, w = self.esp()
        alias(w, "aurora/other", cluster_of(w, "aurora/stage2.bin"), 3000)
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "is used by both")

    def test_truncated_chain_and_size_without_cluster(self):
        img, w = self.esp()
        patch_entry(w, "aura-try", size=5000)                  # one 512-byte cluster for 5000 bytes
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), "shorter than its 5000 bytes")
        img, w = self.esp()
        patch_entry(w, "aura-try", cluster=0)
        w.close()
        self.assertRefused(self.problems(img, ["aura-try"]), f"{len(ARMED)} bytes but no cluster")

    def test_marker_in_a_free_cluster_is_never_disarmed(self):
        """The state behind 25 trial starts in the coordinator's replay: Aura reads the armed bytes from the
        cluster even though the FAT marks it free. ktrial.fat refuses to read it, and the check refuses too."""
        img, w = self.esp()
        w.set(cluster_of(w, "aura-try"), 0)
        w.close()
        f = fat.open_device(str(img))
        self.addCleanup(f.close)
        with self.assertRaises(Refused):
            f.read_file(f.lookup("aura-try"))
        raw = img.read_bytes()
        self.assertIn(ARMED, raw)                         # the bytes Aura reads are still there
        self.assertRefused(fat.hazards(f, ["aura-try"]), "broken")

    # ---------------------------------------------------------------------------- unreliable reads
    def flaky(self, img: Path, hook) -> fat.Fat:
        fd = os.open(img, os.O_RDONLY | os.O_CLOEXEC)
        self.addCleanup(os.close, fd)
        return fat.Fat(lambda off, n: hook(off, n, os.pread(fd, n, off)), os.lseek(fd, 0, os.SEEK_END))

    def test_io_error_fails_closed(self):
        img, w = self.esp()
        w.close()
        on = {"fail": False}

        def hook(off, n, data):
            if on["fail"] and off >= 512:
                raise OSError(errno.EIO, "Input/output error")
            return data
        f = self.flaky(img, hook)
        on["fail"] = True
        self.assertRefused(fat.hazards(f, ["aura-try"]), "could not be read")

    def test_short_read_fails_closed(self):
        img, w = self.esp()
        w.close()
        on = {"short": False}
        f = self.flaky(img, lambda off, n, data: data[:-1] if on["short"] and n > 4 else data)
        on["short"] = True
        self.assertRefused(fat.hazards(f, ["aura-try"]), "short read")

    def test_changing_volume_fails_closed(self):
        img, w = self.esp()
        w.close()
        probe = fat.open_device(str(img))
        root = probe.cluster_offset(probe.root_cluster)
        probe.close()
        seen = {"n": 0}

        def hook(off, n, data):
            if off == root:
                seen["n"] += 1
                if seen["n"] > 2:          # someone writes the root directory while we check
                    data = data[:200] + bytes([data[200] ^ 0x01]) + data[201:]
            return data
        self.assertRefused(fat.hazards(self.flaky(img, hook), ["aura-try"]), "changed while it was checked")


class EngineGuardTests(Images, unittest.TestCase):
    """The live guards, driven through a sandbox with a raw-ESP image standing in for /dev/nvme0n1p3."""

    def raw_of(self, img: Path):
        return lambda: (fat.open_device(str(img)), 0)

    def cross_linked(self) -> Path:
        img, w = self.esp()
        alias(w, "aura-try" + TMP_SUFFIX, cluster_of(w, "aura-try"), len(ARMED))
        w.close()
        return img

    def state(self, w: World) -> tuple[dict, dict]:
        return V.snapshot(w.dir / "sb/efi"), V.snapshot(w.dir / "sb/root")

    def test_every_operation_refuses_before_changing_anything(self):
        img = self.cross_linked()
        for op, setup in (("install", []), ("arm", ["install"]), ("disarm", ["install", "arm"]),
                          ("rollback", ["install", "arm"]), ("rollback", ["install"])):
            with self.subTest(op=op, setup=setup):
                w = World(self)
                for step in setup:
                    getattr(w.eng, step)()
                w.eng.raw_esp = self.raw_of(img)
                before = self.state(w)
                with self.assertRaises(Refused) as cm:
                    getattr(w.eng, op)()
                msg = str(cm.exception)
                self.assertIn(f"{op} refused before changing anything", msg)
                self.assertIn("possibly armed", msg)
                self.assertIn("fsck.fat", msg)
                self.assertEqual(self.state(w), before)

    def test_unreadable_raw_esp_fails_closed(self):
        w = World(self)

        def broken():
            raise OSError(errno.EIO, "Input/output error")
        w.eng.raw_esp = broken
        before = self.state(w)
        with self.assertRaises(Refused) as cm:
            w.eng.install()
        self.assertIn("the raw ESP cannot be read", str(cm.exception))
        self.assertEqual(self.state(w), before)

    def mirror(self, w: World):
        """A raw ESP that is a fresh image of the sandbox's EFI folder at each call (marker 4 KiB aligned)."""
        def raw():
            self.n += 1
            img = FW.mkfs(self.dir / f"mirror{self.n}.img", 48, "-F", "32", "-S", "512", "-s", "1")
            FW.image_tree(w.dir / "sb/efi", img, placement={bc.MARKER: lambda off: off % 4096 == 0})
            f = fat.open_device(str(img))
            img.unlink()
            return f, 0
        return raw

    def test_full_cycle_with_every_guard_on(self):
        w = World(self)
        efi0, root0 = w.efi(), w.root()
        w.eng.raw_esp = self.mirror(w)
        self.assertEqual(w.eng.install(), "staged")
        self.assertEqual(w.eng.arm(), "armed")          # includes arm's own raw verification
        self.assertEqual(w.eng.disarm(), "staged")
        self.assertEqual(w.eng.arm(), "armed")
        self.assertEqual(w.eng.rollback(), "clean")     # guarded payload removals and slot rmdir
        self.assertEqual(w.efi(), efi0)
        self.assertEqual(w.root(), root0)

    def test_arm_never_claims_a_restore_it_could_not_do(self):
        """Raw verification after the marker write fails and the marker cannot be freed safely: arm must say
        the marker may still be armed, not that it was restored."""
        good, wr = self.esp()
        wr.close()
        bad = self.cross_linked()
        w = World(self)
        armed = w.plan["marker"]["armed"].encode()

        def raw():                    # consistent until our marker is written, damaged afterwards
            return fat.open_device(str(bad if w.sys.efi.read(bc.MARKER) == armed else good)), 0
        w.eng.install()
        w.eng.raw_esp = raw
        with self.assertRaises(Refused) as cm:
            w.eng.arm()
        msg = str(cm.exception)
        self.assertIn("could not be restored safely, so it may still be armed", msg)
        self.assertNotIn("the marker was restored", msg)
        self.assertEqual(w.sys.efi.read(bc.MARKER), armed)


class Recorder:
    """Stands in for `os` inside ktrial.volume and logs the calls that order vfat's writes."""

    def __init__(self):
        self.log: list[tuple] = []
        self.fds: dict[int, tuple[str, str]] = {}

    def __getattr__(self, name):
        return getattr(os, name)

    def open(self, path, flags, mode=0o777, **kw):
        fd = os.open(path, flags, mode, **kw)
        kind = ("create" if flags & os.O_CREAT else "hold" if flags & os.O_NONBLOCK else
                "dir" if flags & os.O_DIRECTORY else "file")
        self.fds[fd] = (kind, Path(path).name)
        if kind == "hold":
            self.log.append(("hold", Path(path).name))
        return fd

    def fsync(self, fd):
        self.log.append(("fsync", self.fds[fd][1]))
        return os.fsync(fd)

    def close(self, fd):
        kind, name = self.fds.pop(fd)
        if kind == "hold":
            self.log.append(("release", name))
        return os.close(fd)

    def rename(self, a, b):
        self.log.append(("rename", Path(a).name, Path(b).name))
        return os.rename(a, b)

    def unlink(self, p):
        self.log.append(("unlink", Path(p).name))
        return os.unlink(p)

    def rmdir(self, p):
        self.log.append(("rmdir", Path(p).name))
        return os.rmdir(p)


class VfatOrderTests(unittest.TestCase):
    """The exact order of syscalls that SJ, SK and SL rehearsed (research/vfat-rehearsal.md sections 8, 9)."""

    def setUp(self):
        TMP.mkdir(parents=True, exist_ok=True)
        td = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(td.cleanup)
        self.base = Path(td.name) / "efi"
        (self.base / "aurora").mkdir(parents=True)
        self.vol = V.Volume(self.base, "efi", casefold=True)

    def run_logged(self, fn) -> list[tuple]:
        rec = Recorder()
        with mock.patch.object(V, "os", rec):
            fn()
        return rec.log

    def test_replace_holds_the_old_file_and_syncs_directory_before_file(self):
        (self.base / "aura-try").write_bytes(b"spent\naurora/stage2-eye79.bin\n")
        log = self.run_logged(lambda: self.vol.write_atomic("aura-try", ARMED, tmp_suffix=TMP_SUFFIX))
        tmp = "aura-try" + TMP_SUFFIX
        self.assertEqual(log, [
            ("fsync", "efi"),              # P8: the new clusters' FAT entries before any entry points at them
            ("fsync", tmp),
            ("hold", "aura-try"),          # P5: the replaced marker's clusters stay allocated until released
            ("rename", tmp, "aura-try"),
            ("fsync", "efi"),              # the removed temporary slots first ...
            ("fsync", "aura-try"),         # ... then the marker's entry
            ("release", "aura-try"),
            ("fsync", "aura-try"),         # the old clusters' free reaches the disk last
        ])
        self.assertEqual((self.base / "aura-try").read_bytes(), ARMED)

    def test_new_file_order(self):
        log = self.run_logged(lambda: self.vol.write_atomic("aurora/new.bin", b"x" * 100, tmp_suffix=TMP_SUFFIX))
        tmp = "new.bin" + TMP_SUFFIX
        self.assertEqual(log, [("fsync", "aurora"), ("fsync", tmp), ("rename", tmp, "new.bin"),
                               ("fsync", "aurora"), ("fsync", "new.bin"), ("fsync", "new.bin")])

    def test_remove_frees_only_after_the_entry_is_gone(self):
        (self.base / "aura-try.ktrial-tmp").write_bytes(ARMED)
        log = self.run_logged(lambda: self.vol.remove("aura-try.ktrial-tmp"))
        self.assertEqual(log, [("hold", "aura-try.ktrial-tmp"), ("unlink", "aura-try.ktrial-tmp"),
                               ("fsync", "efi"), ("release", "aura-try.ktrial-tmp"), ("fsync", "efi")])

    def test_rmdir_frees_only_after_the_entry_is_gone(self):
        (self.base / "aurora/eye84").mkdir()
        log = self.run_logged(lambda: self.vol.rmdir("aurora/eye84"))
        self.assertEqual(log, [("hold", "eye84"), ("rmdir", "eye84"), ("fsync", "aurora"),
                               ("release", "eye84"), ("fsync", "aurora")])

    def test_only_live_volumes_sync_the_host(self):
        from ktrial import system as S
        with mock.patch.object(V.os, "sync") as sync:
            sandbox = S.sandbox(self.base / "sb")
            sandbox.root.sync_all()
            sandbox.efi.sync_all()
            self.assertEqual(sync.call_count, 0)
            V.Volume(self.base, "root").sync_all()     # the live default, as system.live() builds it
            self.assertEqual(sync.call_count, 1)


if __name__ == "__main__":
    unittest.main()
