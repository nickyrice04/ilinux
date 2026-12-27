import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import idle
import install
import timers


class Measurements(unittest.TestCase):
    def test_disjoint_and_repeated_deadlines(self):
        block = ("Timer List Version: v0.11\ncpu: 16\n"
                 "asahi_core3g176SharedENtB7_18RawHrTimerCallback3runB1d_ [aurora], S:01\n"
                 " # expires at 12345-12345 nsecs [in 125536 to 125536 nsecs]\n")
        sample = block * 2 + block.replace("12345", "23456") + block.replace("g176", "g166")
        self.assertEqual(timers.deadlines(sample),
                         {"reads": 4, "present": 3, "unique_deadlines": 2, "cpus": [16]})
        with self.assertRaises(ValueError):
            timers.deadlines(block.split(" # expires")[0])

    def test_engine_names(self):
        base = ["drm-client-id:\t123", "drm-engine-compute:\t7 ns"]
        old = base + ["drm-driver: aurora", "drm-engine-vertex: 8 ns", "drm-engine-fragment: 9 ns"]
        new = base + ["drm-driver: aurora-agx", "drm-engine-render: 9 ns",
                      "drm-curfreq-render: 338000000 Hz", "drm-engine-tiling: 8 ns"]
        self.assertEqual(idle.client_counters(new), (123, (8, 9, 7)))
        self.assertEqual(idle.client_counters(old), idle.client_counters(new))
        self.assertIsNone(idle.client_counters(base))
        with self.assertRaises(KeyError):
            idle.client_counters(new[:-1])
        for invalid in (new[:-1] + ["drm-engine-tiling: 8 us"], old + old):
            with self.assertRaises(ValueError):
                idle.client_counters(invalid)

    def test_interrupts_are_by_name_and_can_be_absent(self):
        rows = " CPU0 CPU1\n37: 410 8 AIC-FIQ 1 Level arch_timer\n" \
               "99: 25 1 AIC2 68336 Level 2302600000.mailbox-recv\n"
        self.assertEqual(idle.interrupts(rows),
                         {"arch_timer": 418, "2302600000.mailbox-recv": 26})
        self.assertEqual(idle.interrupts(" CPU0\n"), {})

    @staticmethod
    def sample(t):
        return dict(worker=dict(t=t, work=t * 100_000_000, runs=t * 520, wait=100),
                    switches=t * 510, irq={"arch_timer": t * 700},
                    freq={"policy12": {100: t * 70, 150: t * 30}},
                    clients={1: [0, 0, t * 5_000_000]}, ticks=[t, 0, 0, t * 99, 0, 0, 0, 0])

    def test_cached_counter_deltas(self):
        x = idle.summary(self.sample(10), self.sample(12))
        self.assertEqual(x["visible_engine_ms_per_s"]["compute"], 5)
        self.assertEqual(x["cpufreq"]["policy12"]["time_at_max_pct"], 30)
        self.assertEqual(x["one_cpu_pct"], 10)
        self.assertEqual(x["voluntary_per_s"], 510)
        self.assertEqual(x["interrupts_per_s"]["arch_timer"], 700)
        self.assertIsNone(x["gpu_busy_pct"])

    def test_counter_reset_and_changed_clients(self):
        start, end = self.sample(1), self.sample(2)
        end["clients"][1] = [0, 0, 0]
        self.assertIsNone(idle.summary(start, end)["visible_engine_ms_per_s"])
        end["clients"] = {}
        result = idle.summary(start, end)
        self.assertTrue(result["client_set_changed"])
        self.assertIsNone(result["visible_engine_ms_per_s"])


class Files(unittest.TestCase):
    def test_rollback_and_local_edits(self):
        with tempfile.TemporaryDirectory() as td:
            files = [tuple(Path(td) / f"{i}-{label}" for label in ("old", "new", "live"))
                     for i in range(2)]
            for old, new, live in files:
                new.write_bytes(b"new")
                old.write_bytes(b"old")
                live.write_bytes(b"old")
                live.chmod(0o755)
            with patch.object(install, "pairs", return_value=files):
                install.change("apply")
                install.change("check")
                self.assertEqual(files[0][2].stat().st_mode & 0o777, 0o755)
                install.change("undo")
                self.assertEqual(files[0][2].read_bytes(), b"old")
                write = install.put
                def fail_second(dest, expected, data):
                    if dest == files[1][2]:
                        raise OSError("test write failed")
                    write(dest, expected, data)
                with patch.object(install, "put", side_effect=fail_second):
                    with self.assertRaises(OSError):
                        install.change("apply")
                self.assertEqual([row[2].read_bytes() for row in files], [b"old", b"old"])
                files[1][2].write_bytes(b"edited")
                with self.assertRaises(ValueError):
                    install.change("apply")
                self.assertEqual(files[0][2].read_bytes(), b"old")
                self.assertEqual(files[1][2].read_bytes(), b"edited")


if __name__ == "__main__":
    unittest.main()
