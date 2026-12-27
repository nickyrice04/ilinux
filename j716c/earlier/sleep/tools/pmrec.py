#!/usr/bin/env python3
"""Decode an eyepmwd flight-recorder image.

Input is the raw region as exposed by debugfs eyepmwd/previous (saved to a
file after the boot that follows a failed test). Prints the header, every
callback that started but never returned (the hang candidates), the last
events before the reset and the slowest callbacks; --json for machines.

The format is defined in kmod/eyepmwd/eyepmwd.c (struct eyepm_hdr and
struct eyepm_ent, little endian, version 1).
"""
import argparse
import json
import struct
import sys
import time

MAGIC = 0x4D505945
VERSION = 1
HDR = struct.Struct("<IHHIIQQQQQIIIIQ64s112s")
ENT = struct.Struct("<QQIIHHhBBBBHHH40s24s24s")
assert HDR.size == 256 and ENT.size == 128

PHASES = ["none", "dpm_prepare", "dpm_suspend", "dpm_suspend_late",
          "dpm_suspend_noirq", "dpm_resume_noirq", "dpm_resume_early",
          "dpm_resume", "dpm_complete"]
KINDS = {1: "cb", 2: "phase", 3: "note"}
STATES = {1: "start", 2: "done", 3: "end", 4: "warn", 5: "fatal", 6: "arm",
          7: "disarm", 8: "load", 9: "user", 10: "panic", 11: "stall"}
HSTATES = ["idle", "armed", "warned", "fatal", "panic"]
VERBS = {0x02: "suspend", 0x10: "resume", 0x01: "freeze", 0x08: "quiesce",
         0x04: "hibernate", 0x20: "thaw", 0x40: "restore", 0x80: "recover"}


def fletcher16(data):
    a = b = 0
    for x in data:
        a = (a + x) % 255
        b = (b + a) % 255
    return (b << 8) | a


def _s(raw):
    return raw.split(b"\0", 1)[0].decode("utf-8", "replace")


def classify(blob):
    zero = blob.count(0)
    if zero == len(blob):
        return "zero-filled"
    if zero * 4 > len(blob) * 3:
        return "mostly zero"
    return "not a record"


def parse(blob):
    """Return a dict with the header and the valid entries sorted by seq."""
    out = {"size": len(blob), "valid": False, "entries": [], "bad": 0}
    if len(blob) < HDR.size:
        out["classification"] = "too short"
        return out
    (magic, version, hdr_size, ent_size, nr, region_size, phys, boot_real_s, seq,
     updated_ns, state, transitions, warnings, flags, _rsvd, release, note) = HDR.unpack_from(blob)
    if (magic != MAGIC or version != VERSION or hdr_size != HDR.size
            or ent_size != ENT.size or region_size != len(blob)
            or nr != (len(blob) - HDR.size) // ENT.size):
        out["classification"] = classify(blob)
        return out
    out.update(valid=True, classification="record", nr=nr, phys=phys,
               boot_real_s=boot_real_s, header_seq=seq, updated_ns=updated_ns,
               state=HSTATES[state] if state < len(HSTATES) else str(state),
               transitions=transitions, warnings=warnings, flags=flags,
               release=_s(release), note=_s(note))
    ents = []
    for i in range(nr):
        off = HDR.size + i * ENT.size
        raw = bytearray(blob[off:off + ENT.size])
        f = ENT.unpack_from(raw)
        if f[0] == 0:
            continue
        csum = f[13]
        raw[38:40] = b"\0\0"
        if fletcher16(raw) != csum:
            out["bad"] += 1
            continue
        (sq, t_ns, dur_us, pid, cpu, event, err, kind, st, phase, eflags,
         _r0, _r1, _c, dev, drv, info) = f
        ents.append({
            "seq": sq, "t_ns": t_ns, "dur_us": dur_us, "pid": pid, "cpu": cpu,
            "event": event, "err": err, "kind": KINDS.get(kind, str(kind)),
            "state": STATES.get(st, str(st)),
            "phase": PHASES[phase] if phase < len(PHASES) else str(phase),
            "flags": eflags, "dev": _s(dev), "drv": _s(drv), "info": _s(info)})
    ents.sort(key=lambda e: e["seq"])
    # Keep the newest contiguous run: older wrapped entries are stale.
    if ents:
        top = ents[-1]["seq"]
        ents = [e for e in ents if top - e["seq"] < nr]
    out["entries"] = ents
    return out


def verb(event):
    return VERBS.get(event & 0xFF, f"event{event:#x}")


def describe(e):
    if e["kind"] == "cb":
        s = f"{e['drv']} {e['dev']} {e['phase']} {e['info']}{verb(e['event'])} {e['state']}"
        if e["state"] == "done":
            s += f" {e['dur_us']} us" + (f" err {e['err']}" if e["err"] else "")
        return s
    if e["kind"] == "phase":
        return f"phase {e['info']} {e['state']} ({e['event']})"
    text = e["dev"] + e["info"] if e["state"] == "user" else \
        " ".join(x for x in (e["info"], e["drv"], e["dev"]) if x)
    return f"note {e['state']} {text} ({e['event']})"


def summarize(p, tail=20):
    s = {k: p.get(k) for k in ("valid", "classification", "size", "bad", "nr", "phys",
                               "boot_real_s", "state", "transitions", "warnings",
                               "release", "note")}
    ents = p["entries"]
    s["entries"] = len(ents)
    s["last_seq"] = ents[-1]["seq"] if ents else 0
    last_t = max((e["t_ns"] for e in ents), default=0)
    s["open"] = [{"dev": e["dev"], "drv": e["drv"], "phase": e["phase"],
                  "info": e["info"], "verb": verb(e["event"]), "seq": e["seq"],
                  "pid": e["pid"], "age_ms": (last_t - e["t_ns"]) // 1_000_000,
                  "warned": bool(e["flags"] & 1)}
                 for e in ents if e["kind"] == "cb" and e["state"] == "start"]
    s["callbacks_done"] = sum(1 for e in ents if e["kind"] == "cb" and e["state"] == "done")
    phases = [e for e in ents if e["kind"] == "phase"]
    s["last_phase"] = f"{phases[-1]['info']} {phases[-1]['state']}" if phases else None
    s["notes"] = [describe(e) for e in ents if e["kind"] == "note"]
    s["tail"] = [f"{e['seq']:>7} {e['t_ns'] / 1e9:12.6f} cpu{e['cpu']} pid {e['pid']}: {describe(e)}"
                 for e in ents[-tail:]]
    done = [e for e in ents if e["kind"] == "cb" and e["state"] == "done"]
    s["slowest"] = [describe(e) for e in sorted(done, key=lambda e: -e["dur_us"])[:10]]
    return s


def report(s):
    lines = []
    if not s["valid"]:
        lines.append(f"no record: {s['classification']} ({s['size']} bytes)")
        return "\n".join(lines)
    boot = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s["boot_real_s"])) \
        if s["boot_real_s"] else "?"
    lines.append(f"record of kernel {s['release']} booted {boot}: state {s['state']}, "
                 f"{s['transitions']} transitions, {s['warnings']} warnings, "
                 f"{s['entries']} entries (last seq {s['last_seq']}, {s['bad']} damaged)")
    if s["note"]:
        lines.append(f"header note: {s['note']}")
    lines.append(f"last phase event: {s['last_phase']}")
    if s["open"]:
        lines.append("callbacks that never returned:")
        for o in s["open"]:
            lines.append(f"  {o['drv']} {o['dev']} {o['phase']} {o['info']}{o['verb']} "
                         f"(seq {o['seq']}, pid {o['pid']}, started {o['age_ms']} ms before the "
                         f"last entry{', warned' if o['warned'] else ''})")
    else:
        lines.append("no callback left open")
    lines.append("last entries:")
    lines += ["  " + t for t in s["tail"]]
    if s["slowest"]:
        lines.append("slowest completed callbacks:")
        lines += ["  " + t for t in s["slowest"]]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("image")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--tail", type=int, default=20)
    a = ap.parse_args()
    with open(a.image, "rb") as f:
        s = summarize(parse(f.read()), a.tail)
    print(json.dumps(s, indent=1) if a.json else report(s))
    return 0 if s["valid"] else 2


if __name__ == "__main__":
    sys.exit(main())
