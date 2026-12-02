#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for the Lab Kernel CTRR correction. Fixtures only: no policy read or write."""
import hashlib
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = (HERE / "reenroll_recovery.sh").read_text()
REVIEWED_WRITER = "471af612049e522f9e68368475a60f6c51cdac7dd176afaffa8d3ea86b2cd0a5"
IMAGE_SHA = "69f90c75f7ba2bb201d90061b235e414db2aacbecd6d474e388afa8122ff9e59"
FUNCTIONS = "stop() { echo \"$1\" >&2; exit 1; }\npolicy_mode() {" + \
    SCRIPT.split("policy_mode() {", 1)[1].split("main() {", 1)[0]

# Row spacing follows the installed 26B131 formatter recorded for the Lab readback.
ENABLED = "Kernel CTRR Status:          Enabled    (sip2): absent"
DISABLED = "Kernel CTRR Status:          Disabled   (sip2): 1"
PERMISSIVE = "Security Mode:               Permissive (smb0 && smb1): 1"


def policy(ctrr=ENABLED, mode=PERMISSIVE, reference="a" * 96, environment="one true recoveryOS",
           pairing="Paired", integrity="Valid"):
    rows = ["OS Type                                       : " + environment,
            "OS Pairing Status                             : " + pairing,
            "Pairing Integrity                             : " + integrity,
            "CustomKC or fuOS Image4 Hash            (coih): " + reference,
            mode, ctrr, "Boot Args Filtering Status:  Enabled    (sip3): absent"]
    return "\n".join(row for row in rows if row) + "\n"


def shell(body, **env):
    return subprocess.run(["/bin/bash", "-eu", "-c", FUNCTIONS + "\n" + body],
                          env={"LC_ALL": "C", **env}, capture_output=True, text=True, timeout=5)


def reviewed_writer():
    """Render the enrolled USB1 writer through the published chain, as tools/usb-lab does."""
    base = runpy.run_path(str(ROOT / "tools/ram2-enrollment/prepare.py"))
    text = base["render"]("enroll_recovery_v3.sh").decode()
    text = text.replace("RAM2", "USB1").replace("ram2", "usb1").replace(base["RAM2"], IMAGE_SHA)
    if hashlib.sha256(text.encode()).hexdigest() != REVIEWED_WRITER:
        raise ValueError("Reviewed USB1 writer rendering changed")
    return text


class SourceBinding(unittest.TestCase):
    def test_reviewed_blocks_are_reused_verbatim(self):
        writer = reviewed_writer()
        shared = "(\nset -eu\n" + writer.split("(\nset -eu\n", 1)[1].split("main() {\n", 1)[0]
        body = writer.split("main() {\n", 1)[1]
        environment = body[body.index('    [ "$(/usr/bin/id -u)" = 0 ] &&'):
                           body.index("    lab_policy=$(/usr/bin/bputil -d")]
        staged = body[body.index('    [ -d "$KIT" ] && [ ! -L "$KIT" ]'):
                      body.index("    printf 'USB1 exact file verified")]
        for block in (shared, environment, staged):
            self.assertEqual(SCRIPT.count(block), 1)
        self.assertIn("IMAGE=\"$KIT/usb1.macho\"", shared)
        self.assertIn(IMAGE_SHA, shared)
        subprocess.run(["/bin/bash", "-n", "-c", SCRIPT], check=True, timeout=5)

    def test_only_reviewed_apple_operations(self):
        tools = sorted(set(re.findall(r"/(?:usr/)?s?bin/[a-z0-9_]+", SCRIPT)))
        self.assertEqual(tools, ["/bin/bash", "/sbin/sha256", "/usr/bin/bputil", "/usr/bin/id",
                                 "/usr/bin/kmutil", "/usr/bin/openssl", "/usr/bin/plutil",
                                 "/usr/bin/shasum", "/usr/bin/stat", "/usr/sbin/diskutil",
                                 "/usr/sbin/sysctl"])
        self.assertEqual(SCRIPT.count("/usr/bin/bputil -nc -v \"$lab_group\" </dev/tty"), 1)
        self.assertEqual(len(re.findall(r"/usr/bin/bputil (?!-d -v|-nc -v)", SCRIPT)), 0)
        self.assertEqual(SCRIPT.count("/usr/bin/kmutil"), 1)
        self.assertIn('configure-boot --custom-boot-object "$IMAGE" --volume "$LAB" --compress </dev/tty',
                      SCRIPT)
        # Macintosh HD's group is only ever read. One policy form is written, for the Lab group.
        forms = sorted(set(re.findall(r"/usr/bin/bputil ([^<>|&)]*?)(?: 2>/dev/null| </dev/tty)", SCRIPT)))
        self.assertEqual(forms, ['-d -v "$lab_group"', '-d -v "$orig_group"', '-nc -v "$lab_group"'])
        self.assertEqual(SCRIPT.count("/usr/bin/bputil"), 4)
        for word in ("--raw", "bless", "nvram", "csrutil", "/bin/rm", "eraseVolume", "deleteVolume",
                     "--username", "--password"):
            self.assertNotIn(word, SCRIPT)

    def test_invocation_guard(self):
        for args in ([], ["--enroll-approved"], ["--reenroll-approved", "extra"]):
            proc = subprocess.run(["/bin/bash", str(HERE / "reenroll_recovery.sh"), *args],
                                  capture_output=True, timeout=5)
            self.assertEqual(proc.returncode, 1)
            self.assertIn(b"missing approved re-enrollment invocation", proc.stderr)


class Parsers(unittest.TestCase):
    def test_installed_formatter_rows(self):
        for raw, expected in ((policy(), "Enabled"), (policy(DISABLED), "Disabled"),
                              (policy("Kernel CTRR Status: Enabled"), "Enabled"),
                              (policy("Kernel CTRR Status: Disabled (sip2): true"), "Disabled"),
                              (policy().replace("\n", "\r\n"), "Enabled")):
            out = shell('ctrr_state "$RAW"', RAW=raw)
            self.assertEqual((out.returncode, out.stdout), (0, expected + "\n"))
        out = shell('lab_mode_state "$RAW"', RAW=policy())
        self.assertEqual((out.returncode, out.stdout), (0, "Permissive\n"))
        # The reviewed enrollment parser does not know this row. That is why a Lab parser exists.
        self.assertNotEqual(shell('policy_mode "$RAW"', RAW=policy()).returncode, 0)
        self.assertEqual(shell('policy_mode "$RAW"', RAW="Security Mode: Full (smb0): absent\n").stdout,
                         "Full\n")

    def test_ctrr_refusals(self):
        for raw in (policy(""), policy(ENABLED + "\n" + DISABLED), policy(ENABLED.replace("absent", "1")),
                    policy(DISABLED.replace("): 1", "): absent")), policy(ENABLED.replace("sip2", "sip3")),
                    policy("Kernel CTRR Status: Enabledish"), policy("Kernel CTRR Status:Enabled"),
                    policy("Kernel CTRR Status: Unknown"), policy(ENABLED) + "Kernel CTRR Status   : Disabled\n"):
            self.assertNotEqual(shell('ctrr_state "$RAW"', RAW=raw).returncode, 0, raw)

    def test_mode_refusals(self):
        for raw in (policy(mode=PERMISSIVE.replace("&&", "||")), policy(mode=PERMISSIVE.replace("): 1", "): 0")),
                    policy(mode=""), policy() + "Security Mode   : Full\n",
                    policy(mode="Security Mode: Permissiveish")):
            self.assertNotEqual(shell('lab_mode_state "$RAW"', RAW=raw).returncode, 0, raw)

    def test_pairing_guard(self):
        for reference in ("a" * 96, "absent", "0123456789ABCDEFabcdef"):
            self.assertEqual(shell('lab_pairing_guard "$RAW"', RAW=policy(reference=reference)).returncode, 0)
        refused = (policy(environment="macOS"), policy(environment="recoveryOS"),
                   policy(pairing="Not Paired"), policy(pairing="Unpaired"), policy(integrity="Invalid"),
                   policy(reference=""), policy(reference="private sentinel"), policy(reference="a/b"),
                   policy() + "OS Type: one true recoveryOS\n", policy() + "Pairing: Paired\n",
                   policy() + "Other (coih): absent\n", policy() + "Target: Not Paired\n",
                   policy().replace("OS Pairing Status", "Other"),
                   "\n".join(policy().splitlines()[:3] + policy().splitlines()[4:]) + "\n")
        for raw in refused:
            out = shell('lab_pairing_guard "$RAW"', RAW=raw)
            self.assertNotEqual(out.returncode, 0, raw)
            self.assertNotIn("sentinel", out.stdout + out.stderr)
            self.assertNotIn("a" * 16, out.stdout + out.stderr)


FAKES = r'''
phase() { /bin/cat "$STATE"; }
fake_bputil() {
    if [ "$1" = -d ]; then
        if [ "$3" = LAB ]; then
            case "$(phase)" in
                0) printf '%s' "$RAW0" ;;
                1) printf '%s' "$RAW1" ;;
                *) [ "$FINAL_READ" = 0 ] || return 1; printf '%s' "$RAW2" ;;
            esac
        elif [ "$(phase)" = 0 ]; then printf '%s' "$ORIG0"; else printf '%s' "$ORIG1"; fi
    else
        printf 'bputil %s\n' "$*" >> "$EVENT"
        [ "$POLICY_EXIT" = 0 ] || return "$POLICY_EXIT"
        echo 1 > "$STATE"
    fi
}
fake_writer() {
    printf 'kmutil %s\n' "$*" >> "$EVENT"
    [ "$WRITER_EXIT" = 0 ] || return "$WRITER_EXIT"
    echo 2 > "$STATE"
}
fake_stat() {
    case "$2" in
        '%u:%Lp') if [ "$3" = "$KIT" ]; then echo '0:700'; else echo '0:600'; fi ;;
        '%z') echo 153190400 ;;
        *) if [ "$(phase)" = 0 ]; then echo "$IDENT0"; else echo "$IDENT1"; fi ;;
    esac
}
digest_image() { printf '%s' "$DIGEST"; }
mount_info() { printf '%s' "$1"; }
plist() { if [ "$1" = "$LAB" ]; then printf '%s' "$FINAL_GROUP"; else echo LAB; fi; }
lab_group=LAB; orig_group=ORIGINAL; data_group=LAB; EXPECTED_SHA=fixture; DATA=DATA
main() {
    local lab_policy orig_policy orig_mode lab_mode identity ctrr final=Unknown
'''


class Flow(unittest.TestCase):
    """The real guards and the real end of main, with discovery, files and Apple tools replaced."""

    def run_flow(self, **changes):
        tail = SCRIPT.split("    policies_checked\n    [ \"$ctrr\" != Unknown ]", 1)[1]
        tail = "    policies_checked\n    [ \"$ctrr\" != Unknown ]" + tail.split('\nif [ "$#" -ne 1 ]', 1)[0]
        text = (FUNCTIONS + FAKES + tail + "\nmain")
        for real, fake in (("/usr/bin/bputil", "fake_bputil"), ("/usr/bin/stat", "fake_stat"),
                           ("/usr/bin/kmutil", "fake_writer"), ("</dev/tty", "</dev/null")):
            self.assertIn(real, text)
            text = text.replace(real, fake)
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "usb1.macho"
            image.touch()
            state = Path(tmp) / "state"
            state.write_text("0\n")
            event = Path(tmp) / "events"
            env = {"LC_ALL": "C", "KIT": tmp, "IMAGE": str(image), "LAB": "/Volumes/iLinux Boot Lab",
                   "STATE": str(state), "EVENT": str(event), "FINAL_GROUP": "LAB", "DIGEST": "fixture",
                   "RAW0": policy(), "RAW1": policy(DISABLED, reference="absent"), "RAW2": policy(DISABLED),
                   "ORIG0": "Security Mode: Full (smb0): absent\n", "ORIG1": "Security Mode: Full (smb0): absent\n",
                   "IDENT0": "same", "IDENT1": "same", "POLICY_EXIT": "0", "WRITER_EXIT": "0", "FINAL_READ": "0"}
            env.update(changes)
            proc = subprocess.run(["/bin/bash", "-eu", "-c", text], env=env, capture_output=True,
                                  text=True, timeout=5)
            events = event.read_text().splitlines() if event.exists() else []
            return proc, events, str(image)

    def check(self, changes, code, steps, line=None):
        proc, events, image = self.run_flow(**changes)
        policy_step = "bputil -nc -v LAB"
        writer = f"kmutil configure-boot --custom-boot-object {image} --volume /Volumes/iLinux Boot Lab --compress"
        expected = [{"policy": policy_step, "writer": writer}[step] for step in steps]
        self.assertEqual((proc.returncode, events), (code, expected), proc.stderr)
        if line:
            self.assertIn(line, proc.stdout + proc.stderr)
        self.assertNotIn("a" * 16, proc.stdout + proc.stderr)
        return proc

    def test_enabled_lab_is_corrected_then_enrolled(self):
        proc = self.check({}, 0, ["policy", "writer"], "Apple writer finished with Lab Kernel CTRR Disabled")
        self.assertIn("Lab Kernel CTRR is Enabled", proc.stdout)

    def test_rerun_skips_the_policy_step(self):
        for reference in ("absent", "b" * 96):
            self.check({"RAW0": policy(DISABLED, reference=reference)}, 0, ["writer"],
                       "already Disabled")

    def test_nothing_runs_before_every_check_passes(self):
        full = "Security Mode: Full (smb0): absent\n"
        for changes in ({"ORIG0": "Security Mode: Reduced (smb0): 1\n"},
                        {"ORIG0": full + "Security Mode   : Reduced\n"},
                        {"RAW0": policy(mode="Security Mode: Reduced (smb0): 1")},
                        {"RAW0": policy(mode="Security Mode: Full (smb0): absent")},
                        {"RAW0": policy(pairing="Not Paired")}, {"RAW0": policy(environment="macOS")},
                        {"RAW0": policy(integrity="Invalid")}, {"RAW0": policy("")},
                        {"RAW0": policy(ENABLED + "\n" + DISABLED)}, {"DIGEST": "other"},
                        {"FINAL_GROUP": "OTHER"}):
            with self.subTest(changes=changes):
                self.check(changes, 1, [])

    def test_declined_or_failed_policy_step_stops_before_the_writer(self):
        self.check({"POLICY_EXIT": "1"}, 1, ["policy"], "Apple policy outcome unconfirmed")

    def test_policy_step_must_leave_protected_state_intact(self):
        for changes in ({"ORIG1": "Security Mode: Reduced (smb0): 1\n"},
                        {"RAW1": policy(DISABLED, mode="Security Mode: Reduced (smb0): 1")},
                        {"RAW1": policy(DISABLED, pairing="Not Paired")}, {"IDENT1": "changed"}):
            with self.subTest(changes=changes):
                self.check(changes, 1, ["policy"])

    def test_unconfirmed_ctrr_is_reported_after_keeping_the_lab_usable(self):
        self.check({"RAW1": policy(reference="absent"), "RAW2": policy()}, 4, ["policy", "writer"],
                   "Lab Kernel CTRR reads Enabled")
        self.check({"RAW2": policy("")}, 4, ["policy", "writer"], "Lab Kernel CTRR reads Unknown")
        self.check({"FINAL_READ": "1"}, 4, ["policy", "writer"], "Lab Kernel CTRR reads Unknown")

    def test_writer_failure(self):
        self.check({"WRITER_EXIT": "9"}, 1, ["policy", "writer"], "Apple writer outcome unconfirmed")


class Transport(unittest.TestCase):
    def test_one_paste_line(self):
        prepare = runpy.run_path(str(HERE / "prepare.py"))
        digest = hashlib.sha256(SCRIPT.encode()).hexdigest()
        line = prepare["command"]("0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(line.count("\n"), 0)
        self.assertIn(digest, line)
        self.assertIn("/0123456789abcdef0123456789abcdef01234567/tools/usb1-ctrr/reenroll_recovery.sh", line)
        self.assertLess(len(SCRIPT.encode()), prepare["MAX_BYTES"])
        subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
        for bad in ("main", "0123", "0123456789ABCDEF0123456789abcdef01234567"):
            with self.assertRaises(ValueError):
                prepare["command"](bad)
        pinned = HERE / "recovery-command.txt"
        if pinned.exists():
            text = pinned.read_text()
            commit = re.search(r"/ilinux/([0-9a-f]{40})/tools/usb1-ctrr/", text)
            self.assertTrue(commit and text == prepare["command"](commit.group(1)) + "\n")

    def test_download_refusals_and_exact_invocation(self):
        prepare = runpy.run_path(str(HERE / "prepare.py"))
        fixture = b'[[ "$#" = 1 && "$1" = --reenroll-approved ]] || exit 2\nprintf "%s\\n" FIXTURE_RAN\n'
        real = hashlib.sha256(SCRIPT.encode()).hexdigest()
        for name, body, pinned, status, allowed in (
                ("approved", fixture, fixture, 0, True), ("changed download", fixture + b"\n", fixture, 0, False),
                ("failed download", fixture, fixture, 22, False), ("no hash tool", fixture, fixture, 0, False),
                ("invalid syntax", fixture + b"if (\n", fixture + b"if (\n", 0, False)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                downloaded, source = Path(tmp) / "downloaded.sh", Path(tmp) / "fixture.sh"
                source.write_bytes(body)
                line = prepare["command"]("0" * 40).replace(real, hashlib.sha256(pinned).hexdigest())
                for tool, fake in (("/usr/bin/mktemp", "fake_mktemp"), ("/usr/bin/curl", "fake_download"),
                                   ("/sbin/sha256", "fake_hash")):
                    self.assertIn(tool, line)
                    line = line.replace(tool, fake)
                functions = ('fake_mktemp() { printf \'%s\\n\' "$DOWNLOADED"; }\n'
                             'fake_download() { /bin/cp "$FIXTURE" "$DOWNLOADED" && return "$CURL_STATUS"; }\n'
                             'fake_hash() { [ "$NO_HASH" = 0 ] && /sbin/sha256 "$@"; }\n')
                outcome = subprocess.run(["/bin/bash", "-c", functions + line], capture_output=True, text=True,
                                         timeout=5, env={"FIXTURE": str(source), "DOWNLOADED": str(downloaded),
                                                         "CURL_STATUS": str(status),
                                                         "NO_HASH": str(int(name == "no hash tool"))})
                self.assertEqual(outcome.returncode, 0 if allowed else 1)
                self.assertEqual(outcome.stdout, "FIXTURE_RAN\n" if allowed else "")
                self.assertFalse(downloaded.exists())


class Verifier(unittest.TestCase):
    def test_single_expectation_change(self):
        prepare = runpy.run_path(str(HERE / "prepare.py"))
        before = 'return lab == "Permissive" and ctrr == "Enabled" and present and exact'
        after = prepare["corrected_verifier"](("x\n" + before + "\n").encode(), check_pin=False).decode()
        self.assertEqual(after, 'x\nreturn lab == "Permissive" and ctrr == "Disabled" and present and exact\n')
        for malformed in (b"x\n", (before + "\n" + before + "\n").encode()):
            with self.assertRaises(ValueError):
                prepare["corrected_verifier"](malformed, check_pin=False)
        source = ROOT / "build/usb1-stock-lab-v1/verify_selected.py"
        if source.exists():
            fixed = prepare["corrected_verifier"](source.read_bytes())
            module = {"__name__": "fixture", "__file__": str(source)}
            exec(compile(fixed, "verify_selected_nc", "exec"), module)
            passed = module["phase_passed"]
            self.assertTrue(passed("usb1", "Full", "Permissive", "Disabled", True, True))
            for row in (("usb1", "Full", "Permissive", "Enabled", True, True),
                        ("usb1", "Full", "Permissive", "UNKNOWN", True, True),
                        ("usb1", "Reduced", "Permissive", "Disabled", True, True),
                        ("usb1", "Full", "Reduced", "Disabled", True, True),
                        ("usb1", "Full", "Permissive", "Disabled", False, True),
                        ("usb1", "Full", "Permissive", "Disabled", True, False)):
                self.assertFalse(passed(*row))
            lab = b"Security Mode:               Permissive (smb0 && smb1): 1\r\n" + DISABLED.encode() + b"\n"
            self.assertEqual(module["policy_value"](lab, "ctrr"), "Disabled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
