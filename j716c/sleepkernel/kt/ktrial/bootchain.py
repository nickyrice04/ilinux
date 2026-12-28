"""The J716c boot chain as data: Aura Stage 2 files, the one-shot `aura-try` marker, payload
measurements and the trial command-line policies. Pure functions only; no I/O.

Boot chain (read from /usr/local/lib/ilinux/apply-v10, the live device tree and the boot measurements):
  Aura 1.0.0b19 Stage 1 (raw, on the SSD) reads the FAT EFI partition. If `aura-try` holds
  "armed\\n<stage2>\\n" it rewrites the marker to "spent\\n<stage2>\\n" and loads that Stage 2 once;
  otherwise it loads aurora/stage2.bin. A Stage 2 file is the 3,899,392-byte Aura 1.0.0b20 body followed by
  two text lines: `boot=<ESP PARTUUID>;<slot>/Image.gz;<slot>/t6050-j716c-j716s.dtb;<slot>/initramfs.cpio.gz`
  and `chosen.bootargs=<kernel command line>`. Linux then sees /proc/device-tree/chosen/aurora,trial and
  /sys/firmware/aurora/boot_security/measurements.

Limits below are from Aura's source (research/aura-trial-semantics.md, b19 b226aae1 / b20 faaeed17):
Stage 1 reads a marker of 8..4096 bytes that starts with exactly "armed\n"; the path (line 2) must be printable
ASCII without ';' or '\\', with no empty, '.' or '..' component, and at most 127 bytes; names resolve
case-insensitively. Stage 2 config values (chosen.bootargs, boot=) are at most 1024 bytes each.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .common import Refused, need, sha256

BODY_BYTES = 3_899_392
# Aura 1.0.0b20 Stage 2 bodies that macOS staged (apply-v10 STAGED): with and without Aura's log on the panel.
AURA_B20_BODIES = {
    "9212c5b3e78e7d9ce3899f69226fdf30e03cc8818155b4746ce7e9a18adc2f58": "b20-log",
    "e214d29d55785954776fa59843502c88261259d1843768a28000d5f59cfa5b99": "b20-quiet",
}
# v9's Stage 2 body (Aura b19, kit v8). Kept on the ESP as aurora/stage2.bin.v9: macOS's deepest fallback.
AURA_B19_V9_BODY = "17a03caf6d8f59b25f3fa7fd36e36e8a83abe63f4fac7e6a4d3717904995903e"

TREE = "t6050-j716c-j716s.dtb"
PAYLOAD = ("Image.gz", TREE, "initramfs.cpio.gz")
DEFAULT_STAGE2 = "aurora/stage2.bin"
V9_STAGE2 = "aurora/stage2.bin.v9"
MARKER = "aura-try"
V10_SLOT = "aurora/v10"
# Paths ktrial must never create, replace or delete (other boot chains, macOS fallbacks, logs).
PROTECTED = ("aurora/stage2.bin.v9", "aurora/v9", "aurora/v10", "aurora/staged", "aurora/repair",
             "aurora/stage2-v10-j716s.bin", "aurora/stage2-v10-j716s-quiet.bin", "aurora/stage2-repair.bin",
             "ilinux-logs", "EFI", "m1n1", "asahi")
SLOT = re.compile(r"aurora/eye[0-9]{2,3}[a-z]?")
RELEASE = re.compile(r"7\.[0-9]+\.[0-9]+-[0-9]+-[0-9]+-ARCH")              # signed upstream linux-aurora
# A locally built variant must carry its own tag so it never shares /usr/lib/modules/<release>, a slot or a
# uname with a signed upstream build: e.g. CONFIG_LOCALVERSION="-dart1-ARCH" -> 7.3.0-1-79-dart1-ARCH.
LOCAL_RELEASE = re.compile(r"7\.[0-9]+\.[0-9]+-[0-9]+-[0-9]+-[a-z][a-z0-9]{1,15}-ARCH")
ANY_RELEASE = re.compile(RELEASE.pattern + "|" + LOCAL_RELEASE.pattern)
UUID = re.compile(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# Aura b20 Stage 2 reads each config value up to 1024 bytes (payload.c MAX_VAR_SIZE); a longer line stops the
# parse and loses every later line, including the trial and ESP values Stage 1 appends. ktrial writes at most
# 1000 bytes. Linux then gets bootargs + " idle=nop arm64.nowfxt" (b20 on T6050), well inside arm64's 2048.
AURA_VALUE_MAX = 1024
BOOTARGS_MAX = 1000
AURA_APPENDS = ("idle=nop", "arm64.nowfxt")
# Stage 1 marker and trial-image limits (trial.rs, chainload.rs).
MARKER_MIN, MARKER_MAX = 8, 4096
TRIAL_PATH_MAX = 127
FILE_MAX = 256 << 20            # Stage 1 and Stage 2 refuse empty files and files over 256 MiB


@dataclass(frozen=True)
class Stage2:
    body: bytes
    esp: str
    slot: str
    bootargs: tuple[str, ...]

    def encode(self) -> bytes:
        line = ";".join([self.esp] + [f"{self.slot}/{name}" for name in PAYLOAD])
        args = " ".join(self.bootargs)
        need(len(line) <= AURA_VALUE_MAX and len(args) <= AURA_VALUE_MAX, "Stage 2 value over Aura's 1024 bytes")
        return self.body + f"boot={line}\nchosen.bootargs={args}\n".encode()

    @property
    def kind(self) -> str | None:
        return AURA_B20_BODIES.get(sha256(self.body))

    def paths(self) -> tuple[str, ...]:
        return tuple(f"{self.slot}/{name}" for name in PAYLOAD)


_TAIL = re.compile(
    rb"boot=(" + UUID.pattern + rb");(aurora/[a-z0-9][a-z0-9-]{0,30})/Image\.gz;\2/t6050-j716c-j716s\.dtb;"
    rb"\2/initramfs\.cpio\.gz\nchosen\.bootargs=([ -~]{1,1024})\n")


def parse_stage2(data: bytes) -> Stage2:
    """Strictly parse an Aura b20 Stage 2 file as apply-v10 writes it. Anything else is refused."""
    need(len(data) > BODY_BYTES, "Stage 2 shorter than the Aura body")
    body, tail = data[:BODY_BYTES], data[BODY_BYTES:]
    match = _TAIL.fullmatch(tail)
    need(match is not None, "Stage 2 configuration lines are not the expected boot=/chosen.bootargs= pair")
    raw = match.group(3).decode()
    tokens = tuple(raw.split(" "))
    need(all(tokens) and " ".join(tokens) == raw, "Stage 2 command line has empty words or double spaces")
    stage = Stage2(body, match.group(1).decode(), match.group(2).decode(), tokens)
    need(stage.encode() == data, "Stage 2 does not round-trip")
    return stage


def stage2_name(slot: str) -> str:
    need(SLOT.fullmatch(slot), f"unexpected trial slot {slot!r}")
    return f"aurora/stage2-{slot.split('/', 1)[1]}.bin"


def is_protected(path: str) -> bool:
    folded = path.casefold()
    return any(folded == p.casefold() or folded.startswith(p.casefold() + "/") for p in PROTECTED)


# ---------------------------------------------------------------------------------------------- marker
_MARKER = re.compile(rb"(armed|spent)\n(aurora/[A-Za-z0-9_.-]{1,80}\.bin)\n")


def marker_state(data: bytes | None) -> tuple[str, str | None]:
    """('absent'|'armed'|'spent'|'unrecognized', stage2 path or None)."""
    if data is None:
        return "absent", None
    match = _MARKER.fullmatch(data)
    if not match:
        return "unrecognized", None
    return match.group(1).decode(), match.group(2).decode()


def valid_fat_path(path: str) -> bool:
    """Aura's valid_fat_path (chainload.rs): printable ASCII except ';' and '\\', no empty/./.. parts."""
    return bool(path) and all(0x20 <= ord(c) < 0x7f and c not in ";\\" for c in path) and \
        all(part not in ("", ".", "..") for part in path.split("/"))


def stage1_marker(data: bytes | None) -> tuple[str, str | None]:
    """How Aura b19 Stage 1 reads `aura-try` (trial.rs armed_path + chainload.rs checks):
    ('absent'|'ignored-size'|'not-armed'|'invalid-path'|'armed', path). Only 'armed' is spent and tried;
    'invalid-path' stays armed (a ';' line is what a b20 Stage 2 would take as an unwatched boot= trial)."""
    if data is None:
        return "absent", None
    if not MARKER_MIN <= len(data) <= MARKER_MAX:
        return "ignored-size", None
    if not data.startswith(b"armed\n") or b"\n" not in data[6:]:
        return "not-armed", None
    raw = data[6:data.index(b"\n", 6)]
    try:
        path = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "not-armed", None
    return ("armed" if valid_fat_path(path) else "invalid-path"), path


def marker_bytes(state: str, path: str) -> bytes:
    need(state in ("armed", "spent"), "marker state")
    data = f"{state}\n{path}\n".encode()
    need(marker_state(data) == (state, path), "marker path not representable")
    need(len(path) <= TRIAL_PATH_MAX and valid_fat_path(path), "marker path outside Aura's limits")
    if state == "armed":
        need(stage1_marker(data) == ("armed", path), "Stage 1 would not take this marker")
    return data


def measurements(stage2: bytes, payload: dict[str, bytes]) -> dict[str, str]:
    """What /sys/firmware/aurora/boot_security/measurements reports for a start of these files."""
    return {"esp-kernel": sha256(payload["Image.gz"]), "esp-dtb": sha256(payload[TREE]),
            "esp-initramfs": sha256(payload["initramfs.cpio.gz"]), "next-stage": sha256(stage2)}


def parse_measurements(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for row in text.splitlines():
        parts = row.split()
        need(len(parts) == 5 and re.fullmatch(r"[0-9a-f]{64}", parts[4]), "unexpected measurement row")
        need(parts[2] not in found, "duplicate measurement")
        found[parts[2]] = parts[4]
    return found


# ------------------------------------------------------------------------------- command-line policies
@dataclass(frozen=True)
class Edit:
    op: str          # "replace" or "append"
    old: str | None  # the exact word replaced (replace only)
    new: str
    why: str


# One key may appear once on the command line; systemd.mask= may repeat with different units.
_SINGLE = ("panic=", "watchdog.open_timeout=", "systemd.watchdog_sec=", "systemd.crash_action=",
           "module_blacklist=", "aurora.g15_plus_support=", "drm_aurora.g15_plus_support=")
KEEP_WATCHDOG_USEC = 60_000_000   # `ktrial keep`: systemd's RuntimeWatchdogUSec for the rest of the trial

# Builds whose signed module tree carries both GPU drivers with the coexistence parameters (drm/asahi
# `aurora.ko`, today's driver and Mesa; drm/aurora `drm_aurora.ko`, the new UAPI). Only these may use the
# guarded-legacy policy, and only from the package with this digest (research/kernel-84-legacy.md).
LEGACY_GPU_RELEASES = {"7.3.0-1-84-ARCH": "2285c4bd7eb19206a3eb2016bf52b745f15a194bc4bbb3b9c83cef2d8759773b"}
# Builds that run as upstream ships them: drm/aurora takes the GPU by default, the installed Mesa 27 speaks to it.
NEW_GPU_RELEASES = ("7.3.0-1-100-ARCH", "7.3.0-1-100-eye1-ARCH")
LEGACY_GPU_MODULES = {"aurora": "kernel/drivers/gpu/drm/asahi/aurora.ko",
                      "drm_aurora": "kernel/drivers/gpu/drm/aurora/drm_aurora.ko"}
LEGACY_GPU_PARAM = "g15_plus_support"
GPU_DEVICE = "/sys/bus/platform/devices/2302600000.gpu"
RESTRICTED_POLICIES = {"guarded-legacy": LEGACY_GPU_RELEASES}
# Open upstream problems that put a policy on hold: written into its plans and shown as a WARN gate row at
# install and arm. The supervisor decides; lifting a hold is a reviewed change to this table.
POLICY_HOLDS = {"guarded-legacy": (
    "HOLD: upstream #7199 is open and unbisected: a T6050 Mac running drm/asahi resets spontaneously under "
    "active desktop load, in a commit range build 84 contains. Run only if the supervisor accepts that risk "
    "(research/kernel-84-legacy.md, sections 7 and 8).")}

_GUARDED = (
        Edit("replace", "panic=0", "panic=10",
             "A kernel panic reboots after 10 s instead of freezing. Stage 1 has already spent the marker, "
             "so the next start is the default build."),
        Edit("append", None, "watchdog.open_timeout=900",
             "Auto-return, as upstream's 12-minute aurora-stage2-guard does: Aura's trial watchdog is still "
             "running when Linux starts and the kernel feeds it only until userspace opens /dev/watchdog or "
             "900 s pass. A start that hangs anywhere (initramfs, PID 1, a dark desktop) resets into the default "
             "about 15 minutes after boot. `ktrial keep` hands the watchdog to systemd to keep a good trial."),
        Edit("append", None, "systemd.crash_action=reboot",
             "A crashed PID 1 reboots (default is to freeze)."),
        Edit("append", None, "systemd.mask=eyelinux-cpu.service",
             "The adaptive CPU requester accepts only build 58; it would fail four times and stay failed. "
             "The stock ceiling service and the thermal manager (vendor fallback) still run."),
        Edit("append", None, "module_blacklist=apple_sep",
             "Keeps an unqualified Secure Enclave driver from rewriting SEP host state, xART or the keybag "
             "that Touch ID on build 58 depends on. Touch ID is unavailable during this start."),
        Edit("append", None, "systemd.mask=aurora-sep-host-state-repair.service",
             "Its repair rewrites the SEP host-state store; not wanted while the driver is withheld."),
        Edit("append", None, "systemd.mask=ilinux-touchid-load.service",
             "Would only fail to load the withheld driver."),
        Edit("append", None, "systemd.mask=aurora-touchid-boot.service",
             "Waits for the withheld driver at every boot."),
)
_SEP_GUARD = "module_blacklist=apple_sep"
_SEP_WORDS = (_SEP_GUARD, "systemd.mask=aurora-sep-host-state-repair.service", "systemd.mask=ilinux-touchid-load.service",
              "systemd.mask=aurora-touchid-boot.service")

POLICIES: dict[str, tuple[Edit, ...]] = {
    # Exactly the reviewed build 71 loader from kernel/loaders-58-71: only the three payload paths change.
    "plain": (),
    # Recommended for a first supervised start of an unqualified kernel. Every word applies to that one
    # start only (it lives in the trial's Stage 2) and each is read back by `ktrial verify-boot`.
    "guarded": _GUARDED,
    # guarded, but Touch ID's driver may load, as on build 58 today. Kernel 79 refuses every deep sleep on the J716c
    # without it (sleep.c, "SEP has no prepared irreversible sleep request"). Its files in /var/lib keep build 58's
    # format (summit/rollout/next79). Back them up before arming; the driver writes to them, as build 58's does.
    "guarded-sep": tuple(e for e in _GUARDED if e.new not in _SEP_WORDS),
    # guarded, keeping today's GPU driver (drm/asahi) and so today's Mesa on a build that also ships
    # drm/aurora. Restricted to LEGACY_GPU_RELEASES (RESTRICTED_POLICIES).
    "guarded-legacy": tuple(
        Edit(e.op, e.old, "module_blacklist=apple_sep,drm_aurora",
             e.why + " drm_aurora is refused too: the kernel never loads it, so it cannot bind the GPU first "
             "and keep its firmware running for the whole start (it cannot be unbound). One word, because a "
             "second module_blacklist= would replace the first.")
        if e.new == _SEP_GUARD else e for e in _GUARDED) + (
        Edit("append", None, "aurora.g15_plus_support=1",
             "drm/asahi binds this M5 GPU. Its default (-1) yields to drm/aurora whenever drm/aurora was "
             "built, a compile-time fact, so without this word the GPU would stay unbound. libkmod passes "
             "name.param= words from /proc/cmdline to the module when udev loads it."),
        Edit("append", None, "drm_aurora.g15_plus_support=0",
             "drm/aurora's explicit coexistence opt-out for M3 and later. Redundant with the blacklist; "
             "kept so the intent holds if the blacklist is ever dropped."),
        Edit("append", None, "modprobe.blacklist=drm_aurora",
             "libkmod skips drm_aurora when udev resolves the GPU's alias, which both drivers match, so the "
             "alias load goes on to aurora.ko without an error, whatever the loader does after a refused "
             "module. module_blacklist= above still refuses drm_aurora from any other loader."),
    ),
}


def _key(word: str) -> str:
    return word.split("=", 1)[0] + "=" if "=" in word else word


def apply_policy(tokens: tuple[str, ...], policy: str) -> tuple[str, ...]:
    need(policy in POLICIES, f"unknown policy {policy!r}")
    out = list(tokens)
    for edit in POLICIES[policy]:
        if edit.op == "replace":
            need(out.count(edit.old) == 1, f"policy {policy}: expected exactly one {edit.old!r}")
            out[out.index(edit.old)] = edit.new
        elif edit.op == "append":
            need(edit.new not in out, f"policy {policy}: {edit.new!r} already present")
            if _key(edit.new) in _SINGLE:
                need(not any(_key(w) == _key(edit.new) for w in out),
                     f"policy {policy}: {_key(edit.new)} already set")
            out.append(edit.new)
        else:  # pragma: no cover - table is static
            raise Refused("unknown edit")
    result = tuple(out)
    need(len(" ".join(result)) <= BOOTARGS_MAX, "command line over ktrial's 1000-byte limit (Aura b20 reads 1024)")
    for required in ("rdinit=/init", "rw"):
        need(required in result, f"command line lost {required}")
    need([w for w in result if w.startswith("root=")] == [w for w in tokens if w.startswith("root=")] and
         [w for w in result if w.startswith("rootflags=")] == [w for w in tokens if w.startswith("rootflags=")],
         "policy touched the root selection")
    return result


def derive_trial(default: bytes, slot: str, policy: str) -> bytes:
    """The trial Stage 2: the default's exact body, ESP and arguments, with only the payload slot and the
    policy's words changed. Verified by re-parsing and undoing the change."""
    base = parse_stage2(default)
    need(base.kind is not None, "default Stage 2 body is not a pinned Aura b20 build")
    need(base.slot == V10_SLOT, "the default does not start the v10 payload")
    need(SLOT.fullmatch(slot) is not None, f"unexpected trial slot {slot!r}")
    trial = Stage2(base.body, base.esp, slot, apply_policy(base.bootargs, policy))
    data = trial.encode()
    again = parse_stage2(data)
    need(again == trial, "trial Stage 2 round trip")
    need(undo(data, policy) == default, "trial Stage 2 does not map back to the default")
    return data


def undo(trial: bytes, policy: str) -> bytes:
    """Reverse of derive_trial for verification: slot back to v10 and policy words removed or restored."""
    stage = parse_stage2(trial)
    words = list(stage.bootargs)
    for edit in reversed(POLICIES[policy]):
        need(words.count(edit.new) == 1, f"policy word {edit.new!r} missing or repeated")
        if edit.op == "replace":
            words[words.index(edit.new)] = edit.old
        else:
            need(words[-1] == edit.new, "policy words not in the appended order")
            words.pop()
    return Stage2(stage.body, stage.esp, V10_SLOT, tuple(words)).encode()


def classify_policy(default: bytes, trial: bytes, slot: str) -> str:
    for name in POLICIES:
        try:
            if derive_trial(default, slot, name) == trial:
                return name
        except Refused:
            continue
    raise Refused("trial Stage 2 matches no known policy")
