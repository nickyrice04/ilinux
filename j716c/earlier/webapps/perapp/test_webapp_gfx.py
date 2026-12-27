# SPDX-License-Identifier: MIT
"""Tests for webapp_gfx.py against a temporary HOME only. Run: python3 -I -B perapp/test_webapp_gfx.py"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import webapp_gfx as w  # noqa: E402

V1 = {"chromium": "153.0.8010.36-1", "mesa-aurora": "1:26.3.0-1", "vulkan-aurora": "1:26.3.0-1",
      "omarchy-dev": "4.0.0-1", "omarchy-settings-dev": "4.0.0-1", "kernel": "7.3.0"}
OMARCHY_FLAGS = ("--ozone-platform=wayland\n--ozone-platform-hint=wayland\n--password-store=gnome-libsecret\n"
                 "--enable-features=TouchpadOverscrollHistoryNavigation,OverlayScrollbar\n--no-default-browser-check\n")


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="webapp-gfx-test-")
        self.home = Path(self.tmp.name)
        (self.home / ".config").mkdir()
        (self.home / ".config/chromium-flags.conf").write_text(OMARCHY_FLAGS)
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for k in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME"):
            os.environ.pop(k, None)
        self.ver = mock.patch.object(w, "versions", return_value=dict(V1))
        self.ver.start()

    def tearDown(self):
        self.ver.stop()
        self.env.stop()
        self.tmp.cleanup()

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = w.main(["--home", str(self.home), *args])
        return rc, out.getvalue() + err.getvalue()

    def files(self):
        return sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*") if p.is_file())

    def test_plan_and_dry_install_write_nothing(self):
        before = self.files()
        rc, out = self.run_tool("plan", "Video Site", "https://video.example/watch?v=1", "--profile", "angle-vulkan")
        self.assertEqual(rc, 0)
        self.assertIn("--enable-features=TouchpadOverscrollHistoryNavigation,OverlayScrollbar,Vulkan,VulkanFromANGLE,DefaultANGLEVulkan", out)
        rc, out = self.run_tool("install", "Video Site", "https://video.example/", "--profile", "software")
        self.assertEqual(rc, 0)
        self.assertIn("add --apply", out)
        self.assertEqual(self.files(), before)

    def test_install_verify_undo_cycle(self):
        rc, out = self.run_tool("install", "Video Site", "https://video.example/a%20b", "--profile", "angle-vulkan", "--apply")
        self.assertEqual(rc, 0, out)
        d = self.home / ".local/share/applications/webapp-gfx-video-site.desktop"
        m = self.home / ".local/state/webapp-gfx/video-site.json"
        text = d.read_text()
        exec_line = next(l for l in text.splitlines() if l.startswith("Exec="))
        self.assertIn(f"--user-data-dir={self.home}/.local/share/webapp-gfx/profiles/video-site", exec_line)
        self.assertIn("--app=https://video.example/a%%20b", exec_line)
        self.assertIn("--use-angle=vulkan", exec_line)
        self.assertNotIn("omarchy-launch-webapp", text)       # omarchy-webapp-remove-all leaves it alone
        self.assertNotIn("omarchy-webapp-handler", text)
        for bad in ("no-sandbox", "ignore-gpu-blocklist", "unsafe", "disable-gpu-sandbox"):
            self.assertNotIn(bad, text)
        man = json.loads(m.read_text())
        self.assertEqual(man["versions"], V1)
        # never overwrites
        rc, out = self.run_tool("install", "Video Site", "https://other.example/", "--profile", "software", "--apply")
        self.assertEqual(rc, 3)
        self.assertEqual(d.read_text(), text)
        self.assertEqual(self.run_tool("verify")[0], 0)
        # an update: requalify
        with mock.patch.object(w, "versions", return_value=dict(V1, chromium="154.0.1-1")):
            rc, out = self.run_tool("requalify")
        self.assertEqual(rc, 1)
        self.assertIn("chromium: 153.0.8010.36-1 -> 154.0.1-1", out)
        self.assertIn("run_trial.sh", out)
        # Omarchy changes its features: the merged list is stale
        (self.home / ".config/chromium-flags.conf").write_text(OMARCHY_FLAGS.replace("OverlayScrollbar", "OverlayScrollbar,NewThing"))
        rc, out = self.run_tool("verify", "Video Site")
        self.assertEqual(rc, 1)
        self.assertIn("features changed", out)
        # undo keeps the profile unless asked
        prof = self.home / ".local/share/webapp-gfx/profiles/video-site"
        (prof / "Default").mkdir(parents=True)
        rc, out = self.run_tool("undo", "Video Site")
        self.assertIn("dry run", out)
        self.assertTrue(d.exists())
        rc, out = self.run_tool("undo", "Video Site", "--apply")
        self.assertEqual(rc, 0, out)
        self.assertFalse(d.exists())
        self.assertFalse(m.exists())
        self.assertTrue(prof.exists())

    def test_undo_leaves_changed_launcher_and_purges_only_its_profile(self):
        self.assertEqual(self.run_tool("install", "Mail", "https://mail.example/", "--profile", "software", "--apply")[0], 0)
        d = self.home / ".local/share/applications/webapp-gfx-mail.desktop"
        d.write_text(d.read_text() + "# edited by the user\n")
        prof = self.home / ".local/share/webapp-gfx/profiles/mail"
        prof.mkdir(parents=True)
        other = self.home / ".local/share/webapp-gfx/profiles/other"
        other.mkdir()
        rc, out = self.run_tool("undo", "Mail", "--purge-profile", "--apply")
        self.assertEqual(rc, 1)
        self.assertTrue(d.exists())
        self.assertFalse(prof.exists())
        self.assertTrue(other.exists())

    def test_rejects_bad_input(self):
        for url in ('https://x.example/"; rm -rf ~', "http://x.example/", "https://x.example/a b", "https://x.example/$(id)",
                    "file:///etc/passwd", "https://x.example/`id`"):
            self.assertEqual(self.run_tool("plan", "App", url, "--profile", "default")[0], 3, url)
        for name in ("../x", "", "a" * 41, "x/y", "My app\n"):
            self.assertEqual(self.run_tool("plan", name, "https://x.example/", "--profile", "default")[0], 3, name)
        self.assertEqual(self.files(), [".config/chromium-flags.conf"])

    def test_manifest_cannot_redirect_undo(self):
        self.assertEqual(self.run_tool("install","App","https://app.example/","--profile","default","--apply")[0],0)
        path=w.paths(self.home)["state"]/"app.json"
        m=json.loads(path.read_text())
        external=self.home/"unrelated.desktop"
        external.write_bytes(Path(m["desktop_path"]).read_bytes())
        for key,value in (("desktop_path",str(external)),("profile_dir",str(self.home)),("slug","..")):
            path.write_text(json.dumps({**m,key:value}))
            self.assertEqual(self.run_tool("undo","App","--apply")[0],3)
            self.assertTrue(external.exists())
            self.assertTrue(path.exists())
            self.assertTrue(Path(m["desktop_path"]).exists())

    def test_undo_rejects_redirected_profile_root(self):
        self.assertEqual(self.run_tool("install","App","https://app.example/","--profile","default","--apply")[0],0)
        p=w.paths(self.home)["profiles"]
        other=self.home/"external/app"
        other.mkdir(parents=True)
        p.parent.mkdir(exist_ok=True,parents=True)
        p.symlink_to(other.parent,target_is_directory=True)
        self.assertEqual(self.run_tool("undo","App","--purge-profile","--apply")[0],3)
        self.assertTrue(other.is_dir())

    def test_profiles_are_safe_and_features_merge_last_wins(self):
        for k, p in w.PROFILES.items():
            self.assertFalse([f for f in p["flags"] if w.DENY.match(f)], k)
        conf = self.home / "f.conf"
        conf.write_text("--enable-features=A,B\n# --enable-features=X\n--enable-features=C\n")
        self.assertEqual(w.conf_features(conf), ["C"])
        self.assertEqual(w.desktop_quote("a b%"), '"a b%%"')


if __name__ == "__main__":
    unittest.main(verbosity=2)
