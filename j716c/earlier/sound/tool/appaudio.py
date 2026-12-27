#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Per-application audio profiles for PipeWire, applied only when that application starts.

A profile is a few environment variables that the PipeWire client libraries (native, the
ALSA plugin and JACK) and libpulse read at start-up. Nothing in the audio service changes:
no configuration file, device, default output, volume, mute, limiter, DSP graph or speaker
protection, and no daemon restart. Closing the application ends the effect.

  appaudio.py profiles                                  list profiles and what they set
  appaudio.py plan  APP.desktop --profile P [--pin SINK]   show the launcher it would write
  appaudio.py install APP.desktop --profile P [--pin SINK] [--apply]
  appaudio.py list | verify [NAME] | requalify NAME --apply | undo NAME [--apply]
  appaudio.py run --profile P [--pin SINK] -- COMMAND [ARGS...]   one-off, no files written

install writes one new launcher, "<Name> (audio: <profile>)", in
~/.local/share/applications/appaudio-<slug>.desktop and a manifest in
~/.local/state/appaudio/<slug>.json (hashes and audio package versions). The original
launcher is untouched. verify reports a changed launcher, a changed source launcher or
changed audio packages (after an update) as "requalify". undo removes exactly those two files.
"""
import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

TOOL_VERSION = 1
TRACKED = ("pipewire", "libpipewire", "pipewire-pulse", "pipewire-jack", "pipewire-alsa", "wireplumber",
           "aurora-audio", "speakerguardd-v2", "alsa-ucm-conf-aurora", "bluez")

# Values are evidence-based defaults; see summit/sound/README.md for the measurements.
PROFILES = {
    "daw": {
        "env": {"PIPEWIRE_QUANTUM": "256/48000"},
        "why": "JACK/ALSA/native recording apps: 256 frames (5.3 ms) and 48 kHz held for the whole graph "
               "while the app runs, so another app cannot switch the rate under the session.",
    },
    "daw-flexible": {
        "env": {"PIPEWIRE_LATENCY": "256/48000"},
        "why": "Requests 256 frames without forcing; the graph may still change rate when it is idle.",
    },
    "game": {
        "env": {"PIPEWIRE_LATENCY": "512/48000", "PULSE_LATENCY_MSEC": "30"},
        "why": "Games (SDL, Wine/Proton via PulseAudio): about 10 ms buffers instead of the smallest "
               "possible, fewer crackles under load.",
    },
    "video": {
        "env": {"PIPEWIRE_LATENCY": "1024/48000", "PIPEWIRE_PROPS": "{ channelmix.normalize=true }"},
        "why": "Video editing and playback: steady 21 ms quantum; 5.1/7.1 downmix to stereo is "
               "normalized so it cannot clip on outputs without a limiter (native/ALSA/JACK apps).",
    },
    "plain": {
        "env": {},
        "why": "No change (a control launcher for A/B comparison).",
    },
}

# Never pin an application to a raw amplifier or microphone node.
RAW_SINK = re.compile(r"(^sgv2\.(?!voicing\.|spatial\.))|rawspeakers|rawmics|raw mic|(pro-output-.*platform-sound)"
                      r"|(platform-sound.*pro-output-)|^alsa_input\.|\.monitor$", re.I)
SINK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+@-]{0,199}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,59}$")
DESKTOP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.desktop$")


class Refuse(Exception):
    pass


# PIPEWIRE_NODE and PIPEWIRE_PROPS reach every stream of the process, its recording streams too
# (lab scenario pin-capture). DAWs record, so the pin is not offered with their profiles.
PIN_NOTE = ("note: --pin also applies to the app's recording streams (microphone, voice chat); they "
            "wait for the pinned output and get no input while pinned. Pin only apps that just play.")
NO_PIN_PROFILES = ("daw", "daw-flexible")


def paths():
    home = Path.home()
    env = os.environ
    data = Path(env.get("XDG_DATA_HOME") or home / ".local/share")
    state = Path(env.get("XDG_STATE_HOME") or home / ".local/state")
    return {"apps": data / "applications", "state": state / "appaudio", "data": data}


def data_dirs():
    p = paths()
    extra = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [p["data"]] + [Path(d) for d in extra.split(":") if d]


def slug_of(name):
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise Refuse("name: 1-60 letters, digits, space, '.', '_', '+' or '-'")
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def check_sink(sink):
    if sink is None:
        return None
    if not SINK_RE.fullmatch(sink):
        raise Refuse("--pin: a sink node.name (letters, digits and ._:+@-), as shown by wpctl status -n")
    if RAW_SINK.search(sink):
        raise Refuse(f"--pin {sink}: raw amplifier, microphone and monitor nodes are never targets; "
                     "pin the speakers' voicing sink, the headphones, a USB, HDMI or Bluetooth output")
    return sink


def profile_env(profile, pin=None):
    if profile not in PROFILES:
        raise Refuse(f"unknown profile {profile}; one of {', '.join(PROFILES)}")
    env = dict(PROFILES[profile]["env"])
    pin = check_sink(pin)
    if pin and profile in NO_PIN_PROFILES:
        raise Refuse(f"--pin is not offered with the {profile} profile: it would also hold the app's "
                     "recording streams, which then get no input. Choose the interface inside the DAW.")
    if pin:
        # Native/ALSA/JACK streams target the sink and stay silent rather than fall back to
        # another output when it disappears; PulseAudio clients get it as their default sink.
        # node.linger keeps WirePlumber 0.5.18 from destroying the stream ("defined target not
        # found") when the sink vanishes or during a rescan; node.dont-move makes it use the
        # stream's own target instead of a target.object in the default metadata, so the
        # stream relinks when the sink returns (measured, lab hotplug-dontmove scenarios).
        env["PIPEWIRE_NODE"] = pin
        env["PULSE_SINK"] = pin
        props = env.get("PIPEWIRE_PROPS", "{ }").strip()
        env["PIPEWIRE_PROPS"] = props[:-1].rstrip() + " node.dont-fallback=true node.linger=true node.dont-move=true }"
    return env


def find_desktop(desktop_id):
    if not DESKTOP_ID_RE.fullmatch(desktop_id or "") or desktop_id.startswith("appaudio-"):
        raise Refuse("APP: a desktop file id such as org.kde.kdenlive.desktop (not an appaudio launcher)")
    for d in data_dirs():
        f = d / "applications" / desktop_id
        if f.is_file():
            return f
    raise Refuse(f"{desktop_id} not found in the applications directories")


def read_entry(path):
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read_string(Path(path).read_text(encoding="utf-8"))
        e = cp["Desktop Entry"]
    except (OSError, UnicodeError, configparser.Error, KeyError) as ex:
        raise Refuse(f"{path}: not a readable desktop entry") from ex
    if e.get("Type", "Application") != "Application" or not e.get("Exec") or e.get("Hidden") == "true":
        raise Refuse(f"{path}: no launchable application")
    if e.get("DBusActivatable") == "true":
        raise Refuse(f"{path}: D-Bus activated; launch it with 'appaudio.py run' instead")
    return {"Name": e.get("Name", "App"), "Exec": e["Exec"], "Icon": e.get("Icon", ""),
            "Terminal": e.get("Terminal", "false")}


def desktop_value(v):
    """Quote an environment assignment for a Desktop Entry Exec line."""
    v = v.replace("%", "%%")
    if re.search(r"[\s\"'\\><~|&;$*?#()`{}]", v):
        return '"' + re.sub(r'(["`$\\])', r"\\\1", v) + '"'
    return v


def build(desktop_id, profile, pin=None):
    src = find_desktop(desktop_id)
    entry = read_entry(src)
    env = profile_env(profile, pin)
    label = f"{entry['Name']} (audio: {profile}{', pinned' if pin else ''})"
    base = desktop_id[:-len(".desktop")]
    slug = slug_of(re.sub(r"[^A-Za-z0-9 ._+-]", "-", base)[:40] + "-" + profile)
    assigns = " ".join(desktop_value(f"{k}={v}") for k, v in sorted(env.items()))
    exec_line = ("env " + assigns + " " + entry["Exec"]) if env else entry["Exec"]
    p = paths()
    text = "\n".join([
        "[Desktop Entry]", "Version=1.0", "Type=Application", f"Name={label}",
        f"Comment=Starts {entry['Name']} with the appaudio {profile} profile; audio service unchanged",
        f"Exec={exec_line}", f"Icon={entry['Icon']}", f"Terminal={entry['Terminal']}",
        "Categories=AudioVideo;", f"X-AppAudio-Profile={profile}", f"X-AppAudio-Source={desktop_id}",
        f"X-AppAudio-Tool-Version={TOOL_VERSION}", ""])
    return {"name": slug, "desktop_id": desktop_id, "profile": profile, "pin": pin, "env": env,
            "source_path": str(src), "source_sha256": sha(src), "label": label,
            "desktop_path": str(p["apps"] / f"appaudio-{slug}.desktop"),
            "manifest_path": str(p["state"] / f"{slug}.json"), "desktop_text": text}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def versions():
    out = {}
    for pkg in TRACKED:
        try:
            r = subprocess.run(["pacman", "-Q", pkg], capture_output=True, text=True, timeout=10)
            words = r.stdout.split()
            out[pkg] = words[1] if r.returncode == 0 and len(words) == 2 else None
        except (OSError, subprocess.TimeoutExpired):
            out[pkg] = None
    out["kernel"] = os.uname().release
    return out


def check_path(p):
    p = Path(p)
    if not p.is_absolute() or p.resolve() != p:
        raise Refuse(f"unexpected or redirected path {p}")


def write_new(path, text):
    path = Path(path)
    check_path(path.parent if path.parent.exists() else path.parent.parent)
    path.parent.mkdir(parents=True, exist_ok=True)
    check_path(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def rollback_text(b):
    return (f"rollback:  appaudio.py undo {shlex.quote(b['name'])} --apply\n"
            f"  by hand: rm {shlex.quote(b['desktop_path'])} {shlex.quote(b['manifest_path'])}")


def load_manifests(name=None):
    st = paths()["state"]
    files = [st / f"{slug_of(name)}.json"] if name else sorted(st.glob("*.json"))
    out = []
    for f in files:
        try:
            check_path(f)
            if not f.is_file() or f.stat().st_size > 65536 or f.stat().st_uid != os.getuid():
                raise Refuse(f"no launcher record named {f.stem}")
            m = json.loads(f.read_text())
            p = paths()
            if (m.get("tool_version") != TOOL_VERSION or m["name"] != f.stem
                    or m["desktop_path"] != str(p["apps"] / f"appaudio-{m['name']}.desktop")
                    or m["manifest_path"] != str(f)
                    or not re.fullmatch("[0-9a-f]{64}", m["desktop_sha256"])
                    or m["profile"] not in PROFILES or not isinstance(m["versions"], dict)):
                raise Refuse(f"launcher record {f.name} does not match this tool's paths")
            out.append(m)
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise Refuse(f"invalid launcher record {f.name}") from e
    return out


def cmd_profiles(a):
    for k, v in PROFILES.items():
        print(f"{k:13} {' '.join(f'{x}={y}' for x, y in v['env'].items()) or '(nothing)'}")
        print(f"{'':13} {v['why']}")
    print("--pin SINK    adds PIPEWIRE_NODE, PULSE_SINK, node.dont-fallback, node.linger and node.dont-move: "
          "the app stays on that output, goes silent instead of moving to the speakers when it "
          "disappears and reconnects when it returns; mixers cannot move it (native, ALSA and JACK "
          "apps; PulseAudio apps use it as their default only). Not offered with "
          + " or ".join(NO_PIN_PROFILES) + ".")
    print(PIN_NOTE)
    return 0


def cmd_plan(a, apply=False):
    b = build(a.app, a.profile, a.pin)
    print(f"launcher: {b['desktop_path']}\nmanifest: {b['manifest_path']}\n")
    print(b["desktop_text"])
    print(rollback_text(b))
    if a.pin:
        print("\n" + PIN_NOTE)
    if not apply:
        print("\n(dry run; add --apply to install)")
        return 0
    for k in ("desktop_path", "manifest_path"):
        if Path(b[k]).exists() or Path(b[k]).is_symlink():
            raise Refuse(f"{b[k]} exists; undo it first")
    write_new(b["desktop_path"], b["desktop_text"])
    m = {k: b[k] for k in ("name", "desktop_id", "profile", "pin", "env", "source_path", "source_sha256",
                           "label", "desktop_path", "manifest_path")}
    m.update(tool_version=TOOL_VERSION, desktop_sha256=sha(b["desktop_path"]), versions=versions(),
             installed=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    try:
        write_new(b["manifest_path"], json.dumps(m, indent=1, sort_keys=True) + "\n")
    except Exception:
        os.unlink(b["desktop_path"])
        raise
    print("installed")
    return 0


def check_one(m, now):
    issues = []
    d = Path(m["desktop_path"])
    if not d.is_file():
        issues.append("launcher missing")
    elif sha(d) != m["desktop_sha256"]:
        issues.append("launcher edited")
    src = Path(m["source_path"])
    if not src.is_file():
        issues.append("source launcher gone (app removed or renamed)")
    elif sha(src) != m["source_sha256"]:
        issues.append("source launcher changed (app update): rebuild with undo + install")
    changed = sorted(k for k in set(m["versions"]) | set(now) if m["versions"].get(k) != now.get(k))
    if changed:
        issues.append("requalify after update: " + ", ".join(
            f"{k} {m['versions'].get(k)} -> {now.get(k)}" for k in changed))
    return issues


def cmd_verify(a):
    ms = load_manifests(a.name)
    if not ms:
        print("no appaudio launchers")
        return 0
    now = versions()
    bad = 0
    for m in ms:
        issues = check_one(m, now)
        bad += bool(issues)
        print(f"{m['name']}: {'ok' if not issues else '; '.join(issues)}")
    return 1 if bad else 0


def cmd_requalify(a):
    (m,) = load_manifests(a.name)
    issues = [i for i in check_one(m, versions()) if not i.startswith("requalify")]
    if issues:
        raise Refuse("; ".join(issues))
    if not a.apply:
        print("would record the current package versions as tested (add --apply after re-testing)")
        return 0
    m["versions"] = versions()
    m["requalified"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    f = Path(m["manifest_path"])
    check_path(f)
    tmp = f.with_name(f.name + ".new")
    write_new(tmp, json.dumps(m, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, f)
    print("requalified")
    return 0


def cmd_list(a):
    for m in load_manifests():
        print(f"{m['name']}: {m['label']}  [{' '.join(f'{k}={v}' for k, v in sorted(m['env'].items()))}]")
    return 0


def cmd_undo(a):
    (m,) = load_manifests(a.name)
    d, f = Path(m["desktop_path"]), Path(m["manifest_path"])
    check_path(d.parent)
    check_path(f.parent)
    if d.exists() and sha(d) != m["desktop_sha256"]:
        raise Refuse(f"{d} was edited after install; remove it by hand if intended")
    print(f"remove {d}\nremove {f}")
    if not a.apply:
        print("(dry run; add --apply)")
        return 0
    if d.exists():
        d.unlink()
    f.unlink()
    print("removed")
    return 0


def cmd_run(a):
    env = profile_env(a.profile, a.pin)
    if not a.command:
        raise Refuse("run: give the command after --")
    cmd = a.command[1:] if a.command[0] == "--" else a.command
    for k, v in sorted(env.items()):
        print(f"appaudio: {k}={v}", file=sys.stderr)
    if a.pin:
        print("appaudio: " + PIN_NOTE, file=sys.stderr)
    os.execvpe(cmd[0], cmd, {**os.environ, **env})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("profiles")
    for c in ("plan", "install"):
        s = sub.add_parser(c)
        s.add_argument("app")
        s.add_argument("--profile", required=True)
        s.add_argument("--pin")
        if c == "install":
            s.add_argument("--apply", action="store_true")
    sub.add_parser("list")
    s = sub.add_parser("verify")
    s.add_argument("name", nargs="?")
    for c in ("requalify", "undo"):
        s = sub.add_parser(c)
        s.add_argument("name")
        s.add_argument("--apply", action="store_true")
    s = sub.add_parser("run")
    s.add_argument("--profile", required=True)
    s.add_argument("--pin")
    s.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "profiles":
            return cmd_profiles(a)
        if a.cmd == "plan":
            return cmd_plan(a)
        if a.cmd == "install":
            return cmd_plan(a, apply=a.apply)
        return {"list": cmd_list, "verify": cmd_verify, "requalify": cmd_requalify,
                "undo": cmd_undo, "run": cmd_run}[a.cmd](a)
    except Refuse as e:
        print(f"appaudio: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
