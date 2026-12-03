#!/bin/bash
# SPDX-License-Identifier: MIT
# Test-only service in the no-disk, no-network guest. The guest boots the image's own default
# target, as the Mac will, and this runs once that target's services have had time to act.
set -euo pipefail
trap 'rc=$?; if [ "$rc" != 0 ]; then echo "ILINUX_USB1_OMARCHY_VM_FAILED line $LINENO"; fi; systemctl --no-block poweroff' EXIT
say() { echo "VMCHECK $*"; }
PS4='+VMSTEP ${LINENO}: '
set -x

test "$(cat /proc/1/comm)" = systemd
# Kits v4-v7 run the exact-board kernel; kits v8 and v9 the Aurora testing-20261202.3 kernel.
case "$(uname -r)" in
    7.3.0-j716c-bringup-unified) stack=v7 ;;
    7.3.0-1-51-ARCH) stack=v8 ;;
    *) exit 1 ;;
esac
# Kit v9 shares v8's kernel; the builder records which stack it built.
recorded=$(cat /usr/share/ilinux/kit-stack)
case "$stack:$recorded" in
    v7:v7|v8:v8) ;;
    v8:v9) stack=v9 ;;
    *) exit 1 ;;
esac
say "kernel $(uname -r), stack $stack"
test "$(getconf PAGESIZE)" = 16384
test "$(ls /sys/class/net)" = lo
for disk in /sys/block/*; do
    case "${disk##*/}" in loop*|ram*|zram*|'*') ;; *) exit 1 ;; esac
done
grep -q ' rw ' /proc/cmdline
grep -q -w 'arm64.nomte' /proc/cmdline
test "$(systemctl get-default)" = graphical.target
say "default target $(systemctl get-default), reached multi-user: $(systemctl is-active multi-user.target)"
say "consoles: $(awk '{print $1}' /proc/consoles | paste -sd, -)"

# Firmware: exact bytes, root-owned, readable by the kernel loader.
sha256sum -c /usr/local/lib/ilinux-usb1-smoke/firmware.sha256
test "$(stat -c '%U:%a' /usr/lib/firmware/apple /usr/lib/firmware/apple/centauri | sort -u)" = root:755
test "$(stat -c '%U:%a' /usr/lib/firmware)" = root:755
test "$(head -c 4 /usr/lib/firmware/apple/tpmtfw-j716c.bin)" = HIDF
test "$(dd if=/usr/lib/firmware/apple/centauri/j716c-ftab.bin bs=1 skip=32 count=8 status=none)" = rkosftab

# sudo works for the desktop user, and only by the add-on's rule.
test "$(stat -c '%U:%G:%a' /etc/sudoers.d/90-ilinux-ram-session)" = root:root:440
test "$(stat -c '%a' /etc/sudoers.d)" = 750
visudo -c >/dev/null
test "$(runuser -u omarchy -- sudo -n id -u)" = 0

# The lock screen can be opened: the account has the recorded password, checked the way PAM does.
test "$(systemctl is-active ilinux-session.service)" = active
test "$(passwd -S omarchy | awk '{print $2}')" = P
password=$(cut -d: -f2 /usr/share/ilinux/session-account)
printf '%s\0' "$password" | runuser -u omarchy -- /usr/bin/unix_chkpwd omarchy nullok
if printf '%s\0' "not-$password" | runuser -u omarchy -- /usr/bin/unix_chkpwd omarchy nullok; then exit 1; fi
# The same unit applied this Mac's desktop defaults to the untouched image files, keeping owners.
python3 -I -c 'import json
l = json.load(open("/home/omarchy/.config/omarchy/shell.json"))["bar"]["layout"]
assert l["centerBegin"] == l["center"] == l["centerEnd"] == [], l
assert [w["id"] for w in l["right"]][-2:] == ["omarchy.clock", "omarchy.power"], l'
grep -q -x 'hl.config({ input = { sensitivity = -0.15 } })' /home/omarchy/.config/hypr/input.lua
test "$(stat -c '%u:%g' /home/omarchy/.config/omarchy/shell.json /home/omarchy/.config/hypr/input.lua | sort -u)" = 1000:1000
say "desktop defaults applied: bar middle clear of the camera housing, pointer sensitivity -0.15"

# No leftover proxy, for login sessions and for this shell alike.
if grep -q -i -E '^[^#]*proxy' /etc/environment; then exit 1; fi
test -z "$(runuser -l omarchy -c 'echo "${HTTPS_PROXY:-}${https_proxy:-}${HTTP_PROXY:-}${http_proxy:-}"')"

# First-boot provisioning stayed off and its queue is untouched.
test "$(systemctl show -p ConditionResult --value omarchy-provision-hardware.service)" = no
test "$(systemctl show -p ActiveState --value omarchy-provision-hardware.service)" = inactive
test -s /var/lib/omarchy/image/deferred-steps
test ! -e /etc/pacman.d/gnupg/pubring.gpg || say "pacman keyring already present in the image"

# Suspend is off, by Omarchy's own switch and in logind.
omarchy-sleep-disabled
test "$(busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager HandleLidSwitch)" = 's "ignore"'
test "$(busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager HandleLidSwitchExternalPower)" = 's "ignore"'
can=$(busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager CanSuspend)
say "CanSuspend $can"
case "$can" in 's "yes"'|'s "challenge"') exit 1 ;; esac
test -f /home/omarchy/.local/state/omarchy/indicators/stay-awake

# The clock starts no earlier than the kit's build date.
test "$(date +%s)" -ge "$(stat -c %Y /usr/lib/clock-epoch)"
say "clock $(date -u '+%Y-%m-%d %H:%M:%S') epoch file $(date -u -d "@$(stat -c %Y /usr/lib/clock-epoch)" '+%Y-%m-%d')"

# Services the add-on enables, and the existing ones it must not disturb.
test "$(systemctl is-enabled ilinux-cpu-ceiling.service)" = enabled
test "$(systemctl is-enabled ilinux-battery.service)" = enabled
test "$(systemctl is-enabled bluetooth.service)" = enabled
test "$(systemctl is-enabled NetworkManager.service)" = enabled
test "$(systemctl is-active NetworkManager.service)" = active
test "$(readlink /etc/systemd/system/display-manager.service)" = /usr/lib/systemd/system/sddm.service
test "$(systemctl is-active ilinux-cpu-ceiling.service)" = active
runuser -u omarchy -- /usr/local/bin/ilinux-cpu status
# Raising the ceiling needs root, and a frequency driver this guest does not have.
if runuser -u omarchy -- /usr/local/bin/ilinux-cpu full; then exit 1; fi
if /usr/local/bin/ilinux-cpu full; then exit 1; fi
grep -q 'RAM session' /usr/share/ilinux/build-info.txt
# pacman's keyring is set up in the background at boot, with signature checks left on.
test "$(systemctl is-enabled ilinux-pacman-keyring.service)" = enabled
for _ in $(seq 90); do
    case "$(systemctl is-active ilinux-pacman-keyring.service || true)" in active|failed) break ;; esac
    sleep 2
done
test "$(systemctl is-active ilinux-pacman-keyring.service)" = active
test -s /etc/pacman.d/gnupg/trustdb.gpg
grep -q -E '^SigLevel *= *Required' /etc/pacman.conf
say "pacman keyring initialized at boot"
if [ "$stack" != v7 ]; then
    # Omarchy's Bluetooth menu opens bluetui, which the v8 root carries.
    test -x /usr/bin/bluetui
    say "bluetui present for Omarchy's Bluetooth menu"
fi

# The thermal manager runs. With no frequency driver or SMC here it holds the safe ceiling,
# says the hotspot is unreadable, and stops cleanly (restoring the safe ceiling) and restarts.
test "$(systemctl is-enabled ilinux-thermald.service)" = enabled
test "$(systemctl is-active ilinux-thermald.service)" = active
for _ in $(seq 20); do [ -s /run/ilinux-cpu/thermal.json ] && break; sleep 0.5; done
python3 -I -c 'import json; s = json.load(open("/run/ilinux-cpu/thermal.json"))
assert s["cap_khz"] == 2100000 and s["requested_khz"] <= 2100000, s
assert s["sensor"] is None and s["die_c"] is None and s["config"]["die_hard_c"] == 110.0, s
assert s["config"]["die_low_c"] == 102.0 and s["config"]["fan_assist"] is True, s
assert s["fan_assist"]["status"] == "no settable fans" and not s["fan_assist"]["engaged"], s
print("VMCHECK thermal manager holds", s["cap_khz"] // 1000, "MHz without a sensor; fan assist:", s["fan_assist"]["status"])'
status=$(runuser -u omarchy -- /usr/local/bin/ilinux-cpu status)
case "$status" in *"Thermal manager: hotspot unreadable, ceiling 2100 MHz"*) ;; *) exit 1 ;; esac
systemctl stop ilinux-thermald.service
test "$(systemctl show -p Result --value ilinux-thermald.service)" = success
systemctl start ilinux-thermald.service
test "$(systemctl is-active ilinux-thermald.service)" = active
# The qualification refuses to raise anything without the SoC hotspot sensor, and writes nothing.
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-usb1-smoke-thermal
if runuser -u omarchy -- env HOME=/run/ilinux-usb1-smoke-thermal /usr/local/bin/ilinux-thermal-qual > /run/qual.out 2>&1; then exit 1; fi
grep -q 'No SoC hotspot sensor (TCMb) found' /run/qual.out
test -z "$(ls -A /run/ilinux-usb1-smoke-thermal)"
python3 -I -c 'import sys; sys.path.insert(0, "/usr/local/lib/ilinux/bench"); import thermal_summary, json
ref = json.load(open("/usr/local/lib/ilinux/bench/macos-thermal-reference.json"))
assert ref["fma-18t-300s"]["hotspot_max_c"] > 100 and ref["fma-1t-180s"]["gflops"] > 100, ref'
say "thermal qualification refused without a sensor; macOS reference installed"
# The power check needs the SMC's power channels, which this guest does not have: it says so and
# writes nothing. Its macOS reference is installed.
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-usb1-smoke-power
if runuser -u omarchy -- env HOME=/run/ilinux-usb1-smoke-power /usr/local/bin/ilinux-power-check > /run/power.out 2>&1; then exit 1; fi
grep -q 'No SMC power channels' /run/power.out
test -z "$(ls -A /run/ilinux-usb1-smoke-power)"
python3 -I -c 'import json; r = json.load(open("/usr/local/lib/ilinux/bench/macos-smc-power-reference.json"))
assert len(r["keys"]) == 79 and 8 < r["keys"]["PSTR"]["mean"] < 12, r["keys"].get("PSTR")'
say "power check refused without SMC power channels; macOS reference installed"
# The notch switch needs the built-in panel; here it reports that it has none and changes nothing.
if runuser -u omarchy -- /usr/local/bin/ilinux-notch > /run/notch.out 2>&1; then exit 1; fi
grep -q 'Notch: no control in this kernel' /run/notch.out
if runuser -u omarchy -- /usr/local/bin/ilinux-notch hidden > /run/notch.out 2>&1; then exit 1; fi
grep -q 'no notch control' /run/notch.out
# Omarchy's bar reads the camera housing's height from here.
python3 -I -c 'import json; c = json.load(open("/usr/share/omarchy-platform/display-cutouts.json"))
assert c == {"panels": [{"connector": "eDP", "width": 3456, "height": 2234, "top": 64}]}, c'
test "$(stat -c '%U:%a' /usr/share/omarchy-platform /usr/share/omarchy-platform/display-cutouts.json | paste -sd' ')" = "root:755 root:644"
say "notch switch reports no panel; cutout file for the bar installed"
if [ "$stack" = v9 ]; then
    # The camera's sensor tuning (in the firmware checksum list above) starts with the word the
    # kernel's camera driver checks.
    test "$(od -An -tx1 -N4 /usr/lib/firmware/apple/isp_2224_01XX.dat | tr -d ' \n')" = 22240106
    test "$(stat -c %s /usr/lib/firmware/apple/isp_2224_01XX.dat)" = 28660
    # The audio profiles for this Mac's two sound cards, root-owned, beside the stock ones.
    ucm=/usr/share/alsa/ucm2/conf.d
    test -s "$ucm/macaudio/MacBook Pro J716.conf"
    test -s "$ucm/aop_audio/MacBook Pro J716 High-Power Audio Interface.conf"
    grep -q 'cs42l84' "$ucm/macaudio/MacBook Pro J716.conf"
    test "$(find "$ucm/macaudio" "$ucm/aop_audio" "$ucm/apple_dcp" "$ucm/t8140-aop-audio" -printf '%U:%m\n' | sort -u | paste -sd' ')" = "0:644 0:755"
    test "$(find "$ucm/macaudio" "$ucm/aop_audio" "$ucm/apple_dcp" "$ucm/t8140-aop-audio" -type f | wc -l)" = 74
    test -s /usr/share/licenses/alsa-ucm-conf-aurora/LICENSE
    test -s "$ucm/HDA-Intel/HDA-Intel.conf"
    say "v9: camera tuning and the audio profiles for both sound cards installed"
    # Speakers stay locked: the base root (job 104) masks every speaker unit, system and user; the
    # staged test reports that and refuses to start without the sound card; the engine has no
    # state and no process; the add-on's marker and sound-service rules keep the raw speaker
    # output out of the desktop.
    for unit in aurora-speaker-upgrade.service speakerguardd-v2-provision.service speakerguardd-v2-seat.path \
                speakerguardd-v2-seat.service speakerguardd-v2-selfcheck.service speakerguardd-v2-sleep.service \
                speakerguardd-v2-switchtest.service speakerguardd-v2.service; do
        test "$(systemctl is-enabled "$unit" || true)" = masked
        test "$(readlink "/etc/systemd/system/$unit")" = /dev/null
    done
    for unit in speakerguardd-v2-graph.service speakerguardd-v2-session.service; do
        test "$(systemctl --global is-enabled "$unit" || true)" = masked
        test "$(readlink "/etc/systemd/user/$unit")" = /dev/null
    done
    test -z "$(pgrep -a speakerguard || true)"
    test ! -e /var/lib/aurora-speaker-upgrade && test ! -e /var/lib/speakerguardd && test ! -e /etc/speakerguardd
    test "$(stat -c '%U:%a' /run/speakerguardd-graph/speakerguardd-owns-speakers)" = root:644
    test "$(stat -c '%U:%a' /etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf)" = root:644
    runuser -u omarchy -- /usr/local/bin/ilinux-speaker-test status > /run/speaker.out 2>&1
    grep -q 'Masks: 10 of 10 speaker units masked' /run/speaker.out
    if runuser -u omarchy -- /usr/local/bin/ilinux-speaker-test prepare > /run/speaker.out 2>&1; then exit 1; fi
    grep -q 'sound card AppleJ716 not found' /run/speaker.out
    test ! -e /var/lib/aurora-speaker-upgrade && test ! -e /var/lib/speakerguardd
    test "$(readlink /etc/systemd/system/speakerguardd-v2.service /etc/systemd/system/speakerguardd-v2-provision.service | sort -u)" = /dev/null
    # The packages job 104 installed, and what the engine and its collector load.
    pipewire --version | grep -q '1\.6\.11'
    test "$(pacman -Q speakerguardd-v2 aurora-speaker-upgrade spandsp | awk '{print $2}' | paste -sd' ')" = "1.0.0alpha.2-20 0.1-0.36 3.1.1-1"
    python3 -c "from cryptography.hazmat.primitives.ciphers.aead import AESGCM; import ctypes; ctypes.CDLL('liblzfse.so')"
    grep -q -F '<https://aurora-silicon.org/lv2/sgv2#6ch-vi>' /usr/lib/lv2/sgv2.lv2/manifest.ttl
    python3 -c "import ctypes; ctypes.CDLL('/usr/lib/lv2/sgv2.lv2/libsgv2_lv2.so').lv2_descriptor"
    say "v9: speakers locked: 10 of 10 speaker units masked, and the staged test refuses without the sound card"
fi
# The kernel parses the idle switch of the WFI kit. This guest is not a J716c, so it refuses it.
if grep -q -w 'j716c.wfi=probe' /proc/cmdline; then
    kernel_log=$(journalctl -k -b -o cat --no-pager)
    case "$kernel_log" in *'Apple: J716c shallow-WFI probe refused'*) ;; *) exit 1 ;; esac
    say "j716c.wfi=probe parsed and refused on this virtual machine, as expected"
fi

# The Wi-Fi module the kit pins is the file on disk (v7: the rebuilt one, v8: the kernel's own),
# and the running kernel accepts it.
sha256sum -c /usr/share/ilinux/wifi-module.sha256
test "$(modinfo -F vermagic apple_centauri_t6050 | cut -d' ' -f1)" = "$(uname -r)"
modprobe apple_centauri_t6050
test -d /sys/module/apple_centauri_t6050
test "$(cat /sys/module/apple_centauri_t6050/initstate)" = live
modprobe -r apple_centauri_t6050
test ! -d /sys/module/apple_centauri_t6050
say "pinned Wi-Fi module loaded and unloaded"
# The Wi-Fi report runs to the end without a Wi-Fi device and says so.
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-usb1-smoke-wifi
runuser -u omarchy -- env HOME=/run/ilinux-usb1-smoke-wifi /usr/local/bin/ilinux-wifi-report | tee /run/wifi-report.out
grep -q 'no Wi-Fi interface' /run/wifi-report.out
grep -q 'module pinned by this kit: yes' /run/ilinux-usb1-smoke-wifi/ilinux-wifi-report.txt
test "$(stat -c '%a' /run/ilinux-usb1-smoke-wifi/ilinux-wifi-report.txt)" = 600
# The baseline tool runs end to end. The VM has no frequency driver or SMC, so only the capped
# phase runs, the full phase is refused, and the safe ceiling is restored at the end.
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-usb1-smoke-baseline
runuser -u omarchy -- env HOME=/run/ilinux-usb1-smoke-baseline /usr/local/bin/ilinux-baseline > /run/baseline.out 2>&1
tail -20 /run/baseline.out
result=$(ls -d /run/ilinux-usb1-smoke-baseline/ilinux-baseline-*)
grep -q '"kernel":"fma"' "$result/capped/cpu.jsonl"
grep -q '"kernel":"freq"' "$result/capped/cpu.jsonl"
grep -q 'full: ilinux-cpu full: refused' "$result/status.json"
grep -q 'end: ilinux-cpu safe' "$result/status.json"
grep -q 'cpu fma 18t' "$result/summary.txt"
test ! -e "$result/bin"
say "baseline tool ran: $(grep -c . "$result/capped/cpu.jsonl") CPU results"
# The GPU report runs to the end without GPU hardware: no render node, every test reported.
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-usb1-smoke-gpu
runuser -u omarchy -- env HOME=/run/ilinux-usb1-smoke-gpu /usr/local/bin/ilinux-gpu-report > /run/gpu.out 2>&1
result=$(ls -d /run/ilinux-usb1-smoke-gpu/ilinux-gpu-*)
test -s "$result/info.json"
grep -q 'CPU ceiling per run: safe 2100 MHz, full 2100 MHz' "$result/summary.txt"
test "$(grep -c -E '^(alu|fill|draws|upload|readback) ' "$result/summary.txt")" = 5
say "GPU report ran: $(sed -n 1p "$result/summary.txt")"
# glbench builds against the root's EGL and OpenGL. Drawing needs a GL 4.1 driver, which the
# VM may not offer; the result is reported, not required.
cc -O2 /usr/local/lib/ilinux/bench/glbench.c -o /run/glbench -lEGL -lOpenGL
if GLB_W=256 GLB_H=256 timeout 60 /run/glbench alu > /run/glbench.out 2>&1; then
    say "glbench in the VM: $(head -1 /run/glbench.out)"
else
    say "glbench in the VM did not draw: $(tail -1 /run/glbench.out)"
fi
# Every driver this image relies on resolves against the running kernel.
for module in aurora appledrm apple_centauri_t6050 btcentauri_t6050 apple-soc-cpufreq macsmc-hwmon macsmc-power; do
    modprobe --show-depends "$module" >/dev/null
done
# The battery driver is held back from automatic loading, then loaded by its own service.
modprobe --showconfig | grep -q '^blacklist macsmc_power$'
# The internal SSD's driver is refused outright, whatever asks for it.
modprobe --showconfig | grep -q '^install nvme_apple /bin/false$'
if modprobe nvme_apple 2>/dev/null; then exit 1; fi
test ! -d /sys/module/nvme_apple
for _ in $(seq 120); do
    [ "$(cat /run/ilinux-battery 2>/dev/null)" != loaded ] || break
    sleep 0.5
done
test "$(cat /run/ilinux-battery)" = loaded
grep -q '^macsmc_power ' /proc/modules
runuser -u omarchy -- /usr/local/bin/ilinux-battery status

# What the rest of the default boot did, for the record. A virtual machine has no display
# hardware, so the login manager's own state is reported, not required.
say "display-manager $(systemctl is-active display-manager.service || true)"
if [ "$stack" = v7 ]; then
    # The firewall cannot run on this kernel (no nftables). It is masked, and nothing else failed.
    test "$(systemctl is-enabled ufw.service || true)" = masked
else
    # This kernel has nftables as modules: the firewall unit stays as the image has it.
    test "$(systemctl is-enabled ufw.service || true)" != masked
    say "firewall $(systemctl is-enabled ufw.service || true), $(systemctl is-active ufw.service || true)"
fi
say "nft: $( (nft list ruleset 2>&1 || true) | head -1)"
# Any failed unit is shown with the end of its journal before the check below stops the run.
for unit in $(systemctl --failed --no-legend --plain | awk '{print $1}'); do
    journalctl -b -u "$unit" -o cat --no-pager | tail -12 | sed "s/^/VMCHECK $unit: /" || true
done
test -z "$(systemctl --failed --no-legend)"
say "bluetooth $(systemctl is-active bluetooth.service || true), timesyncd $(systemctl is-active systemd-timesyncd.service || true)"
say "system state $(systemctl is-system-running || true)"
systemctl --failed --no-legend | sed 's/^/VMCHECK failed unit: /' || true
say "boot took $(systemd-analyze 2>/dev/null | head -1 || true)"

# The report must run to the end on a machine where most hardware is absent.
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-usb1-smoke
runuser -u omarchy -- env HOME=/run/ilinux-usb1-smoke /usr/local/bin/ilinux-hw-report | tee /run/ilinux-usb1-smoke/report
grep -q 'Internal SSD *OK' /run/ilinux-usb1-smoke/report
grep -q 'Thermal manager *FAIL *no SoC hotspot sensor, so the CPU stays at the safe ceiling; ceiling 2100 MHz' /run/ilinux-usb1-smoke/report
grep -q -E '^CPU idle +OK +WFI \(no idle=nop' /run/ilinux-usb1-smoke/report
grep -q -E '[0-9]+ OK, [0-9]+ not OK' /run/ilinux-usb1-smoke/report
grep -q -E '^Notch +FAIL +no notch switch' /run/ilinux-usb1-smoke/report
grep -q -E '^HDMI +FAIL +no HDMI connector' /run/ilinux-usb1-smoke/report
grep -q -E '^Power readings +FAIL +0 SMC power channels' /run/ilinux-usb1-smoke/report
grep -q -E '^Camera tuning +FAIL +the camera driver has not named its sensor' /run/ilinux-usb1-smoke/report
if grep -q -i -E 'serial|([0-9a-f]{2}:){5}[0-9a-f]{2}' /run/ilinux-usb1-smoke/ilinux-hw-report.txt; then exit 1; fi
echo ILINUX_USB1_OMARCHY_VM_PASS
