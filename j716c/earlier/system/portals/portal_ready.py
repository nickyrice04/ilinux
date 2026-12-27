#!/usr/bin/python3 -IB
"""Say whether screen sharing and file dialogs have the pieces they need.

Reads package files and three small settings files. It never contacts the portal,
the session bus, the compositor, PipeWire or a browser, and it changes nothing.
YES means the installed pieces fit together. It does not prove that a share works.
"""
import argparse
import configparser
import json
import os
from pathlib import Path
import re
import sys

IMPL = "org.freedesktop.impl.portal."
CAST, FILES = IMPL + "ScreenCast", IMPL + "FileChooser"
XDPH = "hyprland"
LIMIT = 256 << 10


class Portals:
    """Backend selection as in xdg-desktop-portal 1.22.1, xdp-portal-config.c."""

    def __init__(self, root, home, desktop):
        self.root, self.home = root, home
        names = desktop.split(":") if desktop else []
        self.desktops = [n.lower() for n in names if re.fullmatch(r"[A-Za-z0-9_-]+", n)]
        sub = "xdg-desktop-portal"
        data = [home / ".local/share", self.at("/usr/local/share"), self.at("/usr/share")]
        config = [home / ".config", self.at("/etc/xdg"), self.at("/etc")]
        self.backends = {}
        for base in data:
            for path in sorted((base / sub / "portals").glob("*.portal")):
                keys = section(path, "portal")
                if path.stem not in self.backends and keys.get("DBusName") and keys.get("Interfaces"):
                    self.backends[path.stem] = keys
        self.configs = []
        for base in config + data:
            for name in [d + "-portals.conf" for d in self.desktops] + ["portals.conf"]:
                if preferred := section(base / sub / name, "preferred"):
                    self.configs.append(preferred)
                    break

    def at(self, path):
        return self.root / str(path).lstrip("/")

    def offers(self, name, interface):
        return interface in items(self.backends.get(name, {}).get("Interfaces", ""))

    def find(self, interface):
        """Return the backend name, or None if nothing would answer."""
        ordered = sorted(self.backends, key=lambda n: (not self.used_in(n), n))
        for config in self.configs:
            if "none" in items(config.get(interface, config.get("default", ""))):
                return None
            for key in (interface, "default"):
                for name in items(config.get(key, "")):
                    for choice in ordered if name == "*" else [name]:
                        if self.offers(choice, interface):
                            return choice
        for name in ordered:
            if self.used_in(name) and self.offers(name, interface):
                return name
        return "gtk" if self.offers("gtk", interface) else None

    def used_in(self, name):
        used = [u.lower() for u in items(self.backends[name].get("UseIn", ""))]
        return any(d in used for d in self.desktops)

    def pinned(self, interface):
        return any(interface in config for config in self.configs)

    def missing(self, bus):
        """List what is absent from the files that would start this bus name."""
        services = self.at("/usr/share/dbus-1/services")
        for path in sorted(services.glob("*.service")):
            keys = section(path, "D-BUS Service")
            if keys.get("Name") != bus:
                continue
            gone = []
            command = keys.get("Exec", "").split()
            if not command or not runnable(self.at(command[0])):
                gone.append(command[0] if command else bus + " command")
            unit = keys.get("SystemdService")
            if unit and not self.at("/usr/lib/systemd/user/" + unit).is_file():
                gone.append(unit)
            return gone
        return ["a service file for " + bus]


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as stream:
            return stream.read(LIMIT)
    except (FileNotFoundError, NotADirectoryError):
        return ""


def section(path, name):
    parser = configparser.RawConfigParser(strict=False, delimiters=("=",), comment_prefixes=("#",))
    parser.optionxform = str
    try:
        parser.read_string(read(path))
    except configparser.Error:
        return {}
    return dict(parser[name]) if parser.has_section(name) else {}


def items(value):
    return [part for part in value.split(";") if part]


def runnable(path):
    return path.is_file() and os.access(path, os.X_OK)


def hyprlang(text):
    """Read `group { key = value }` and `group:key = value`, last one wins."""
    values, groups = {}, []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line.endswith("{"):
            groups.append(line[:-1].strip())
        elif line == "}":
            groups = groups[:-1]
        elif "=" in line:
            key, value = line.split("=", 1)
            values[":".join([*groups, key.strip()])] = value.strip()
    return values


def picker(portals, settings):
    """Return the share picker's path and, if it cannot start, a reason."""
    name = settings.get("screencopy:custom_picker_binary") or "hyprland-share-picker"
    if name.startswith("/"):
        return name, "" if runnable(portals.at(name)) else name + " is missing or not executable"
    if "/" in name:
        return name, name + " is not a full path, and ~ is not expanded"
    for folder in (portals.at("/usr/local/bin"), portals.at("/usr/bin"), portals.home / ".local/bin"):
        if runnable(folder / name):
            return str(folder / name), ""
    return name, name + " is not installed"


def version(portals, package):
    for path in portals.at("/var/lib/pacman/local").glob(package + "-*"):
        name, number, _ = (path.name.rsplit("-", 2) + ["", ""])[:3]
        if name == package:
            return tuple(int(n) for n in re.findall(r"\d+", number.split(":")[-1]))
    return ()


def check(root, home, desktop):
    portals = Portals(root, home, desktop)
    front = portals.missing("org.freedesktop.portal.Desktop")
    report = {}
    for label, interface in (("screen_share", CAST), ("file_picker", FILES)):
        name = portals.find(interface)
        if name:
            problems = front + portals.missing(portals.backends[name]["DBusName"])
        else:
            problems = front + [f"no backend answers for {interface.rsplit('.', 1)[1]}"
                                f" when the desktop is {desktop or 'not set'!r}"]
        report[label] = {"backend": name, "problems": problems}

    share, notes = report["screen_share"], []
    if not runnable(portals.at("/usr/bin/pipewire")):
        share["problems"].append("pipewire is not installed")
    if share["backend"] == XDPH:
        settings = hyprlang(read(home / ".config/hypr/xdph.conf"))
        share["picker"], reason = picker(portals, settings)
        if reason:
            share["problems"].append("the share picker cannot start: " + reason + ". Every share would look cancelled")
        hidden = re.search(r"^hide_token_restore:\s*true\b",
                           read(home / ".config/hyprland-preview-share-picker/config.yaml"), re.M)
        token = settings.get("screencopy:allow_token_by_default", "0").lower() in ("1", "true", "yes", "on")
        if token and hidden and Path(share["picker"]).name == "hyprland-preview-share-picker":
            notes.append("Every share lets the app reuse it without asking, and the picker hides that choice.")
        backend = version(portals, "xdg-desktop-portal-hyprland")
        if backend and backend <= (1, 5, 0):
            notes.append("A reused window share can switch to another window of the same app if the first one closed.")
        if backend and backend < (1, 5, 0):
            notes.append("A share can freeze for good after running out of buffers. Portal 1.5.0 fixes that.")
    if version(portals, "pipewire") == (1, 6, 12):
        notes.append("One Asahi user reported that shares never start with PipeWire 1.6.12.")
    order = items(portals.configs[0].get("default", "")) if portals.configs else []
    if report["file_picker"]["backend"] == "gtk" and not portals.pinned(FILES) and XDPH in order[:1]:
        notes.append("A later Hyprland portal also offers file dialogs and would replace the GTK one. Pin it to keep GTK.")
    for part in report.values():
        part["ready"] = not part["problems"]
    return {**report, "notes": notes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                     epilog="Exit status: 0 both ready, 1 something is missing, 2 could not read.")
    parser.add_argument("--root", type=Path, default=Path("/"), help="installed system to read")
    parser.add_argument("--home", type=Path, default=Path.home(), help="home folder whose settings to read")
    parser.add_argument("--desktop", default=os.environ.get("XDG_CURRENT_DESKTOP", ""), help="XDG_CURRENT_DESKTOP to assume")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = check(args.root, args.home, args.desktop)
    except OSError as error:
        print("Could not read " + str(error.filename or "a file"), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for label, key in (("Screen sharing", "screen_share"), ("File dialogs", "file_picker")):
            part = report[key]
            print(f"{label}: {'YES' if part['ready'] else 'NO'} ({part['backend'] or 'no backend'})")
            for problem in part["problems"]:
                print("  Missing: " + problem)
        for note in report["notes"]:
            print("Note: " + note)
    return 0 if all(report[k]["ready"] for k in ("screen_share", "file_picker")) else 1


if __name__ == "__main__":
    sys.exit(main())
