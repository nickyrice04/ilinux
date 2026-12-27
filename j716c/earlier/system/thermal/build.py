"""Derive the candidates from the installed manager. Reads one file, installs nothing.

    build.py            check fan-listing.patch and fan-cache.patch against the pinned source
    build.py --write    regenerate both patches
"""
import difflib
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = Path("/usr/local/lib/eyelinux-thermal-light.py")
PIN = "4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae"

FANS = '''def fans():
    found = []
    for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        for path in sorted(hw.glob("fan*_input")):
            value = read(path)
            if value is not None and value.lstrip("-").isdigit():
                found.append(int(value))
    return found
'''

# Recommended: the same listing every cycle, without pathlib's per-entry objects and regex.
LISTING = '''def listed(folder, start, end=""):
    """Sorted names in a sysfs folder, as Path.glob(start + "*" + end) finds them. No cache."""
    try:
        return sorted(n for n in os.listdir(folder) if n.startswith(start) and n.endswith(end))
    except OSError:
        return []


def fans():
    found = []
    for hw in listed("/sys/class/hwmon", "hwmon"):
        for name in listed(f"/sys/class/hwmon/{hw}", "fan", "_input"):
            value = read(f"/sys/class/hwmon/{hw}/{name}")
            if value is not None and value.lstrip("-").isdigit():
                found.append(int(value))
    return found
'''

# Alternative: remember the paths while the set of hwmon devices is unchanged. The class link of a
# new device appears before its files, so a listing is kept only once power/ exists (added last).
CACHE = '''class FanInputs:
    """fan*_input paths, listed again whenever the set of hwmon devices changes.

    Fan files are created only while a device registers, and sysfs never reuses its inode
    number. Its power folder comes after them, so a device still being added is not kept.
    """

    def __init__(self):
        self.key, self.paths = None, []

    def get(self):
        try:
            with os.scandir("/sys/class/hwmon") as entries:
                key = sorted((e.name, e.inode()) for e in entries)
        except OSError:
            key = None
        if not key or key != self.key:
            whole = key and all(os.path.isdir(f"/sys/class/hwmon/{name}/power") for name, _ in key)
            self.paths = [path for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*"))
                          for path in sorted(hw.glob("fan*_input"))]
            self.key = key if whole else None
        return self.paths


fan_inputs = FanInputs()


def fans():
    found = []
    for path in fan_inputs.get():
        value = read(path)
        if value is not None and value.lstrip("-").isdigit():
            found.append(int(value))
    return found
'''

READ = '''def read(path, default=None):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default
'''

# Add-on measured separately: one unbuffered descriptor per read, still opened fresh each time.
RAW = '''def read(path, default=None):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        try:
            data = b""
            while part := os.read(fd, 65536):
                data += part
        finally:
            os.close(fd)
    except OSError:
        return default
    return data.decode().strip()
'''


def swap(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError("the pinned source does not contain this block exactly once")
    return source.replace(old, new)


def base():
    data = BASE.read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise RuntimeError("the installed manager is not the reviewed file")
    return data.decode()


def variants():
    source = base()
    out = {"base": source,
           "listing": swap(source, FANS, LISTING),
           "cache": swap(source, FANS, CACHE)}
    out["listing+raw"] = swap(out["listing"], READ, RAW)
    out["cache+raw"] = swap(out["cache"], READ, RAW)
    for text in out.values():
        compile(text, "<candidate>", "exec")
    return out


def patch(name, sources):
    return "".join(difflib.unified_diff(
        sources["base"].splitlines(True), sources[name].splitlines(True),
        "a/eyelinux-thermal-light.py", "b/eyelinux-thermal-light.py"))


FILES = {"listing": HERE / "fan-listing.patch", "cache": HERE / "fan-cache.patch"}

if __name__ == "__main__":
    sources = variants()
    for name, path in FILES.items():
        text = patch(name, sources)
        if sys.argv[1:] == ["--write"]:
            path.write_text(text)
        if path.read_text() != text:
            raise SystemExit(f"{path.name} does not match its source")
        print(path.name, hashlib.sha256(sources[name].encode()).hexdigest())
