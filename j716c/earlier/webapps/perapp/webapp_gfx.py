#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""webapp_gfx: a per-app graphics choice for Chromium web apps, reversible.

  webapp_gfx.py profiles                       list the graphics profiles
  webapp_gfx.py plan NAME URL --profile P      show the launcher it would write; writes nothing
  webapp_gfx.py install NAME URL --profile P   same as plan unless --apply is given
  webapp_gfx.py list | verify [NAME] | requalify
  webapp_gfx.py undo NAME [--purge-profile]    dry run unless --apply

Why a separate profile: GPU flags act on a whole browser process. An Omarchy
web app (omarchy-launch-webapp) is handed to the already running Chromium, so
flags given to it are ignored. A launcher written here starts its own Chromium
with its own --user-data-dir under ~/.local/share/webapp-gfx/profiles/NAME
(new, empty: the app must be signed in to once; the main profile is never
read or changed) and the profile's flags.

Chromium honours only the last --enable-features, so the features from
$XDG_CONFIG_HOME/chromium-flags.conf (Omarchy puts some there) are merged into
the launcher's own list when a profile adds features.

Writes, with --apply only, and never over an existing file:
  ~/.local/share/applications/webapp-gfx-SLUG.desktop
  ~/.local/state/webapp-gfx/SLUG.json   (what was written, its sha256, versions)
omarchy-webapp-remove-all does not touch these launchers (it matches only
Exec=omarchy-launch-webapp / omarchy-webapp-handler). Undo removes a launcher
only if it is unchanged since install, and the profile only with --purge-profile.
No unsafe flag can be produced (see DENY); the GPU blocklist is never bypassed.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

TOOL_VERSION = 1
CHROMIUM = "/usr/bin/chromium"
PROFILES = {
    "default": {"flags": [], "features": [],
                "why": "Chromium's own choice on Wayland (ANGLE on Mesa OpenGL ES via EGL); only the separate profile differs"},
    "angle-gl": {"flags": ["--use-angle=gl"], "features": [],
                 "why": "pins ANGLE's OpenGL backend, so a future default change does not apply to this app"},
    "angle-vulkan": {"flags": ["--use-angle=vulkan"], "features": ["Vulkan", "VulkanFromANGLE", "DefaultANGLEVulkan"],
                     "why": "ANGLE and Skia on Mesa Vulkan; Chromium still refuses it if the blocklist says so"},
    "software": {"flags": ["--disable-gpu"], "features": [],
                 "why": "CPU raster and compositing for an app that misbehaves on the GPU (costs CPU and battery)"},
    "xwayland": {"flags": ["--ozone-platform=x11"], "features": [],
                 "why": "runs the app through XWayland instead of native Wayland (not testable headless)"},
}
DENY = re.compile(r"^--(no-sandbox|disable-gpu-sandbox|disable-setuid-sandbox|disable-namespace-sandbox|"
                  r"disable-seccomp-filter-sandbox|no-zygote|single-process|in-process-gpu|ignore-gpu-blocklist|"
                  r"ignore-gpu-blacklist|enable-unsafe-webgpu|enable-unsafe-swiftshader|disable-web-security|"
                  r"allow-file-access-from-files|allow-file-access|disable-site-isolation-trials|"
                  r"use-fake-ui-for-media-stream|use-fake-device-for-media-stream|remote-debugging-port|"
                  r"remote-debugging-address|remote-debugging-pipe|remote-allow-origins|"
                  r"disable-gpu-driver-bug-workarounds|disable-gpu-watchdog|gpu-no-context-lost|test-type)(=|$)")
TRACKED = ("chromium", "mesa-aurora", "vulkan-aurora", "omarchy-dev", "omarchy-settings-dev")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$")
URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~:/?#\[\]@!&()*+,;=%-]*)?$")
TRIAL = "~/Projects/eyelinux/summit/webapps/runner/run_trial.sh"


class Refuse(Exception):
    pass


def paths(home):
    env = os.environ
    data = Path(env.get("XDG_DATA_HOME") or home / ".local/share")
    state = Path(env.get("XDG_STATE_HOME") or home / ".local/state")
    config = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    return {"apps": data / "applications", "profiles": data / "webapp-gfx" / "profiles",
            "state": state / "webapp-gfx", "flags": config / "chromium-flags.conf"}


def slug_of(name):
    if not isinstance(name,str) or not NAME_RE.fullmatch(name):
        raise Refuse("NAME: 1-40 letters, digits, space, _ or -")
    return re.sub(r"[ _]+", "-", name.strip()).lower()


def check_url(url):
    if not isinstance(url,str) or not URL_RE.fullmatch(url):
        raise Refuse("URL must be https:// with no spaces, quotes, backslashes, backticks or $")
    return url


def conf_features(conf):
    """The --enable-features list Chromium would see from the flags file (last occurrence wins)."""
    feats = []
    try:
        lines = conf.read_text().splitlines()
    except OSError:
        return feats
    for ln in lines:
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        try:
            words = shlex.split(ln, comments=True)
        except ValueError:
            continue
        for w in words:
            if w.startswith("--enable-features="):
                feats = [f for f in w.split("=", 1)[1].split(",") if f]
    return feats


def desktop_quote(arg):
    """Desktop Entry Exec quoting: %% for %, and double quotes around anything with reserved characters."""
    arg = arg.replace("%", "%%")
    if re.search(r"[\s\"'\\><~|&;$*?#()`]", arg):
        return '"' + re.sub(r'(["`$\\])', r"\\\1", arg) + '"'
    return arg


def build(name, url, profile, home):
    if profile not in PROFILES:
        raise Refuse(f"unknown profile {profile}; one of {', '.join(PROFILES)}")
    slug, url = slug_of(name), check_url(url)
    p = paths(home)
    prof = PROFILES[profile]
    profile_dir = p["profiles"] / slug
    args = [CHROMIUM, f"--user-data-dir={profile_dir}", f"--app={url}"] + prof["flags"]
    base = conf_features(p["flags"])
    if prof["features"]:
        merged = list(dict.fromkeys(base + prof["features"]))
        args.append("--enable-features=" + ",".join(merged))
    bad = [a for a in args if DENY.match(a)]
    if bad:
        raise Refuse(f"unsafe flags {bad}")
    exec_line = " ".join(desktop_quote(a) for a in args)
    text = "\n".join([
        "[Desktop Entry]", "Version=1.0", "Type=Application", f"Name={name}",
        f"Comment=Web app in its own Chromium profile, graphics profile {profile} (webapp-gfx)",
        f"Exec={exec_line}", "Terminal=false", "StartupNotify=true", "Icon=chromium", "Categories=Network;",
        f"X-WebappGfx-Profile={profile}", f"X-WebappGfx-Tool-Version={TOOL_VERSION}", ""])
    return {"name": name, "slug": slug, "url": url, "profile": profile, "args": args, "conf_features": base,
            "desktop_path": str(p["apps"] / f"webapp-gfx-{slug}.desktop"), "manifest_path": str(p["state"] / f"{slug}.json"),
            "profile_dir": str(profile_dir), "desktop_text": text}


def versions():
    out = {}
    for pkg in TRACKED:
        r = subprocess.run(["pacman", "-Q", pkg], capture_output=True, text=True)
        out[pkg] = r.stdout.split()[1] if r.returncode == 0 and len(r.stdout.split()) == 2 else None
    out["kernel"] = os.uname().release
    return out


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_path(p):
    if not p.is_absolute() or p.resolve() != p:
        raise Refuse("unexpected or redirected launcher path")


def write_new(path, text):
    path = Path(path)
    check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def rollback_text(b):
    return (f"rollback:  webapp_gfx.py undo {shlex.quote(b['name'])} --apply\n"
            f"  by hand: rm {shlex.quote(b['desktop_path'])} {shlex.quote(b['manifest_path'])}\n"
            f"  profile (sign-ins for this app only), if wanted: rm -r {shlex.quote(b['profile_dir'])}")


def load_manifests(home, name=None):
    st = paths(home)["state"]
    check_path(st)
    files = [st / f"{slug_of(name)}.json"] if name is not None else sorted(st.glob("*.json"))
    out = []
    for f in files:
        try:
            check_path(f)
            if not f.is_file() or f.stat().st_size > 65536 or f.stat().st_uid != os.getuid():
                raise Refuse("missing or invalid launcher record")
            m = json.loads(f.read_text())
            # Reconstruct every removable path from the requested name and
            # the current XDG roots. The saved record alone grants no access.
            b = build(m["name"],m["url"],m["profile"],home)
            if (str(f) != b["manifest_path"] or
                    any(m[k]!=b[k] for k in ("slug","profile_dir","desktop_path")) or
                    not re.fullmatch("[0-9a-f]{64}",m["desktop_sha256"]) or
                    not isinstance(m["versions"],dict) or not isinstance(m["args"],list)):
                raise Refuse("launcher record does not match current paths")
            for k in ("desktop_path","profile_dir"):
                check_path(Path(b[k]))
            out.append(m)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as e:
            raise Refuse("missing or invalid launcher record") from e
    return out


def cmd_plan(a, home, apply=False):
    b = build(a.name, a.url, a.profile, home)
    print(f"profile {a.profile}: {PROFILES[a.profile]['why']}")
    if b["conf_features"] and PROFILES[a.profile]["features"]:
        print(f"merged with --enable-features from {paths(home)['flags']}: {','.join(b['conf_features'])}")
    print(f"\n{b['desktop_path']}:\n{b['desktop_text']}")
    print(f"manifest: {b['manifest_path']}\nChromium profile (created by Chromium on first start): {b['profile_dir']}")
    print(rollback_text(b))
    if not apply:
        print("\ndry run: nothing written" + ("; add --apply to write" if a.cmd == "install" else ""))
        return 0
    for p in (b["desktop_path"],b["manifest_path"],b["profile_dir"]):
        check_path(Path(p))
    for p in (b["desktop_path"], b["manifest_path"]):
        if os.path.lexists(p):
            raise Refuse(f"{p} exists; undo first (nothing written)")
    write_new(b["desktop_path"], b["desktop_text"])
    m = {k: b[k] for k in ("name", "slug", "url", "profile", "args", "conf_features", "desktop_path", "profile_dir")}
    m.update(tool_version=TOOL_VERSION, desktop_sha256=sha(b["desktop_path"]), versions=versions(),
             installed_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    try:
        write_new(b["manifest_path"], json.dumps(m, indent=1) + "\n")
    except OSError:
        os.unlink(b["desktop_path"])
        raise
    print(f"\nwritten. Requalify after Chromium, Mesa or Omarchy updates: webapp_gfx.py requalify")
    return 0


def check_one(m, home, now):
    issues = []
    d = Path(m["desktop_path"])
    if not d.exists():
        issues.append("launcher missing")
    elif sha(d) != m["desktop_sha256"]:
        issues.append("launcher changed since install")
    if any(DENY.match(x) for x in m["args"]):
        issues.append("unsafe flag in launcher")
    cur = conf_features(paths(home)["flags"])
    if PROFILES.get(m["profile"], {}).get("features") and cur != m["conf_features"]:
        issues.append(f"chromium-flags.conf features changed ({','.join(cur)}); undo and install again to merge")
    changed = {k: (v, now.get(k)) for k, v in m["versions"].items() if now.get(k) != v}
    return issues, changed


def cmd_verify(a, home):
    ms = load_manifests(home, getattr(a, "name", None))
    now = versions()
    worst = 0
    for m in ms:
        issues, changed = check_one(m, home, now)
        state = "ok" if not issues and not changed else ("requalify" if not issues else "check")
        worst = max(worst, 0 if state == "ok" else 1)
        print(f"{m['name']} [{m['profile']}]: {state}" + "".join(f"\n  {i}" for i in issues)
              + "".join(f"\n  {k}: {o} -> {n}" for k, (o, n) in changed.items()))
    if not ms:
        print("no launchers installed by webapp_gfx")
    return worst


def cmd_requalify(a, home):
    rc = cmd_verify(argparse.Namespace(name=None), home)
    print(f"\nTo requalify: run the guarded trial in an authorised slot ({TRIAL}), read evidence/trial-*/summary.txt,\n"
          "then for each app either keep it (undo + install again to record the new versions) or switch profile.")
    return rc


def cmd_list(a, home):
    for m in load_manifests(home):
        print(f"{m['name']:20} {m['profile']:12} {m['url']}")
    return 0


def cmd_undo(a, home):
    [m] = load_manifests(home, a.name)
    p = paths(home)
    d, man = Path(m["desktop_path"]), p["state"] / f"{m['slug']}.json"
    prof = Path(m["profile_dir"])
    plan, rc = [], 0
    if d.exists() and sha(d) == m["desktop_sha256"]:
        plan.append(("rm", d))
    elif d.exists():
        print(f"{d} changed since install: left in place, remove it by hand if wanted")
        rc = 1
    plan.append(("rm", man))
    if a.purge_profile:
        if prof.parent == p["profiles"] and prof.name == m["slug"] and prof.is_dir() and not prof.is_symlink():
            plan.append(("rmtree", prof))
    elif prof.exists():
        print(f"kept the app's Chromium profile {prof} (add --purge-profile to delete it)")
    for op, path in plan:
        print(("" if a.apply else "would ") + f"{'remove' if op == 'rm' else 'delete tree'} {path}")
        if a.apply:
            shutil.rmtree(path) if op == "rmtree" else path.unlink()
    if not a.apply:
        print("dry run: nothing removed; add --apply")
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("--home", type=Path, default=Path.home(), help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("profiles")
    for c in ("plan", "install"):
        s = sub.add_parser(c)
        s.add_argument("name")
        s.add_argument("url")
        s.add_argument("--profile", required=True, choices=list(PROFILES))
        if c == "install":
            s.add_argument("--apply", action="store_true")
    s = sub.add_parser("verify")
    s.add_argument("name", nargs="?")
    sub.add_parser("requalify")
    sub.add_parser("list")
    s = sub.add_parser("undo")
    s.add_argument("name")
    s.add_argument("--purge-profile", action="store_true")
    s.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    if os.geteuid() == 0:
        print("run as the desktop user, not root", file=sys.stderr)
        return 2
    try:
        if a.cmd == "profiles":
            for k, v in PROFILES.items():
                print(f"{k:13} {' '.join(v['flags'] + (['+features ' + ','.join(v['features'])] if v['features'] else [])) or '(no flags)'}"
                      f"\n              {v['why']}")
            return 0
        if a.cmd in ("plan", "install"):
            return cmd_plan(a, a.home, apply=getattr(a, "apply", False))
        return {"verify": cmd_verify, "requalify": cmd_requalify, "list": cmd_list, "undo": cmd_undo}[a.cmd](a, a.home)
    except Refuse as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
