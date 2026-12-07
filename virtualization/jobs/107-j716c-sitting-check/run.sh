#!/bin/bash
# SPDX-License-Identifier: MIT
# Smoke-run ilinux-sitting-check (tools/usb1-omarchy/ssd/sitting-check/) against a real kernel's
# /sys and /proc, in the network-isolated ARM64 build VM: the kit v9 root unpacked into a tmpfs and
# a chroot with the VM's proc, sys and dev. The VM has no Apple hardware, so the checks themselves
# fail. What is tested: every subcommand runs to its end on the root's own Python and tools, ends
# with the exit status its result calls for, prints no traceback and writes only its reports.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
B=/mnt/v9root
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
mkdir -p "$B"
mountpoint -q "$B" || mount -t virtiofs v9root "$B" -o ro
findmnt -n -o OPTIONS -M "$B" | grep -Eq '(^|,)ro(,|$)'
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"

W=$(mktemp -d /run/j716c-sitting.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
mkdir -p "$R/proc" "$R/sys" "$R/dev" "$R/run" "$R/tmp"
mount -t proc proc "$R/proc"
mount --rbind /sys "$R/sys"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
chmod 0755 "$R"
install -m 0644 "$J/ilinux-sitting-check" "$R/tmp/ilinux-sitting-check"
install -d -m 0700 "$R/tmp/saved"
chroot "$R" /usr/bin/python3 --version > "$O/python-version.txt" 2>&1
# Everything the root holds before the runs, to show afterwards that only the reports were added.
(cd "$R" && find . -xdev \( -path ./proc -o -path ./sys -o -path ./dev -o -path ./run -o -path ./tmp \) -prune \
    -o -newer "$R/tmp/ilinux-sitting-check" -print | sort) > "$O/newer-before.txt"

run() {  # NAME "EXPECTED EXIT CODES" ARGS...
    local name=$1 codes=$2 rc=0
    shift 2
    timeout 120 chroot "$R" /usr/bin/env -i PATH=/usr/bin:/usr/sbin LC_ALL=C \
        /usr/bin/python3 -I -B /tmp/ilinux-sitting-check "$@" > "$O/$name.txt" 2>&1 || rc=$?
    printf '%s: exit %s\n' "$name" "$rc" >> "$O/summary.txt"
    if grep -q Traceback "$O/$name.txt"; then
        printf '%s: traceback\n' "$name" >> "$O/summary.txt"
        return 1
    fi
    case " $codes " in
        *" $rc "*) ;;
        *) printf '%s: expected exit %s\n' "$name" "$codes" >> "$O/summary.txt"; return 1 ;;
    esac
}

status=0
run baseline "0 2" baseline --save-dir /tmp/saved --stamp vm || status=1
run v92-hdmi "2 3" v92 hdmi --save-dir /tmp/saved --stamp vm || status=1
run v92-sd "2 3" v92 sd --no-save || status=1
run v92-all "2 3" v92 all --no-save || status=1
run watch "0" watch --minutes 0.1 --interval 1 --label smoke --save-dir /tmp/saved --stamp vm || status=1
run camera "2" camera --seconds 1 --no-save || status=1
run mic "2" mic --seconds 1 --no-save || status=1
run refused "2" watch --label "Not Valid" --no-save || status=1

(cd "$R/tmp/saved" && find . -type f | sort) > "$O/saved-files.txt"
printf '%s\n' ./sitting-baseline-vm/facts.json ./sitting-baseline-vm/report.txt ./sitting-v92-hdmi-vm/facts.json \
    ./sitting-v92-hdmi-vm/report.txt ./sitting-watch-smoke-vm/facts.json ./sitting-watch-smoke-vm/report.txt \
    ./sitting-watch-smoke-vm/timeline.jsonl | cmp - "$O/saved-files.txt" || { echo "unexpected report files"; status=1; }
# mic may leave its recording (here an empty one, with no sound server) in the account's home.
(cd "$R" && find . -xdev \( -path ./proc -o -path ./sys -o -path ./dev -o -path ./run -o -path ./tmp \) -prune \
    -o -newer "$R/tmp/ilinux-sitting-check" -print | grep -v -x -E '\./home/omarchy(/ilinux-mic-vm\.wav|/ilinux-mic-[0-9-]+\.wav)?' |
    sort) > "$O/newer-after.txt" || true
cmp "$O/newer-before.txt" "$O/newer-after.txt" || { echo "the runs changed the root outside /tmp"; status=1; }
mkdir -p "$O/saved"
cp -r "$R/tmp/saved/." "$O/saved/"
exit "$status"
