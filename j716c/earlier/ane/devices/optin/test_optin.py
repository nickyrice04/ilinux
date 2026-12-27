#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for chromium_pipewire_camera.py on throwaway flags files.

  python3 -I -B devices/optin/test_optin.py WORKDIR

Every case gets its own XDG_CONFIG_HOME, XDG_STATE_HOME and system flags path
under WORKDIR and runs the real CLI in a subprocess. Nothing outside WORKDIR is
read or written.
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "chromium_pipewire_camera.py"
F = "WebRtcPipeWireCamera"
# Omarchy's shipped config/chromium-flags.conf (omacom/omarchy, branch quattro), MIT,
# Copyright (c) David Heinemeier Hansson. Used verbatim as a fixture.
OMARCHY = """--ozone-platform=wayland
--ozone-platform-hint=wayland
--password-store=gnome-libsecret
--enable-features=TouchpadOverscrollHistoryNavigation,OverlayScrollbar,AcceleratedVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxZeroCopyGL,AcceleratedVideoEncoder
--load-extension=/usr/share/omarchy/default/chromium/extensions/copy-url,/usr/share/omarchy/default/chromium/extensions/yt-dlp,/usr/share/omarchy/default/chromium/extensions/whatsapp-slim
--no-default-browser-check
--no-first-run
"""
OMARCHY_FEATURES = ["TouchpadOverscrollHistoryNavigation", "OverlayScrollbar", "AcceleratedVideoDecodeLinuxGL",
                    "AcceleratedVideoDecodeLinuxZeroCopyGL", "AcceleratedVideoEncoder"]


class Case:
    def __init__(self, work, name):
        self.dir = work / name
        self.cfg, self.state = self.dir / "config", self.dir / "state"
        self.cfg.mkdir(parents=True)
        self.state.mkdir()
        self.flags = self.cfg / "chromium-flags.conf"
        self.system = self.dir / "etc-chromium-flags.conf"

    def run(self, *args):
        env = {"PATH": "/usr/bin", "HOME": str(self.dir), "XDG_CONFIG_HOME": str(self.cfg),
               "XDG_STATE_HOME": str(self.state), "LANG": "C.UTF-8"}
        p = subprocess.run([sys.executable, "-I", "-B", str(TOOL), *args, "--system-flags-file", str(self.system)],
                           env=env, capture_output=True, text=True, timeout=30)
        return p.returncode, p.stdout + p.stderr

    def status(self):
        code, out = self.run("status", "--json")
        assert code == 0, out
        return json.loads(out)

    def sha(self):
        return hashlib.sha256(self.flags.read_bytes()).hexdigest() if self.flags.exists() else None


def expect(cond, detail):
    if not cond:
        raise AssertionError(detail)


def t_omarchy_roundtrip(c):
    c.flags.write_text(OMARCHY)
    os.chmod(c.flags, 0o640)
    before = c.sha()
    code, out = c.run("enable")
    expect(code == 0 and "dry run" in out and c.sha() == before, f"dry run wrote or failed: {code} {out}")
    expect("gnome-libsecret" not in out and "/usr/share/omarchy" not in out, "diff leaked other switch values")
    code, out = c.run("enable", "--apply")
    expect(code == 0, out)
    text = c.flags.read_text()
    expect(text.count("--enable-features=") == 1, "a second --enable-features line was added")
    st = c.status()
    expect(st["pipewire_camera"] == "enabled", st)
    expect(st["effective_enable_features"]["features"] == OMARCHY_FEATURES + [F], st)
    expect([ln for ln in text.splitlines() if "enable-features" not in ln] ==
           [ln for ln in OMARCHY.splitlines() if "enable-features" not in ln], "other lines changed")
    expect(stat.S_IMODE(c.flags.stat().st_mode) == 0o640, "file mode not preserved")
    key_dirs = list((c.state / "device-readiness/chromium-pipewire-camera").iterdir())
    expect(len(key_dirs) == 1 and stat.S_IMODE(key_dirs[0].stat().st_mode) == 0o700, "state dir not 0700")
    expect(stat.S_IMODE((key_dirs[0] / "before").stat().st_mode) == 0o600, "saved original not 0600")
    blob = json.dumps(st)
    expect("gnome-libsecret" not in blob and "/usr/share/omarchy" not in blob, "status leaked switch values")
    code, out = c.run("enable", "--apply")
    expect(code == 0 and "already enabled" in out, f"second enable: {code} {out}")
    code, out = c.run("disable")
    expect(code == 0 and "dry run" in out and c.sha() != before, "disable dry run wrote")
    code, out = c.run("disable", "--apply")
    expect(code == 0 and c.sha() == before, f"not restored byte for byte: {out}")
    expect(stat.S_IMODE(c.flags.stat().st_mode) == 0o640, "mode changed by restore")
    expect(not (c.state / "device-readiness/chromium-pipewire-camera").exists() or
           not any((c.state / "device-readiness/chromium-pipewire-camera").iterdir()), "state left behind")


def t_no_file(c):
    code, out = c.run("enable", "--apply")
    expect(code == 0 and c.flags.exists(), out)
    expect(c.status()["effective_enable_features"]["features"] == [F], c.flags.read_text())
    code, out = c.run("disable", "--apply")
    expect(code == 0 and not c.flags.exists(), f"created file not removed: {out}")


def t_two_lines_last_wins(c):
    c.flags.write_text("--enable-features=Old1\n--ozone-platform=wayland\n--enable-features=Effective1,Effective2\n")
    code, out = c.run("enable", "--apply")
    expect(code == 0, out)
    lines = c.flags.read_text().splitlines()
    expect(lines[0] == "--enable-features=Old1", "the shadowed line was touched")
    expect(lines[2] == f"--enable-features=Effective1,Effective2,{F}", lines)


def t_user_disabled(c):
    c.flags.write_text(f"--enable-features=A\n--disable-features=B,{F}\n")
    before = c.sha()
    code, out = c.run("enable", "--apply")
    expect(code == 3 and c.sha() == before, f"{code} {out}")
    expect(c.status()["pipewire_camera"] == "disabled by --disable-features", "status wrong")


def t_already_by_user(c):
    c.flags.write_text(f"--enable-features=A,{F}\n")
    before = c.sha()
    code, out = c.run("enable", "--apply")
    expect(code == 0 and "already enabled" in out and c.sha() == before, out)
    code, out = c.run("disable", "--apply")
    expect(code == 3 and c.sha() == before, f"removed a user's own setting: {code} {out}")


def t_edited_after_merge(c):
    c.flags.write_text(OMARCHY)
    c.run("enable", "--apply")
    with c.flags.open("a") as f:
        f.write("--force-dark-mode\n")
    code, out = c.run("disable", "--apply")
    expect(code == 0 and "edited after enable" in out, out)
    text = c.flags.read_text()
    expect(text == OMARCHY + "--force-dark-mode\n", f"surgical undo wrong:\n{text}")


def t_edited_after_append(c):
    c.flags.write_text("--ozone-platform=wayland\n")
    c.run("enable", "--apply")
    text = c.flags.read_text().replace(f"--enable-features={F}", f"--enable-features={F},UserAdded")
    c.flags.write_text(text)
    code, out = c.run("disable", "--apply")
    expect(code == 0, out)
    st = c.status()
    expect(st["effective_enable_features"]["features"] == ["UserAdded"], st)


def t_replaced_by_refresh(c):
    c.flags.write_text(OMARCHY)
    c.run("enable", "--apply")
    c.flags.write_text(OMARCHY)  # omarchy-refresh-chromium copies the default back
    code, out = c.run("disable")
    expect(code == 0 and "nothing to undo" in out and c.sha() == hashlib.sha256(OMARCHY.encode()).hexdigest(), out)
    code, out = c.run("disable", "--apply")
    expect(code == 0 and "cleared" in out, out)
    code, out = c.run("enable")
    expect(code == 0 and "dry run" in out, f"stale record blocks enable: {code} {out}")


def t_symlink(c):
    real = c.dir / "real.conf"
    real.write_text("--enable-features=A\n")
    c.flags.symlink_to(real)
    code, out = c.run("enable", "--apply")
    expect(code == 3 and real.read_text() == "--enable-features=A\n", f"{code} {out}")


def t_quoting(c):
    c.flags.write_text('"--enable-features=A,B" --no-first-run\n')
    code, out = c.run("enable", "--apply")
    expect(code == 0, out)
    expect(c.status()["effective_enable_features"]["features"] == ["A", "B", F], c.flags.read_text())
    d = Case(c.dir, "inner")
    d.flags.write_text('--enable-features="A,B"\n')
    before = d.sha()
    code, out = d.run("enable", "--apply")
    expect(code == 3 and d.sha() == before, f"quoted value: {code} {out}")


def t_hash_inside_token(c):
    # g_shell_parse_argv: '#' starts a comment only at the start of a token.
    c.flags.write_text("--homepage=https://example.org/#top --enable-features=A # trailing comment\n")
    code, out = c.run("enable", "--apply")
    expect(code == 0, out)
    expect(c.flags.read_text() == f"--homepage=https://example.org/#top --enable-features=A,{F} # trailing comment\n",
           c.flags.read_text())
    expect("example.org" not in out, "diff leaked a switch value")


def t_system_file(c):
    c.system.write_text("--enable-features=SystemA\n")
    c.flags.write_text("--ozone-platform=wayland\n")
    before = c.sha()
    code, out = c.run("enable", "--apply")
    expect(code == 3 and c.sha() == before, f"{code} {out}")
    c.flags.write_text("--enable-features=UserB\n")  # user list already overrides the system one
    code, out = c.run("enable", "--apply")
    expect(code == 0 and c.status()["effective_enable_features"]["features"] == ["UserB", F], out)


def t_unbalanced_line_skipped(c):
    c.flags.write_text("--enable-features=Good\n--enable-features='Broken\n")
    code, out = c.run("enable", "--apply")
    expect(code == 0, out)
    lines = c.flags.read_text().splitlines()
    expect(lines == [f"--enable-features=Good,{F}", "--enable-features='Broken"], lines)


CASES = [t_omarchy_roundtrip, t_no_file, t_two_lines_last_wins, t_user_disabled, t_already_by_user,
         t_edited_after_merge, t_edited_after_append, t_replaced_by_refresh, t_symlink, t_quoting,
         t_hash_inside_token, t_system_file, t_unbalanced_line_skipped]


def main(workdir):
    work = Path(workdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    failed = 0
    for t in CASES:
        try:
            t(Case(work, t.__name__))
            print(f"PASS  {t.__name__}")
        except Exception as e:  # report every case
            failed += 1
            print(f"FAIL  {t.__name__}: {e}")
    print(f"{len(CASES) - failed}/{len(CASES)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
