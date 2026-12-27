"""An executable model of what Aura b19 Stage 1 and b20 Stage 2 do with the EFI partition at power-on.

Used by the crash-consistency tests and the rehearsal to answer "if the power is cut now, what starts
next?" from the bytes actually on the (sandbox) EFI volume. The rules follow Aura's source as recorded in
research/aura-trial-semantics.md (Appendix A; b19 b226aae1, b20 faaeed17):

  Stage 1: the marker is the ESP root regular file named `aura-try` ignoring case. A marker of 8..4096 bytes
  that starts with exactly "armed\\n" and has a valid path on line 2 is spent first (bytes 0-5 become
  "spent\\n" in place; size and the rest unchanged). Then a path of at most 127 bytes that names a regular,
  non-empty file of at most 256 MiB (names resolve ignoring case; two matches are ambiguous) is loaded as
  the trial; otherwise the configured aurora/stage2.bin loads on the same start. Every other marker is left
  alone and the configured Stage 2 loads. An armed marker whose path is invalid stays armed; with ';' fields
  a b20 Stage 2 would boot it as an unwatched `boot=` trial (reported here as "foreign").
  Stage 2: ktrial only predicts Stage 2 files it can parse strictly (pinned b20 body + boot=/bootargs
  lines). It loads the three payload files (ignoring case); a missing one fails the start: a trial then
  waits 15 s and restarts into the default (marker already spent); a default that fails restarts by
  watchdog in a loop until the files are fixed.
  Aura b20 appends " idle=nop arm64.nowfxt" to chosen.bootargs on T6050.

Not modelled: NVMe or spend failures (Stage 1 then boots the configured image and leaves the marker as it
was or indeterminate), the iBoot boot-args room for " aura-trial", the 4 KiB alignment of the marker's
first cluster (checked live by ktrial.fat), image placement failures (same-start fallback to the default).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import bootchain as bc
from .common import Refused, sha256
from .volume import Volume


@dataclass
class Start:
    kind: str                     # "default" | "trial" | "failed" | "foreign" | "indeterminate"
    stage2: str                   # EFI path of the Stage 2 that Stage 1 chose
    reason: str = ""
    stage2_sha256: str | None = None
    measurements: dict[str, str] = field(default_factory=dict)
    cmdline: str = ""
    marker_after: bytes | None = None   # marker content after Stage 1 ran (None: absent)
    marker_changed: bool = False
    marker_name: str | None = None      # the on-disk spelling of the marker Stage 1 found

    def summary(self) -> str:
        return f"{self.kind} via {self.stage2} ({self.reason})" if self.reason else f"{self.kind} via {self.stage2}"


def lookup(efi: Volume, path: str, *, want: str = "file") -> tuple[str | None, str]:
    """Resolve path component by component ignoring case, as Aura's FAT reader does.
    Returns (actual relative path or None, reason)."""
    current = ""
    parts = path.split("/")
    for i, part in enumerate(parts):
        names = [n for n in efi.listdir(current) if n.casefold() == part.casefold()]
        if not names:
            return None, f"{path}: not found"
        if len(names) > 1:
            return None, f"{path}: ambiguous ({', '.join(names)})"
        current = f"{current}/{names[0]}" if current else names[0]
        kind = efi.kind(current)
        if i < len(parts) - 1 and kind != "dir":
            return None, f"{path}: {current} is not a directory"
    if efi.kind(current) != want:
        return None, f"{path}: not a regular {want}"
    return current, ""


def _marker(efi: Volume) -> tuple[str | None, bytes | None, str]:
    """Stage 1 takes the first root regular file named aura-try ignoring case. More than one candidate is
    reported as indeterminate (FAT directory order decides; ktrial never creates a second spelling)."""
    names = [n for n in efi.listdir("") if n.casefold() == bc.MARKER and efi.kind(n) == "file"]
    if len(names) > 1:
        return None, None, "several root files named aura-try ignoring case: " + ", ".join(names)
    if not names:
        return None, None, ""
    size = os.lstat(efi.path(names[0])).st_size
    if size > bc.MARKER_MAX:   # Stage 1 does not read it; keep a short stand-in of the same verdict
        return names[0], b"\0" * (bc.MARKER_MAX + 1), ""
    return names[0], efi.read(names[0], limit=bc.MARKER_MAX), ""


def resolve(efi: Volume) -> Start:
    """What the next power-on does, without changing anything."""
    name, marker, problem = _marker(efi)
    if problem:
        return Start("indeterminate", bc.DEFAULT_STAGE2, problem)
    verdict, path = bc.stage1_marker(marker)
    if verdict == "armed":
        spent = b"spent\n" + marker[6:]
        if len(path) > bc.TRIAL_PATH_MAX:
            start = _load(efi, bc.DEFAULT_STAGE2, "default")
            start.reason = "trial path over 127 bytes: marker spent, trial wasted"
        else:
            actual, why = lookup(efi, path)
            size = efi.digest(actual)[1] if actual else 0
            if actual is None or not 0 < size <= bc.FILE_MAX:
                start = _load(efi, bc.DEFAULT_STAGE2, "default")
                start.reason = f"trial Stage 2 unusable ({why or f'{size} bytes'}): default on the same start"
            else:
                start = _load(efi, actual, "trial")
        start.marker_after, start.marker_changed, start.marker_name = spent, True, name
        return start
    start = _load(efi, bc.DEFAULT_STAGE2, "default")
    start.marker_after, start.marker_name = marker, name
    if verdict == "ignored-size":
        start.reason = f"marker of {len(marker)} bytes ignored"
    elif verdict == "invalid-path":
        if ";" in (path or ""):
            return Start("foreign", bc.DEFAULT_STAGE2, "armed boot= line: a b20 Stage 2 would boot it unwatched",
                         marker_after=marker, marker_name=name)
        start.reason = "armed marker with an invalid path: ignored and left armed"
    return start


def _load(efi: Volume, stage2_path: str, kind: str) -> Start:
    actual, why = lookup(efi, stage2_path)
    if actual is None:
        return Start("failed", stage2_path, f"Stage 2: {why}")
    try:
        data = efi.read(actual, limit=8 << 20)
    except Refused as e:
        return Start("failed", stage2_path, f"Stage 2 unreadable: {e}")
    if data is None:
        return Start("failed", stage2_path, "Stage 2 file missing")
    try:
        stage = bc.parse_stage2(data)
    except Refused as e:
        return Start("failed", stage2_path, f"Stage 2 config: {e}", sha256(data))
    if stage.kind is None:
        return Start("failed", stage2_path, "Stage 2 body is not a pinned Aura b20 build", sha256(data))
    payload = {}
    for name, path in zip(bc.PAYLOAD, stage.paths()):
        found, why = lookup(efi, path)
        blob = efi.read(found, limit=bc.FILE_MAX) if found else None
        if not blob:
            return Start("failed", stage2_path, f"payload {why or 'empty: ' + path}", sha256(data))
        payload[name] = blob
    return Start(kind, stage2_path, "", sha256(data), bc.measurements(data, payload),
                 " ".join(stage.bootargs + bc.AURA_APPENDS))


def power_on(efi: Volume) -> Start:
    """Stage 1's side effect, then the start: an armed marker becomes spent before the trial loads."""
    start = resolve(efi)
    if start.marker_changed:
        _stage1_write(efi, start.marker_name, start.marker_after)
    return start


def _stage1_write(efi: Volume, name: str, data: bytes) -> None:
    # Stage 1 is not ktrial: it rewrites the first block in place (same file, same size), outside the fault plan.
    path = efi.path(name)
    with open(path, "r+b") as f:
        f.write(data[:6])
        f.flush()
        os.fsync(f.fileno())
