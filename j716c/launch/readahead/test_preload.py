"""Exercise the real one-shot entry point in a private directory."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

WORKER = Path(__file__).with_name("launch-readahead")


class PreloadTest(unittest.TestCase):
    def test_generator_keeps_stable_alias_for_same_library_only(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            traces = "/usr/lib/libbz2.so.1.0.8\n/usr/lib/libbz2.so.1\n/usr/lib/libpython3.14.so.1.0\n"
            if not all(Path(p).is_file() for p in traces.splitlines()):
                self.skipTest("local library fixtures absent")
            for app in ("chatgpt", "chromium", "foot", "claude", "nautilus"):
                (home / f"files-{app}.txt").write_text(traces)
            # Exercise the real CLI without scanning the desktop for running apps.
            code = ("import os, runpy, sys\nreal=os.listdir\n"
                    "os.listdir=lambda path: [] if path=='/proc' else real(path)\n"
                    "sys.argv.pop(0)\nrunpy.run_path(sys.argv[0], run_name='__main__')")
            subprocess.run([sys.executable, "-IS", "-c", code, WORKER.with_name("make-lists.py"),
                            folder, folder], check=True, timeout=5, capture_output=True)
            lines = (home / "10-chatgpt.list").read_text().splitlines()[1:]
            self.assertEqual(lines, ["/usr/lib/libbz2.so.1", "/usr/lib/libpython3.14.so.1.0"])

    def run_loader(self, *lines, fault=""):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "sample").write_bytes(b"x" * ((9 << 20) + 99))
            (home / "link").symlink_to("sample")
            (home / "alias").hardlink_to(home / "sample")
            (home / "empty").touch()
            os.mkfifo(home / "pipe")
            (home / "apps.list").write_text("\n".join(lines) + "\n")
            (home / "notes.txt").write_text("~/absent\n")
            command = [WORKER, folder]
            if fault:
                code = ("import os, runpy, sys\n" + fault +
                        "\nsys.argv.pop(0)\nrunpy.run_path(sys.argv[0], run_name='__main__')")
                command = [sys.executable, "-IS", "-c", code, *command]
            result = subprocess.run(command, env={**os.environ, "HOME": str(home)},
                                    check=True, timeout=5, text=True, capture_output=True)
            self.assertEqual(result.stderr, "")
            return result.stdout.strip()

    def test_duplicate_paths_aliases_and_special_files(self):
        self.assertEqual(self.run_loader("# note", "~/sample", "~/link", "~/alias", "~/sample",
                                         "~/empty", "~/pipe", "~/missing", "~/missing", ""),
                         "2 files, 9 MiB, 1 listed files not found, 0 incomplete reads")

    def test_unsupported_advice(self):
        row = self.run_loader("~/sample", fault="def reject(*args): raise OSError()\nos.posix_fadvise=reject")
        self.assertEqual(row, "1 files, 9 MiB, 0 listed files not found, 0 incomplete reads")

    def test_partial_transfer_then_fallback(self):
        row = self.run_loader("~/sample", fault="""
real = os.sendfile
def short(out, fd, offset, count):
    if offset: raise OSError()
    return real(out, fd, offset, min(count, 50000))
os.sendfile = short""")
        self.assertEqual(row, "1 files, 9 MiB, 0 listed files not found, 0 incomplete reads")

    def test_short_file_is_reported(self):
        row = self.run_loader("~/sample", fault="os.sendfile=lambda *args: 0")
        self.assertEqual(row, "1 files, 0 MiB, 0 listed files not found, 1 incomplete reads")


if __name__ == "__main__":
    unittest.main()
