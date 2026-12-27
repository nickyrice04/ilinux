#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reversible, per-browser opt-in for Chromium's PipeWire camera path.

  chromium_pipewire_camera.py status  [--flags-file F] [--json]
  chromium_pipewire_camera.py enable  [--flags-file F] [--apply]
  chromium_pipewire_camera.py disable [--flags-file F] [--apply]

enable adds WebRtcPipeWireCamera to the --enable-features switch Chromium will
actually use. Arch's chromium launcher reads /etc/chromium-flags.conf, then
$XDG_CONFIG_HOME/chromium-flags.conf, one line at a time with g_shell_parse_argv
(lines starting with # or with unbalanced quotes are skipped), and Chromium
keeps only the last copy of a repeated switch (base/command_line.cc). A second
--enable-features line would therefore silently drop every feature on the
first one (Omarchy's default file has five), so this tool merges into the
effective switch and never adds a duplicate. It refuses instead of overriding:
when the feature is listed in --disable-features, when the effective switch is
in the system file, when the switch is quoted so it cannot be edited exactly,
when the flags file is a symlink, and when run as root.

Without --apply nothing is written; the planned change is shown with values of
other switches hidden. With --apply the original file is kept (mode 0600) under
$XDG_STATE_HOME/device-readiness/ and disable puts it back byte for byte, or,
if the file was edited since, removes only what enable added. Chromium itself
falls back to V4L2 when the camera portal is missing, denied or lists no camera
(media/capture/video/linux/video_capture_device_factory_linux.cc).
Exit: 0 done or nothing to do, 2 usage or environment error, 3 refused.
"""
import argparse
import difflib
import hashlib
import json
import os
import shlex
import sys
import tempfile
import time
from pathlib import Path

FEATURE = "WebRtcPipeWireCamera"
MARKER = "# chromium_pipewire_camera.py: opt-in to the PipeWire camera portal; undo with 'disable'"
SCHEMA = "chromium-pipewire-camera/1"
SHOWN = ("enable-features", "disable-features")


class Refused(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lines_of(text):
    """Split on \\n only, keeping it, as the launcher's line reader does."""
    out, start = [], 0
    while start < len(text):
        j = text.find("\n", start)
        end = len(text) if j < 0 else j + 1
        out.append(text[start:end])
        start = end
    return out


def comment_start(line):
    """Index where a g_shell_parse_argv comment starts: '#' at the start of a token, unquoted."""
    quote, esc, prev_space = None, False, True
    for i, c in enumerate(line):
        if esc:
            esc, prev_space = False, False
            continue
        if quote:
            if c == "\\" and quote == '"':
                esc = True
            elif c == quote:
                quote = None
            continue
        if c == "\\":
            esc, prev_space = True, False
        elif c in "'\"":
            quote, prev_space = c, False
        elif c == "#" and prev_space:
            return i
        else:
            prev_space = c in " \t"
    return len(line)


def tokens_of_line(raw):
    """Tokens of one line, or None when the launcher skips it."""
    line = raw.rstrip("\r\n")
    if line.lstrip().startswith("#") or not line.strip():
        return None
    try:
        toks = shlex.split(line[:comment_start(line)], comments=False, posix=True)
    except ValueError:  # unbalanced quotes
        return None
    return toks or None


def split_switch(token):
    """(name, value or None) for --name[=value] / -name[=value], else None."""
    for prefix in ("--", "-"):
        if token.startswith(prefix) and len(token) > len(prefix) and token[len(prefix)] != "-":
            name, eq, value = token[len(prefix):].partition("=")
            return name, (value if eq else None)
    return None


def feature_names(value):
    names = []
    for entry in (value or "").split(","):
        name = entry.strip().lstrip("*").split("<")[0].split(":")[0]
        if name:
            names.append(name)
    return names


def tokens_of(text):
    return [t for raw in lines_of(text or "") for t in (tokens_of_line(raw) or [])]


def scan(files):
    """files: [(kind, path, text or None)] in launcher order -> effective switches, switch names."""
    eff = {name: None for name in SHOWN}
    names = set()
    for kind, path, text in files:
        for i, raw in enumerate(lines_of(text or "")):
            for t in tokens_of_line(raw) or []:
                sw = split_switch(t)
                if not sw:
                    continue
                names.add(sw[0])
                if sw[0] in eff:
                    eff[sw[0]] = {"kind": kind, "path": str(path), "line": i, "token": t, "value": sw[1]}
    return eff, sorted(names)


def check_edit(old_text, new_text, old_tok, new_tok):
    """The only allowed difference: one token replaced (or appended when old_tok is None,
    or removed when new_tok is None). Every other token keeps its value and order."""
    exp = tokens_of(old_text)
    if old_tok is None:
        exp.append(new_tok)
    else:
        i = len(exp) - 1 - exp[::-1].index(old_tok)
        if new_tok is None:
            del exp[i]
        else:
            exp[i] = new_tok
    if tokens_of(new_text) != exp:
        raise Refused("internal check failed: the edit would change more than the one switch")


def paths(args):
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    user = Path(os.path.abspath(args.flags_file or cfg / "chromium-flags.conf"))
    key = sha(str(user).encode())[:12]
    return user, Path(args.system_flags_file), state / "device-readiness" / "chromium-pipewire-camera" / key


def read_bytes(p):
    try:
        return p.read_bytes()
    except FileNotFoundError:
        return None


def decode(b):
    return None if b is None else b.decode("utf-8")


def guard(user):
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise Refused("run as the desktop user, not root")
    if user.is_symlink():
        raise Refused(f"{user} is a symlink; edit its target deliberately instead")
    if user.exists() and not user.is_file():
        raise Refused(f"{user} is not a regular file")
    if not user.parent.is_dir():
        raise Refused(f"{user.parent} does not exist")


def plan_enable(user_text, sys_text, user, system):
    eff, _ = scan([("system", system, sys_text), ("user", user, user_text)])
    dis, en = eff["disable-features"], eff["enable-features"]
    if dis and FEATURE in feature_names(dis["value"]):
        raise Refused(f"{FEATURE} is listed in --disable-features ({dis['kind']} file); left as you set it")
    if en and FEATURE in feature_names(en["value"]):
        return None, {"action": "none"}
    if en and en["kind"] == "system":
        raise Refused(f"the effective --enable-features is in {system}; a user line would replace it. "
                      "Add the feature there, or copy that list into your file first")
    text = user_text or ""
    if en is None:
        sep = "" if not text or text.endswith("\n") else "\n"
        line = f"--enable-features={FEATURE}"
        new = f"{text}{sep}{MARKER}\n{line}\n"
        check_edit(text, new, None, line)
        return new, {"action": "append-line", "line": line}
    lines = lines_of(text)
    raw = lines[en["line"]]
    pos = raw.rfind(en["token"])
    if pos < 0:
        raise Refused("the effective --enable-features is quoted or escaped; add the feature by hand")
    value = en["value"] or ""
    add = ("," if value and not value.endswith(",") else "") + FEATURE
    end = pos + len(en["token"])
    lines[en["line"]] = raw[:end] + add + raw[end:]
    new = "".join(lines)
    check_edit(text, new, en["token"], en["token"] + add)
    return new, {"action": "merge", "token_before": en["token"], "token_after": en["token"] + add}


def plan_remove(text, change):
    """Remove only the opt-in from a file edited after enable. None when it is gone."""
    lines = lines_of(text)
    if change["action"] == "append-line":
        idx = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == change["line"]]
        if idx:
            i = idx[-1]
            drop = {i} | ({i - 1} if i > 0 and lines[i - 1].rstrip("\r\n") == MARKER else set())
            new = "".join(ln for j, ln in enumerate(lines) if j not in drop)
            check_edit(text, new, change["line"], None)
            return new
    for i in range(len(lines) - 1, -1, -1):
        for t in reversed(tokens_of_line(lines[i]) or []):
            sw = split_switch(t)
            if not (sw and sw[0] == "enable-features" and FEATURE in feature_names(sw[1])):
                continue
            kept = [e for e in sw[1].split(",") if feature_names(e) != [FEATURE]]
            new_tok = t.split("=", 1)[0] + "=" + ",".join(kept)
            pos = lines[i].rfind(t)
            if pos < 0:
                raise Refused("the switch holding the feature is quoted; remove it by hand")
            lines[i] = lines[i][:pos] + new_tok + lines[i][pos + len(t):]
            new = "".join(lines)
            check_edit(text, new, t, new_tok)
            return new
    return None


def redact(raw):
    toks = tokens_of_line(raw)
    if toks is None:
        return "# (comment)" if raw.lstrip().startswith("#") else raw.rstrip("\r\n")
    shown = []
    for t in toks:
        sw = split_switch(t)
        if sw is None:
            shown.append("<argument>")
        elif sw[0] in SHOWN or sw[1] is None:
            shown.append(t)
        else:
            shown.append(f"--{sw[0]}=<hidden>")
    return " ".join(shown)


def show_diff(path, old, new):
    a = [redact(x) + "\n" for x in lines_of(decode(old) or "")]
    b = [redact(x) + "\n" for x in lines_of(decode(new) or "")]
    out = "".join(difflib.unified_diff(a, b, f"{path} (now)", f"{path} (planned)", n=0))
    sys.stdout.write(out or "(no change)\n")


def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def write_atomic(path, data, mode):
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def cmd_status(args):
    user, system, state_dir = paths(args)
    ub, sb = read_bytes(user), read_bytes(system)
    files = [("system", system, decode(sb)), ("user", user, decode(ub))]
    eff, names = scan(files)
    en, dis = eff["enable-features"], eff["disable-features"]
    if dis and FEATURE in feature_names(dis["value"]):
        mode = "disabled by --disable-features"
    elif en and FEATURE in feature_names(en["value"]):
        mode = "enabled"
    else:
        mode = "off (Chromium default: direct V4L2 capture)"
    sf = state_dir / "state.json"
    state = json.loads(sf.read_text()) if sf.exists() else None
    rep = {"schema": SCHEMA, "feature": FEATURE, "pipewire_camera": mode,
           "flags_files": [{"kind": k, "path": str(p), "exists": t is not None} for k, p, t in files],
           "effective_enable_features": {"features": feature_names(en["value"]) if en else [],
                                         "from": f"{en['kind']} file line {en['line'] + 1}" if en else None},
           "effective_disable_features": feature_names(dis["value"]) if dis else [],
           "switch_names": names,
           "optin": None if state is None else {"action": state["change"]["action"], "applied": state["applied"],
                                                "file_unchanged_since": sha(ub or b"") == state["after_sha256"]}}
    if args.json:
        print(json.dumps(rep, indent=1))
    else:
        print(f"{FEATURE}: {mode}")
        for f in rep["flags_files"]:
            print(f"{f['kind']} flags file: {f['path']} ({'present' if f['exists'] else 'absent'})")
        print("effective --enable-features: " + (", ".join(rep["effective_enable_features"]["features"]) or "(none)"))
        if rep["optin"]:
            print(f"opt-in recorded by this tool: {json.dumps(rep['optin'])}")
    return 0


def cmd_enable(args):
    user, system, state_dir = paths(args)
    guard(user)
    ub, sb = read_bytes(user), read_bytes(system)
    if (state_dir / "state.json").exists():
        eff, _ = scan([("system", system, decode(sb)), ("user", user, decode(ub))])
        if eff["enable-features"] and FEATURE in feature_names(eff["enable-features"]["value"]):
            print(f"{FEATURE} is already enabled by this tool; nothing to do")
            return 0
        raise Refused(f"a stale opt-in record is in {state_dir}; run 'disable --apply' to clear it first")
    new, change = plan_enable(decode(ub), decode(sb), user, system)
    if new is None:
        print(f"{FEATURE} is already enabled; nothing to do")
        return 0
    nb = new.encode("utf-8")
    show_diff(user, ub, nb)
    if not args.apply:
        print("dry run: nothing written (add --apply)")
        return 0
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if ub is not None:
        write_private(state_dir / "before", ub)
    mode = user.stat().st_mode & 0o7777 if ub is not None else 0o644
    state = {"schema": SCHEMA, "flags_file": str(user), "existed": ub is not None,
             "before_sha256": sha(ub) if ub is not None else None, "after_sha256": sha(nb), "mode": mode,
             "change": change, "applied": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    write_private(state_dir / "state.json", (json.dumps(state, indent=1) + "\n").encode())
    write_atomic(user, nb, mode)
    print(f"enabled; restart Chromium to use it. Undo: {Path(sys.argv[0]).name} disable --apply")
    return 0


def clear_state(state_dir):
    for f in ("state.json", "before"):
        (state_dir / f).unlink(missing_ok=True)
    try:
        state_dir.rmdir()
    except OSError:
        pass


def cmd_disable(args):
    user, system, state_dir = paths(args)
    guard(user)
    sf = state_dir / "state.json"
    ub = read_bytes(user)
    if not sf.exists():
        eff, _ = scan([("user", user, decode(ub))])
        if eff["enable-features"] and FEATURE in feature_names(eff["enable-features"]["value"]):
            raise Refused(f"{FEATURE} is in {user} but was not added by this tool; left as it is")
        print("no opt-in recorded and the feature is not enabled; nothing to do")
        return 0
    state = json.loads(sf.read_text())
    if ub is not None and sha(ub) == state["after_sha256"]:
        if state["existed"]:
            target = (state_dir / "before").read_bytes()
            if sha(target) != state["before_sha256"]:
                raise Refused(f"the saved original in {state_dir} does not match its recorded hash")
            how = "restored the original file byte for byte"
        else:
            target = None
            how = "removed the file that enable created"
        show_diff(user, ub, target)
    else:
        new = plan_remove(decode(ub), state["change"]) if ub is not None else None
        if new is None:
            print("the file no longer holds the opt-in (replaced or edited, e.g. by omarchy-refresh-chromium); "
                  "nothing to undo")
            if args.apply:
                clear_state(state_dir)
                print("cleared this tool's record")
            return 0
        target = new.encode("utf-8")
        how = "the file was edited after enable: removed only the feature enable added"
        show_diff(user, ub, target)
    if not args.apply:
        print("dry run: nothing written (add --apply)")
        return 0
    if target is None:
        user.unlink()
    else:
        write_atomic(user, target, state.get("mode", 0o644))
    clear_state(state_dir)
    print(f"disabled: {how}; restart Chromium")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("status", "enable", "disable"))
    ap.add_argument("--flags-file", help="per-browser flags file (default $XDG_CONFIG_HOME/chromium-flags.conf)")
    ap.add_argument("--system-flags-file", default="/etc/chromium-flags.conf", help=argparse.SUPPRESS)
    ap.add_argument("--apply", action="store_true", help="write the change (default: dry run)")
    ap.add_argument("--json", action="store_true", help="status as JSON")
    args = ap.parse_args(argv)
    try:
        return {"status": cmd_status, "enable": cmd_enable, "disable": cmd_disable}[args.command](args)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3
    except (OSError, UnicodeDecodeError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
