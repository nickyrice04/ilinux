#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Is a USB-C port empty, or is something plugged in that isn't working?

  portcheck.py [--expect PORT=USE[,USE...]] ... [--json] [--root DIR]

PORT is left-rear, left-front, right, magsafe, a kernel name such as port2, or any.
USE is charge, data, usb3 or display.

Linux can't see a dock it never detected, so say what you plugged in and where.
Exit 0: nothing wrong. 1: something is. 2: can't check this machine. 3: can't tell.

Reads values the kernel already holds under /sys. Opens no device, writes nothing,
and never prints names, serial numbers or vendor IDs of what is plugged in.
"""
import argparse
import json
import os
import re
import sys

SCHEMA = "eyelinux.system.docks.portcheck/1"
DT = "sys/firmware/devicetree/base"
TYPEC = "sys/class/typec"
USES = ("charge", "data", "usb3", "display")
WAIT = "If you just plugged it in, wait 10 seconds and run this again."


class Tree:
    """Bounded reads under one root. Refuses anything outside /sys."""

    def __init__(self, root="/"):
        self.root = os.path.realpath(root)

    def path(self, rel):
        if not rel.startswith("sys/") or ".." in rel.split("/"):
            raise ValueError(f"outside /sys: {rel}")  # not an OSError, which readers treat as "no value"
        return os.path.join(self.root, rel)

    def raw(self, rel):
        try:
            with open(self.path(rel), "rb") as f:
                return f.read(4096)
        except OSError:
            return None

    def read(self, rel):
        raw = self.raw(rel)
        return None if raw is None else raw.decode("utf-8", "replace").strip("\0\n ")

    def ls(self, rel):
        try:
            return sorted(os.listdir(self.path(rel)))
        except OSError:
            return []

    def has(self, rel):
        return os.path.exists(self.path(rel))

    def real(self, rel):
        """Where a link ends, relative to the root, or None."""
        p = os.path.realpath(self.path(rel))
        return os.path.relpath(p, self.root) if os.path.exists(p) and p.startswith(self.root) else None


def number(text, base=10):
    try:
        return int(text, base)
    except (TypeError, ValueError):
        return None


def graph(t):
    """Which controller each connector is wired to: {endpoint handle: '382280000.usb'}."""
    out = {}
    for soc in (x for x in t.ls(DT) if x.startswith("soc")):
        for n in t.ls(f"{DT}/{soc}"):
            m = re.fullmatch(r"(usb|acio)@([0-9a-f]+)", n)
            if m:
                end = "port/endpoint" if m[1] == "usb" else "ports/port@1/endpoint"
                handle = t.raw(f"{DT}/{soc}/{n}/{end}/phandle")
                if handle and len(handle) == 4:
                    out[handle] = f"{m[2]}.{m[1]}"
    return out


def wired(t, wires, node, port):
    handle = t.raw(f"{node}/connector/ports/port@{port}/endpoint/remote-endpoint") if node else None
    return wires.get(handle)


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"^USB-C ", "", label).lower()).strip("-")


def partner_kind(t, base, host):
    """hub, charger, adapter, peripheral or None. Only the type bits of the ID are used."""
    v = number(t.read(f"{base}/identity/id_header"), 16)
    if v:
        up, down = v >> 27 & 7, v >> 23 & 7
        if 1 in (up, down):
            return "hub"
        return "charger" if up == 3 or down == 3 else {2: "peripheral", 5: "adapter"}.get(up)
    kind = t.read(f"{base}/type")
    return {"hub": "hub", "psd": "charger", "power_brick": "charger", "ama": "adapter",
            "peripheral": "peripheral"}.get(kind)


def usb_under(t, controller):
    """What answered on one controller: buses, hubs, other devices, fastest link in Mb/s."""
    names = t.ls("sys/bus/usb/devices")
    buses = {n[3:] for n in names if re.fullmatch(r"usb\d+", n)
             and controller in (t.real(f"sys/bus/usb/devices/{n}") or "").split("/")}
    found = [n for n in names if re.fullmatch(r"\d+-[\d.]+", n) and n.split("-")[0] in buses]
    hubs = sum(t.read(f"sys/bus/usb/devices/{n}/bDeviceClass") == "09" for n in found)
    speeds = [number((t.read(f"sys/bus/usb/devices/{n}/speed") or "").split(".")[0]) for n in found]
    return {"buses": len(buses), "hubs": hubs, "devices": len(found) - hubs,
            "speed": max((s for s in speeds if s), default=None)}


def port_facts(t, port, wires, routers):
    base, mate = f"{TYPEC}/{port}", f"{TYPEC}/{port}-partner"
    data, power = t.read(f"{base}/data_role") or "", t.read(f"{base}/power_role") or ""
    node = t.real(f"{base}/device/of_node")
    label = t.read(f"{node}/connector/label") if node else None
    power_only = bool(node) and not t.has(f"{node}/connector") and (data, power) == ("[device]", "[sink]")
    host = True if "[host]" in data else False if "[device]" in data else None
    supplies = [t.read(f"{base}/device/power_supply/{s}/online") for s in t.ls(f"{base}/device/power_supply")]
    partner = t.has(mate)
    f = {"port": port, "node": node, "name": label or ("MagSafe" if power_only else port),
         "power_only": power_only, "liquid": t.read(f"{base}/contaminant"), "partner": partner,
         "host": host, "kind": partner_kind(t, mate, host) if partner else None,
         "taking_power": "1" in supplies if any(s in ("0", "1") for s in supplies) else None,
         "display_mode": any(t.read(f"{mate}/{a}/svid") == "ff01" and t.read(f"{mate}/{a}/active") == "yes"
                             for a in t.ls(mate) if re.fullmatch(rf"{port}-partner\.\d+", a)),
         "thunderbolt": False, "usb": None}
    controller = wired(t, wires, node, 0)
    if controller:
        f["usb"] = usb_under(t, controller)
    f["thunderbolt"] = wired(t, wires, node, 3) in routers
    return f


def collect(t):
    board = (t.raw(f"{DT}/compatible") or b"").decode("ascii", "replace").split("\0")
    if not any(c.startswith("apple,") for c in board):
        return None
    wires = graph(t)
    routers = set()          # USB4 routers with something attached
    for d in t.ls("sys/bus/thunderbolt/devices"):
        if re.fullmatch(r"\d+-(?!0$)[0-9a-f]+", d):
            routers |= {p for p in (t.real(f"sys/bus/thunderbolt/devices/{d}") or "").split("/") if p.endswith(".acio")}
    names = [n for n in t.ls(TYPEC) if re.fullmatch(r"port\d+", n)]
    ports = [port_facts(t, p, wires, routers) for p in sorted(names, key=lambda n: int(n[4:]))]
    seen, missing = {p.pop("node") for p in ports}, []
    for soc in (x for x in t.ls(DT) if x.startswith("soc")):
        for bus in (x for x in t.ls(f"{DT}/{soc}") if x.startswith("spmi@")):
            for n in (x for x in t.ls(f"{DT}/{soc}/{bus}") if x.startswith("usb-pd@")):
                node = f"{DT}/{soc}/{bus}/{n}"
                if node not in seen and (t.read(f"{node}/status") or "okay") == "okay":
                    missing.append(t.read(f"{node}/connector/label") or "MagSafe")
    screens = sum(t.read(f"sys/class/drm/{c}/status") == "connected"
                  for c in t.ls("sys/class/drm") if re.fullmatch(r"card\d+-DP-\d+", c))
    return {"schema": SCHEMA, "board": board[0], "ports": ports, "missing": sorted(missing), "usb_c_screens": screens}


def blocked(p):
    """The driver hides whatever is plugged in until the port is known to be dry."""
    if p["liquid"] == "liquid":
        return "no", "Linux reports liquid in this port and has turned it off. Unplug it at both ends and let it dry for a day."
    if p["liquid"] not in (None, "none"):
        return "unclear", "The liquid check hasn't finished, and the port stays off until it does. Try again in a minute."
    return None


def usb_answer(p):
    u = p["usb"]
    if p["power_only"]:
        return "no", "MagSafe carries power only. Use a USB-C port."
    if u is None:
        return "unclear", "Can't match this port to its USB controller."
    if u["hubs"] + u["devices"]:
        return "yes", f"{u['hubs']} hub(s) and {u['devices']} other device(s) answered."
    if p["thunderbolt"]:
        return "unclear", "A Thunderbolt device is connected, but no USB device answered on this port."
    if u["buses"]:
        return "no", "USB started, but nothing answered. Try another cable, then the dock's own power supply."
    if p["host"] is False and p["kind"] == "charger":
        return "no", "This is a charger."
    if p["host"] is False:
        return "no", "Something is attached, but the Mac isn't in charge of the USB link, so no device can appear."
    return "no", "Something is attached, but USB never started on this port."


def answer(p, use, facts):
    """(yes | no | unclear, why) for one use of one port."""
    if use == "charge" and p["taking_power"]:
        return "yes", "Taking power. A weak supply can still lose ground under load, so watch the battery level."
    stop = blocked(p)
    if stop:
        return stop
    if not p["partner"]:
        return "no", "Linux sees nothing in this port. Try the plug the other way up, another port, then another cable."
    if use == "charge":
        return ("unclear", "Can't read this port's power state.") if p["taking_power"] is None else \
            ("no", "Attached, but not supplying power to the Mac.")
    if use in ("data", "usb3"):
        got, why = usb_answer(p)
        if use == "data" or got != "yes":
            return got, why
        speed = p["usb"]["speed"]
        if speed is None:
            return "unclear", "Devices answered, but not their speed."
        if speed >= 5000:
            return "yes", f"Fastest link {speed} Mb/s."
        return "no", f"Fastest link {speed} Mb/s, which is USB 2. " + (
            "The display may be using all the fast lanes, which some docks do by design." if p["display_mode"]
            else "Check that the cable is rated for USB 3 or faster.")
    if p["power_only"]:
        return "no", "MagSafe carries power only. Use a USB-C port."
    if not (p["display_mode"] or p["thunderbolt"]):
        return "no", ("No DisplayPort connection. The cable, adapter or dock may not carry video, "
                      "or it is a DisplayLink dock, which needs its own driver.")
    sources = sum(q["display_mode"] or q["thunderbolt"] for q in facts["ports"])
    if not facts["usb_c_screens"]:
        return "no", "The video link is up, but no screen is connected through it. Check the screen's input and power."
    if facts["usb_c_screens"] < sources:
        return "unclear", "Fewer screens than video links, and Linux doesn't say which port each one uses."
    return "yes", "A screen is connected over USB-C."


def glance(p):
    """(ok | problem | unclear, text) without being told what to expect."""
    stop = blocked(p)
    if stop:
        return ("problem" if stop[0] == "no" else "unclear"), stop[1]
    if not p["partner"]:
        return "ok", "Linux sees nothing plugged in."
    power = "Supplying power to the Mac. " if p["taking_power"] else ""
    if p["power_only"] or p["kind"] == "charger" and not (p["usb"] or {}).get("buses"):
        return "ok", power.strip() or "Attached, not supplying power."
    got, why = usb_answer(p)
    if got == "yes":
        slow = p["usb"]["hubs"] and (p["usb"]["speed"] or 5000) < 5000
        return "ok", power + why + (" USB 2 speed only." if slow else "")
    if p["thunderbolt"]:
        return "ok", power + "Thunderbolt device connected."
    if p["kind"] == "hub" and got == "no":
        return "problem", f"{power}A hub or dock is attached, but its USB isn't working. {why} {WAIT}"
    if p["display_mode"]:
        return "ok", power + "Video only, no USB. Normal for a plain display adapter."
    return "unclear", f"{power}{why} If you expect more, add --expect {slug(p['name'])}=data. {WAIT}"


def parse_expect(items, facts):
    known = {}
    for p in facts["ports"]:
        known[p["port"]] = known[slug(p["name"])] = p["port"]
    gone = {slug(m): m for m in facts["missing"]}
    out = []
    for item in items:
        where, eq, uses = item.partition("=")
        uses = list(dict.fromkeys(uses.split(",")))
        if not eq or any(u not in USES for u in uses):
            raise ValueError(f"{item!r}: write PORT=USE, with USE from {', '.join(USES)}")
        if where != "any" and where not in known and where not in gone:
            raise ValueError(f"{where!r}: no such port. Use {', '.join(sorted({slug(p['name']) for p in facts['ports']}))} or any")
        out.append((where, known.get(where), uses))
    return out


def judge(facts, expected=()):
    order = {"yes": 0, "unclear": 1, "no": 2}
    glances = [dict(zip(("port", "name", "status", "text"), (p["port"], p["name"], *glance(p)))) for p in facts["ports"]]
    answers = []
    for where, port, uses in expected:
        if where != "any" and port is None:
            answers += [{"where": where, "use": u, "answer": "no", "why": "This port's controller didn't start. Shut down fully, then start again."}
                        for u in uses]
            continue
        pool = [p for p in facts["ports"] if (p["port"] == port if port else not p["power_only"])]
        tries = [[(u, *answer(p, u, facts)) for u in uses] for p in pool]
        # For "any", report the port that comes closest, preferring one with something in it.
        best = min(zip(tries, pool), key=lambda x: ([order[a] for _, a, _ in x[0]].count(2), sum(order[a] for _, a, _ in x[0]),
                                                    not x[1]["partner"]), default=None)
        if best is None:
            answers.append({"where": where, "use": uses[0], "answer": "no", "why": "No USB-C port was found."})
            continue
        answers += [{"where": slug(best[1]["name"]), "use": u, "answer": a, "why": w} for u, a, w in best[0]]
    problem = bool(facts["missing"]) or not facts["ports"] or any(g["status"] == "problem" for g in glances) \
        or any(a["answer"] == "no" for a in answers)
    unclear = any(a["answer"] == "unclear" for a in answers) if expected else any(g["status"] == "unclear" for g in glances)
    return {"exit": 1 if problem else 3 if unclear else 0, "ports": glances, "answers": answers}


def show(facts, verdict):
    lines = [{0: "Nothing wrong that Linux can see.", 1: "Something isn't working.", 3: "Can't tell yet."}[verdict["exit"]], ""]
    lines += [f"{a['where']}={a['use']}: {a['answer']}. {a['why']}" for a in verdict["answers"]] + ([""] if verdict["answers"] else [])
    lines += [f"{g['name']}: {g['text']}" for g in verdict["ports"]]
    lines += [f"{m}: the port's controller didn't start. Shut down fully, then start again." for m in facts["missing"]]
    if not facts["ports"] and not facts["missing"]:
        lines.append("No Type-C ports. The port driver isn't loaded.")
    if not verdict["answers"] and verdict["exit"] == 0:
        lines += ["", "Plugged something in? Linux can't see a dock it never detected. Run again with, for example, --expect right=data"]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--expect", action="append", default=[], metavar="PORT=USE")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default="/", help="read a saved or made-up tree instead")
    args = ap.parse_args(argv)
    facts = collect(Tree(args.root))
    if facts is None:
        print("Not an Apple silicon Mac, or /sys is missing.")
        return 2
    try:
        expected = parse_expect(args.expect, facts)
    except ValueError as e:
        print(e)
        return 2
    verdict = judge(facts, expected)
    print(json.dumps({**facts, "verdict": verdict}, indent=1) if args.json else show(facts, verdict))
    return verdict["exit"]


if __name__ == "__main__":
    sys.exit(main())
