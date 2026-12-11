# SPDX-License-Identifier: MIT
# The iLinux repair start (tools/usb1-omarchy/ssd/repair-modules/README.md). The repair initramfs's
# init sources this file after it mounts the root at /new_root, before systemd starts.
#
# Why: Omarchy's kernel-modules-hook enables linux-modules-cleanup.service, which at every start
# moves each /usr/lib/modules/<release> that is neither the running kernel's nor owned by a
# package into /usr/lib/modules/.old/, and its tmpfiles line (R! .old/*) empties .old at the next
# start. Our kernels are unpacked, not packaged: the v10 trial start moved v9's modules away, the
# next start deleted them, and v9 has started since with no drivers beyond its initramfs.
#
# What, in order; nothing here stops the start, and systemd starts next whatever happens:
#   1. each kernel whose folder lacks modules.dep: back from .old if it is there, otherwise, for
#      v9's, copied from this image's /restore (kit v9's own folder), under a temporary name first;
#   2. mask linux-modules-cleanup.service and drop its basic.target link;
#   3. a log on the EFI partition (ilinux-logs/<UTC>-repair/), which macOS reads: what happened,
#      the module folders, and the journal of the last six starts, with IDs blanked.
# The initramfs has only a few programs, so the root's own run through the root's own loader.
repair_root=${repair_root:-/new_root}
repair_restore=${repair_restore:-/restore}
repair_releases=${repair_releases:-"7.3.0-1-51-ARCH 7.3.0-1-58-ARCH"}
repair_esp_device=${repair_esp_device:-}
repair_esp_mount=${repair_esp_mount:-/esp}

# The root's own programs through its own loader. systemd's keep their main library in
# /usr/lib/systemd, which the initramfs doesn't have, so that folder is on the path too.
repair_tool() {
    "$repair_root/usr/lib/ld-linux-aarch64.so.1" --library-path "$repair_root/usr/lib:$repair_root/usr/lib/systemd" \
        "$repair_root/usr/bin/$1" "${@:2}"
}

repair_blank() {
    repair_tool sed -E -e 's/PARTUUID=[0-9A-Fa-f-]+/PARTUUID=<id>/g' \
        -e 's/[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}/<id>/g' \
        -e 's/(^|[^0-9a-f])[0-9a-f]{32}([^0-9a-f]|$)/\1<id32>\2/g' \
        -e 's/(^|[^0-9a-f])[0-9a-f]{32}([^0-9a-f]|$)/\1<id32>\2/g' \
        -e 's/([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}/<mac>/g' \
        -e 's/(SerialNumber|[Ss]erial [Nn]umber|serial-number)[:=]? *[^ ,;]+/\1 <serial>/g' \
        -e 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<email>/g' \
        -e "s/(wireless network|[Ss][Ss][Ii][Dd])([ =:]+)[\"'][^\"']*[\"']/\1\2<ssid>/g"
}

repair() {
    local r=$repair_root m=$repair_root/usr/lib/modules k
    echo "kernel $(cat /proc/sys/kernel/osrelease)"
    for k in $repair_releases; do
        if [ -e "$m/$k/modules.dep" ]; then
            echo "$k in place"
        elif [ -d "$m/.old/$k" ] && [ -e "$m/.old/$k/modules.dep" ]; then
            repair_tool rm -rf "$m/$k"
            if repair_tool mv "$m/.old/$k" "$m/$k"; then echo "$k moved back from .old"; else echo "$k could not be moved back"; fi
        elif [ -e "$repair_restore/$k/modules.dep" ]; then
            repair_tool rm -rf "$m/.restoring-$k" "$m/$k"
            if repair_tool cp -a "$repair_restore/$k" "$m/.restoring-$k" && repair_tool mv "$m/.restoring-$k" "$m/$k"; then
                echo "$k restored from the repair image: $(repair_tool find "$m/$k" -type f | repair_tool wc -l) files"
            else
                echo "$k could not be restored"
            fi
        else
            echo "$k missing, with no copy"
        fi
    done
    mkdir -p "$r/etc/systemd/system"
    if repair_tool ln -sfn /dev/null "$r/etc/systemd/system/linux-modules-cleanup.service"; then
        echo "linux-modules-cleanup.service masked"
    else
        echo "linux-modules-cleanup.service could not be masked"
    fi
    repair_tool rm -f "$r/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service"
    repair_tool sync
}

repair_esp_log() {
    local r=$repair_root dev=$repair_esp_device uuid= dir b journal=$repair_root/var/log/journal
    if [ -z "$dev" ] && [ -r /proc/device-tree/chosen/asahi,efi-system-partition ]; then
        read -r -d '' uuid < /proc/device-tree/chosen/asahi,efi-system-partition
        dev=$(blkid -l -o device -t "PARTUUID=$uuid" 2>/dev/null)
    fi
    [ -n "$dev" ] || { echo "log: the EFI partition was not found"; return 0; }
    mkdir -p "$repair_esp_mount"
    mount -t vfat -o rw "$dev" "$repair_esp_mount" || { echo "log: the EFI partition did not mount"; return 0; }
    dir=$repair_esp_mount/ilinux-logs/$(repair_tool date -u +%Y%m%d-%H%M%S)-repair
    mkdir -p "$dir"
    {
        printf '%s\n' "$repair_out"
        echo "== module folders"
        repair_tool ls -la "$r/usr/lib/modules" "$r/usr/lib/modules/.old"
        echo "== the cleanup service"
        repair_tool ls -la "$r/etc/systemd/system/linux-modules-cleanup.service"
    } 2>&1 | repair_blank > "$dir/repair.txt"
    repair_tool journalctl -D "$journal" --list-boots --no-pager 2>&1 | repair_blank > "$dir/starts.txt"
    # This start isn't in the journal yet: -0 is the last start before it, -1 the one before that.
    for b in 0 1 2 3 4 5; do
        repair_tool journalctl -D "$journal" -b "-$b" -k -o short-monotonic --no-pager 2>&1 | repair_blank > "$dir/start-$b-kernel.log"
        repair_tool journalctl -D "$journal" -b "-$b" -p warning -o short-monotonic --no-pager 2>&1 | repair_blank > "$dir/start-$b-warnings.log"
        repair_tool journalctl -D "$journal" -b "-$b" -o short-monotonic --no-pager 2>&1 | repair_blank | repair_tool gzip -6 > "$dir/start-$b-journal.log.gz"
    done
    repair_tool tail -n 400 "$r/var/log/pacman.log" 2>&1 | repair_blank > "$dir/pacman-log.txt"
    repair_tool sync
    repair_tool umount "$repair_esp_mount"   # the initramfs has mount but no umount
    echo "log: EFI partition ${dir#$repair_esp_mount/}"
}

repair_out=$(repair 2>&1)
mkdir -p "$repair_root/var/log"
printf 'ilinux repair start\n%s\n' "$repair_out" >> "$repair_root/var/log/ilinux-repair.log" 2>/dev/null
type say >/dev/null 2>&1 && say "repair: ${repair_out//$'\n'/; }"
repair_log_out=$(repair_esp_log 2>&1)
type say >/dev/null 2>&1 && say "repair: ${repair_log_out//$'\n'/; }"
