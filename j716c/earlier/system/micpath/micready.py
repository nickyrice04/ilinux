#!/usr/bin/python3 -I
"""Will the built-in microphone reach ordinary apps? Text files only.

  micready.py check --root DIR [--notes FILE] [--json]
      Judge a saved copy of a few system text files (or / on a running Mac).
  micready.py kernel --module KO --wiring PY --chassis J716 [--dtb DTB] [--json]
      Before booting a kernel: will the installed audio tool find its microphone?

It never opens a sound device, starts a recording, or looks in a home folder.
Only regular files are opened, so a device node is refused before opening.

Each finding is one of:
  ok       a fact that helps
  stop     a fact that keeps the microphone from apps
  off      a choice or the lid, not a fault: muted, lid closed, permission denied
  warn     a fact that may matter
  missing  nobody recorded this; it says nothing about the microphone
  error    something was recorded, but it can't be read or makes no sense
"""

import argparse
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile

LIMIT = 256 * 1024
MODULE_LIMIT = 1024 * 1024
STATE = "run/speakerguardd-graph/mic/state"
RULES = "usr/share/wireplumber/wireplumber.conf.d/99-asahi.conf"
MIC_CARD = re.compile(r"^Apple([A-Z][0-9]+[a-z]?)(Mic|HPAI|AOP)$")
EXIT = {"proven": 0, "blocked": 1, "unproven": 3, "unknown": 4, "off": 5, "none": 6, "error": 7}
SAYS = {
    "proven": "An ordinary app recorded sound with this kernel and audio package.",
    "unproven": "Everything recorded here looks right, but no ordinary app is on record with this kernel and audio package.",
    "unknown": "Not enough was recorded to tell. This is not a fault.",
    "blocked": "Apps won't get usable sound from the built-in microphone.",
    "off": "The microphone is off by choice or because the lid is closed.",
    "none": "This Mac has no built-in microphone.",
    "error": "Some input can't be read or makes no sense. Fix it before trusting the rest.",
}


class Missing(Exception):
    """The place this would be was never captured."""


class Absent(Exception):
    """The place was captured and the file isn't there."""


class Bad(Exception):
    """Present, but unusable."""


def read_bytes(path, limit):
    try:
        st = os.stat(path)
        if not stat.S_ISREG(st.st_mode):
            raise Bad(f"{path} is not a regular file; not opened")
        with open(path, "rb") as f:
            data = f.read(limit + 1)
    except FileNotFoundError:
        raise Absent(path) from None
    except OSError as e:
        raise Bad(f"{path}: {e.strerror}") from None
    if len(data) > limit:
        raise Bad(f"{path} is larger than {limit} bytes")
    return data


class Root:
    def __init__(self, path):
        self.path = os.path.realpath(path)
        if not os.path.isdir(self.path):
            raise Bad(f"{path} is not a folder")

    def at(self, name):
        full = os.path.realpath(os.path.join(self.path, name))
        if self.path != "/" and os.path.commonpath([full, self.path]) != self.path:
            raise Bad(f"{name} points outside the saved copy")
        return full

    def names(self, name):
        try:
            return sorted(os.listdir(self.at(name)))
        except (FileNotFoundError, NotADirectoryError):
            raise Missing(name) from None
        except OSError as e:
            raise Bad(f"{name}: {e.strerror}") from None

    def text(self, name, captured):
        """`captured` is the folder whose presence means someone looked."""
        try:
            data = read_bytes(self.at(name), LIMIT)
        except Absent:
            if os.path.isdir(self.at(captured)):
                raise
            raise Missing(name) from None
        try:
            return data.decode("utf-8").rstrip("\0\n")
        except UnicodeDecodeError:
            raise Bad(f"{name} is not text") from None


def cards_of(text):
    if not text.strip() or "no soundcards" in text:
        return []
    ids = re.findall(r"^\s*\d+ \[(\S+)\s*\]:", text, re.M)
    if not ids:
        raise Bad("proc/asound/cards has no card lines in it")
    return ids


def key_values(text):
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


class Report:
    def __init__(self):
        self.rows = []

    def add(self, layer, state, text):
        self.rows.append({"layer": layer, "state": state, "text": text})

    def take(self, layer, get, missing, absent=None):
        """get(), or None after recording why not."""
        try:
            return get()
        except Missing:
            self.add(layer, "missing", missing)
        except Absent:
            self.add(layer, *(absent or ("missing", missing)))
        except Bad as e:
            self.add(layer, "error", str(e))
        return None

    def states(self):
        return {r["state"] for r in self.rows}


def check(root, notes=None):
    r = Report()
    card = _hardware(root, r)
    if card is None and any(x["state"] == "none" for x in r.rows):
        return finish(r, "none")
    required = card is not None
    if card:
        required = _software(root, r, card)
    _indicator(root, r)
    proven = _notes(root, r, notes)
    s = r.states()
    if "error" in s:
        return finish(r, "error")
    if "stop" in s:
        return finish(r, "blocked")
    if "off" in s:
        return finish(r, "off")
    if not required:
        return finish(r, "unknown")
    return finish(r, "proven" if proven else "unproven")


def finish(r, verdict):
    return {"verdict": verdict, "means": SAYS[verdict], "findings": r.rows}


def _hardware(root, r):
    model = r.take("Mac", lambda: root.text("proc/device-tree/model", "proc/device-tree"), "Mac model not recorded")
    if model is not None:
        if re.search(r"Mac mini|Mac Studio|Mac Pro", model):
            r.add("Mac", "none", f"{model} has no built-in microphone")
            return None
        if re.search(r"MacBook|iMac", model):
            r.add("Mac", "ok", f"{model} has a built-in microphone")
        else:
            r.add("Mac", "missing", f"not known whether {model!r} has a built-in microphone")
    text = r.take("sound card", lambda: root.text("proc/asound/cards", "proc/asound"), "list of sound cards not recorded")
    if text is None:
        return None
    try:
        cards = cards_of(text)
    except Bad as e:
        r.add("sound card", "error", str(e))
        return None
    mics = [c for c in cards if MIC_CARD.match(c)]
    if len(mics) > 1:
        r.add("sound card", "error", f"more than one built-in microphone card: {', '.join(mics)}")
        return None
    if not mics:
        r.add("sound card", "stop", f"{len(cards)} sound card(s), none of them the built-in microphone")
        return ""
    r.add("sound card", "ok", f"{mics[0]} is present. This doesn't show that it records sound")
    return mics[0]


def _software(root, r, card):
    """True when the path from the card to apps is fully recorded."""
    try:
        text = root.text(STATE, "run")
    except Absent:
        return _fallback(root, r, card, "it was not set up in this start")
    except Missing:
        r.add("processed microphone", "missing", "this start's audio setup not recorded")
        return False
    except Bad as e:
        r.add("processed microphone", "error", str(e))
        return False
    kv = key_values(text)
    result = kv.get("result")
    if result in ("absent", "refused"):
        return _fallback(root, r, card, f"setup reported {result!r}")
    name = kv.get("pipewire", "")
    if result != "pass" or not name or os.path.basename(name) != name:
        r.add("processed microphone", "error", f"{STATE} has no usable result")
        return False
    conf = r.take("processed microphone", lambda: root.text(f"run/speakerguardd-graph/mic/pipewire/{name}", "run"),
                  "", ("stop", f"setup passed but {name} is gone"))
    if conf is None:
        return True
    path = re.search(r'^\s*api\.alsa\.path\s*=\s*"hw:(?:CARD=)?([A-Za-z0-9]+),(?:DEV=)?\d+"', conf, re.M)
    if not path:
        r.add("processed microphone", "error", f"{name} names no sound card")
        return False
    if path[1] != card:
        r.add("processed microphone", "stop", f"it opens {path[1]}, but this kernel calls the card {card}")
        return True
    r.add("processed microphone", "ok", f"set up for {card}. Whether the desktop loaded it is not checked here")
    return True


def _fallback(root, r, card, why):
    text = r.take("processed microphone", lambda: root.text(RULES, "usr/share/wireplumber"),
                  f"{why}; the system's fallback rules were not recorded",
                  ("stop", f"{why}, and there are no fallback rules"))
    if text is None:
        return r.rows[-1]["state"] == "stop"
    # Comments name Macs too, so only active lines count.
    active = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    filters = active.partition("node.software-dsp.rules")[2]
    if f'"hw:{card},' in filters:
        r.add("processed microphone", "ok", f"{why}; the system's fallback filter covers {card}")
    else:
        r.add("processed microphone", "stop",
              f"{why}, and no fallback filter covers {card}. Apps would get the raw microphones, which are very quiet")
    return True


def _indicator(root, r):
    layer = "recording light"
    names = r.take(layer, lambda: root.names("sys/class/sound"), "kernel's recording indicator setting not recorded")
    if names is None:
        return
    seen = set()
    for n in [n for n in names if re.fullmatch(r"pcmC\d+D\d+c", n)][:32]:
        try:
            seen.add(root.text(f"sys/class/sound/{n}/capture_privacy_indicator", "sys/class/sound"))
        except (Absent, Missing):
            continue
        except Bad as e:
            r.add(layer, "error", str(e))
            return
    if seen - {"kernel", "none"}:
        r.add(layer, "error", f"unknown indicator setting: {', '.join(sorted(seen))}")
    elif "kernel" in seen:
        r.add(layer, "warn", "the kernel refuses to record until the screen shows its indicator")
    else:
        r.add(layer, "ok", "the kernel doesn't hold recording back. Any indicator comes from the desktop")


def _version(root):
    names = [n for n in root.names("var/lib/pacman/local") if n.startswith("speakerguardd-v2-")]
    if len(names) != 1:
        raise Missing("speakerguardd-v2")
    return names[0][len("speakerguardd-v2-"):]


def _notes(root, r, notes):
    if notes is None:
        r.add("owner's notes", "missing", "no notes given: lid, mute, permission and past recordings are unknown")
        return False
    if not isinstance(notes, dict):
        r.add("owner's notes", "error", "notes must be a JSON object")
        return False
    for key, kind, bad, layer, good_text, off_text in (
            ("lid_open", bool, False, "lid", "open", "closed: the hardware disconnects the microphones"),
            ("muted", bool, True, "mute", "not muted", "the microphone is muted"),
            ("app_permission", str, "denied", "app permission", "", "the app was refused the microphone")):
        value = notes.get(key)
        if value is None:
            r.add(layer, "missing", "not recorded")
        elif not isinstance(value, kind) or (kind is str and value not in ("granted", "denied", "not needed")):
            r.add(layer, "error", f"{key} can't be {value!r}")
        elif value == bad:
            r.add(layer, "off", off_text)
        else:
            r.add(layer, "ok", good_text or value)
    return _heard(root, r, notes.get("heard"))


def _heard(root, r, heard):
    layer = "past recording"
    if not heard:
        r.add(layer, "missing", "no recording on record")
        return False
    want = ("kernel", "audio_package", "app", "ordinary_app")
    if not isinstance(heard, list) or not all(isinstance(h, dict) and all(k in h for k in want) for h in heard):
        r.add(layer, "error", f"each recording needs {', '.join(want)}")
        return False
    kernel = r.take(layer, lambda: root.text("proc/sys/kernel/osrelease", "proc/sys/kernel"), "running kernel not recorded")
    package = r.take(layer, lambda: _version(root), "audio package version not recorded")
    if kernel is None or package is None:
        return False
    same = [h for h in heard if h["kernel"] == kernel and h["audio_package"] == package]
    apps = [str(h["app"]) for h in same if h["ordinary_app"] is True]
    if apps:
        r.add(layer, "ok", f"worked in {', '.join(apps)} on this kernel and package")
        return True
    if same:
        r.add(layer, "warn", f"worked in a test recorder only ({', '.join(str(h['app']) for h in same)})")
    else:
        r.add(layer, "warn", "the recordings on record are from another kernel or audio package")
    return False


# ------------------------------------------------------------- before a kernel

def card_suffix(data):
    """The card name the M5/M6 microphone driver (t8152_aop_audio) will use."""
    if data[:4] != b"\x7fELF":
        raise Bad("not an uncompressed kernel module")
    new, old = b"Microphones" in data, b"HPAI" in data
    if new == old:
        raise Bad("can't tell which microphone card name this module uses")
    return "Mic" if new else "HPAI"


def load_wiring(path):
    spec = importlib.util.spec_from_file_location("micready_wiring", path)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


def finds_card(wiring, chassis, card):
    """Run the audio tool's own lookup on a made-up /proc/asound with this card."""
    mic = {"node": "audio", "compatible": ["apple,t6050-aop-audio"], "dma_names": ["hpai"],
           "chassis": chassis, "kind": "MacBook Pro", "machine_model": None}
    desc = wiring.describe_mic(mic)
    with tempfile.TemporaryDirectory(prefix="micready-") as proc:
        pcm = os.path.join(proc, card, "pcm0c")
        os.makedirs(pcm)
        with open(os.path.join(pcm, "info"), "w") as f:
            f.write("card: 0\ndevice: 0\nstream: CAPTURE\nid: hpai\n")
        if hasattr(wiring, "live_mic_card"):
            found = wiring.live_mic_card(desc, proc)
            if found is None:
                return False
            desc = dict(desc, card=found)
        return desc["card"] == card and wiring.live_mic_pcm(desc, proc) == 0


def kernel(module, wiring, chassis, dtb=None):
    card = f"Apple{chassis}{card_suffix(read_bytes(module, MODULE_LIMIT))}"
    ok = finds_card(load_wiring(wiring), chassis, card)
    out = {"card": card, "found_by_audio_tool": ok, "needs_screen_indicator": None,
           "verdict": "keeps" if ok else "loses"}
    if dtb:
        out["needs_screen_indicator"] = b"apple,hpai-indicator" in read_bytes(dtb, MODULE_LIMIT)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--root", required=True)
    c.add_argument("--notes")
    k = sub.add_parser("kernel")
    for name in ("--module", "--wiring", "--chassis"):
        k.add_argument(name, required=True)
    k.add_argument("--dtb")
    for p in (c, k):
        p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "kernel":
            out = kernel(a.module, a.wiring, a.chassis, a.dtb)
            print(json.dumps(out, indent=1) if a.json else
                  f"{out['card']}: the audio tool {'finds' if out['found_by_audio_tool'] else 'does not find'} this microphone")
            return 0 if out["found_by_audio_tool"] else 1
        notes = None
        if a.notes:
            try:
                notes = json.loads(read_bytes(a.notes, LIMIT))
            except ValueError as e:
                raise Bad(f"{a.notes} is not JSON: {e}") from None
        out = check(Root(a.root), notes)
    except (Bad, Absent) as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT["error"]
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(f"{out['verdict'].upper()}: {out['means']}")
        for f in out["findings"]:
            print(f"  {f['state']:<8}{f['layer']}: {f['text']}")
    return EXIT[out["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
