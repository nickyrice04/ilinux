#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline review revision. An authorized handoff must supply --enroll-approved.
(
set -eu
set +x
export LC_ALL=C

LAB='/Volumes/iLinux Boot Lab'
DATA='/Volumes/iLinux Boot Lab - Data'
ORIGINAL='/Volumes/Macintosh HD'
KIT="$DATA/iLinux-RAM1"
IMAGE="$KIT/ram1.macho"
EXPECTED_SHA='5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578'
UUID='^[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}$'

stop() {
    printf 'RAM1 enrollment stopped at %s. Keep the Linux test on hold.\n' "$1" >&2
    exit 1
}

plist() {
    printf '%s' "$1" | /usr/bin/plutil -extract "$2" raw -expect "$3" -o - - 2>/dev/null
}

mount_info() {
    [ -d "$1" ] && [ ! -L "$1" ] && /usr/sbin/diskutil info -plist "$1" 2>/dev/null
}

mount_matches() {
    [ "$(plist "$1" MountPoint string)" = "$2" ] &&
    [ "$(plist "$1" VolumeName string)" = "$3" ] &&
    [ "$(plist "$1" Internal bool)" = true ]
}

role_matches() {
    local spec="$1" role="$2" target_id target_uuid row index count=0
    target_id=$(plist "$spec" DeviceIdentifier string) || return 1
    target_uuid=$(plist "$spec" VolumeUUID string) || return 1
    [[ "$target_id" =~ ^disk[0-9]+s[0-9]+$ && "$target_uuid" =~ $UUID ]] || return 1
    for ((index=0; index<volume_count; index++)); do
        row="Containers.$container_index.Volumes.$index"
        [ "$(plist "$inventory" "$row.DeviceIdentifier" string)" = "$target_id" ] || continue
        count=$((count + 1))
        [ "$(plist "$inventory" "$row.APFSVolumeUUID" string)" = "$target_uuid" ] || return 1
        [ "$(plist "$inventory" "$row.Roles" array)" = 1 ] || return 1
        [ "$(plist "$inventory" "$row.Roles.0" string)" = "$role" ] || return 1
    done
    [ "$count" = 1 ]
}

policy_mode() {
    local line value mode='' detail modes=0
    local grammar='^[[:blank:]]+(Full|Reduced|Permissive)([[:blank:]].*)?$'
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        case "$line" in
            "Security Mode:"*)
                modes=$((modes + 1))
                value="${line#Security Mode:}"
                [[ "$value" =~ $grammar ]] || return 1
                mode="${BASH_REMATCH[1]}"
                detail="${BASH_REMATCH[2]-}"
                detail="${detail#"${detail%%[![:blank:]]*}"}"
                detail="${detail%"${detail##*[![:blank:]]}"}"
                case "$mode/$detail" in
                    */|*/Security) ;;
                    'Full/(smb0): absent'|'Full/(smb0): 0'|'Full/(smb0): false') ;;
                    'Reduced/(smb0): 1'|'Reduced/(smb0): true') ;;
                    'Permissive/(smb0, smb1): 1'|'Permissive/(smb0, smb1): true') ;;
                    *) return 1 ;;
                esac ;;
        esac
    done <<< "$1"
    [ "$modes" = 1 ] || return 1
    printf '%s\n' "$mode"
}

policy_matches() {
    local line mode="$2" coih=0 paired=0 current='' older='' current_n=0 older_n=0
    [ "$(policy_mode "$1")" = "$mode" ] || return 1
    [ "$mode" = Reduced ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        case "$line" in
            "Current OS environment: "*)
                current_n=$((current_n + 1)); current="${line#*: }" ;;
            "OS Type: "*) older_n=$((older_n + 1)); older="${line#*: }" ;;
            *": Paired") paired=$((paired + 1)) ;;
            *": Unpaired"|*": Not Paired") return 1 ;;
            *"(coih):"*)
                coih=$((coih + 1))
                [[ "$line" == *"(coih): absent" ]] || return 1 ;;
        esac
    done <<< "$1"
    [ "$paired" = 1 ] && [ "$coih" = 1 ] && [ "$current_n" -le 1 ] && [ "$older_n" -le 1 ] &&
        { [ "$current" = 'one true recoveryOS' ] ||
          { [ "$current_n" = 0 ] && [ "$older" = 'one true recoveryOS' ]; }; }
}

digest_image() {
    local reply
    if [ -x /sbin/sha256 ]; then
        /sbin/sha256 -q "$1"
    elif [ -x /usr/bin/shasum ]; then
        reply=$(/usr/bin/shasum -a 256 "$1") || return 1
        printf '%s\n' "${reply%% *}"
    elif [ -x /usr/bin/openssl ]; then
        reply=$(/usr/bin/openssl dgst -sha256 "$1") || return 1
        printf '%s\n' "${reply##* }"
    else
        return 1
    fi
}

main() {
    local lab_info data_info orig_info lab_group data_group orig_group ct
    local inventory container_count volume_count container_index=-1 i lab_policy orig_policy orig_mode lab_mode identity
    [ "$(/usr/bin/id -u)" = 0 ] &&
        [ "$(/usr/sbin/sysctl -n hw.model 2>/dev/null)" = Mac17,6 ] || stop 'Recovery model'
    [ -d /System/Installation/CDIS ] || stop 'Recovery environment'
    lab_info=$(mount_info "$LAB") && data_info=$(mount_info "$DATA") &&
        orig_info=$(mount_info "$ORIGINAL") || stop 'named volume mount'
    mount_matches "$lab_info" "$LAB" 'iLinux Boot Lab' &&
        mount_matches "$data_info" "$DATA" 'iLinux Boot Lab - Data' &&
        mount_matches "$orig_info" "$ORIGINAL" 'Macintosh HD' || stop 'internal volume identity'
    [ "$(/usr/bin/plutil -extract ProductBuildVersion raw -o - \
        "$LAB/System/Library/CoreServices/SystemVersion.plist" 2>/dev/null)" = 26B131 ] ||
        stop 'Lab build'
    lab_group=$(plist "$lab_info" APFSVolumeGroupID string) &&
        data_group=$(plist "$data_info" APFSVolumeGroupID string) &&
        orig_group=$(plist "$orig_info" APFSVolumeGroupID string) || stop 'volume groups'
    [[ "$lab_group" =~ $UUID && "$data_group" = "$lab_group" &&
       "$orig_group" =~ $UUID && "$orig_group" != "$lab_group" ]] || stop 'group separation'
    ct=$(plist "$lab_info" APFSContainerReference string) || stop 'Lab container'
    [[ "$ct" =~ ^disk[0-9]+$ && "$ct" = "$(plist "$data_info" APFSContainerReference string)" &&
       "$ct" = "$(plist "$orig_info" APFSContainerReference string)" ]] || stop 'container binding'
    inventory=$(/usr/sbin/diskutil apfs list -plist 2>/dev/null) || stop 'APFS inventory'
    container_count=$(plist "$inventory" Containers array) || stop 'APFS inventory shape'
    [[ "$container_count" =~ ^[0-9]{1,3}$ ]] && [ "$container_count" -le 128 ] || stop 'APFS inventory shape'
    for ((i=0; i<container_count; i++)); do
        [ "$(plist "$inventory" "Containers.$i.ContainerReference" string)" = "$ct" ] || continue
        [ "$container_index" = -1 ] || stop 'duplicate container'
        container_index=$i
    done
    [ "$container_index" != -1 ] || stop 'Lab container missing'
    volume_count=$(plist "$inventory" "Containers.$container_index.Volumes" array) || stop 'volume inventory shape'
    [[ "$volume_count" =~ ^[0-9]{1,3}$ ]] && [ "$volume_count" -le 256 ] || stop 'volume inventory shape'
    role_matches "$lab_info" System && role_matches "$data_info" Data &&
        role_matches "$orig_info" System || stop 'System and Data roles'
    lab_policy=$(/usr/bin/bputil -d -v "$lab_group" 2>/dev/null) &&
        orig_policy=$(/usr/bin/bputil -d -v "$orig_group" 2>/dev/null) || stop 'read-only policy'
    orig_mode=$(policy_mode "$orig_policy") || stop 'Macintosh HD policy format'
    [ "$orig_mode" = Full ] || stop 'Macintosh HD Full Security mismatch'
    lab_mode=$(policy_mode "$lab_policy") || stop 'Lab policy format'
    [ "$lab_mode" = Reduced ] || stop 'Lab Reduced Security mismatch'
    policy_matches "$lab_policy" Reduced || stop 'Lab pairing or prior custom reference'
    [ -d "$KIT" ] && [ ! -L "$KIT" ] && [ -f "$IMAGE" ] && [ ! -L "$IMAGE" ] ||
        stop 'staged fileset path'
    [ "$(/usr/bin/stat -f '%u:%Lp' "$KIT")" = '0:700' ] &&
        [ "$(/usr/bin/stat -f '%u:%Lp' "$IMAGE")" = '0:600' ] || stop 'staged file ownership'
    [ "$(/usr/bin/stat -f %z "$IMAGE")" = 153190400 ] || stop 'staged file length'
    identity=$(/usr/bin/stat -f '%d:%i:%z:%m:%c' "$IMAGE") || stop 'staged file metadata'
    [ "$(digest_image "$IMAGE" 2>/dev/null)" = "$EXPECTED_SHA" ] &&
        [ "$(/usr/bin/stat -f '%d:%i:%z:%m:%c' "$IMAGE")" = "$identity" ] ||
        stop 'staged file SHA-256'
    [ "$(plist "$(mount_info "$LAB")" APFSVolumeGroupID string)" = "$lab_group" ] &&
        [ "$(plist "$(mount_info "$DATA")" APFSVolumeGroupID string)" = "$data_group" ] ||
        stop 'last target check'
    printf 'RAM1 exact file verified for iLinux Boot Lab. Keep recording off while Apple authenticates.\n'
    if /usr/bin/kmutil configure-boot --custom-boot-object "$IMAGE" --volume "$LAB" --compress </dev/tty; then
        printf 'RAM1 Apple writer finished. Return to Macintosh HD for exact readback before any RAM1 boot.\n'
    else
        stop 'Apple writer outcome unconfirmed'
    fi
}

if [ "$#" -ne 1 ] || [ "$1" != --enroll-approved ]; then
    stop 'missing approved enrollment invocation'
fi

main
)
