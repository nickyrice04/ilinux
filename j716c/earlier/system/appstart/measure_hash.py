#!/usr/bin/python3 -IB
"""Cost per MiB of a full check and cost of one record lookup, on a generated 8 MiB file in the page cache.

Sizes of the installed programs come from stat. Their contents are not read.
"""
import hashlib, json, os, statistics, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verified as unit
unit.SETTLED = 0
os.umask(0o077)
with tempfile.TemporaryDirectory(dir=HERE) as temp:
    path, run = Path(temp) / "file", Path(temp) / "run"
    run.mkdir()
    data = os.urandom((8 << 20) - 4096)
    path.write_bytes(data)
    pin, mib = hashlib.sha256(data).hexdigest(), len(data) / (1 << 20)
    full, hit = [], []
    fd = os.open(path, os.O_RDONLY)
    unit.verified(fd, path, pin, str(run))
    for _ in range(60):
        start = time.perf_counter()
        with open(path, "rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == pin
        full.append(1e3 * (time.perf_counter() - start) / mib)
        start = time.perf_counter()
        assert unit.verified(fd, path, pin, str(run))
        hit.append(1e3 * (time.perf_counter() - start))
    os.close(fd)
rate, low, high = statistics.median(full), *statistics.quantiles(full, n=10)[::8]
share = Path.home() / ".local/share/eyelinux"
blender = (share / "parity-blender-5.2.3/usr/bin/blender").stat().st_size
godot = (share / "parity-godot-4.6.3/godot").stat().st_size
kit = share / "godot-dotnet-4.6.3-sdk-10.0.405"
managed = sum(p.stat().st_size for p in (kit / "editor/Godot_v4.6.3-stable_mono_linux.arm64",
              kit / "sdk/sdk/10.0.405/dotnet.dll", kit / "sdk/shared/Microsoft.NETCore.App/10.0.16/libcoreclr.so",
              kit / "editor/GodotSharp/Tools/nupkgs/GodotSharp.4.6.3.nupkg"))
routes = {"Blender": blender, "Blender Vulkan button (hashed twice)": 2 * blender, "Godot": godot, "Godot C# (files over 1 MiB)": managed}
print(json.dumps(dict(cpus=sorted(os.sched_getaffinity(0)), hash_ms_per_mib=round(rate, 4), hash_p10_p90=[round(low, 4), round(high, 4)],
    record_hit_ms=round(statistics.median(hit), 4), projected_ms={k: dict(bytes=v, ms=round(rate * v / (1 << 20), 1)) for k, v in routes.items()}), indent=1))
