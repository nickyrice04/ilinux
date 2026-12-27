#!/usr/bin/python3
"""Storage and connectivity kernel messages of recent boots, as privacy-reduced templates.

    python3 -IB summit/bridge79/io/tools/journal_io.py -3 -2 -1 0 > summit/bridge79/io/evidence/journal-io.json

Runs `journalctl -b N -k -o json` as the desktop user (read-only). Keeps kernel lines of the
subsystems below, turns numbers, hex values, addresses and timestamps into placeholders, and
drops any line that could carry a personal value (MAC or Bluetooth address, SSID, serial,
UUID, PARTUUID, label, user path). The output lists, per subsystem and boot, the message
templates with counts, and the templates seen only on build 79 or only on build 58.
"""
import json
import re
import subprocess
import sys

SUBSYSTEMS = {
    "nvme": r"nvme|apple-ans|\bans\b|sart",
    "filesystem": r"btrfs|ext4|vfat|fat-fs|xfs|fstrim|discard",
    "sd": r"\bmmc\d|sdhci",
    "wifi": r"centauri|wlp|wlan|ieee80211|cfg80211|regulatory|80211",
    "bluetooth": r"bluetooth|btcentauri|hci\d",
    "pcie": r"pcieport|\baer\b|pcie|apple-pcie|link up|link down|0000:0\d:",
    "usb_typec": r"typec|sn201202x|tps6598|cd321x|usb-pd|dwc3|xhci|usb \d|usb\d|thunderbolt|acio|atcphy|displayport alt",
    "input": r"\binput\b|input:|mtp|dockchannel|hid-|hid_|magicmouse|keyboard|touchpad|macsmc-input",
    "firmware": r"direct firmware load|firmware: |failed to load firmware|firmware load",
}
DROP = re.compile(r"(?i)([0-9a-f]{2}[:-]){5}[0-9a-f]{2}|ssid|bssid|serial|uuid|partuuid|label|/home/|"
                  r"wpa|eapol|ap_|associat|authenticat|[0-9a-f]{8}-[0-9a-f]{4}-|product:|manufacturer:|"
                  r"/run/media/|/media/")
NOISE = re.compile(r"(?i)reserved mem|fixed dependency cycle")


def template(msg):
    # Device names can be personal ("input: <name> as ...", "[<name>] on ..."); HID ids are vendor:product.
    t = re.sub(r"input: .*? as ", "input: <name> as ", msg)
    t = re.sub(r"\[[^\]]*\]", "[<name>]", t)
    t = re.sub(r"\b[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}(\.[0-9A-Fa-f]{4})?", "<hid>", t)
    t = re.sub(r"0x[0-9a-fA-F]+", "<hex>", t)
    t = re.sub(r"\b[0-9a-f]{6,}\b", "<hex>", t)
    t = re.sub(r"\b\d+(\.\d+)?\b", "<n>", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:220]


def boot(n):
    out = subprocess.run(["/usr/bin/journalctl", "-b", str(n), "-k", "-o", "json", "--no-pager",
                          "--output-fields=MESSAGE"], capture_output=True, text=True, timeout=60,
                         check=False, env={"PATH": "/usr/bin", "LANG": "C"}, cwd="/").stdout
    release, rows = None, {}
    for line in out.splitlines():
        try:
            msg = json.loads(line).get("MESSAGE")
        except ValueError:
            continue
        if not isinstance(msg, str):
            continue
        m = re.search(r"Linux version (7\.\d+\.\d+-\d+-(\d+)-ARCH)", msg)
        if m and release is None:
            release = m.group(1)
        if NOISE.search(msg) or DROP.search(msg):
            continue
        low = msg.lower()
        for sub, pat in SUBSYSTEMS.items():
            if re.search(pat, low):
                key = template(msg)
                rows.setdefault(sub, {})
                rows[sub][key] = rows[sub].get(key, 0) + 1
                break
    return release, rows


def main(argv):
    boots = [int(a) for a in argv] or [-2, -1, 0]
    doc = {"schema": "eyelinux.bridge79.io.journal/1",
           "note": "kernel messages only; numbers and addresses replaced; lines with personal values dropped",
           "boots": {}}
    for n in boots:
        release, rows = boot(n)
        doc["boots"][str(n)] = {"release": release, "subsystems": rows}
    builds = {k: (v["release"] or "").split("-")[2] if v["release"] else None for k, v in doc["boots"].items()}
    t79 = [k for k, b in builds.items() if b == "79"]
    t58 = [k for k, b in builds.items() if b == "58"]
    diff = {}
    for sub in SUBSYSTEMS:
        s79 = set().union(*[doc["boots"][k]["subsystems"].get(sub, {}) for k in t79]) if t79 else set()
        s58 = set().union(*[doc["boots"][k]["subsystems"].get(sub, {}) for k in t58]) if t58 else set()
        # A template is build-specific only if every 58 boot lacks it (79-only) or has it (58-only).
        all58 = set.intersection(*[set(doc["boots"][k]["subsystems"].get(sub, {})) for k in t58]) if t58 else set()
        only79, only58 = sorted(s79 - s58), sorted(all58 - s79)
        if only79 or only58:
            diff[sub] = {"only_79": only79, "only_58_all_boots": only58}
    doc["builds"] = builds
    doc["differences"] = diff
    json.dump(doc, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
