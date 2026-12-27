"""Check the local installation and compare live policy with the measured setup.

Run as the desktop user. The checks have no network, installation or load-test step.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CHECKS = {
    "CPU services": ("../adaptive/verify.py",),
    "Build cache": ("tools/deliver.py", "verify", "cache"),
    "Native tools": ("tools/development.py", "verify"),
    "Background launcher": ("tools/helper.py", "verify", "background"),
    "Linux x86 launcher": ("tools/deliver.py", "verify", "box"),
}
COMMANDS = ("eyelinux-cpu", "cmake", "ctest", "cpack", "ninja", "ccache",
            "eyelinux-background", "eyelinux-x64")


def run(argv):
    return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, check=True, timeout=40).stdout.strip()


def session_weight(name):
    systemd = "/usr/bin/systemctl"
    path = run([systemd, "--user", "show", "--property=ControlGroup", "--value", name])
    if not path.startswith("/user.slice/") or not path.endswith("/" + name) or ".." in path:
        raise ValueError("unexpected slice")
    return int((Path("/sys/fs/cgroup" + path) / "cpu.weight").read_text())


def profile(info):
    expected = {
        "selection": "adaptive", "timing": "short", "wake": True,
        "single_mhz": 3696, "balanced": True, "animations": "false"
    }
    differences = [key for key, value in expected.items() if info[key] != value]
    if info["display"][3] != 120:
        differences.append("refresh rate")
    return differences


def check():
    if os.getuid() != os.geteuid() or os.getuid() != 1000:
        raise SystemExit("Run from the owner's normal desktop session.")
    failures, differences = [], []
    info = None
    for name, (script, *args) in CHECKS.items():
        try:
            result = run(["/usr/bin/python3", "-I", "-B", ROOT / script, *args])
            if script == "../adaptive/verify.py":
                record = json.loads(result)
                differences.extend(profile(record))
                info = {k: record[k] for k in ("power", "selection", "state", "timing",
                        "wake", "balanced", "single_mhz", "limits", "minima", "temperature")}
                info["restarts"] = {k: int(v["NRestarts"]) for k, v in record["services"].items()}
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError,
                TypeError) as error:
            failures.append(f"{name} ({type(error).__name__}). Recheck {script} {' '.join(args)}".rstrip())

    for command in COMMANDS:
        if shutil.which(command) != str(Path.home() / ".local/bin" / command):
            differences.append("PATH lookup for " + command)
    if os.path.lexists(Path.home() / ".local/share/eyelinux/box64-d58d619"):
        failures.append("The Box64 package that failed the arithmetic check is present")
    weights = {}
    for name in ("app.slice", "session.slice"):
        try:
            weights[name] = session_weight(name)
            if weights[name] != 100:
                differences.append(name + " CPU weight")
        except (OSError, ValueError, subprocess.SubprocessError):
            failures.append("Cannot verify " + name)
    return dict(checks=list(CHECKS), failures=failures, differences=differences,
                services=info, weights=weights)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = check()
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        record = result["services"]
        if record:
            print(record["power"], record["selection"], record["state"], sep=" · ")
            print("Current ceilings in MHz", *[v // 1000 for v in record["limits"]])
            print("Current minima in MHz", *[v // 1000 for v in record["minima"]])
            print("Temperature", record["temperature"], "°C")
            for name, count in record["restarts"].items():
                print(name, "running and enabled · restarts", count)
        for name, value in result["weights"].items():
            print(name, "CPU weight", value)
        if not result["failures"]:
            print("Installed files and service checks passed.")
        for item in result["failures"]:
            print("Check failed ·", item)
        for item in result["differences"]:
            print("Different from the trial setup ·", item)
    return 1 if result["failures"] else 2 if result["differences"] else 0


if __name__ == "__main__":
    sys.exit(main())
