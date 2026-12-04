#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests of storage_parity.py: python3 -m unittest benchmarks/test_storage_parity.py"""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("storage_parity", HERE / "storage_parity.py")
parity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parity)


def row(test, mb=0.0, iops=0.0, p50=None, **extra):
    data = {"bench": "storage", "test": test, "MB_per_s": mb, "IOPS": iops}
    if p50 is not None:
        data["lat_us_p50"] = p50
    data.update(extra)
    return data


class Set(unittest.TestCase):
    def test_the_set_is_the_methodology(self):
        self.assertEqual(parity.FILE_MIB, 8192)
        modes = [(mode, block, threads) for mode, block, threads, _ in parity.TESTS]
        self.assertEqual(modes[:3], [("seqwrite", 8192, 1), ("seqread", 8192, 1), ("seqread", 8192, 4)])
        self.assertEqual([t for m, b, t in modes if m == "randread"], [1, 8, 32])
        self.assertTrue(all(seconds == 5 for mode, _, _, seconds in parity.TESTS if mode not in ("seqwrite", "seqread")))
        self.assertEqual(parity.command("sb", Path("/x/f"), parity.TESTS[0]),
                         ["sb", "seqwrite", "/x/f", "-b", "8192", "-t", "1", "-m", "8192"])
        self.assertEqual(parity.command("sb", Path("/x/f"), parity.TESTS[3]),
                         ["sb", "randread", "/x/f", "-b", "4", "-t", "1", "-s", "5"])

    def test_runs_record_every_test_and_delete_the_file(self):
        def fake(words, **kwargs):
            if words[0] == "sb":
                mode = words[1]
                answer = row(mode, mb=1000.0, iops=100.0, p50=None if mode.startswith("seq") else 50.0)
                return subprocess.CompletedProcess(words, 0, json.dumps(answer) + "\n", "")
            return subprocess.CompletedProcess(words, 0, "", "")
        with tempfile.TemporaryDirectory() as base:
            out = Path(base) / "runs.jsonl"
            with patch("builtins.print"):
                parity.run_set("sb", Path(base) / "work", out, runs=2, execute=fake)
            rows = [json.loads(line) for line in out.read_text().splitlines()]
            self.assertEqual(len(rows), 2 * len(parity.TESTS))
            self.assertEqual({r["run"] for r in rows}, {1, 2})
            self.assertFalse((Path(base) / "work" / "storbench.dat").exists())


class Report(unittest.TestCase):
    def write(self, base, rows):
        path = Path(base) / "runs.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def test_medians_and_shares(self):
        name = parity.name
        rows = []
        for mb, iops, p50 in ((9000, 0, None), (10000, 0, None), (20000, 0, None)):
            rows.append(dict(row("seqread", mb=mb), name=name(parity.TESTS[1])))
        for iops, p50 in ((10000, 80.0), (12000, 70.0), (11000, 75.0)):
            rows.append(dict(row("randread", iops=iops, p50=p50), name=name(parity.TESTS[3])))
        with tempfile.TemporaryDirectory() as base:
            found = parity.medians(self.write(base, rows))
            self.assertEqual(found[name(parity.TESTS[1])], [10.0, "GB/s"])
            self.assertEqual(found[name(parity.TESTS[3])], [11000, "IOPS"])
            self.assertEqual(found[name(parity.TESTS[3]) + " p50"], [75.0, "us"])
            reference = Path(base) / "reference.json"
            reference.write_text(json.dumps({name(parity.TESTS[1]): [12.5, "GB/s"],
                                             name(parity.TESTS[3]) + " p50": [60.0, "us"]}))
            table = parity.compare(self.write(base, rows), reference)
            self.assertIn("80%", table.splitlines()[1])   # 10.0 of 12.5 GB/s
            self.assertIn("80%", table.splitlines()[2])   # 60 us on macOS against 75 us: lower is better
            self.assertEqual(len(table.splitlines()), 3)  # only tests the reference has

    def test_the_macos_reference_matches_its_runs(self):
        folder = HERE / "results/macos-2026-12-03-storage"
        self.assertEqual(parity.medians(folder / "runs.jsonl"), json.loads((folder / "reference.json").read_text()))
        rows = [json.loads(line) for line in (folder / "runs.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 3 * len(parity.TESTS))
        self.assertTrue(all(r["file_MiB"] == parity.FILE_MIB for r in rows))


class Durable(unittest.TestCase):
    """Synced writes with the same guarantee on both systems (Linux fdatasync, macOS F_FULLFSYNC)."""

    def fake(self, words, **kwargs):
        if words[0] == "sb":
            mode = words[1]
            answer = row(mode, mb=1000.0, iops=100.0, p50=None if mode.startswith("seq") else 50.0)
            return subprocess.CompletedProcess(words, 0, json.dumps(answer) + "\n", "")
        return subprocess.CompletedProcess(words, 0, "", "")

    def test_only_macos_runs_the_durable_set(self):
        with tempfile.TemporaryDirectory() as base:
            with patch.object(parity.platform, "system", return_value="Linux"):
                with self.assertRaises(SystemExit):
                    parity.run_set("sb", Path(base) / "work", Path(base) / "linux.jsonl", durable=True,
                                   execute=self.fake)
            self.assertFalse((Path(base) / "linux.jsonl").exists())
            out = Path(base) / "runs.jsonl"
            with patch.object(parity.platform, "system", return_value="Darwin"), patch("builtins.print"):
                parity.run_set("sb", Path(base) / "work", out, runs=2, durable=True, execute=self.fake)
            rows = [json.loads(line) for line in out.read_text().splitlines()]
            # The set's 8 GiB file is written first, then fsync and F_FULLFSYNC writes at 1 and 4 threads.
            self.assertEqual([r["name"] for r in rows if r["run"] == 1],
                             ["storage seqwrite 8192 KiB 1t", "storage syncwrite 4 KiB 1t", "storage syncwrite 4 KiB 4t",
                              "storage fullsyncwrite 4 KiB 1t", "storage fullsyncwrite 4 KiB 4t"])
            self.assertEqual(len(rows), 10)

    def test_durable_rows_compare_linux_fdatasync_with_macos_full_fsync(self):
        rows = []
        for iops, p50 in ((160, 6100.0), (166, 6000.0), (170, 5900.0)):
            rows.append(dict(row("syncwrite", iops=iops, p50=p50), name="storage syncwrite 4 KiB 1t"))
        with tempfile.TemporaryDirectory() as base:
            results = Path(base) / "runs.jsonl"
            results.write_text("".join(json.dumps(r) + "\n" for r in rows))
            reference = Path(base) / "reference.json"
            reference.write_text(json.dumps({"storage syncwrite 4 KiB 1t": [7544, "IOPS"],
                                             "storage fullsyncwrite 4 KiB 1t": [332, "IOPS"],
                                             "storage fullsyncwrite 4 KiB 1t p50": [3000.0, "us"]}))
            lines = parity.compare(results, reference).splitlines()
            self.assertIn("2%", lines[1])  # syncwrite against macOS fsync: unequal guarantees
            durable = [line for line in lines if line.startswith("durable write")]
            self.assertEqual(len(durable), 2)
            self.assertIn("50%", durable[0])  # 166 of 332 IOPS
            self.assertIn("50%", durable[1])  # 3000 us on macOS against 6000 us
            self.assertIn("F_FULLFSYNC", lines[-2])
            # Without durable values in the reference the table has no durable rows.
            reference.write_text(json.dumps({"storage syncwrite 4 KiB 1t": [7544, "IOPS"]}))
            self.assertNotIn("durable", parity.compare(results, reference))

    @unittest.skipUnless(shutil.which("cc"), "no C compiler")
    def test_storbench_knows_the_modes(self):
        with tempfile.TemporaryDirectory() as base:
            binary = Path(base) / "storbench"
            subprocess.run(["cc", "-O2", "-pthread", str(HERE / "src/storbench.c"), "-o", str(binary)], check=True,
                           capture_output=True, timeout=120)
            unknown = subprocess.run([str(binary), "fullsync", str(Path(base) / "f")], capture_output=True, text=True)
            self.assertEqual(unknown.returncode, 2)  # an old or mistyped mode no longer runs as a read
            data = Path(base) / "f"
            subprocess.run([str(binary), "seqwrite", str(data), "-m", "4", "-b", "1024"], check=True,
                           capture_output=True, timeout=60)
            reply = subprocess.run([str(binary), "fullsyncwrite", str(data), "-b", "4", "-s", "0.2"], check=True,
                                   capture_output=True, text=True, timeout=60)
            answer = json.loads(reply.stdout)
            self.assertEqual(answer["test"], "fullsyncwrite")
            self.assertGreater(answer["IOPS"], 0)


if __name__ == "__main__":
    unittest.main()
