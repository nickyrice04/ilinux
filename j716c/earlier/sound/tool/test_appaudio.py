# SPDX-License-Identifier: MIT
"""Offline tests for appaudio.py. A temporary HOME and XDG directories only; no audio
service, no real launcher or user file is read or written.

  python3 -I -B tool/test_appaudio.py
"""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import appaudio as aa  # noqa: E402

FAKE_VERSIONS = {"pipewire": "1:1.6.11-2.3", "wireplumber": "0.5.18-1", "kernel": "test"}


class Env:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.sysdata = root / "usr-share"
        (self.sysdata / "applications").mkdir(parents=True)
        self.home.mkdir()
        self.patch = mock.patch.dict(os.environ, {
            "HOME": str(self.home), "XDG_DATA_HOME": str(self.home / ".local/share"),
            "XDG_STATE_HOME": str(self.home / ".local/state"), "XDG_DATA_DIRS": str(self.sysdata)},
            clear=False)
        self.patch.start()
        self.vpatch = mock.patch.object(aa, "versions", lambda: dict(FAKE_VERSIONS))
        self.vpatch.start()
        return self

    def app(self, did="org.example.Editor.desktop", exec_line="editor %F", extra=""):
        p = self.sysdata / "applications" / did
        p.write_text("[Desktop Entry]\nType=Application\nName=Editor\nExec=" + exec_line
                     + "\nIcon=editor\nTerminal=false\n" + extra)
        return p

    def __exit__(self, *exc):
        self.vpatch.stop()
        self.patch.stop()
        self.tmp.cleanup()


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = aa.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


class Profiles(unittest.TestCase):
    def test_profiles_only_touch_client_environment(self):
        allowed = {"PIPEWIRE_LATENCY", "PIPEWIRE_QUANTUM", "PIPEWIRE_PROPS", "PULSE_LATENCY_MSEC"}
        for name, p in aa.PROFILES.items():
            self.assertLessEqual(set(p["env"]), allowed, name)
            for v in p["env"].values():
                self.assertNotRegex(v, r"(?i)volume|mute|limit|channelmix\.disable|monitor", name)

    def test_pin_adds_dont_fallback_and_targets(self):
        env = aa.profile_env("video", "alsa_output.usb-Example_DAC-00.analog-stereo")
        self.assertEqual(env["PIPEWIRE_NODE"], "alsa_output.usb-Example_DAC-00.analog-stereo")
        self.assertEqual(env["PULSE_SINK"], env["PIPEWIRE_NODE"])
        self.assertEqual(env["PIPEWIRE_PROPS"],
                         "{ channelmix.normalize=true node.dont-fallback=true node.linger=true node.dont-move=true }")
        self.assertEqual(aa.profile_env("plain", "sgv2.voicing.j716")["PIPEWIRE_PROPS"],
                         "{ node.dont-fallback=true node.linger=true node.dont-move=true }")

    def test_raw_and_input_targets_refused(self):
        for bad in ("sgv2.amp.j716", "sgv2.protect.j716", "alsa_output.platform-sound.RawSpeakers",
                    "alsa_input.platform-sound.RawMics", "alsa_output.platform-sound.pro-output-1",
                    "alsa_input.usb-Mic-00.mono", "x.monitor", "bad name", "a;rm", "$HOME", ""):
            with self.assertRaises(aa.Refuse, msg=bad):
                aa.profile_env("plain", bad)
        for ok in ("sgv2.voicing.j716", "sgv2.spatial.j716", "bluez_output.00_11.1",
                   "alsa_output.platform-sound.HiFi__Headphones__sink"):
            aa.profile_env("plain", ok)

    def test_unknown_profile(self):
        with self.assertRaises(aa.Refuse):
            aa.profile_env("loud")

    def test_no_pin_with_daw_profiles(self):
        # The pin also holds recording streams (lab scenario pin-capture); DAWs record.
        for profile in ("daw", "daw-flexible"):
            with self.assertRaises(aa.Refuse, msg=profile):
                aa.profile_env(profile, "alsa_output.usb-Example_DAC-00.analog-stereo")
            self.assertNotIn("PIPEWIRE_NODE", aa.profile_env(profile))


class Launchers(unittest.TestCase):
    def test_plan_is_dry(self):
        with Env() as e:
            e.app()
            rc, out, _ = call("plan", "org.example.Editor.desktop", "--profile", "video")
            self.assertEqual(rc, 0)
            self.assertIn('Exec=env PIPEWIRE_LATENCY=1024/48000 "PIPEWIRE_PROPS={ channelmix.normalize=true }" editor %F', out)
            self.assertFalse((e.home / ".local").exists())

    def test_install_verify_undo_roundtrip(self):
        with Env() as e:
            src = e.app()
            before = src.read_bytes()
            rc, out, err = call("install", "org.example.Editor.desktop", "--profile", "daw", "--apply")
            self.assertEqual(rc, 0, err)
            apps = e.home / ".local/share/applications"
            (launcher,) = apps.glob("appaudio-*.desktop")
            text = launcher.read_text()
            self.assertIn("Name=Editor (audio: daw)", text)
            self.assertIn("Exec=env PIPEWIRE_QUANTUM=256/48000 editor %F", text)
            self.assertEqual(oct(launcher.stat().st_mode & 0o777), "0o600")
            (man,) = (e.home / ".local/state/appaudio").glob("*.json")
            m = json.loads(man.read_text())
            self.assertEqual(m["versions"], FAKE_VERSIONS)
            self.assertEqual(call("verify")[0], 0)
            # A second install of the same profile refuses instead of overwriting.
            self.assertEqual(call("install", "org.example.Editor.desktop", "--profile", "daw", "--apply")[0], 3)
            # Package update: verify asks for requalification; requalify records it.
            with mock.patch.object(aa, "versions", lambda: dict(FAKE_VERSIONS, pipewire="1:1.6.12-1")):
                rc, out, _ = call("verify")
                self.assertEqual(rc, 1)
                self.assertIn("requalify after update: pipewire 1:1.6.11-2.3 -> 1:1.6.12-1", out)
                self.assertEqual(call("requalify", m["name"], "--apply")[0], 0)
                self.assertEqual(call("verify")[0], 0)
            # App update changes its own launcher: verify says so.
            src.write_text(src.read_text().replace("editor %F", "editor --new %F"))
            rc, out, _ = call("verify")
            self.assertIn("source launcher changed", out)
            src.write_bytes(before)
            self.assertEqual(call("undo", m["name"])[0], 0)
            self.assertTrue(launcher.exists())
            self.assertEqual(call("undo", m["name"], "--apply")[0], 0)
            self.assertFalse(launcher.exists() or man.exists())
            self.assertEqual(src.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in apps.iterdir()), [])

    def test_edited_launcher_is_not_removed(self):
        with Env() as e:
            e.app()
            call("install", "org.example.Editor.desktop", "--profile", "game", "--apply")
            (launcher,) = (e.home / ".local/share/applications").glob("appaudio-*.desktop")
            launcher.write_text(launcher.read_text() + "# mine\n")
            name = json.loads(next((e.home / ".local/state/appaudio").glob("*.json")).read_text())["name"]
            rc, _, err = call("undo", name, "--apply")
            self.assertEqual(rc, 3)
            self.assertIn("edited", err)
            self.assertTrue(launcher.exists())

    def test_refusals(self):
        with Env() as e:
            e.app(did="org.example.Busd.desktop", extra="DBusActivatable=true\n")
            e.app(did="appaudio-x.desktop")
            for argv in (("plan", "../../etc/passwd", "--profile", "daw"),
                         ("plan", "missing.desktop", "--profile", "daw"),
                         ("plan", "org.example.Busd.desktop", "--profile", "daw"),
                         ("plan", "appaudio-x.desktop", "--profile", "daw"),
                         ("plan", "org.example.Busd.desktop", "--profile", "nope")):
                self.assertEqual(call(*argv)[0], 3, argv)

    def test_symlinked_state_dir_refused(self):
        with Env() as e:
            e.app()
            target = Path(e.tmp.name) / "elsewhere"
            target.mkdir()
            (e.home / ".local/state").mkdir(parents=True)
            (e.home / ".local/state/appaudio").symlink_to(target)
            rc, _, err = call("install", "org.example.Editor.desktop", "--profile", "daw", "--apply")
            self.assertEqual(rc, 3, err)
            self.assertEqual(list(target.iterdir()), [])
            # The launcher written before the refusal must not stay behind either.
            self.assertEqual(list((e.home / ".local/share/applications").glob("*")), [])

    def test_run_execs_with_profile_env(self):
        with Env():
            with mock.patch.object(aa.os, "execvpe") as ex:
                rc = aa.main(["run", "--profile", "game", "--", "mygame", "-x"])
            self.assertIsNone(rc)
            args = ex.call_args[0]
            self.assertEqual(args[:2], ("mygame", ["mygame", "-x"]))
            self.assertEqual(args[2]["PULSE_LATENCY_MSEC"], "30")
            self.assertEqual(args[2]["PIPEWIRE_LATENCY"], "512/48000")

    def test_run_with_pin_warns_about_recording(self):
        with Env():
            err = io.StringIO()
            with mock.patch.object(aa.os, "execvpe") as ex, mock.patch.object(aa.sys, "stderr", err):
                aa.main(["run", "--profile", "game", "--pin", "alsa_output.usb-Example_DAC-00.analog-stereo",
                         "--", "mygame"])
            self.assertEqual(ex.call_args[0][2]["PIPEWIRE_NODE"], "alsa_output.usb-Example_DAC-00.analog-stereo")
            self.assertIn("recording streams", err.getvalue())
            with mock.patch.object(aa.os, "execvpe") as ex, mock.patch.object(aa.sys, "stderr", io.StringIO()):
                self.assertEqual(aa.main(["run", "--profile", "daw", "--pin",
                                          "alsa_output.usb-Example_DAC-00.analog-stereo", "--", "mydaw"]), 3)
            ex.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=1)
