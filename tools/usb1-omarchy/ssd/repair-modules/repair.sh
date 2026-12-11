# SPDX-License-Identifier: MIT
# The iLinux repair start (tools/usb1-omarchy/ssd/repair-modules/README.md). The repair initramfs's
# init sources this file after it mounts the root at /new_root, before systemd starts.
#
# Why: Omarchy's kernel-modules-hook enables linux-modules-cleanup.service, which at every start
# moves each /usr/lib/modules/<release> that is neither the running kernel's nor owned by a
# package into /usr/lib/modules/.old/ (kept 4 weeks). Our kernels are unpacked, not packaged, so the
# v10 trial start (kernel -58) moved v9's modules away and the next v9 start moved v10's: v9 then
# started with no drivers beyond its initramfs (no keyboard, trackpad, GPU or keyboard light).
#
# What: move both kernels' module folders back from .old when they're missing, and mask the
# service. The initramfs has no mv, ln or rm, so the root's own run through its own loader. It
# never stops the start: whatever happens here, systemd starts next.
repair_root=${repair_root:-/new_root}
repair_releases=${repair_releases:-"7.3.0-1-51-ARCH 7.3.0-1-58-ARCH"}

repair() {
    local r=$repair_root k
    local ld=$r/usr/lib/ld-linux-aarch64.so.1 lib=$r/usr/lib
    tool() { "$ld" --library-path "$lib" "$r/usr/bin/$1" "${@:2}"; }
    echo "kernel $(cat /proc/sys/kernel/osrelease)"
    for k in $repair_releases; do
        if [ -e "$r/usr/lib/modules/$k" ]; then
            echo "$k in place"
        elif [ -d "$r/usr/lib/modules/.old/$k" ]; then
            if tool mv "$r/usr/lib/modules/.old/$k" "$r/usr/lib/modules/$k"; then
                echo "$k moved back from .old"
            else
                echo "$k could not be moved back"
            fi
        else
            echo "$k missing, with no copy in .old"
        fi
    done
    mkdir -p "$r/etc/systemd/system"
    if tool ln -sfn /dev/null "$r/etc/systemd/system/linux-modules-cleanup.service"; then
        echo "linux-modules-cleanup.service masked"
    else
        echo "linux-modules-cleanup.service could not be masked"
    fi
    tool rm -f "$r/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service"
    tool sync
}

repair_out=$(repair 2>&1)
mkdir -p "$repair_root/var/log"
printf 'ilinux repair start\n%s\n' "$repair_out" >> "$repair_root/var/log/ilinux-repair.log" 2>/dev/null
type say >/dev/null 2>&1 && say "repair: ${repair_out//$'\n'/; }"
