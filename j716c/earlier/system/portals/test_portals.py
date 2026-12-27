"""Synthetic tests. No portal, bus, display, browser, subprocess or user setting is touched."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import portal_ready as ready

BUS = "org.freedesktop.impl.portal.desktop."
CASTS = "ScreenCast;Screenshot;GlobalShortcuts;InputCapture"


class Tree:
    """A made-up system that matches Omarchy's package defaults until a test changes it."""

    def __init__(self, folder):
        self.root, self.home = Path(folder), Path(folder) / "home/test"
        self.home.mkdir(parents=True)
        for name in ("pipewire", "hyprland-preview-share-picker", "hyprland-share-picker"):
            self.program("usr/bin/" + name)
        self.service("org.freedesktop.portal.Desktop", "xdg-desktop-portal")
        self.backend("hyprland", CASTS, "Hyprland;sway")
        self.backend("gtk", "FileChooser;Settings", "gnome")
        self.write("usr/share/xdg-desktop-portal/hyprland-portals.conf", "[preferred]\ndefault=hyprland;gtk")
        self.conf = self.home / ".config/xdg-desktop-portal/hyprland-portals.conf"
        self.write(self.conf, "[preferred]\ndefault=hyprland;gtk\n")
        self.xdph = self.home / ".config/hypr/xdph.conf"
        self.write(self.xdph, "screencopy {\n    allow_token_by_default = true\n"
                              "    custom_picker_binary = hyprland-preview-share-picker\n}\n")
        self.yaml = self.home / ".config/hyprland-preview-share-picker/config.yaml"
        self.write(self.yaml, "# note\nhide_token_restore: true\n")
        self.package("xdg-desktop-portal-hyprland", "1.4.1-2")
        self.package("pipewire", "1:1.6.11-2.3")

    def write(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def program(self, path):
        self.write(path, "")
        (self.root / path).chmod(0o755)

    def service(self, bus, name):
        self.program("usr/lib/" + name)
        self.write(f"usr/share/dbus-1/services/{bus}.service",
                   f"[D-BUS Service]\nName={bus}\nExec=/usr/lib/{name}\nSystemdService={name}.service\n")
        self.write(f"usr/lib/systemd/user/{name}.service", "[Service]\n")

    def backend(self, name, interfaces, used):
        full = ";".join(ready.IMPL + i for i in interfaces.split(";"))
        self.write(f"usr/share/xdg-desktop-portal/portals/{name}.portal",
                   f"[portal]\nDBusName={BUS}{name}\nInterfaces={full};\nUseIn={used};\n")
        self.service(BUS + name, "xdg-desktop-portal-" + name)

    def package(self, name, version):
        base = self.root / "var/lib/pacman/local"
        for old in base.glob(name + "-[0-9]*"):
            old.rmdir()
        (base / f"{name}-{version}").mkdir(parents=True)

    def check(self, desktop="Hyprland"):
        return ready.check(self.root, self.home, desktop)


class Ready(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=HERE, prefix=".test-")
        self.addCleanup(folder.cleanup)
        self.tree = Tree(folder.name)

    def expect(self, share, files, desktop="Hyprland"):
        report = self.tree.check(desktop)
        self.assertEqual((report["screen_share"]["ready"], report["file_picker"]["ready"]), (share, files), report)
        return report

    def test_omarchy_defaults(self):
        report = self.expect(True, True)
        self.assertEqual(report["screen_share"]["backend"], "hyprland")
        self.assertEqual(report["file_picker"]["backend"], "gtk")
        self.assertTrue(report["screen_share"]["picker"].endswith("/usr/bin/hyprland-preview-share-picker"))
        self.assertEqual(len(report["notes"]), 4)

    def test_picker_that_cannot_start(self):
        for value in ("gone-picker", "/opt/gone", "~/bin/picker"):
            self.tree.write(self.tree.xdph, f"screencopy:custom_picker_binary = {value}\n")
            report = self.expect(False, True)
            self.assertIn("look cancelled", report["screen_share"]["problems"][0])

    def test_picker_without_execute_bit(self):
        (self.tree.root / "usr/bin/hyprland-preview-share-picker").chmod(0o644)
        self.expect(False, True)

    def test_built_in_picker_without_settings(self):
        self.tree.xdph.unlink()
        report = self.expect(True, True)
        self.assertTrue(report["screen_share"]["picker"].endswith("/hyprland-share-picker"))
        self.assertFalse([n for n in report["notes"] if "without asking" in n])

    def test_visible_reuse_choice_removes_note(self):
        self.tree.write(self.tree.yaml, "hide_token_restore: false\n")
        self.assertFalse([n for n in self.expect(True, True)["notes"] if "without asking" in n])

    def test_wrapper_without_desktop_name(self):
        report = self.expect(False, True, desktop="")
        self.assertIsNone(report["screen_share"]["backend"])

    def test_user_file_without_a_match_falls_through(self):
        self.tree.write(self.tree.conf, "[preferred]\ndefault=gtk\n")
        self.assertEqual(self.expect(True, True)["screen_share"]["backend"], "hyprland")

    def test_later_settings_files_still_count(self):
        self.tree.backend("other", "FileChooser", "none")
        self.tree.write(self.tree.conf, "[preferred]\ndefault=absent\n")
        self.tree.write("usr/share/xdg-desktop-portal/hyprland-portals.conf", "[preferred]\ndefault=hyprland;other\n")
        self.assertEqual(self.expect(True, True)["file_picker"]["backend"], "other")

    def test_full_path_to_a_picker(self):
        self.tree.program("home/test/share-picker-90s")
        self.tree.write(self.tree.xdph, "screencopy:custom_picker_binary = /home/test/share-picker-90s\n")
        self.assertEqual(self.expect(True, True)["screen_share"]["picker"], "/home/test/share-picker-90s")

    def test_none_turns_file_dialogs_off(self):
        self.tree.write(self.tree.conf, "[preferred]\ndefault=hyprland;gtk\n" + ready.FILES + "=none\n")
        self.expect(True, False)

    def test_broken_user_file_is_skipped(self):
        self.tree.write(self.tree.conf, "default=hyprland\n")
        self.expect(True, True)

    def test_missing_pieces(self):
        for path, share, files in (("usr/lib/xdg-desktop-portal-gtk", True, False),
                                   ("usr/lib/systemd/user/xdg-desktop-portal-hyprland.service", False, False),
                                   ("usr/lib/xdg-desktop-portal", False, False)):
            (self.tree.root / path).unlink()
            self.expect(share, files)

    def test_no_pipewire(self):
        (self.tree.root / "usr/bin/pipewire").unlink()
        self.expect(False, True)

    def test_later_portal_takes_file_dialogs_unless_pinned(self):
        self.tree.write("usr/share/xdg-desktop-portal/portals/hyprland.portal",
                        (HERE / "reference/xdph-main/hyprland.portal").read_text())
        self.assertEqual(self.expect(True, True)["file_picker"]["backend"], "hyprland")
        self.tree.write(self.tree.conf, "[preferred]\ndefault=hyprland;gtk\n" + ready.FILES + "=gtk\n")
        report = self.expect(True, True)
        self.assertEqual(report["file_picker"]["backend"], "gtk")
        self.assertFalse([n for n in report["notes"] if "Pin it" in n])

    def test_version_notes(self):
        self.tree.package("xdg-desktop-portal-hyprland", "1.5.1-1")
        self.tree.package("pipewire", "1:1.6.12-1")
        notes = " ".join(self.expect(True, True)["notes"])
        self.assertIn("1.6.12", notes)
        self.assertNotIn("switch to another window", notes)

    def test_command_line_and_no_writes(self):
        before = sorted((str(p), p.lstat().st_mtime_ns) for p in self.tree.root.rglob("*"))
        for extra, status in (([], 0), (["--desktop", ""], 1)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ready.main(["--root", str(self.tree.root), "--home", str(self.tree.home),
                                   "--desktop", "Hyprland", "--json", *extra])
            self.assertEqual(code, status)
            self.assertEqual(json.loads(out.getvalue())["file_picker"]["ready"], True)
        self.assertEqual(before, sorted((str(p), p.lstat().st_mtime_ns) for p in self.tree.root.rglob("*")))

    def test_imports_nothing_that_could_reach_the_session(self):
        text = (HERE / "portal_ready.py").read_text()
        self.assertEqual(set(re.findall(r"^(?:import|from) (\w+)", text, re.M)),
                         {"argparse", "configparser", "json", "os", "pathlib", "re", "sys"})
        self.assertFalse(re.findall(r"os\.(?:system|popen|exec|spawn|fork|posix)|/proc|/dev/|/run/", text))


def squeeze(text):
    return re.sub(r"\s+", " ", re.sub(r"//[^\n]*", "", text))


def patched():
    """Apply the candidate patch in memory. Any context mismatch fails."""
    files, name = {}, None
    lines = (HERE / "candidate/window-restore-1.4.1.patch").read_text().splitlines()
    for line in lines:
        if line.startswith("+++ "):
            name = line.split("\t")[0][6:]
            source = (HERE / "reference/xdph-1.4.1" / name).read_text().splitlines()
            files[name], position = [], 0
        elif line.startswith("@@"):
            start = int(re.match(r"@@ -(\d+)", line)[1]) - 1
            files[name] += source[position:start]
            position = start
        elif name and not line.startswith(("diff ", "--- ")):
            if line[:1] in (" ", "-"):
                assert source[position] == line[1:], (name, position + 1)
                position += 1
            if line[:1] in (" ", "+"):
                files[name].append(line[1:])
        elif line.startswith("diff ") and name:
            files[name] += source[position:]
            name = None
    files[name] += source[position:]
    return {key: "\n".join(value) for key, value in files.items()}


ASK = "asks"
TL = "g_pPortalManager->m_sHelpers.toplevel->"


def by_class(token, windows):
    return [w for w in windows if w["cls"] == token["cls"]]


def installed(token, windows):
    same = by_class(token, windows)
    exact = [w for w in windows if w["ptr"] == token["ptr"]]
    return (exact or same)[0]["name"] if same else ASK


def upstream(token, windows):
    exact = [w for w in windows if w["addr"] == token["addr"]]
    if exact and exact[0]["cls"] == token["cls"]:
        return exact[0]["name"]
    same = by_class(token, windows)
    return same[0]["name"] if len(same) == 1 else ASK


def pointer_only(token, windows):
    exact = [w for w in windows if w["ptr"] == token["ptr"] and w["cls"] == token["cls"]]
    return exact[0]["name"] if exact else ASK


def candidate(token, windows):
    exact = [w for w in windows if w["id"] == token["id"] and w["cls"] == token["cls"]]
    return exact[0]["name"] if exact else ASK


VARIANTS = {"1.4.1 and 1.5.0": installed, "main": upstream, "pointer check": pointer_only, "candidate": candidate}


def window(name, cls="chromium", slot=None):
    number = sum(map(ord, name))
    return dict(name=name, cls=cls, ptr=slot or number, addr=slot or number, id=number)


APPROVED = window("approved", slot=7)
CASES = {
    "still open": [window("other"), APPROVED],
    "closed, none left": [window("terminal", "foot")],
    "closed, one other window of that app": [window("other")],
    "closed, two others of that app": [window("other"), window("second")],
    "closed, new window reuses its address": [window("new", slot=7), window("second")],
    "closed, another app reuses its address": [window("other"), window("terminal", "foot", slot=7)],
}
EXPECTED = {
    "still open": ["approved"] * 4,
    "closed, none left": [ASK] * 4,
    "closed, one other window of that app": ["other", "other", ASK, ASK],
    "closed, two others of that app": ["other", ASK, ASK, ASK],
    "closed, new window reuses its address": ["new", "new", "new", ASK],
    "closed, another app reuses its address": ["terminal", "other", ASK, ASK],
}


class Restore(unittest.TestCase):
    def test_outcomes(self):
        found = {case: [rule(APPROVED, windows) for rule in VARIANTS.values()] for case, windows in CASES.items()}
        self.assertEqual(found, EXPECTED)
        saved = json.loads((HERE / "evidence/restore-cases.json").read_text())
        self.assertEqual(saved, {"variants": list(VARIANTS), "cases": found})

    def test_models_match_the_sources(self):
        """The rules above are hand-written. Fail if the code they describe differs."""
        old = squeeze((HERE / "reference/xdph-1.4.1/src/portals/Screencopy.cpp").read_text())
        self.assertIn("(!restoreData.windowClass.empty() && " + TL + "handleFromClass(restoreData.windowClass))", old)
        self.assertIn("WINDOW ? (HANDLEMATCH ? HANDLEMATCH->handle : " + TL +
                      "handleFromClass(restoreData.windowClass)->handle) : nullptr", old)
        released = squeeze((HERE / "reference/xdph-1.5.0/src/portals/Screencopy.cpp").read_text())
        self.assertIn("HANDLEMATCH ? HANDLEMATCH : " + TL + "handleFromClass(restoreData.windowClass)", released)
        main = squeeze((HERE / "reference/xdph-main/src/portals/Screencopy.cpp").read_text())
        self.assertIn("auto HANDLE = " + TL + "handleFromWindowAddress(DATA->windowAddress); "
                      "if (!HANDLE || HANDLE->windowClass != DATA->windowClass) "
                      "HANDLE = " + TL + "uniqueHandleFromClass(DATA->windowClass);", main)
        new = squeeze(patched()["src/portals/Screencopy.cpp"])
        self.assertIn("RESTOREWINDOW = " + TL + "handleFromRestoreID(restoreData.windowHandle);", new)
        self.assertIn("(RESTOREWINDOW && RESTOREWINDOW->windowClass == restoreData.windowClass)", new)
        self.assertIn("WINDOW ? RESTOREWINDOW->handle : nullptr", new)
        self.assertNotIn("handleFromClass", new)

    def test_patch_leaves_prompt_and_output_checks_alone(self):
        old = squeeze((HERE / "reference/xdph-1.4.1/src/portals/Screencopy.cpp").read_text())
        new = squeeze(patched()["src/portals/Screencopy.cpp"])
        for text in ("SHAREDATA = promptForScreencopySelection();",
                     "(!restoreData.output.empty() && g_pPortalManager->getOutputFromName(restoreData.output))",
                     "return {SHAREDATA.type == TYPE_INVALID ? 1 : 0, {}};"):
            self.assertEqual((old.count(text), new.count(text)), (1, 1), text)

    def test_picker_still_blocks_the_portal(self):
        for version in ("1.4.1", "main"):
            text = (HERE / f"reference/xdph-{version}/src/shared/ScreencopyShared.cpp").read_text()
            self.assertIn("if (!proc.runSync())", text)


class Bounded(unittest.TestCase):
    def test_can_only_cancel(self):
        lines = [x for x in (HERE / "candidate/share-picker-90s").read_text().splitlines() if x[:1] not in ("#", "")]
        self.assertEqual(lines, ['exec /usr/bin/timeout --kill-after=2 90 /usr/bin/hyprland-preview-share-picker "$@"'])


if __name__ == "__main__":
    unittest.main()
