#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Per-user install, verify and undo for the exact-name WirePlumber rule
51-apple-m2m-exact.conf (Apple memory-to-memory engines are not cameras).

  m2m_rule.py preflight [--json OUT]   read-only: live names, drop-ins, conflicts
  m2m_rule.py install [--apply]        dry run unless --apply; never overwrites
  m2m_rule.py verify [--json OUT]      rule intact, other config unchanged, names still match
  m2m_rule.py undo [--apply]           dry run unless --apply; removes only an unchanged rule
  m2m_rule.py status
  m2m_rule.py --version

Writes only two files, both with O_EXCL: the rule in
$XDG_CONFIG_HOME/wireplumber/wireplumber.conf.d/ and a state file in
$XDG_STATE_HOME/device-readiness/m2m-rule/. Reads /sys/class/video4linux and
/run/udev/data (never a /dev node), and the WirePlumber and PipeWire drop-in
directories, which it hashes and never changes. It restarts nothing: WirePlumber
reads the rule when it next starts, which is the next login.

Exit codes: 0 ok, 1 problems found (preflight, verify), 2 usage or environment
error, 3 refused (conflict, existing file, or a file changed since install).
--root DIR reads system paths (sys, run/udev, etc, usr/share) under DIR; for tests.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

VERSION = "0.1.0"
HERE = Path(__file__).resolve().parent
RULE_NAME = "51-apple-m2m-exact.conf"
RULE_SHA256 = "6950df329af0ba45440a914974cdd05c39cc383ecaf7092da260f53ca13a7bdb"
NAMES = ("Apple ProRes encoder", "Apple ProRes decoder", "Apple JPEG encoder", "Apple JPEG decoder",
         "Apple AVE video encoder", "Apple AVE MCTF", "Apple scaler/CSC", "avd")
ENGINE_DRIVERS = {"apple-prores", "apple-jpeg", "apple-ave", "apple-scaler", "avd"}
OLD_RULE_NAME = "51-apple-m2m-not-cameras.conf"
OLD_RULE_MARK = "~Apple (ProRes|JPEG|AVE|AVD|scaler)"
SCHEMA = "m2m-rule/1"
STATE_SCHEMA = "m2m-rule-state/1"
# udev properties PipeWire's v4l2 monitor tries, in order, for device.product.name
# (spa/plugins/v4l2/v4l2-udev.c); ID_MODEL_ENC is \xNN-unescaped.
NAME_KEYS = ("ID_MODEL_FROM_DATABASE", "ID_MODEL_ENC", "ID_MODEL", "ID_V4L_PRODUCT")


class Refused(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return None


def xdg(var, default):
    v = os.environ.get(var, "")
    return Path(v) if v.startswith("/") else Path.home() / default


def xdg_dirs(var, default):
    v = [d for d in os.environ.get(var, "").split(":") if d.startswith("/")]
    return v or default


class Paths:
    def __init__(self, root):
        self.root = Path(root)
        self.user_wp = xdg("XDG_CONFIG_HOME", ".config") / "wireplumber"
        self.confd = self.user_wp / "wireplumber.conf.d"
        self.target = self.confd / RULE_NAME
        self.state_dir = xdg("XDG_STATE_HOME", ".local/state") / "device-readiness" / "m2m-rule"
        self.state = self.state_dir / "state.json"
        self.source = HERE / RULE_NAME

    def sys(self, rel):
        return self.root / rel.lstrip("/")

    def wp_dirs(self):
        """WirePlumber config search order (highest first): user, XDG_CONFIG_DIRS, /etc, data dirs."""
        dirs = [self.user_wp]
        dirs += [self.sys(d) / "wireplumber" for d in xdg_dirs("XDG_CONFIG_DIRS", ["/etc/xdg"])]
        dirs.append(self.sys("/etc/wireplumber"))
        dirs += [self.sys(d) / "wireplumber" for d in xdg_dirs("XDG_DATA_DIRS", ["/usr/local/share", "/usr/share"])]
        dirs.append(self.sys("/usr/share/wireplumber"))
        out = []
        for d in dirs:
            if d not in out:
                out.append(d)
        return out

    def guarded_dirs(self):
        """Directories whose files are hashed at install and compared by verify."""
        pw_user = xdg("XDG_CONFIG_HOME", ".config") / "pipewire"
        return [d / "wireplumber.conf.d" for d in self.wp_dirs()] + \
               [pw_user / "pipewire.conf.d", self.sys("/etc/pipewire/pipewire.conf.d")]


# ---- SPA-JSON (WirePlumber/PipeWire config syntax) ----

def spa_parse(path):
    """Parse a config fragment with PipeWire's own spa-json-dump; None if unavailable or invalid."""
    tool = shutil.which("spa-json-dump")
    if not tool:
        return None
    try:
        r = subprocess.run([tool, str(path)], capture_output=True, timeout=10, check=False,
                           env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
        if r.returncode != 0:
            return None
        v = json.loads(r.stdout.decode("utf-8", "replace"))
        return v if isinstance(v, dict) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


TOKEN = re.compile(r'\s+|#[^\n]*|"(?:\\.|[^"\\])*"|[{}\[\]:=,]|[^\s{}\[\]:=,"#]+')


def top_keys(text):
    """Fallback: top-level keys of a relaxed SPA-JSON object (comments, bare words, '=' or ':')."""
    toks = [t for t in TOKEN.findall(text) if t.strip() and not t.startswith("#")]
    base = 1 if toks[:1] == ["{"] else 0
    keys, depth, expect_key = [], base, True
    for t in toks[base:]:
        if t in ("{", "["):
            depth += 1
            expect_key = False
        elif t in ("}", "]"):
            depth -= 1
            if depth == base:
                expect_key = True
        elif depth == base and t not in (":", "=", ","):
            if expect_key:
                keys.append(t[1:-1] if t.startswith('"') else t)
            expect_key = not expect_key
    return keys


def fragment_info(path):
    info = {"path": str(path), "sha256": sha256(path)}
    parsed = spa_parse(path)
    if parsed is not None:
        info["sections"] = sorted(parsed)
        info["parser"] = "spa-json-dump"
        profiles = parsed.get("wireplumber.profiles")
        info["disables_v4l2_monitor"] = isinstance(profiles, dict) and any(
            isinstance(p, dict) and p.get("monitor.v4l2") == "disabled" for p in profiles.values())
        rules = parsed.get("monitor.v4l2.rules")
        info["v4l2_rules"] = json.dumps(rules, sort_keys=True) if rules is not None else None
    else:
        text = read(path) or ""
        info["sections"] = sorted(set(top_keys(text)))
        info["parser"] = "fallback"
        info["disables_v4l2_monitor"] = bool(re.search(r'monitor\.v4l2\s*[=:]\s*"?disabled', text))
        info["v4l2_rules"] = text if "monitor.v4l2.rules" in info["sections"] else None
    return info


def dropins(paths, skip_target=True):
    """Every *.conf fragment WirePlumber would consider, highest priority first."""
    out = []
    for d in paths.wp_dirs():
        confd = d / "wireplumber.conf.d"
        if not confd.is_dir():
            continue
        for f in sorted(confd.glob("*.conf")):
            if skip_target and f == paths.target:
                continue
            if f.is_file():
                out.append(fragment_info(f))
    return out


def entry(f):
    """Hash of a guarded file. Links (speakerguardd links its generated graph files
    from /run into the user's conf.d) are recorded with their target as well."""
    e = {"kind": "link" if f.is_symlink() else "file"}
    if e["kind"] == "link":
        e["link"] = os.readlink(f)
    try:
        e["sha256"] = sha256(f)
    except OSError:
        e["sha256"] = None
    return e


def snapshot(paths):
    snap = {}
    for d in paths.guarded_dirs():
        if d.is_dir():
            for f in sorted(d.iterdir()):
                if f == paths.target or not (f.is_file() or f.is_symlink()):
                    continue
                snap[str(f)] = entry(f)
    main = paths.user_wp / "wireplumber.conf"
    if main.is_file():
        snap[str(main)] = entry(main)
    return snap


# ---- live video nodes (sysfs + udev database, read-only) ----

def unescape(s):
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)


def udev_props(root, devnum):
    text = read(root / "run/udev/data" / f"c{devnum}")
    if text is None:
        return None
    props = {}
    for line in text.splitlines():
        if line.startswith("E:") and "=" in line:
            k, v = line[2:].split("=", 1)
            props[k] = v
    return props


def video_nodes(paths):
    base = paths.sys("/sys/class/video4linux")
    nodes = []
    if not base.is_dir():
        return nodes
    entries = sorted((e for e in base.iterdir() if e.name.startswith("video")),
                     key=lambda e: (len(e.name), e.name))
    for e in entries:
        devnum = read(e / "dev")
        drv = None
        try:
            drv = os.path.basename(os.readlink(e / "device" / "driver"))
        except OSError:
            pass
        props = udev_props(paths.root, devnum) if devnum else None
        name = None
        for k in NAME_KEYS:
            v = (props or {}).get(k)
            if v:
                name = unescape(v) if k == "ID_MODEL_ENC" else v
                break
        caps = (props or {}).get("ID_V4L_CAPABILITIES")
        matched = name in NAMES
        capture = bool(caps and ":capture:" in caps)
        role = "engine" if drv in ENGINE_DRIVERS else ("camera" if capture else "other")
        nodes.append({"node": e.name, "driver": drv, "product_name": name, "capabilities": caps,
                      "bus": (props or {}).get("ID_BUS"),
                      "id_path": (props or {}).get("ID_PATH"), "udev": props is not None,
                      "role": role, "matched": matched})
    return nodes


def node_problems(nodes):
    probs = []
    for n in nodes:
        if not n["udev"]:
            probs.append(("block", "no_udev_data", f"{n['node']}: no udev record, product name unknown"))
        elif n["matched"] and n["capabilities"] and ":capture:" in n["capabilities"]:
            probs.append(("block", "capture_node_matched",
                          f"{n['node']} ({n['driver']}, \"{n['product_name']}\") is a capture device and its name is in the rule"))
        elif n["matched"] and n["driver"] not in ENGINE_DRIVERS:
            probs.append(("block", "foreign_driver_matched",
                          f"{n['node']} ({n['driver']}, \"{n['product_name']}\") matches but is not an Apple engine driver"))
        elif n["role"] == "engine" and not n["matched"]:
            probs.append(("warn", "engine_not_covered",
                          f"{n['node']} ({n['driver']}, \"{n['product_name']}\") is an engine the rule does not name"))
    return probs


# ---- reports ----

def rule_source(paths):
    ok = paths.source.is_file() and sha256(paths.source) == RULE_SHA256
    return {"file": str(paths.source), "sha256": sha256(paths.source) if paths.source.is_file() else None,
            "expected_sha256": RULE_SHA256, "intact": ok, "names": list(NAMES)}


def load_state(paths):
    try:
        st = json.loads(paths.state.read_text())
    except (OSError, ValueError):
        return None
    return st if isinstance(st, dict) else None


def state_target(paths, state):
    """Where this tool installed the rule; the state file wins if XDG_CONFIG_HOME changed since."""
    t = Path(state.get("target") or paths.target)
    if t.name != RULE_NAME or t.parent.name != "wireplumber.conf.d" or not t.is_absolute():
        raise Refused(f"state {paths.state} names an unexpected target {t}")
    return t


def preflight(paths):
    probs = []
    src = rule_source(paths)
    if not src["intact"]:
        probs.append(("block", "rule_source_changed", f"{paths.source} does not match sha256 {RULE_SHA256}"))
    nodes = video_nodes(paths)
    probs += node_problems(nodes)
    frags = dropins(paths)
    for f in frags:
        name = os.path.basename(f["path"])
        if name == OLD_RULE_NAME or (f["v4l2_rules"] and OLD_RULE_MARK in f["v4l2_rules"]):
            probs.append(("block", "old_prefix_rule_present",
                          f"{f['path']} holds the prefix rule; remove it first (devices/README.md, rollback)"))
        elif "monitor.v4l2.rules" in f["sections"]:
            probs.append(("block", "other_v4l2_rules", f"{f['path']} also defines monitor.v4l2.rules"))
        if f["disables_v4l2_monitor"]:
            probs.append(("warn", "v4l2_monitor_disabled", f"{f['path']} disables monitor.v4l2; the rule would have no effect"))
        if name == RULE_NAME:
            probs.append(("block", "same_name_elsewhere", f"{f['path']} has the rule's file name"))
    target = {"path": str(paths.target), "exists": os.path.lexists(paths.target)}
    state = load_state(paths)
    if target["exists"]:
        target["symlink"] = paths.target.is_symlink()
        target["sha256"] = sha256(paths.target) if paths.target.is_file() else None
        if state is None:
            probs.append(("block", "target_exists", f"{paths.target} exists and was not installed by this tool"))
        elif target["sha256"] != RULE_SHA256 or target["symlink"]:
            probs.append(("block", "target_changed", f"{paths.target} differs from the packaged rule"))
    main_override = paths.user_wp / "wireplumber.conf"
    notes = []
    if main_override.is_file():
        notes.append(f"{main_override} replaces the system wireplumber.conf (drop-ins still load)")
    if os.environ.get("WIREPLUMBER_CONFIG_DIR"):
        notes.append("WIREPLUMBER_CONFIG_DIR is set in this shell; the session's WirePlumber may use other directories")
    engines = [n for n in nodes if n["role"] == "engine"]
    live_names = sorted({n["product_name"] for n in nodes if n["matched"]})
    return {"schema": SCHEMA, "kind": "preflight", "tool_version": VERSION, "rule": src,
            "nodes": nodes,
            "summary": {"video_nodes": len(nodes), "engine_nodes": len(engines),
                        "engine_nodes_matched": sum(n["matched"] for n in engines),
                        "matched_nodes": [n["node"] for n in nodes if n["matched"]],
                        "unmatched_nodes": [n["node"] for n in nodes if not n["matched"]],
                        "rule_names_live": live_names,
                        "rule_names_not_live": [x for x in NAMES if x not in live_names]},
            "dropins": frags, "target": target,
            "state": {"path": str(paths.state), "exists": state is not None},
            "problems": [{"severity": s, "id": i, "detail": d} for s, i, d in probs], "notes": notes}


def print_nodes(rep):
    for n in rep["nodes"]:
        mark = "disable" if n["matched"] else "keep"
        print(f"  {n['node']:<8} {mark:<8} {str(n['driver']):<13} {n['role']:<7} "
              f"\"{n['product_name']}\" caps={n['capabilities']}")


def print_problems(rep):
    for p in rep["problems"]:
        print(f"  {p['severity'].upper()}: {p['id']}: {p['detail']}")
    for n in rep.get("notes", []):
        print(f"  note: {n}")


def write_json(path, obj):
    if path:
        Path(path).write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n")


def cmd_preflight(paths, args):
    rep = preflight(paths)
    s = rep["summary"]
    print(f"rule {RULE_NAME}: {'intact' if rep['rule']['intact'] else 'CHANGED'} ({len(NAMES)} exact names)")
    print(f"video nodes: {s['video_nodes']}, engines: {s['engine_nodes']}, "
          f"engines the rule disables: {s['engine_nodes_matched']}")
    print_nodes(rep)
    print(f"names not present now: {', '.join(s['rule_names_not_live']) or 'none'}")
    print(f"WirePlumber drop-ins seen: {len(rep['dropins'])}")
    for f in rep["dropins"]:
        print(f"  {f['path']}: {', '.join(f['sections']) or '(no sections)'}")
    t = rep["target"]
    print(f"target {t['path']}: {'EXISTS' if t['exists'] else 'absent'}; "
          f"state: {'present' if rep['state']['exists'] else 'absent'}")
    print_problems(rep)
    write_json(args.json, rep)
    return 1 if rep["problems"] else 0


def refuse_on(rep, ids=None):
    blocks = [p for p in rep["problems"] if p["severity"] == "block" and (ids is None or p["id"] in ids)]
    if blocks:
        raise Refused("; ".join(f"{p['id']}: {p['detail']}" for p in blocks))


def created_parents(path):
    """Directories that do not exist yet, outermost first."""
    missing = []
    p = path
    while not p.exists():
        missing.append(p)
        p = p.parent
    return list(reversed(missing))


def excl_write(path, data, mode):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


def cmd_install(paths, args):
    rep = preflight(paths)
    state = load_state(paths)
    if state and os.path.lexists(paths.target):
        if paths.target.is_file() and not paths.target.is_symlink() and sha256(paths.target) == RULE_SHA256 \
                and state.get("rule_sha256") == RULE_SHA256:
            print(f"already installed: {paths.target} (verify with: m2m_rule.py verify)")
            return 0
        raise Refused(f"{paths.target} differs from the installed rule; not touching it (see verify)")
    if state:
        raise Refused(f"state {paths.state} exists but the rule file is gone; run undo --apply to clear it")
    if os.path.lexists(paths.target):
        raise Refused(f"{paths.target} already exists and was not installed by this tool; not overwriting")
    refuse_on(rep)
    data = paths.source.read_bytes()
    if hashlib.sha256(data).hexdigest() != RULE_SHA256:
        raise Refused("rule source changed while reading")
    snap = snapshot(paths)
    dirs = created_parents(paths.confd)
    sdirs = created_parents(paths.state_dir)
    print(f"{'' if args.apply else 'dry run: would '}install {paths.target} (sha256 {RULE_SHA256[:16]}...)")
    print(f"  disables {len(rep['summary']['matched_nodes'])} node(s) now: "
          f"{' '.join(rep['summary']['matched_nodes']) or 'none'}; "
          f"keeps: {' '.join(rep['summary']['unmatched_nodes']) or 'none'}")
    print(f"  guards {len(snap)} other WirePlumber/PipeWire config file(s) by hash; changes none of them")
    for p in rep["problems"]:
        print(f"  {p['severity'].upper()}: {p['id']}: {p['detail']}")
    if not args.apply:
        print(f"  would create: {' '.join(map(str, dirs)) or '(directories exist)'}")
        print(f"  would record state: {paths.state}")
        print("  nothing written. WirePlumber is not restarted; the rule applies from its next start (next login).")
        return 0
    for d in dirs + sdirs:
        os.mkdir(d, 0o700 if d in sdirs else 0o755)
    try:
        excl_write(paths.target, data, 0o644)
    except FileExistsError:
        raise Refused(f"{paths.target} appeared during install; not overwriting")
    if sha256(paths.target) != RULE_SHA256:
        os.unlink(paths.target)
        print("installed bytes did not verify; removed again", file=sys.stderr)
        return 1
    st = {"schema": STATE_SCHEMA, "tool_version": VERSION, "installed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "target": str(paths.target), "rule_sha256": RULE_SHA256, "created_dirs": [str(d) for d in dirs],
          "created_state_dirs": [str(d) for d in sdirs],
          "guarded": snap, "disabled_at_install": rep["summary"]["matched_nodes"],
          "kept_at_install": rep["summary"]["unmatched_nodes"]}
    try:
        excl_write(paths.state, (json.dumps(st, indent=1, sort_keys=True) + "\n").encode(), 0o600)
    except OSError as e:
        os.unlink(paths.target)
        raise Refused(f"cannot record state ({e}); rule removed again")
    print(f"installed. state: {paths.state}")
    print("WirePlumber was not restarted; the rule applies from its next start (next login).")
    print(f"rollback: {sys.argv[0]} undo --apply   (or delete {paths.target} before logging in again)")
    return 0


def verify(paths):
    state = load_state(paths)
    probs, notes = [], []
    if state is None:
        return None
    t = state_target(paths, state)
    if not os.path.lexists(t):
        probs.append(("block", "rule_missing", f"{t} is gone"))
    elif t.is_symlink() or not t.is_file():
        probs.append(("block", "rule_not_regular", f"{t} is not a regular file"))
    elif sha256(t) != state.get("rule_sha256") or sha256(t) != RULE_SHA256:
        probs.append(("block", "rule_changed", f"{t} changed since install"))
    now = snapshot(paths)
    now.pop(str(t), None)
    before = state.get("guarded", {})
    for f in sorted(set(before) | set(now)):
        b, n = before.get(f), now.get(f)
        if n is None:
            probs.append(("warn", "guarded_file_removed", f"{f} removed since install (not by this tool)"))
        elif b is None:
            probs.append(("warn", "guarded_file_added", f"{f} added since install"))
        elif b.get("kind") != n["kind"] or b.get("link") != n.get("link"):
            probs.append(("warn", "guarded_file_changed", f"{f} changed type or link target since install"))
        elif b.get("sha256") != n["sha256"]:
            if n["kind"] == "link":
                notes.append(f"{f} -> {n['link']}: generated content changed (managed by its owner, e.g. speakerguardd)")
            else:
                probs.append(("warn", "guarded_file_changed", f"{f} changed since install (not by this tool)"))
    nodes = video_nodes(paths)
    probs += node_problems(nodes)
    for f in dropins(paths):
        if f["path"] == str(t):
            continue
        if "monitor.v4l2.rules" in f["sections"]:
            probs.append(("block", "other_v4l2_rules", f"{f['path']} also defines monitor.v4l2.rules"))
        if f["disables_v4l2_monitor"]:
            probs.append(("warn", "v4l2_monitor_disabled", f"{f['path']} disables monitor.v4l2"))
    matched = [n["node"] for n in nodes if n["matched"]]
    if matched != state.get("disabled_at_install"):
        notes.append(f"nodes the rule disables changed: {state.get('disabled_at_install')} -> {matched}")
    return {"schema": SCHEMA, "kind": "verify", "tool_version": VERSION, "target": str(t),
            "installed_utc": state.get("installed_utc"), "guarded_files": len(now), "nodes": nodes,
            "problems": [{"severity": s, "id": i, "detail": d} for s, i, d in probs], "notes": notes}


def cmd_verify(paths, args):
    rep = verify(paths)
    if rep is None:
        print(f"not installed by this tool (no state at {paths.state}); "
              f"rule file {'present' if os.path.lexists(paths.target) else 'absent'}")
        return 2
    print(f"installed {rep['installed_utc']}: {rep['target']}")
    print_nodes(rep)
    print(f"guarded config files: {rep['guarded_files']}")
    print_problems(rep)
    print("ok" if not rep["problems"] else f"{len(rep['problems'])} problem(s)")
    write_json(args.json, rep)
    return 1 if rep["problems"] else 0


def cmd_undo(paths, args):
    state = load_state(paths)
    t = state_target(paths, state) if state else paths.target
    exists = os.path.lexists(t)
    if state is None:
        if exists:
            raise Refused(f"{t} was not installed by this tool (no state); leaving it")
        print("nothing installed")
        return 0
    if exists:
        if t.is_symlink() or not t.is_file():
            raise Refused(f"{t} is not a regular file; leaving it")
        if sha256(t) != state.get("rule_sha256") or sha256(t) != RULE_SHA256:
            raise Refused(f"{t} changed since install; leaving it (compare with {paths.source})")
    verb = "" if args.apply else "dry run: would "
    print(f"{verb}remove {t}" if exists else f"{t} already gone; {verb}clear state")
    dirs = [Path(d) for d in reversed(state.get("created_dirs", []))]
    if not args.apply:
        print(f"  would then remove empty directories it created: {' '.join(map(str, dirs)) or 'none'}")
        print(f"  would remove state {paths.state}")
        print("  nothing changed. Other files are never touched.")
        return 0
    if exists:
        os.unlink(t)
    for d in dirs:
        try:
            os.rmdir(d)
        except OSError:
            pass
    os.unlink(paths.state)
    for d in [paths.state_dir] + [Path(x) for x in reversed(state.get("created_state_dirs", []))]:
        try:
            os.rmdir(d)
        except OSError:
            pass
    print("removed. WirePlumber was not restarted; without the rule the engines appear again from its next start.")
    return 0


def cmd_status(paths, args):
    state = load_state(paths)
    t = state_target(paths, state) if state else paths.target
    src = rule_source(paths)
    print(f"m2m_rule.py {VERSION}; rule source {'intact' if src['intact'] else 'CHANGED'}")
    if os.path.lexists(t):
        same = t.is_file() and not t.is_symlink() and sha256(t) == RULE_SHA256
        print(f"rule file: {t} ({'matches' if same else 'DIFFERS from'} the packaged rule)")
    else:
        print(f"rule file: {t} absent")
    print(f"state: {paths.state if state else 'none'}" + (f", installed {state.get('installed_utc')}" if state else ""))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="m2m_rule.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"m2m_rule.py {VERSION}")
    ap.add_argument("--root", default="/", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd")
    for name in ("preflight", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--json", metavar="OUT")
    for name in ("install", "undo"):
        p = sub.add_parser(name)
        p.add_argument("--apply", action="store_true")
    sub.add_parser("status")
    args = ap.parse_args(argv)
    if args.cmd is None:
        ap.print_help()
        return 2
    if os.geteuid() == 0:
        print("per-user tool: run it as the desktop user, not root", file=sys.stderr)
        return 2
    if not os.environ.get("HOME", "").startswith("/"):
        print("HOME must be an absolute path", file=sys.stderr)
        return 2
    paths = Paths(args.root)
    try:
        return {"preflight": cmd_preflight, "install": cmd_install, "verify": cmd_verify,
                "undo": cmd_undo, "status": cmd_status}[args.cmd](paths, args)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
