# Stock desktop body. The packager supplies the pinned plist, role, policy and digest functions.
DATA=/System/Volumes/Data
KIT="$DATA/iLinux-USB1"

publisher_loadable() {
    local status=0
    # No arguments returns 2 before renamex_np; dyld failures must stop before
    # any persistent Lab staging scratch or copy is attempted.
    "$1" || status=$?
    [ "$status" = 2 ] || stop 'publisher launch preflight'
}

running_snapshot_uuid() {
    local root="$1" current name snapshots count i row found=0
    current=$(plist "$root" APFSSnapshotUUID string) && [[ "$current" =~ $UUID ]] ||
        stop 'running snapshot UUID'
    name=$(plist "$root" APFSSnapshotName string) && [ -n "$name" ] || stop 'running snapshot name'
    snapshots=$(/usr/sbin/diskutil apfs listSnapshots -plist /) || stop 'mounted snapshot inventory'
    count=$(plist "$snapshots" Snapshots array) || stop 'snapshot array'
    [[ "$count" =~ ^[0-9]{1,3}$ ]] && [ "$count" -le 256 ] || stop 'snapshot count'
    for ((i=0;i<count;i++)); do
        row="Snapshots.$i"
        [ "$(plist "$snapshots" "$row.SnapshotUUID" string)" = "$current" ] || continue
        [ "$(plist "$snapshots" "$row.SnapshotName" string)" = "$name" ] ||
            stop 'running snapshot name mismatch'
        found=$((found+1))
    done
    [ "$found" = 1 ] || stop 'running snapshot membership'
    printf '%s' "$current"
}

guard_stock() {
    local root data inventory ct container_index=-1 volume_count container_count i row dev
    local sysdev origdev='' sys orig rg dg og current raw
    [ "$(/usr/bin/id -u)" = 0 ] && [ "$(/usr/sbin/sysctl -n hw.model)" = Mac17,6 ] &&
        [ "$(/usr/bin/sw_vers -buildVersion)" = 26B131 ] || stop 'stock desktop or build'
    root=$(mount_info /) && data=$(mount_info "$DATA") || stop 'running mounts'
    mount_matches "$root" / 'iLinux Boot Lab' &&
        [ "$(plist "$root" APFSSnapshot bool)" = true ] &&
        [ "$(plist "$root" WritableVolume bool)" = false ] &&
        [ "$(plist "$data" Internal bool)" = true ] &&
        [ "$(plist "$data" MountPoint string)" = "$DATA" ] &&
        [ "$(plist "$data" WritableVolume bool)" = true ] || stop 'running Lab snapshot and Data'
    dev=$(plist "$root" DeviceIdentifier string)
    [[ "$dev" =~ ^(disk[0-9]+s[0-9]+)s[0-9]+$ ]] || stop 'snapshot device'
    sysdev=${BASH_REMATCH[1]}
    sys=$(/usr/sbin/diskutil info -plist "$sysdev") || stop 'underlying System'
    ct=$(plist "$root" APFSContainerReference string)
    rg=$(plist "$root" APFSVolumeGroupID string)
    dg=$(plist "$data" APFSVolumeGroupID string)
    [[ "$ct" =~ ^disk[0-9]+$ && "$rg" =~ $UUID && "$dg" = "$rg" ]] &&
        [ "$(plist "$sys" VolumeName string)" = 'iLinux Boot Lab' ] &&
        [ "$(plist "$sys" APFSVolumeGroupID string)" = "$rg" ] &&
        [ "$(plist "$sys" DeviceIdentifier string)" = "$sysdev" ] &&
        [ "$(plist "$sys" Internal bool)" = true ] &&
        [ "$(plist "$sys" APFSContainerReference string)" = "$ct" ] &&
        [ "$(plist "$data" APFSContainerReference string)" = "$ct" ] || stop 'signed system group'
    current=$(running_snapshot_uuid "$root") || stop 'snapshot binding'
    inventory=$(/usr/sbin/diskutil apfs list -plist) || stop 'APFS inventory'
    container_count=$(plist "$inventory" Containers array)
    [[ "$container_count" =~ ^[0-9]{1,3}$ ]] && [ "$container_count" -le 128 ] || stop 'container count'
    for ((i=0;i<container_count;i++)); do
        [ "$(plist "$inventory" "Containers.$i.ContainerReference" string)" = "$ct" ] || continue
        [ "$container_index" = -1 ] || stop 'duplicate container'
        container_index=$i
    done
    [ "$container_index" != -1 ] || stop 'container identity'
    volume_count=$(plist "$inventory" "Containers.$container_index.Volumes" array)
    [[ "$volume_count" =~ ^[0-9]{1,3}$ ]] && [ "$volume_count" -le 256 ] || stop 'volume count'
    for ((i=0;i<volume_count;i++)); do
        row="Containers.$container_index.Volumes.$i"
        [ "$(plist "$inventory" "$row.Name" string)" = 'Macintosh HD' ] || continue
        [ -z "$origdev" ] || stop 'ambiguous Original'
        origdev=$(plist "$inventory" "$row.DeviceIdentifier" string)
    done
    [[ "$origdev" =~ ^disk[0-9]+s[0-9]+$ && "$origdev" != "$sysdev" ]] || stop 'Original identity'
    orig=$(/usr/sbin/diskutil info -plist "$origdev") || stop 'Original metadata'
    og=$(plist "$orig" APFSVolumeGroupID string)
    [[ "$og" =~ $UUID && "$og" != "$rg" ]] &&
        [ "$(plist "$orig" Internal bool)" = true ] && [ "$(plist "$orig" VolumeName string)" = 'Macintosh HD' ] &&
        [ "$(plist "$orig" APFSContainerReference string)" = "$ct" ] &&
        role_matches "$sys" System && role_matches "$data" Data && role_matches "$orig" System || stop 'volume roles'
    raw=$(/usr/bin/bputil -d -v "$og") && [ "$(policy_mode "$raw")" = Full ] || stop 'Original Full'
    raw=$(/usr/bin/bputil -d -v "$rg") && [ "$(policy_mode "$raw")" = Full ] || stop 'Lab Full'
    printf '%s\n' "$raw" | /usr/bin/awk '/\(coih\)[[:blank:]]*:/{n++; if ($0 !~ /:[[:blank:]]*absent[[:space:]]*$/) bad=1} END{exit !(n==1 && !bad)}' || stop 'stock Lab boot reference'
    # The caller compares this private binding in memory and never prints it.
    printf '%s|%s|%s|%s|%s' "$rg" "$dg" "$og" "$current" "$(plist "$data" VolumeUUID string)"
}

main() {
    [ "$#" = 1 ] && [ "$1" = --stage ] || stop 'staging invocation'
    local source before temp f
    source=$(cd -P -- "$(dirname -- "$0")" && pwd -P)
    [ "$(/usr/bin/stat -f '%u:%Lp' "$source")" = '0:700' ] || stop 'verified kit directory'
    before=$(guard_stock) || stop 'stock preflight'
    publisher_loadable "$source/publish"
    umask 077
    temp=$(/usr/bin/mktemp -d "$DATA/.ilinux-usb1.XXXXXXXX") || stop 'private Lab scratch'
    trap '/bin/rm -f "$temp/usb1.macho" "$temp/enroll.sh"; /bin/rmdir "$temp"' EXIT
    for f in usb1.macho enroll.sh; do
        [ -f "$source/$f" ] && [ ! -L "$source/$f" ] || stop 'kit files'
        /usr/bin/install -m 600 "$source/$f" "$temp/$f" || stop 'Lab copy'
    done
    [ "$(digest_image "$temp/usb1.macho")" = "$EXPECTED_SHA" ] &&
        [ "$(/usr/bin/stat -f %z "$temp/usb1.macho")" = 153190400 ] &&
        [ "$(digest_image "$temp/enroll.sh")" = "$WRITER_SHA" ] || stop 'copied bytes'
    [ "$(guard_stock)" = "$before" ] || stop 'stock binding changed'
    # link(2) semantics for publishing a directory via the standard macOS
    # renamex_np helper: an existing destination is never replaced.
    "$source/publish" "$temp" "$KIT" || stop 'exclusive publication'
    trap - EXIT
    printf 'USB1 staged and verified on stock iLinux Boot Lab 26B131.\n'
}
main "$@"
)
