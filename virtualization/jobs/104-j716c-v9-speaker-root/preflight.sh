#!/bin/bash
# SPDX-License-Identifier: MIT
# Speaker preflight for kit v9, before any boot. It runs from the job 104 root, in a chroot:
#
#   1. The community's tuning collector, as the staged test's first stage will on the Mac. It
#      reads this model's tuning from Apple's pinned restore image by HTTPS ranges, so this is
#      the one job step in the repository with the network on. In mode "reuse" the bundle an
#      earlier preflight kept is unpacked instead, and the network stays off.
#   2. The tuning reader: identify, validate, compile and the voicing check.
#   3. The engine's own gate, provisioning and wiring derivation on the kit's device tree, as
#      far as they go in a VM: there is no sound card, so provisioning must stop exactly there.
#   4. The kit's side: its rules that keep the desktop off the amplifiers' raw devices must be
#      the ones the engine writes for this card, its marker the one this root's audio profile
#      checks, and the staged test must see all ten units masked.
#
# The device tree is the kit's own (the runner writes it with the kit's transform). The two
# values the boot loader adds on the Mac are stand-ins from make_preflight_adt.py: a made-up
# serial number and this Mac's speaker ID.
set -uo pipefail
export LC_ALL=C
umask 077
J=/mnt/job
B=/mnt/v9root
I=/mnt/pre
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
set -e
mode=$(cat "$J/mode")
shares="v9root pre"
case "$mode" in
    collect) ;;
    reuse) shares="$shares bundle" ;;
    *) echo "unknown mode: $mode"; exit 2 ;;
esac
for share in $shares; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
done
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"
if [ "$mode" = collect ]; then
    for _ in $(seq 90); do getent hosts updates.cdn-apple.com > /dev/null 2>&1 && break; sleep 1; done
    getent hosts updates.cdn-apple.com > /dev/null
fi

W=$(mktemp -d /run/j716c-v9-speaker-preflight.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
mkdir -p "$R/proc" "$R/sys" "$R/dev" "$R/run" "$R/tmp" "$R/preflight"
mount -t proc proc "$R/proc"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
if [ "$mode" = collect ]; then
    # Name resolution inside the root, wherever its resolv.conf points.
    target=$(readlink -m "$R/etc/resolv.conf")
    case "$target" in "$R"/*) ;; *) target="$R$(readlink "$R/etc/resolv.conf")" ;; esac
    mkdir -p "$(dirname "$target")"
    cat /etc/resolv.conf > "$target"
fi
install -m 0600 "$I/adt.bin" "$I/speaker-id" "$R/preflight/"

# The helpers read /proc/device-tree, a link to /sys/firmware/devicetree/base. No sysfs is
# mounted in this root, so the kit's tree is written where that link points, one directory per
# node and one file per property, as the kernel shows it.
test "$(readlink "$R/proc/device-tree")" = /sys/firmware/devicetree/base
dt=$R/sys/firmware/devicetree/base
mkdir -p "$dt"
python3 -I - "$J/kit-tree.dtb" "$dt" <<'PY'
import os
import struct
import sys

blob = open(sys.argv[1], "rb").read()
magic, _, off_struct, off_strings = struct.unpack(">IIII", blob[:16])
if magic != 0xD00DFEED:
    raise SystemExit("not a flattened device tree")
at, path = off_struct, [sys.argv[2]]
while True:
    (token,) = struct.unpack(">I", blob[at:at + 4])
    at += 4
    if token == 1:      # a node begins
        end = blob.index(b"\0", at)
        name = blob[at:end].decode()
        at = (end + 4) & ~3
        path.append(os.path.join(path[-1], name) if name else path[-1])
        os.makedirs(path[-1], exist_ok=True)
    elif token == 2:    # a node ends
        path.pop()
    elif token == 3:    # a property
        size, name_at = struct.unpack(">II", blob[at:at + 8])
        at += 8
        name = blob[off_strings + name_at:blob.index(b"\0", off_strings + name_at)].decode()
        with open(os.path.join(path[-1], name), "wb") as stream:
            stream.write(blob[at:at + size])
        at = (at + size + 3) & ~3
    elif token == 9:    # the end
        break
    elif token != 4:
        raise SystemExit(f"unexpected device tree token {token}")
PY
install -m 0444 "$J/dt-serial-number" "$dt/serial-number"
mkdir -p "$dt/chosen"
install -m 0444 "$I/speaker-id" "$dt/chosen/asahi,speaker-id"
find "$dt" -type d -exec chmod 0555 {} +
test "$(tr -d '\0' < "$dt/compatible" | head -c 11)" = apple,j716c

bundle=/var/lib/aurora-speaker-upgrade/bundle
install -d -m 0700 "$R/var/lib/aurora-speaker-upgrade"
url=$(python3 -I -c 'import json, sys
for image in json.load(open(sys.argv[1]))["restore_images"]:
    if image.get("build") == "26B131" and image["url"].startswith("https://updates.cdn-apple.com/"):
        print(image["url"])' "$R/usr/share/aurora-speaker-upgrade/restore-images.json")
test -n "$url"
printf '%s\n' "$url" > "$O/restore-image-url.txt"
set +e
if [ "$mode" = collect ]; then
    start=$(date +%s)
    chroot "$R" /usr/bin/aurora-speaker-upgrade collect --out "$bundle" --ipsw "$url" \
        --adt /preflight/adt.bin --chosen /preflight/speaker-id -v > "$O/collect.log" 2>&1
    printf '%s\n' "$?" > "$O/collect-exit.txt"
    printf '%s\n' "$(( $(date +%s) - start ))" > "$O/collect-seconds.txt"
    # Kept privately for later offline work: Apple's tuning for this model and this Mac's
    # calibration. A later run in mode "reuse" starts from it.
    if [ -d "$R$bundle" ]; then
        tar -C "$R/var/lib/aurora-speaker-upgrade" -cf "$O/bundle.PRIVATE.tar" bundle
    fi
else
    tar -C "$R/var/lib/aurora-speaker-upgrade" -xf /mnt/bundle/bundle.PRIVATE.tar
fi
T=(chroot "$R" /usr/bin/aurora-speaker-tuning)
"${T[@]}" identify --json --bundle "$bundle" > "$W/identify.json" 2> "$O/identify-errors.txt"
printf '%s\n' "$?" > "$O/identify-exit.txt"
"${T[@]}" validate --bundle "$bundle" > "$O/validate.txt" 2>&1
printf '%s\n' "$?" > "$O/validate-exit.txt"
# The compiler binds a bundle to the unit it was collected on. Here that unit is the stand-in.
python3 -I -c 'import json, sys
record = json.load(open(sys.argv[1]))
open(sys.argv[2], "w").write(str(record.get("unit_id") or ""))
json.dump({k: v for k, v in record.items() if k != "unit_id"}, open(sys.argv[3], "w"), indent=1, sort_keys=True)' \
    "$W/identify.json" "$R/preflight/unit-id" "$O/identify.json"
"${T[@]}" compile --bundle "$bundle" --board j716c --unit-id-file /preflight/unit-id --voicing-pre \
    -o /preflight/params.bin > "$O/compile.txt" 2>&1
printf '%s\n' "$?" > "$O/compile-exit.txt"
"${T[@]}" blob /preflight/params.bin > "$O/blob.txt" 2>&1
"${T[@]}" voicing-check --attestations /usr/share/speakerguardd/parity.json --bundle "$bundle" \
    > "$O/voicing-check.txt" 2>&1
printf '%s\n' "$?" > "$O/voicing-check-exit.txt"
(cd "$R$bundle" && find . -type f | sort | xargs -d '\n' sha256sum) > "$O/bundle-files.sha256" 2>/dev/null
test -s "$R/preflight/params.bin" && stat -c %s "$R/preflight/params.bin" > "$O/params-bytes.txt"

# The engine's own helpers, started the way the staged test's prepare stage starts them: the
# bundle and the desktop account named in provision.conf, everything else from the device tree.
chroot "$R" /usr/bin/id omarchy > "$O/session-account.txt" 2>&1
install -d -m 0755 "$R/etc/speakerguardd"
printf 'SGV2_BUNDLE=%s\nSGV2_SEAT_USER=omarchy\n' "$bundle" > "$R/etc/speakerguardd/provision.conf"
chmod 0644 "$R/etc/speakerguardd/provision.conf"
H=/usr/lib/speakerguardd-v2
chroot "$R" "$H/speakerguardd-gate" prepare --wait 0 > "$O/gate-prepare.txt" 2>&1
printf '%s\n' "$?" > "$O/gate-prepare-exit.txt"
chroot "$R" /usr/bin/python3 -I "$H/wiring.py" describe -- --bundle "$bundle" \
    > "$O/wiring.json" 2> "$O/wiring-errors.txt"
printf '%s\n' "$?" > "$O/wiring-exit.txt"
chroot "$R" "$H/speakerguardd-provision" run --card-wait 0 > "$O/provision.txt" 2>&1
printf '%s\n' "$?" > "$O/provision-exit.txt"
chroot "$R" "$H/speakerguardd-provision" status > "$O/provision-status.txt" 2>&1
python3 -I -c 'import json, sys
record = json.load(open(sys.argv[1]))
if record.get("unit") not in (None, "-", "malformed"):
    record["unit"] = "<unit>"
json.dump(record, open(sys.argv[2], "w"), indent=1, sort_keys=True)' \
    "$R/var/lib/speakerguardd/provision.json" "$O/provision.json"
(cd "$R" && find etc/speakerguardd var/lib/speakerguardd run/speakerguardd-graph run/speakerguardd \
    -type f 2>/dev/null | sort) > "$O/provision-files.txt"

# The kit's side. What the engine itself would write for this card, and the name of its marker:
cp "$O/wiring.json" "$R/preflight/wiring.json"
chroot "$R" /usr/bin/python3 -I -c 'import json, sys
sys.path.insert(0, "/usr/lib/speakerguardd-v2")
import gen
machine = json.load(open("/preflight/wiring.json"))["machine"]
print(json.dumps({"rules": gen.wireplumber_raw_conf(machine["card"], machine["name"], False),
                  "marker": "/run/speakerguardd-graph/" + gen.UCM_MARKER}))' \
    > "$O/engine-lock.json" 2> "$O/engine-lock-errors.txt"
cp "$J/kit-wireplumber-rules.conf" "$J/kit-tmpfiles.conf" "$O/"
profiles=$R/usr/share/alsa/ucm2/conf.d/macaudio
cp "$profiles/laptops/HiFi.conf" "$O/root-audio-profile-laptops.conf"
cp "$profiles/MacBook Pro J716.conf" "$O/root-audio-profile-j716.conf"
# The staged test, read-only, as the desktop account and under this root's Python.
chmod 0755 "$R"   # made under this script's umask; the account must be able to enter its root
install -m 0755 "$J/ilinux-speaker-test" "$R/tmp/ilinux-speaker-test"
chroot --userspec=omarchy:omarchy "$R" /usr/bin/env HOME=/tmp XDG_RUNTIME_DIR=/tmp USER=omarchy \
    /usr/bin/python3 /tmp/ilinux-speaker-test status > "$O/tool-status.txt" 2>&1
printf '%s\n' "$?" > "$O/tool-status-exit.txt"
# The desktop's sound service, as the desktop account, with the new packages and the kit's rules
# in place: it must start and stay up. A VM has no sound card, so this shows that the
# configuration loads, not what the card would offer.
install -D -m 0644 "$J/kit-wireplumber-rules.conf" \
    "$R/etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf"
install -d -m 0700 -o 1000 -g 1000 "$R/tmp/sound"
cat > "$R/tmp/sound-start" <<'SOUND'
#!/bin/bash
export XDG_RUNTIME_DIR=/tmp/sound HOME=/tmp/sound
cd /tmp/sound
pipewire > pipewire.log 2>&1 &
sleep 2
timeout 12 wireplumber > wireplumber.log 2>&1 &
sleep 7
wpctl status > wpctl-status.txt 2>&1
echo "$?" > wpctl-exit.txt
wait %2
echo "$?" > wireplumber-exit.txt
kill %1
wait
SOUND
chmod 0755 "$R/tmp/sound-start"
chroot --userspec=omarchy:omarchy "$R" /usr/bin/dbus-run-session -- /tmp/sound-start > "$O/sound-start.txt" 2>&1
for f in pipewire.log wireplumber.log wpctl-status.txt wpctl-exit.txt wireplumber-exit.txt; do
    cp "$R/tmp/sound/$f" "$O/sound-$f" 2>/dev/null
done
set -e
# No output names the unit, not even the stand-in's.
unit=$(cat "$R/preflight/unit-id")
if [ "${#unit}" = 64 ]; then
    for f in "$O"/*.txt "$O"/*.json "$O"/*.log "$O"/*.sha256; do
        if [ -f "$f" ] && [ "$f" != "$O/build.log" ]; then sed -i "s/$unit/<unit>/g" "$f"; fi
    done
fi
python3 -I - "$O" "$mode" <<'PY'
import json
import sys
from pathlib import Path

out, mode = Path(sys.argv[1]), sys.argv[2]


def text(name):
    path = out / name
    return path.read_text() if path.is_file() else ""


def record(name):
    try:
        return json.loads(text(name))
    except ValueError:
        return {}


code = lambda name: text(f"{name}-exit.txt").strip()
identify, provision, wiring = record("identify.json"), record("provision.json"), record("wiring.json")
engine_lock = record("engine-lock.json")


def rules(conf):
    """A configuration file's lines without comments, blanks and indentation."""
    return [line.strip() for line in conf.splitlines() if line.strip() and not line.strip().startswith("#")]


marker_lines = [line.split() for line in text("kit-tmpfiles.conf").splitlines() if line.startswith("f ")]
kit_marker = marker_lines[0][1] if len(marker_lines) == 1 else None
machine = wiring.get("machine") or {}
reasons = provision.get("reasons") or []
checks = {
    "collect": code("collect") == "0" if mode == "collect" else None,
    "identify": code("identify") == "0",
    "validate": code("validate") == "0",
    "compile": code("compile") == "0" and (out / "params-bytes.txt").is_file(),
    "voicing check": code("voicing-check") == "0",
    "bundle verified": identify.get("verified") is True and identify.get("kind") == "Installer",
    "board": identify.get("board") == "j716c",
    "acoustic id": identify.get("acoustic_id") == 41,
    "macos build": identify.get("macos_build") == "26B131",
    "unit bound": identify.get("unit_bound") is True,
    # The gate must find nothing wrong with the board or the tuning: in a VM only the card is missing.
    "gate admits the board": code("gate-prepare") == "1" and "j716c is gated; no speaker card" in text("gate-prepare.txt"),
    "wiring derived": code("wiring") == "0" and machine.get("key") == "j716" and machine.get("card") == "AppleJ716"
                      and machine.get("amps") == 6 and machine.get("sense") == 12 and machine.get("plugin") == "6ch-vi",
    # Provisioning must get through the provenance, policy and compile steps and stop at the card.
    "provisioning stops at the card only": code("provision") == "1" and len(reasons) == 1
                                           and reasons[0].startswith("no ALSA card bound to the device tree's")
                                           and provision.get("compiled") is True
                                           and provision.get("provenance") == "own-macos"
                                           and provision.get("compile_refusals") == 0
                                           and provision.get("board") == "j716c"
                                           and provision.get("seat_user") == "omarchy",
    "kit rules are the engine's own for this card": bool(engine_lock.get("rules"))
                                                    and rules(text("kit-wireplumber-rules.conf")) == rules(engine_lock["rules"]),
    "kit marker is the one the audio profile checks": kit_marker is not None and kit_marker == engine_lock.get("marker")
                                                      and f'Path "{kit_marker}"' in text("root-audio-profile-laptops.conf")
                                                      and "/conf.d/macaudio/laptops/HiFi.conf" in text("root-audio-profile-j716.conf"),
    "staged test sees ten masked units": code("tool-status") == "0"
                                         and "Masks: 10 of 10 speaker units masked" in text("tool-status.txt"),
    # 124 is the time limit: the service was still running when it ended.
    "sound service starts with the kit's rules": text("sound-wireplumber-exit.txt").strip() == "124"
                                                 and text("sound-wpctl-exit.txt").strip() == "0",
}
checks = {name: result for name, result in checks.items() if result is not None}
facts = {
    "mode": mode,
    "protection units": provision.get("protection_units"),
    "voicing pre-stage": provision.get("voicing_pre"),
    "machine": machine,
    "wiring hash": (wiring.get("wiring") or {}).get("hash"),
    "unit channels": (wiring.get("wiring") or {}).get("unit_channels"),
}
(out / "preflight.json").write_text(json.dumps({"checks": checks, "facts": facts, "identify": identify}, indent=1) + "\n")
print(json.dumps(checks))
sys.exit(0 if all(checks.values()) else 1)
PY
printf '%s\n' PREFLIGHT_PASS
